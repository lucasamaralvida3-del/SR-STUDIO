#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
typedef struct{float x,y,z;}V;
static inline V v(float x,float y,float z){V r={x,y,z};return r;}
static inline V add(V a,V b){return v(a.x+b.x,a.y+b.y,a.z+b.z);}
static inline V sub(V a,V b){return v(a.x-b.x,a.y-b.y,a.z-b.z);}
static inline V mul(V a,float s){return v(a.x*s,a.y*s,a.z*s);}
static inline V had(V a,V b){return v(a.x*b.x,a.y*b.y,a.z*b.z);}
static inline float dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static inline V cross(V a,V b){return v(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x);}
static inline V norm(V a){return mul(a,1/sqrtf(dot(a,a)));}
static inline float mn(float a,float b){return a<b?a:b;} static inline float mx(float a,float b){return a>b?a:b;}
typedef struct{uint64_t s;}R;
static inline uint32_t nx(R*r){uint64_t o=r->s;r->s=o*6364136223846793005ULL+1442695040888963407ULL;uint32_t x=((o>>18)^o)>>27,t=o>>59;return(x>>t)|(x<<((-t)&31));}
static inline float U(R*r){return (nx(r)>>8)*(1.0f/16777216.0f);}
/* primitivas: 0 capsula, 1 caixa, 2 cilindro com tampas (eixo a-b) */
typedef struct{int kind,mat,set;V a,b;float r;V lo,hi;}P;
typedef struct{V lo,hi;int l,r,s,n;}N;
#define MAXP 60000
static P prim[MAXP];static int np;static N node[2*MAXP];static int nn;static int idx[MAXP];
static int push(P p){V e=v(p.r,p.r,p.r);if(p.kind==1){p.lo=p.a;p.hi=p.b;}else{p.lo=sub(v(mn(p.a.x,p.b.x),mn(p.a.y,p.b.y),mn(p.a.z,p.b.z)),e);p.hi=add(v(mx(p.a.x,p.b.x),mx(p.a.y,p.b.y),mx(p.a.z,p.b.z)),e);}prim[np]=p;return np++;}
static void cap(V a,V b,float r,int m,int s){P p={0,m,s,a,b,r};push(p);}
static void cyl(V a,V b,float r,int m,int s){P p={2,m,s,a,b,r};push(p);}
static void box(V a,V b,int m,int s){P p={1,m,s,a,b,0};push(p);}
static int axis;static int cmp(const void*a,const void*b){P*p=&prim[*(int*)a],*q=&prim[*(int*)b];float x=((float*)&p->lo)[axis]+((float*)&p->hi)[axis],y=((float*)&q->lo)[axis]+((float*)&q->hi)[axis];return x<y?-1:x>y;}
static int build(int s,int n){int me=nn++;V lo=v(1e9,1e9,1e9),hi=v(-1e9,-1e9,-1e9);for(int i=s;i<s+n;i++){P*p=&prim[idx[i]];lo=v(mn(lo.x,p->lo.x),mn(lo.y,p->lo.y),mn(lo.z,p->lo.z));hi=v(mx(hi.x,p->hi.x),mx(hi.y,p->hi.y),mx(hi.z,p->hi.z));}
 node[me].lo=lo;node[me].hi=hi;node[me].s=s;node[me].n=n;node[me].l=-1;if(n>3){V d=sub(hi,lo);axis=d.x>d.y?(d.x>d.z?0:2):(d.y>d.z?1:2);qsort(idx+s,n,sizeof(int),cmp);int h=n/2;int l=build(s,h);int r=build(s+h,n-h);node[me].l=l;node[me].r=r;}return me;}
