"""Pobiera NMT (WCS) i ortofotomape (WMS) GUGiK dla Rakowa, rownolegle. Uklad lokalny: x=E-644200, y=N-313800."""
import requests,sys,os
from concurrent.futures import ThreadPoolExecutor
E0,N0=644200,313800
O=os.path.join(os.path.dirname(__file__),'../data/raw')
W='https://mapy.geoportal.gov.pl/wss/service/PZGIK/'
def get(name,url,params,t=20):
    p=f'{O}/{name}'
    if os.path.exists(p): return name+' cached'
    for i in range(2):
        try:
            r=requests.get(url,params=params,timeout=t)
            ct=r.headers.get('content-type','')
            if r.ok and 'xml' not in ct and 'html' not in ct and len(r.content)>2000:
                open(p,'wb').write(r.content); return f'{name} ok {len(r.content)} {ct}'
            err=f'{r.status_code} {ct} {r.text[:300]}'
        except Exception as e: err=repr(e)[:200]
    return f'{name} FAIL {err}'
jobs=[]
def dtm(n,x0,y0,x1,y1,s=1):
    jobs.append((n,W+'NMT/GRID1/WCS/DigitalTerrainModelFormatTIFF',[('SERVICE','WCS'),('VERSION','2.0.1'),('REQUEST','GetCoverage'),('COVERAGEID','DTM_PL-KRON86-NH_TIFF'),('FORMAT','image/tiff'),('SUBSET',f'x({E0+x0},{E0+x1})'),('SUBSET',f'y({N0+y0},{N0+y1})')]+([('SCALEFACTOR',str(s))] if s!=1 else [])))
def orto(n,x0,y0,x1,y1,px,res='HighResolution'):
    jobs.append((n,W+'ORTO/WMS/'+res,dict(SERVICE='WMS',VERSION='1.1.1',REQUEST='GetMap',LAYERS='Raster',STYLES='',SRS='EPSG:2180',BBOX=f'{E0+x0},{N0+y0},{E0+x1},{N0+y1}',WIDTH=px,HEIGHT=px,FORMAT='image/jpeg')))
for i in range(2):
    for j in range(2):
        if (i,j)!=(0,1): dtm(f'dtm_{i}{j}.tif',-900+i*900,-900+j*900,i*900,j*900)
orto('orto_podole.jpg',-60,-110,100,50,1600,'StandardResolution')
orto('orto_far.jpg',-4000,-4000,4000,4000,3000,'StandardResolution')
for i in range(3):
    for j in range(3): dtm(f'dtm_01_{i}{j}.tif',-900+i*300,j*300,-600+i*300,300+j*300)
for i in range(4):
    for j in range(4): orto(f'orto_{i}{j}.jpg',-900+i*450,-900+j*450,-450+i*450,-450+j*450,2250,'StandardResolution')
if __name__=='__main__':
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(lambda a:get(*a),jobs): print(r,flush=True)
