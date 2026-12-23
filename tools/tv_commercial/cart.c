#include "rt.h"
#include <pthread.h>
/* Carrinho de supermercado em metal cromado. Camadas: 1 atras, 2 frente, 3 chao (sombra e reflexo). */
enum{CHROME=1,TUBE,RED,RUBBER,HUB,ZINC};
#define BACK 1
#define FRONT 2
#define ALL 3
static V L(V a,V b,float t){return add(mul(a,1-t),mul(b,t));}
static void grid(V tr,V tf,V br,V bf,int nv,int nh,int set){ /* painel de arame */
 for(int i=0;i<=nv;i++){float t=(float)i/nv;cap(L(tr,tf,t),L(br,bf,t),.27f,CHROME,set);}
 for(int j=1;j<nh;j++){float t=(float)j/nh;cap(L(tr,br,t),L(tf,bf,t),.34f,CHROME,set);}}
static void tube(V*p,int n,float r,int m,int set){for(int i=0;i+1<n;i++)cap(p[i],p[i+1],r,m,set);}
static void bend(V a,V c,V b,int k,V*o){for(int i=0;i<=k;i++){float t=(float)i/k;o[i]=add(add(mul(a,(1-t)*(1-t)),mul(c,2*t*(1-t))),mul(b,t*t));}}
static void model(void){
 V T[2][2],B[2][2]; /* [lado][0 tras,1 frente] ; lado 1 = perto da camera */
 for(int s=0;s<2;s++){float k=s?1:-1;T[s][0]=v(-43,99,28*k);T[s][1]=v(52,93,22.5f*k);B[s][0]=v(-33,56,21*k);B[s][1]=v(41,59,17*k);}
 for(int s=0;s<2;s++){int set=s?FRONT:BACK;grid(T[s][0],T[s][1],B[s][0],B[s][1],21,8,set);cap(T[s][0],T[s][1],.95f,TUBE,set);cap(B[s][0],B[s][1],.62f,CHROME,set);
  V a=L(T[s][0],B[s][0],.33f),b=L(T[s][1],B[s][1],.33f);float k=s?.55f:-.55f;a.z+=k;b.z+=k;cap(a,b,.55f,CHROME,set);}
 grid(T[0][1],T[1][1],B[0][1],B[1][1],10,8,FRONT);cap(T[0][1],T[1][1],.95f,TUBE,FRONT);cap(B[0][1],B[1][1],.62f,CHROME,FRONT);
 grid(T[0][0],T[1][0],B[0][0],B[1][0],12,6,BACK);cap(T[0][0],T[1][0],.8f,TUBE,BACK);
 grid(B[0][0],B[0][1],B[1][0],B[1][1],18,9,BACK);
 /* assento dobrado atras */
 {V a=v(-38,95,-25),b=v(-38,95,25),c=v(-28,70,-23),d=v(-28,70,23);grid(a,b,c,d,12,4,BACK);}
 for(int s=0;s<2;s++){float k=s?1:-1;
  /* braco e cabo */
  V o[13];bend(v(-41,86,28.6f*k),v(-52,104,28.6f*k),v(-62,106,28.6f*k),10,o);tube(o,11,1.25f,TUBE,BACK);cap(v(-41,86,28.6f*k),v(-33,58,23*k),1.25f,TUBE,BACK);
  /* chassi */
  V q[13];bend(v(-36,60,24*k),v(-47,18,25.5f*k),v(-26,17,25*k),12,q);tube(q,13,1.35f,TUBE,BACK);
  V e[13];bend(v(-26,17,25*k),v(20,16,22*k),v(52,17,17*k),12,e);tube(e,13,1.35f,TUBE,BACK);
  cap(v(33,17,19.6f*k),v(37,58,17.2f*k),1.15f,TUBE,BACK);
  cap(v(-26,17,25*k),v(-20,56,21.4f*k),1.0f,TUBE,BACK);
  /* rodizios */
  float X[2]={-38,47},Z[2]={25.2f*k,17.6f*k};
  for(int w=0;w<2;w++){float x=X[w],z=Z[w];cyl(v(x,13.2f,z),v(x,17.6f,z),1.5f,ZINC,BACK);cyl(v(x,12.4f,z),v(x,13.6f,z),3.1f,ZINC,BACK);
   float c=x-2.6f;for(int g=-1;g<2;g+=2){cap(v(x+1.2f,12.6f,z+2.25f*g),v(c,6.3f,z+2.25f*g),.62f,ZINC,BACK);cap(v(x-2.6f,12.6f,z+2.25f*g),v(c,6.3f,z+2.25f*g),.62f,ZINC,BACK);cap(v(x-.7f,12.6f,z+2.25f*g),v(c,6.3f,z+2.25f*g),.62f,ZINC,BACK);}
   cyl(v(c,6.3f,z-1.55f),v(c,6.3f,z+1.55f),6.3f,RUBBER,BACK);cyl(v(c,6.3f,z-1.7f),v(c,6.3f,z+1.7f),4.3f,HUB,BACK);cyl(v(c,6.3f,z-3.0f),v(c,6.3f,z+3.0f),1.05f,ZINC,BACK);}
 }
 cap(v(-62,106,-28.6f),v(-62,106,28.6f),1.2f,TUBE,BACK);cap(v(-62,106,-24.5f),v(-62,106,24.5f),2.15f,RED,BACK);
 cap(v(-38,20,-25),v(-38,20,25),1.2f,TUBE,BACK);cap(v(47,17,-17),v(47,17,17),1.2f,TUBE,BACK);
 for(int i=0;i<=11;i++){float t=i/11.f;cap(v(-30,18.6f,-23+46*t),v(50,18.6f,-16.5f+33*t),.3f,CHROME,BACK);}
 for(int i=0;i<=5;i++){float t=i/5.f,h=24-7*t;cap(v(-30+80*t,18.2f,-h),v(-30+80*t,18.2f,h),.45f,CHROME,BACK);}
}
/* o corredor em volta: teto com lampadas, gondolas dos dois lados e piso claro */
static V shelf(float x,float y,int side){int row=(int)floorf(y/36);float in=y/36-row;if(in>.93f)return v(1.5f,1.45f,1.35f);if(in<.07f)return v(.75f,.75f,.76f);int cell=(int)floorf(x/11);float h=hsh(cell,row,side),fill=.55f+.35f*hsh(cell,row,side+9);if(in>fill+.07f)return v(.12f,.11f,.11f);V c=hue(h*1.7f+.02f*row,.35f+.35f*hsh(cell,row,side+3),.30f+.6f*hsh(cell,row,side+5));return c;}
static V around(V o,V d){float best=1e9;V c=v(.4f,.4f,.42f);
 if(d.y>1e-4f){float t=(430-o.y)/d.y;if(t<best){best=t;float x=o.x+d.x*t,z=o.z+d.z*t;float ux=fabsf(fmodf(fabsf(x+90)+0,210)-105),uz=fabsf(fmodf(fabsf(z)+130,260)-130);c=(ux<24&&uz<95)?v(15,14.6f,13.8f):v(.30f,.30f,.31f);float f=expf(-(x*x+z*z)*2e-7f);c=mul(c,f);}}
 if(d.y<-1e-4f){float t=(0-o.y)/d.y;if(t<best){best=t;float x=o.x+d.x*t,z=o.z+d.z*t;float g=(fmodf(fabsf(x),60)<.8f||fmodf(fabsf(z),60)<.8f)?.18f:.34f;c=v(g*1.02f,g,g*.96f);}}
 for(int s=0;s<2;s++){float Z=s?620:-240;if(d.z*(s?1:-1)>1e-4f){float t=(Z-o.z)/d.z;if(t<best&&t>0){float x=o.x+d.x*t,y=o.y+d.y*t;if(y<216){best=t;float m=fmodf(fabsf(x+40),310);c=m<95?v(.035f,.035f,.04f):mul(shelf(x,y,s*17),s?.75f:.95f);}else if(y<430){best=t;c=v(.16f,.16f,.17f);}}}}
 return c;}
