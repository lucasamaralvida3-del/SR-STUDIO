#include "rt.h"
#include <pthread.h>
/* Supermercado: 1 = fundo desfocado, 2 = balcao e piso (com mascara da cor da campanha) */
enum{GOODS=1,STEEL,PANEL,TOP,KICK,LED,WALL};
static V colr[MAXP];
static void good(float x,float y,float z,float dx,float dz,int k,int s){int a=(int)(x*3)+(int)(z*7);float h=15+13*hsh(k,1,2),q=hsh(k,2,3);static const V pal[16]={{.60,.045,.04},{.74,.50,.05},{.06,.13,.40},{.05,.26,.10},{.78,.75,.68},{.36,.17,.07},{.66,.24,.04},{.20,.38,.55},{.80,.79,.77},{.30,.03,.06},{.70,.62,.42},{.10,.32,.34},{.55,.08,.05},{.82,.70,.20},{.45,.45,.44},{.14,.08,.05}};V c=mul(pal[(int)(hsh(k,3,4)*16)&15],.75f+.35f*hsh(k,a,5));
 float hw=dx*.46f,hd=dz*.46f;int id;if(q<.45f){P p={1,GOODS,s,v(x-hw,y,z-hd),v(x+hw,y+h,z+hd),0};id=push(p);}else{float r=mn(hw,hd);P p={2,GOODS,s,v(x,y,z),v(x,y+h,z),r};id=push(p);}colr[id]=c;}
static void model(void){
 for(int g=-6;g<=6;g++){float cx=g*265.f+60;float z0=-520,z1=-1750;P b={1,STEEL,1,v(cx-4,0,z1),v(cx+4,205,z0),0};colr[push(b)]=v(.55f,.55f,.56f);
  for(int l=0;l<5;l++){float y=14+l*38;P s={1,STEEL,1,v(cx-46,y-3,z1),v(cx+46,y,z0),0};colr[push(s)]=v(.82f,.82f,.82f);
   for(int i=0;i<118;i++){float z=z0-6-i*11.2f;if(hsh(i/4,l,g+40)>.93f)continue;int k=(i/4)*7+l*131+g*977;good(cx-38,y,z,13,10.5f,k,1);good(cx+38,y,z,13,10.5f,k+5,1);}
   for(int i=0;i<8;i++)good(cx-40+i*11.4f,y,z0+7,10.6f,11,l*31+g*77+i/4,1);
   P e={1,STEEL,1,v(cx-47,y-4,z0+14),v(cx+47,y,z0+15),0};colr[push(e)]=v(.9f,.9f,.88f);}
  P h={1,GOODS,1,v(cx-47,205,z0-2),v(cx+47,236,z0+3),0};colr[push(h)]=hsh(g,3,9)<.5f?v(.72f,.05f,.05f):v(.05f,.14f,.62f);}
 for(int l=0;l<6;l++){float y=14+l*38;P s={1,STEEL,1,v(-1900,y-4,-1995),v(1900,y,-1940),0};colr[push(s)]=v(.8f,.8f,.8f);for(int i=0;i<330;i++)good(-1870+i*11.4f,y,-1950,10.6f,11,l*57+i/5*3,1);}
 P w={1,WALL,1,v(-3000,0,-2010),v(3000,430,-2000),0};colr[push(w)]=v(.62f,.60f,.56f);
 P p={1,PANEL,2,v(-4000,7,-138),v(4000,53,-60),0};colr[push(p)]=v(.80f,.80f,.80f);
 P t={1,TOP,2,v(-4000,53,-142),v(4000,56,-55),0};colr[push(t)]=v(.86f,.86f,.86f);
 P k={1,KICK,2,v(-4000,0,-138),v(4000,7,-66),0};colr[push(k)]=v(.05f,.05f,.055f);
 P l={1,LED,2,v(-4000,52.2f,-58.8f),v(4000,53,-57),0};colr[push(l)]=v(5,4.8f,4.4f);}