static void finish(void){for(int i=0;i<np;i++)idx[i]=i;nn=0;build(0,np);}
typedef struct{float t;V n;int p;}H;
static inline int hitp(const P*p,V o,V d,float tmax,float*T,V*n){
 if(p->kind==1){float t0=-1e9,t1=1e9;int ax=0;float sg=0;for(int i=0;i<3;i++){float oo=((float*)&o)[i],dd=((float*)&d)[i],l=((float*)&p->a)[i],h=((float*)&p->b)[i];float inv=1/(fabsf(dd)<1e-9f?1e-9f:dd);float a=(l-oo)*inv,b=(h-oo)*inv;float s=-1;if(a>b){float q=a;a=b;b=q;s=1;}if(a>t0){t0=a;ax=i;sg=s;}if(b<t1)t1=b;}if(t0>t1||t1<1e-3f)return 0;if(t0<1e-3f)return 0;if(t0>=tmax)return 0;*T=t0;*n=v(0,0,0);((float*)n)[ax]=sg;return 1;}
 V ba=sub(p->b,p->a),oa=sub(o,p->a);float baba=dot(ba,ba),bard=dot(ba,d),baoa=dot(ba,oa),rdoa=dot(d,oa),oaoa=dot(oa,oa);
 float a=baba-bard*bard,b=baba*rdoa-baoa*bard,c=baba*oaoa-baoa*baoa-p->r*p->r*baba,h=b*b-a*c;
 if(h<0)return 0;
 float t=(-b-sqrtf(h))/mx(a,1e-9f),y=baoa+t*bard;
 if(y>0&&y<baba){if(t<1e-3f||t>=tmax)return 0;*T=t;V q=sub(add(oa,mul(d,t)),mul(ba,y/baba));*n=mul(q,1/p->r);return 1;}
 if(p->kind==0){V oc=y<=0?oa:sub(o,p->b);b=dot(d,oc);c=dot(oc,oc)-p->r*p->r;h=b*b-c;if(h>0){t=-b-sqrtf(h);if(t<1e-3f||t>=tmax)return 0;*T=t;*n=mul(add(oc,mul(d,t)),1/p->r);return 1;}return 0;}
 t=((y<0?0:baba)-baoa)/(fabsf(bard)<1e-9f?1e-9f:bard);if(fabsf(b+a*t)<sqrtf(h)){if(t<1e-3f||t>=tmax)return 0;*T=t;*n=mul(ba,(y<0?-1:1)/sqrtf(baba));return 1;}return 0;}
static int trace(V o,V d,float tmax,int mask,H*out,int any){if(!np)return 0;int st[64],sp=0,found=0;st[sp++]=0;V inv=v(1/(fabsf(d.x)<1e-9f?1e-9f:d.x),1/(fabsf(d.y)<1e-9f?1e-9f:d.y),1/(fabsf(d.z)<1e-9f?1e-9f:d.z));out->t=tmax;
 while(sp){N*n=&node[st[--sp]];float ax=(n->lo.x-o.x)*inv.x,bx=(n->hi.x-o.x)*inv.x,ay=(n->lo.y-o.y)*inv.y,by=(n->hi.y-o.y)*inv.y,az=(n->lo.z-o.z)*inv.z,bz=(n->hi.z-o.z)*inv.z;
  float t0=mx(mx(mn(ax,bx),mn(ay,by)),mn(az,bz)),t1=mn(mn(mx(ax,bx),mx(ay,by)),mx(az,bz));if(t1<mx(t0,0)||t0>out->t)continue;
  if(n->l<0){for(int i=n->s;i<n->s+n->n;i++){P*p=&prim[idx[i]];if(!(p->set&mask))continue;float t;V nn_;if(hitp(p,o,d,out->t,&t,&nn_)){out->t=t;out->n=nn_;out->p=idx[i];found=1;if(any)return 1;}}}
  else{st[sp++]=n->l;st[sp++]=n->r;}}
 return found;}
static inline void basis(V n,V*a,V*b){V u=fabsf(n.x)>.9f?v(0,1,0):v(1,0,0);*a=norm(cross(u,n));*b=cross(n,*a);}
static V coss(V n,R*r){float u=U(r),w=6.2831853f*U(r),s=sqrtf(u);V a,b;basis(n,&a,&b);return norm(add(add(mul(a,s*cosf(w)),mul(b,s*sinf(w))),mul(n,sqrtf(mx(0,1-u)))));}
static V gloss(V refl,float rough,R*r){if(rough<=0)return refl;float al=rough*rough,u=U(r),w=6.2831853f*U(r);float ct=sqrtf((1-u)/(1+(al*al-1)*u)),s=sqrtf(mx(0,1-ct*ct));V a,b;basis(refl,&a,&b);return norm(add(add(mul(a,s*cosf(w)),mul(b,s*sinf(w))),mul(refl,ct)));}
static inline float hsh(int x,int y,int s){uint32_t h=x*374761393u+y*668265263u+s*2147483647u;h=(h^(h>>13))*1274126177u;return((h^(h>>16))&0xffffff)/16777216.0f;}
static V hue(float h,float s,float l){h=h-floorf(h);float r=fabsf(h*6-3)-1,g=2-fabsf(h*6-2),b=2-fabsf(h*6-4);r=mx(0,mn(1,r));g=mx(0,mn(1,g));b=mx(0,mn(1,b));return v(l*(1-s+s*r),l*(1-s+s*g),l*(1-s+s*b));}
