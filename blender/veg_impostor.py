"""Impostory 8-widokowe: -- gatunek [...]  -> raw/imp_<g>_<w>_{d,n}.png + meta/imp_<g>.json
Klatka k: kamera patrzy z kierunku (sin k45, 0, cos k45) w ukladzie three.js (k=0 od +Z, k=2 od +X)."""
import bpy, sys, os, math, json
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import veg_render as VR
OUT=VR.OUT
TMP=os.environ.get('VEG_TMP','/private/tmp/claude-502/s/508928195874/scratchpad/veg')
FW,FH=256,384

def mats(name,normal):
    m=bpy.data.materials.new('i_'+name); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    out=N('ShaderNodeOutputMaterial'); em=N('ShaderNodeEmission')
    leaf=name.startswith('leaf_'); base=name[5:] if leaf else name
    base=base.replace('juniperdin','juniperd')   # podklad: w impostorze bez rozjasnienia (brak tam cieni)
    d=f'{OUT}/{base}_d.webp'
    if not os.path.exists(d): d=f'{VR.TEX}/{base}_d.jpg'
    t=VR.tex(nt,d)
    if normal:
        geo=N('ShaderNodeNewGeometry')
        flip=N('ShaderNodeMapRange'); flip.inputs['To Min'].default_value=1; flip.inputs['To Max'].default_value=-1
        L(geo.outputs['Backfacing'],flip.inputs['Value'])
        nn=N('ShaderNodeVectorMath'); nn.operation='SCALE'; L(geo.outputs['Normal'],nn.inputs[0]); L(flip.outputs[0],nn.inputs['Scale'])
        sep=N('ShaderNodeSeparateXYZ'); L(nn.outputs[0],sep.inputs[0])
        neg=N('ShaderNodeMath'); neg.operation='MULTIPLY'; neg.inputs[1].default_value=-1; L(sep.outputs['Y'],neg.inputs[0])
        cmb=N('ShaderNodeCombineXYZ'); L(sep.outputs['X'],cmb.inputs['X']); L(sep.outputs['Z'],cmb.inputs['Y']); L(neg.outputs[0],cmb.inputs['Z'])
        ma=N('ShaderNodeVectorMath'); ma.operation='MULTIPLY_ADD'; L(cmb.outputs[0],ma.inputs[0])
        ma.inputs[1].default_value=(.5,.5,.5); ma.inputs[2].default_value=(.5,.5,.5); L(ma.outputs[0],em.inputs['Color'])
    else:
        att=N('ShaderNodeAttribute'); att.attribute_name='Color'
        sep=N('ShaderNodeSeparateColor'); L(att.outputs['Color'],sep.inputs[0])
        ao=N('ShaderNodeVectorMath'); ao.operation='SCALE'; L(t.outputs['Color'],ao.inputs[0]); pw=N('ShaderNodeMath'); pw.operation='POWER'; pw.inputs[1].default_value=1.6 if leaf else 1.0
        L(sep.outputs['Red'],pw.inputs[0]); L(pw.outputs[0],ao.inputs['Scale'])
        L(ao.outputs[0],em.inputs['Color'])
    if leaf:
        tr=N('ShaderNodeBsdfTransparent'); mx=N('ShaderNodeMixShader')
        cut=N('ShaderNodeMath'); cut.operation='GREATER_THAN'; cut.inputs[1].default_value=.45; L(t.outputs['Alpha'],cut.inputs[0])
        L(cut.outputs[0],mx.inputs[0]); L(tr.outputs[0],mx.inputs[1]); L(em.outputs[0],mx.inputs[2]); L(mx.outputs[0],out.inputs[0])
    else: L(em.outputs[0],out.inputs[0])
    return m

def run(sp):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    meta=json.load(open(f'{TMP}/meta/{sp}.json'))
    before=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f'{OUT}/{sp}.glb')
    protos={o.name:o for o in set(bpy.data.objects)-before if o.type=='MESH'}
    for o in protos.values():
        for c in list(o.users_collection): c.objects.unlink(o)
    sc=bpy.context.scene
    sc.render.engine='CYCLES'; sc.cycles.samples=12; sc.cycles.use_denoising=False; sc.cycles.use_adaptive_sampling=False
    sc.cycles.transparent_max_bounces=128; sc.cycles.filter_width=1.2
    sc.render.film_transparent=True; sc.render.resolution_x=FW*8*2; sc.render.resolution_y=FH*2
    sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_mode='RGBA'
    sc.render.threads_mode='FIXED'; sc.render.threads=4; sc.render.dither_intensity=.5
    cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
    result={}
    for vn,v in meta['variants'].items():
        p=protos[v['lod0']]
        rmax=v['maxRadius']; H=v['height']
        W=max(2*rmax*1.02,H*1.05/1.5); Hf=W*1.5; cy=Hf*.5-Hf*.015
        objs=[]
        for k in range(8):
            o=bpy.data.objects.new(f'i{k}',p.data); o.location=((k-3.5)*W,0,0); o.rotation_euler=(0,0,-k*math.pi/4)
            sc.collection.objects.link(o); objs.append(o)
        # klatki sa rozlaczne, bo W >= srednica
        cam.ortho_scale=W*8; co.location=(0,-500,cy); co.rotation_euler=(math.pi/2,0,0); cam.clip_end=2000
        names=[s.material.name.split('.')[0].replace('i_','') for s in p.material_slots]
        for pas,transform in (('d','Standard'),('n','Raw')):
            for slot,n in zip(p.material_slots,names):
                slot.material=bpy.data.materials.get('i_'+n+pas) or mats(n,pas=='n')
                slot.material.name='i_'+n+pas if not slot.material.name.startswith('i_'+n+pas) else slot.material.name
            sc.view_settings.view_transform=transform
            sc.render.filepath=f'{TMP}/raw/imp_{sp}_{vn}_{pas}.png'; bpy.ops.render.render(write_still=True)
        for s,n in zip(p.material_slots,names): s.material.name='i_'+n
        for o in objs: bpy.data.objects.remove(o)
        result[vn]={'albedo':f'imp_{sp}_{vn}_d.webp','normal':f'imp_{sp}_{vn}_n.webp','frames':8,'frameWidth':round(W,3),'frameHeight':round(Hf,3),'centerY':round(cy,3)}
        print('IMP',sp,vn,W,Hf)
    json.dump(result,open(f'{TMP}/meta/imp_{sp}.json','w'))

for sp in sys.argv[sys.argv.index('--')+1:]: run(sp)
