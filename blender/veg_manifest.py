""".venv/bin/python blender/veg_manifest.py : obrobka impostorow i zapis game/assets/veg/manifest.json
Kolejnosc budowy (B = Blender -b -P): B veg_atlas.py -- <atlasy> ; veg_post.py <atlasy> ; veg_bark.py ;
B veg_trees.py ; B veg_impostor.py -- <drzewa> ; veg_manifest.py ; podglad: veg_render.py, veg_scene.py, veg_lodcheck.py"""
import os, json, glob
from veg_post import process, TMP, OUT
TREES=['pine','birch','alder','willow','osier','robinia','lime','maple','poplar','apple','cherry','walnut','spruce','bluespruce','thuja','juniper','junipergate','lilac']
ORDER=TREES+['hedge','forsythia','boxball','grass','reed','herbs']
BARK={'bark':'../tex/bark','bark_pine':'../tex/bark_pine','bark_willow':'../tex/bark_willow','bark_birch':'bark_birch','bark_pinetop':'bark_pinetop'}
species={}; used=set()
def brighten_inner():
    # ciemnozielony podklad jalowca przy bramie: atlas ~3x jasniejszy (liniowo), bo wnetrze korony lezy w cieniu
    from PIL import Image, ImageFilter
    import numpy as np
    im=Image.open(OUT+'/juniperd_d.webp').convert('RGBA').resize((384,384),Image.LANCZOS)
    a=np.asarray(im,np.float32)/255
    rgb=np.clip((a[...,:3]**2.2)*np.array([3.3,3.6,4.6]),0,1)**(1/2.2)
    al=np.asarray(im.getchannel('A').filter(ImageFilter.MaxFilter(3)),np.float32)/255
    Image.fromarray((np.dstack([rgb,al])*255+.5).astype(np.uint8)).save(OUT+'/juniperdin_d.webp',quality=75,method=6,exact=True)
for sp in ORDER:
    m=json.load(open(f'{TMP}/meta/{sp}.json'))
    m['kind']='tree' if sp in TREES else ('ground' if sp in ('grass','reed','herbs') else 'shrub')
    ip=f'{TMP}/meta/imp_{sp}.json'
    if os.path.exists(ip):
        for vn,imp in json.load(open(ip)).items():
            a=f"{TMP}/raw/{imp['albedo'][:-5]}.png"; n=f"{TMP}/raw/{imp['normal'][:-5]}.png"
            process(a,None,f"{OUT}/{imp['albedo']}",None,q=80,boost=1.2)
            process(n,None,f"{OUT}/{imp['normal']}",None,q=70,boost=1.0)
            m['variants'][vn]['impostor']=imp
    for v in m['variants'].values(): used|=set(v['materials'])
    species[sp]=m
import veg_farforest
veg_farforest.build(species, OUT)
mats={}
for n in sorted(used):
    if n.startswith('leaf_'):
        a=n[5:]; mats[n]={'albedo':a+'_d.webp','normal':a+'_n.webp','alphaTest':(.35 if a in ('pine','thuja','juniper','juniperd','juniperdin','grass') else .45),'doubleSided':True,'normalEncoding':'tangent_rgb'}
        if a=='juniperdin': mats[n]['normal']='juniperd_n.webp'; brighten_inner()
    else:
        p=BARK[n]; ext='jpg' if p.startswith('..') else 'webp'
        mats[n]={'albedo':f'{p}_d.{ext}','normal':f'{p}_n.webp','size':1.0,'normalEncoding':'rg_xy_b_roughness'}
notes={
 'vertexColor':'COLOR_0: R = AO (mnozyc albedo liniowe: albedo*R), G = podatnosc na wiatr 0..1, B = faza losowa karty/galezi, A = 1. NIE uzywac RGB jako tint.',
 'leafNormals':'normalne lisci sa wygiete sferycznie od srodka korony; nie odwracac ich dla tylnych scianek (bez faceDirection).',
 'barkUV':'UV kory w metrach (uv/size); v wzdluz galezi.',
 'leafUV':'UV atlasow lisci 0..1 (konwencja glTF).',
 'impostor':'8 klatek 256x384 w jednym rzedzie, orto, bez oswietlenia (albedo z AO^1.6 dla lisci, dopasowane do przyciemnienia samocieniem lod0; bez koloru translucency). Klatka k = widok z kierunku (sin(k*45),0,cos(k*45)) od drzewa do kamery (three.js). Quad frameWidth x frameHeight [m], srodek w (0,centerY,0), pomnozyc przez skale instancji. Normalne w przestrzeni widoku klatki (R w prawo, G w gore, B do kamery).'}
json.dump({'notes':notes,'materials':mats,'species':species},open(OUT+'/manifest.json','w'),indent=1)
tot=sum(os.path.getsize(f) for f in glob.glob(OUT+'/*'))
print('MB',round(tot/1e6,2))