static V shade(V o,V d,R*r,int depth0,H*first){V thr=v(1,1,1),sum=v(0,0,0);
 for(int b=depth0;b<7;b++){H h;float tf=d.y<-1e-4f?-o.y/d.y:1e9;int got;if(first){h=*first;got=1;first=0;}else got=trace(o,d,mn(tf,5000),ALL,&h,0);
  if(!got){sum=add(sum,had(thr,around(o,d)));if(tf<1e8&&b<3){/* o piso visto no metal recebe a sombra do carrinho */
     V q=add(o,mul(d,tf-.02f));H g;if(trace(q,coss(v(0,1,0),r),600,ALL,&g,1)){V k=had(thr,around(o,d));sum=sub(sum,mul(k,.8f));}}break;}
  P*p=&prim[h.p];V x=add(o,mul(d,h.t)),n=h.n;if(dot(n,d)>0)n=mul(n,-1);float c=mx(0,-dot(n,d)),f=powf(1-c,5);V rf=add(d,mul(n,2*c));
  o=add(x,mul(n,.01f));
  if(p->mat==CHROME||p->mat==TUBE||p->mat==ZINC){V F0=p->mat==ZINC?v(.52f,.53f,.55f):v(.76f,.77f,.79f);float ro=p->mat==CHROME?.16f:p->mat==TUBE?.13f:.40f;d=gloss(rf,ro,r);if(dot(d,n)<=0)break;thr=had(thr,add(F0,mul(sub(v(1,1,1),F0),f)));}
  else{V al=p->mat==RED?v(.72f,.018f,.022f):p->mat==RUBBER?v(.035f,.036f,.040f):v(.50f,.51f,.53f);float F=.045f+.955f*f;float pr=mx(.15f,F);
   if(U(r)<pr){d=gloss(rf,p->mat==RED?.22f:.5f,r);if(dot(d,n)<=0)break;thr=mul(thr,F/pr);}else{d=coss(n,r);thr=mul(had(thr,al),(1-F)/(1-pr));}}
  float m=mx(thr.x,mx(thr.y,thr.z));if(b>2){if(U(r)>m)break;thr=mul(thr,1/m);}}
 return sum;}
