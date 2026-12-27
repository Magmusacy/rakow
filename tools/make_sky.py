"""CC0 HDRI (Poly Haven) -> game/assets/sky.jpg (gorna polkula, 4096x1024+, kodowanie: v=(L/S)^(1/G)) + sky_env.bin (256x128 float16 RGBA, bez tarczy slonca) + sky.json"""
import requests,os,json,sys
os.environ['OPENCV_IO_ENABLE_OPENEXR']='1'
import cv2,numpy as np
N=sys.argv[1] if len(sys.argv)>1 else 'table_mountain_1_puresky'
p=f'data/raw/{N}.hdr'
if not os.path.exists(p):
    u=requests.get(f'https://api.polyhaven.com/files/{N}',timeout=20).json()['hdri']['4k']['hdr']['url']
    open(p,'wb').write(requests.get(u,timeout=50).content)
a=cv2.imread(p,cv2.IMREAD_UNCHANGED)[...,::-1].astype(np.float32); H,W=a.shape[:2]
L=a@np.array([.2126,.7152,.0722],np.float32)
y,x=np.unravel_index(L[:H//2+20].argmax(),(H//2+20,W)); 
m=L>L.max()*.3; ys,xs=np.nonzero(m); el=90-ys.mean()/H*180; u=xs.mean()/W
print('max',L.max(),'sun el',el,'u',u,'median',np.median(L[:H//2]),'p99.9',np.percentile(L[:H//2],99.9))
S,G=12.,2.6
up=a[:H//2+32]            # do ~1.4 st. pod horyzontem
v=np.clip(up/S,0,1)**(1/G); rng=np.random.default_rng(1); v=v+(rng.random(v.shape)-.5)/255
cv2.imwrite('game/assets/sky.jpg',(np.clip(v,0,1)*255+.5).astype(np.uint8)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,97,cv2.IMWRITE_JPEG_SAMPLING_FACTOR,cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
e=np.minimum(a,40); e=cv2.resize(e,(256,128),interpolation=cv2.INTER_AREA)
# dolna polkula = odbite swiatlo od trawy i ziemi
hor=e[58:64].mean((0,1)); g=np.array([.30,.27,.15],np.float32)*hor*.55
t=np.clip((np.arange(128)-64)/6,0,1)[:,None,None]; e=e*(1-t)+g*t
np.concatenate([e,np.ones((128,256,1))],2).astype('<f2').tofile('game/assets/sky_env.bin')
d=30; sun=a[max(0,y-d):y+d,max(0,x-d):x+d]; c=sun[L[max(0,y-d):y+d,max(0,x-d):x+d]>L.max()*.1].mean(0)
json.dump({'S':S,'G':G,'rows':int(up.shape[0]),'H':H,'sun_u':float(u),'sun_el':float(el),'horizon':[float(t) for t in hor],'src':N},open('game/assets/sky.json','w'))
print(open('game/assets/sky.json').read(),'sun col',c/c.max(),os.path.getsize('game/assets/sky.jpg'))
