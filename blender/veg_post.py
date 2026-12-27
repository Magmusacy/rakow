"""PNG z renderow -> WebP: downsample z premultiplikacja, rozlanie koloru pod alfa. Uruchamiac .venv/bin/python."""
import sys, os
import numpy as np
from PIL import Image
TMP=os.environ.get('VEG_TMP','/private/tmp/claude-502/s/508928195874/scratchpad/veg')
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
OUT=ROOT+'/game/assets/veg'

def down(a,f=2):
    h,w,c=a.shape
    return a.reshape(h//f,f,w//f,f,c).mean((1,3))

def dilate(rgb,a,default):
    """push-pull: wypelnia kolor pod przezroczystoscia srednia sasiadow."""
    w=(a>0.02).astype(np.float32)*a
    levels=[(rgb*w[...,None],w)]
    while min(levels[-1][1].shape)>1:
        c,wt=levels[-1]
        h,W=wt.shape
        c=np.pad(c,((0,h%2),(0,W%2),(0,0)),mode='edge'); wt=np.pad(wt,((0,h%2),(0,W%2)),mode='edge')
        h,W=wt.shape
        levels.append((c.reshape(h//2,2,W//2,2,3).sum((1,3)),wt.reshape(h//2,2,W//2,2).sum((1,3))))
    c,wt=levels[-1]
    acc=np.where(wt[...,None]>0,c/np.maximum(wt[...,None],1e-6),default)
    for c,wt in levels[-2::-1]:
        up=np.repeat(np.repeat(acc,2,0),2,1)[:wt.shape[0],:wt.shape[1]]
        own=c/np.maximum(wt[...,None],1e-6)
        k=np.clip(wt,0,1)[...,None]
        acc=own*k+up*(1-k)
    return acc

def process(dpath,npath,outd,outn,q=86,qn=80,boost=1.08,normal_dilate=True):
    d=np.asarray(Image.open(dpath).convert('RGBA'),np.float32)/255
    al=d[...,3:]; pm=down(np.concatenate([d[...,:3]*al,al],2))
    a=pm[...,3]; rgb=pm[...,:3]/np.maximum(a[...,None],1e-6)
    mean=(pm[...,:3].sum((0,1))/max(a.sum(),1))
    rgb=np.clip(dilate(rgb,a,mean),0,1)
    a2=np.clip(a*boost,0,1)
    Image.fromarray((np.dstack([rgb,a2])*255+.5).astype(np.uint8)).save(outd,quality=q,method=6,exact=True,alpha_quality=92)
    if npath:
        n=np.asarray(Image.open(npath).convert('RGBA'),np.float32)/255
        al=n[...,3:]; pm=down(np.concatenate([n[...,:3]*al,al],2))
        a=pm[...,3]; nn=pm[...,:3]/np.maximum(a[...,None],1e-6)
        nn=dilate(nn,a,np.array([.5,.5,1.0],np.float32))
        v=nn*2-1; v/=np.maximum(np.linalg.norm(v,axis=2,keepdims=True),1e-6)
        # pol rozdzielczosci dla normalnych: budzet wagi
        im=Image.fromarray(((v*.5+.5)*255+.5).astype(np.uint8))
        if im.width>=1024: im=im.resize((im.width//2,im.height//2),Image.LANCZOS)
        im.save(outn,quality=qn,method=6)

if __name__=='__main__':
    os.makedirs(OUT,exist_ok=True)
    for n in sys.argv[1:]:
        process(f'{TMP}/raw/{n}_d.png',f'{TMP}/raw/{n}_n.png',f'{OUT}/{n}_d.webp',f'{OUT}/{n}_n.webp')

def contact(names,path,cols=4,cell=480):
    from PIL import ImageDraw
    rows=(len(names)+cols-1)//cols
    S=Image.new('RGB',(cols*cell,rows*cell),(120,140,170))
    for i,n in enumerate(names):
        im=Image.open(f'{OUT}/{n}_d.webp').convert('RGBA'); im.thumbnail((cell,cell))
        x,y=(i%cols)*cell,(i//cols)*cell
        S.paste(im,(x,y),im); ImageDraw.Draw(S).text((x+4,y+4),n,fill=(255,255,255))
    S.save(path,quality=88)