static int W,Ht,SPP,LAYER;static float*img;static int nextrow;static pthread_mutex_t mu=PTHREAD_MUTEX_INITIALIZER;
extern V C0;static V eye,fw,rt_,up;static float span,X0,Y0;
static void*work(void*a){(void)a;for(;;){pthread_mutex_lock(&mu);int y=nextrow++;pthread_mutex_unlock(&mu);if(y>=Ht)return 0;R r={(uint64_t)y*7919+LAYER*131+17};for(int i=0;i<9;i++)nx(&r);
 for(int x=0;x<W;x++){V s=v(0,0,0);float al=0;for(int k=0;k<SPP;k++){
   float px=X0+(x+U(&r))/W*span,py=Y0-(y+U(&r))/Ht*span*Ht/W;V tgt=add(add(C0,mul(rt_,px)),mul(up,py));V d=norm(sub(tgt,eye));V o=add(eye,mul(d,400));H h;
   if(LAYER<3){if(!trace(o,d,9000,LAYER,&h,0))continue;
     V c=shade(o,d,&r,0,&h);float mm=mx(c.x,mx(c.y,c.z));if(mm>14)c=mul(c,14/mm);s=add(s,c);al+=1;}
   else{float t=d.y<0?-eye.y/d.y:-1;if(t<0)continue;V q=add(eye,mul(d,t));if(fabsf(q.x)>150||fabsf(q.z)>120)continue;q.y=.01f;
     /* sombra */float e=0,eo=0;for(int j=0;j<2;j++){V w=coss(v(0,1,0),&r);V c=around(q,w);float l=(c.x+c.y+c.z)/3;e+=l;H g;if(!trace(q,w,900,ALL,&g,1))eo+=l;}
     /* reflexo */float c0=-d.y,F=.05f+.95f*powf(1-c0,5);F=mn(F*.75f,.5f);V w=gloss(v(d.x,-d.y,d.z),.16f,&r);if(w.y<0)w.y=-w.y;H g;V cr=v(0,0,0);float hit=0;if(trace(q,w,900,ALL,&g,0)){hit=1;cr=shade(q,w,&r,1,0);float mm=mx(cr.x,mx(cr.y,cr.z));if(mm>8)cr=mul(cr,8/mm);}
     /* guarda: rgb = reflexo ponderado ; w = luz perdida (acumulada) */
     s=add(s,mul(cr,F));al+=F*hit;img[(Ht*W+y*W+x)*4]+=e;img[(Ht*W+y*W+x)*4+1]+=eo;}
  }
  float*o=img+(y*W+x)*4;o[0]=s.x/SPP;o[1]=s.y/SPP;o[2]=s.z/SPP;o[3]=al/SPP;}}
}
int main(int c,char**a){ /* camada largura altura amostras saida yaw pitch */
 LAYER=atoi(a[1]);W=atoi(a[2]);Ht=atoi(a[3]);SPP=atoi(a[4]);float yaw=atof(a[6])*.0174533f,pit=atof(a[7])*.0174533f;model();finish();fprintf(stderr,"%d pecas\n",np);
 float D=520;V c0=v(0,54,0);eye=add(c0,v(D*sinf(yaw)*cosf(pit),D*sinf(pit),D*cosf(yaw)*cosf(pit)));fw=norm(sub(c0,eye));rt_=norm(cross(fw,v(0,1,0)));up=cross(rt_,fw);
 /* alvo no plano que passa pelo centro */span=170;X0=-88;Y0=66;
 V keep=c0;(void)keep;/* tgt = c0 + ... */
 for(int i=0;i<np;i++){} 
 /* desloca o mundo: usa c0 como origem do plano */
 rt_=rt_;img=calloc((size_t)W*Ht*8,sizeof(float));
 /* mover primitivas para que c0 seja a origem seria pior para o piso: soma c0 no alvo */
 C0=c0;pthread_t t[2];for(int i=0;i<2;i++)pthread_create(t+i,0,work,0);for(int i=0;i<2;i++)pthread_join(t[i],0);
 FILE*f=fopen(a[5],"wb");fwrite(img,4,(size_t)W*Ht*8,f);fclose(f);return 0;}
V C0;
