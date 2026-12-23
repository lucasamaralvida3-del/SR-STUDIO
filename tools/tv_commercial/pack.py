#!/usr/bin/env python3
"""Junta as medidas do traçador e grava as imagens que o painel usa. Uso: pack.py <pasta dos .bin> plate cart"""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

WORK = sys.argv[1]
OUT = str(Path(__file__).resolve().parents[2] / "src/srstudio/assets/tv_commercial") + "/"


def aces(x): 
    x=x*.62; return np.clip((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0,1)
def load(p,w,h): return np.fromfile(p,np.float32).reshape(2,h,w,4)
def rgba(p,w,h):
    a=load(p,w,h)[0]; al=a[...,3:4]; c=np.where(al>1e-4,a[...,:3]/np.maximum(al,1e-4),0); c=aces(c)**(1/2.2)
    return Image.fromarray((np.concatenate([c,al],-1)*255+.5).clip(0,255).astype(np.uint8),'RGBA')
def floor(p,w,h):
    d=load(p,w,h); e=d[1]; sh=1-np.where(e[...,0]>0,e[...,1]/np.maximum(e[...,0],1e-6),1); sh=np.clip(sh,0,1)*.80
    r=d[0]; c=aces(r[...,:3])**(1/2.2); ra=r[...,3]
    al=1-(1-sh)*(1-ra*.85); rgb=np.where(al[...,None]>1e-4,c*.9/np.maximum(al[...,None],1e-4),0).clip(0,1)
    return Image.fromarray((np.concatenate([rgb,al[...,None]],-1)*255+.5).clip(0,255).astype(np.uint8),'RGBA')
def tone(x,e=1.0): return aces(x*e)**(1/2.2)
def plate():
    a=load(f'{WORK}/P1.bin',1440,270)[0][...,:3].copy()
    a=cv2.bilateralFilter(np.minimum(a,6),0,.30,4); a=cv2.GaussianBlur(a,(0,0),2.4)
    a=cv2.resize(a,(2016,540),interpolation=cv2.INTER_CUBIC).clip(0)
    y=np.linspace(0,1,540)[:,None,None]
    c=tone(a,.95*(1.06-.20*y))
    Image.fromarray((c*255).astype('uint8')).save(OUT+'corredor.webp',quality=82,method=6)
    d=load(f'{WORK}/P2.bin',1920,1080); al=d[0][...,3]; rows=al.mean(1)
    c=d[0][...,:3]/np.maximum(al[...,None],1e-3); m=np.clip(d[1][...,0],0,1)
    top=int(np.argmax(rows>.5)); edge=top+int(np.argmax(m[top:].mean(1)>.5)); print('topo',top/1080*1080,'painel',edge)
    dark=c.mean((1,2)); base=edge+20+int(np.argmax(dark[edge+20:]<.25*dark[edge+60])); print('rodape',base)
    floor_=next(i for i in range(base,1080) if dark[i]>2.2*dark[base+6]); print('piso',floor_)
    cc=c.copy(); mm=m.copy()
    cc[:floor_]=cv2.blur(c[:floor_],(401,1)); mm[:floor_]=cv2.blur(m[:floor_],(401,1))
    f=cv2.bilateralFilter(np.minimum(c[floor_:],4).astype(np.float32),0,.12,3); cc[floor_:]=cv2.blur(f,(5,1)); mm[floor_:]=cv2.blur(m[floor_:],(9,3))
    rgb=(tone(cc,.80)*255).astype('uint8'); 
    alpha=(cv2.blur(al,(401,1))*255).clip(0,255).astype('uint8')
    im=Image.fromarray(np.dstack([rgb,alpha]),'RGBA').crop((0,top,1920,1080)); im.save(OUT+'balcao.webp',quality=86,method=6)
    Image.fromarray((mm*255).astype('uint8')[top:]).save(OUT+'balcao-cor.webp',quality=80,method=6)
def fade(f):
    # Some antes do limite em que o traçador parou de medir: nenhuma borda reta no piso.
    a=np.asarray(f).copy(); al=a[...,3].astype(np.float32)/255; h,w=al.shape
    al=np.clip((al-.07)/.93,0,1); y,x=np.mgrid[0:h,0:w].astype(np.float32); d=np.sqrt(((x/w-.50)/.47)**2+((y/h-.80)/.215)**2)
    al*=np.clip((1-d)/.30,0,1)**.8; a[...,3]=(al*255).astype('uint8'); return Image.fromarray(a,'RGBA')
def cart():
    w,h=1700,1300
    for l,n in ((1,'fundo'),(2,'frente')): rgba(f'{WORK}/C{l}.bin',w,h).save(OUT+f'carrinho-{n}.webp',quality=84,method=6)
    f=floor(f'{WORK}/C3.bin',w,h).filter(ImageFilter.GaussianBlur(2.4)); f=fade(f).resize((w//2,h//2),Image.LANCZOS); f.save(OUT+'carrinho-chao.webp',quality=78,method=6)
for k in sys.argv[2:]: globals()[k]()