static V ceil_(float x,float z){float ux=fabsf(fmodf(fabsf(x)+0,240)-120),uz=fabsf(fmodf(fabsf(z)+60,300)-150);if(ux<26&&uz<100)return v(13,12.6f,11.8f);return v(.50f,.50f,.50f);}
static V env(V o,V d,int*floorhit,float*tt){*floorhit=0;*tt=1e9;if(d.y>1e-5f){float t=(430-o.y)/d.y;V p=add(o,mul(d,t));if(fabsf(p.z)<2600&&fabsf(p.x)<4000)return ceil_(p.x,p.z);return v(.5f,.5f,.5f);}if(d.y<-1e-5f){*floorhit=1;*tt=-o.y/d.y;}return v(.5f,.5f,.5f);}
static int MASK=3;
static V path(V o,V d,R*r,V*pan,int spec0){V thr=v(1,1,1),sum=v(0,0,0);int isp=0,diffuse=0;
 for(int b=0;b<5;b++){H h;int fl;float tf;V e=env(o,d,&fl,&tf);int got=trace(o,d,fl?tf:9000,MASK,&h,0);
  V n,x,al;float ro=0,F0=.04f;int m=0;
  if(!got){if(!fl||tf>6000){sum=add(sum,had(thr,e));break;}x=add(o,mul(d,tf));n=v(0,1,0);float gx=fmodf(fabsf(x.x+31),82),gz=fmodf(fabsf(x.z+20),82);float a=(gx<.5f||gz<.5f)?.36f:.60f+.03f*hsh((int)floorf((x.x+31)/82),(int)floorf((x.z+20)/82),3);al=v(a,a*.975f,a*.93f);ro=.17f;F0=.05f;}
  else{P*p=&prim[h.p];m=p->mat;if(m==LED){sum=add(sum,had(thr,colr[h.p]));break;}x=add(o,mul(d,h.t));n=h.n;al=colr[h.p];ro=m==TOP?.14f:m==PANEL?.26f:m==GOODS?.35f:.45f;}
  if(dot(n,d)>0)n=mul(n,-1);float c=-dot(n,d),F=F0+(1-F0)*powf(1-c,5);if(!got)F*=.7f;if(m==PANEL&&!diffuse)isp=1;if(!isp&&!diffuse&&0)isp=0;
  o=add(x,mul(n,.02f));float pr=mx(.12f,mn(.9f,F));
  if(U(r)<pr&&m!=WALL){d=gloss(add(d,mul(n,2*c)),ro,r);if(dot(d,n)<=0)break;thr=mul(thr,F/pr);if(m==PANEL)isp=0;/* brilho do painel nao leva a cor */}
  else{if(m==WALL)pr=0,F=0;d=coss(n,r);thr=mul(had(thr,al),(1-F)/(1-pr));diffuse=1;}
  float mm=mx(thr.x,mx(thr.y,thr.z));if(b>1){if(U(r)>mm)break;thr=mul(thr,1/mm);}}
 float mm=mx(sum.x,mx(sum.y,sum.z));if(mm>14)sum=mul(sum,14/mm);if(isp)*pan=sum;(void)spec0;return sum;}
static int W,Ht,SPP,LAYER,nextrow;static float*img,AP;static pthread_mutex_t mu=PTHREAD_MUTEX_INITIALIZER;
static void*work(void*a){(void)a;for(;;){pthread_mutex_lock(&mu);int y=nextrow++;pthread_mutex_unlock(&mu);if(y>=Ht)return 0;R r={(uint64_t)y*7919+LAYER*131+17};for(int i=0;i<9;i++)nx(&r);
 for(int x=0;x<W;x++){V s=v(0,0,0),pa=v(0,0,0);float al=0;for(int k=0;k<SPP;k++){V eye=v(0,125,1400);
  float px=((x+U(&r))/W*5760-2880)/6,py=(1030-(y+U(&r))/Ht*1080)/6;float f=1.0f+95/1400.f;V d0=sub(v(px,py,0),eye);V foc=add(eye,mul(d0,f));
  if(LAYER==1){float q=sqrtf(U(&r))*AP,w=6.2831853f*U(&r);eye.x+=q*cosf(w);eye.y+=q*sinf(w);}
  V d=norm(sub(foc,eye)),pan=v(0,0,0);
  if(LAYER==2){H h;float tf=d.y<0?-eye.y/d.y:1e9;int g=trace(eye,d,mn(tf,9000),2,&h,0);if(!g){V q=add(eye,mul(d,tf));if(d.y>=0||q.z<-140)continue;}}
  V c=path(eye,d,&r,&pan,0);s=add(s,c);pa=add(pa,pan);al+=1;}
  float*o=img+(y*W+x)*4;o[0]=s.x/SPP;o[1]=s.y/SPP;o[2]=s.z/SPP;o[3]=al/SPP;img[(Ht*W+y*W+x)*4]=(pa.x+pa.y+pa.z)/mx(1e-6f,s.x+s.y+s.z);}}}
int main(int c,char**a){LAYER=atoi(a[1]);W=atoi(a[2]);Ht=atoi(a[3]);SPP=atoi(a[4]);AP=atof(a[6]);MASK=LAYER==1?1:3;model();finish();fprintf(stderr,"%d\n",np);img=calloc((size_t)W*Ht*8,4);pthread_t t[2];for(int i=0;i<2;i++)pthread_create(t+i,0,work,0);for(int i=0;i<2;i++)pthread_join(t[i],0);FILE*f=fopen(a[5],"wb");fwrite(img,4,(size_t)W*Ht*8,f);fclose(f);return 0;}
