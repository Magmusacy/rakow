"""Kafle kory (1x1 m, bezszwowe), ktorych brak w game/assets/tex: brzoza i gorna (ruda) kora sosny.
.venv/bin/python blender/veg_bark.py   -> veg/bark_*_d.webp, _n.webp (R,G = normalna XY, B = roughness)"""
import os, numpy as np
from PIL import Image
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','game','assets','veg')
S=512; rng=np.random.default_rng(4)
def vnoise(fx,fy):
    g=rng.random((fy,fx))
    y,x=np.mgrid[0:S,0:S]/S
    x=x*fx; y=y*fy; ix=x.astype(int); iy=y.astype(int); tx=x-ix; ty=y-iy
    tx=tx*tx*(3-2*tx); ty=ty*ty*(3-2*ty)
    a=g[iy%fy,ix%fx]; b=g[iy%fy,(ix+1)%fx]; c=g[(iy+1)%fy,ix%fx]; d=g[(iy+1)%fy,(ix+1)%fx]
    return (a*(1-tx)+b*tx)*(1-ty)+(c*(1-tx)+d*tx)*ty
def fbm(fx,fy,o=4):
    v=0; a=.5
    for i in range(o): v=v+a*vnoise(fx<<i,fy<<i); a*=.5
    return v/(1-a*2)
def save(name,col,height,rough,strength):
    Image.fromarray((np.clip(col,0,1)*255).astype(np.uint8)).save(f'{OUT}/{name}_d.webp',quality=82,method=6)
    dx=(np.roll(height,-1,1)-np.roll(height,1,1))*strength; dy=(np.roll(height,1,0)-np.roll(height,-1,0))*strength
    n=np.dstack([-dx,-dy,np.ones_like(dx)]); n/=np.linalg.norm(n,axis=2,keepdims=True)
    out=np.dstack([n[...,0]*.5+.5,n[...,1]*.5+.5,np.full((S,S),rough)])
    Image.fromarray((out*255).astype(np.uint8)).save(f'{OUT}/{name}_n.webp',quality=82,method=6)
def c(r,g,b): return np.array([r,g,b])/255.0
def mix(a,b,t): return a*(1-t[...,None])+b*t[...,None]
os.makedirs(OUT,exist_ok=True)
# brzoza
col=mix(c(214,208,196),c(168,160,148),np.clip((fbm(4,6)-.45)*3,0,1))
col=mix(col,c(226,222,212),np.clip((fbm(3,24)-.55)*4,0,1))
h=fbm(6,48)*.3
y,x=np.mgrid[0:S,0:S]
mark=np.zeros((S,S))
for i in range(420):
    cx,cy=rng.integers(0,S,2); w=rng.integers(5,34); hh=rng.integers(1,4)
    dx=((x-cx+S//2)%S-S//2)/w; dy=((y-cy+S//2)%S-S//2)/hh
    mark=np.maximum(mark,np.clip(1.4-(dx*dx+dy*dy),0,1)*rng.uniform(.45,1))
scar=np.clip((fbm(5,4)-.62)*9,0,1)*np.clip(fbm(24,48)*2.4-.6,0,1)
col=mix(col,c(62,56,50),mark); col=mix(col,c(38,34,30),scar)
save('bark_birch',col,h-mark*.5+scar*(fbm(40,16)-.5)*2,0.75,2.5)
# sosna - gora: cienkie luszczace sie platki, pomaranczowo-rude
a=fbm(10,14); b=fbm(5,7); flake=np.floor(a*9)/9
col=mix(c(168,96,52),c(214,146,82),np.clip((flake-.3)*2.2,0,1))
col=mix(col,c(190,150,112),np.clip((b-.55)*4,0,1))
edge=(np.abs(flake-np.roll(flake,3,0))+np.abs(flake-np.roll(flake,3,1)))>0.05
col=col*(1-.38*edge[...,None])*(0.82+.36*fbm(48,24,3))[...,None]
save('bark_pinetop',col,flake*.8+fbm(32,32)*.2,0.8,3)
