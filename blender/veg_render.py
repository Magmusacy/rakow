"""Rendery kontrolne: GLB z teksturami, niskie slonce z boku/tylu, kamera na wysokosci oczu.
Blender -b -P blender/veg_render.py -- out.png plik:wezel[,plik:wezel...] [--dist d] [--res WxH] [--az st]"""
import bpy, sys, os, math, random
from mathutils import Vector
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
OUT=ROOT+'/game/assets/veg'; TEX=ROOT+'/game/assets/tex'

def tex(nt,path,color=True):
    t=nt.nodes.new('ShaderNodeTexImage'); t.image=bpy.data.images.load(path,check_existing=True)
    if not color: t.image.colorspace_settings.name='Non-Color'
    return t

def material(name):
    m=bpy.data.materials.new('r_'+name); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    out=N('ShaderNodeOutputMaterial'); bs=N('ShaderNodeBsdfPrincipled')
    bs.inputs['Roughness'].default_value=.62
    att=N('ShaderNodeAttribute'); att.attribute_name='Color'
    sep=N('ShaderNodeSeparateColor'); L(att.outputs['Color'],sep.inputs[0])
    leaf=name.startswith('leaf_'); base=name[5:] if leaf else name
    d=f'{OUT}/{base}_d.webp'
    if not os.path.exists(d): d=f'{TEX}/{base}_d.jpg'
    t=tex(nt,d)
    ao=N('ShaderNodeVectorMath'); ao.operation='SCALE'; L(t.outputs['Color'],ao.inputs[0]); L(sep.outputs['Red'],ao.inputs['Scale'])
    L(ao.outputs[0],bs.inputs['Base Color'])
    if not leaf:
        L(bs.outputs[0],out.inputs[0]); return m
    geo=N('ShaderNodeNewGeometry')
    # normalna wierzcholkowa bez odwracania tylnej strony (jak w grze)
    flip=N('ShaderNodeMapRange'); flip.inputs['To Min'].default_value=1; flip.inputs['To Max'].default_value=-1
    L(geo.outputs['Backfacing'],flip.inputs['Value'])
    nn=N('ShaderNodeVectorMath'); nn.operation='SCALE'; L(geo.outputs['Normal'],nn.inputs[0]); L(flip.outputs[0],nn.inputs['Scale'])
    L(nn.outputs[0],bs.inputs['Normal'])
    bs.inputs['Specular IOR Level'].default_value=.25
    tl=N('ShaderNodeBsdfTranslucent')
    warm=N('ShaderNodeVectorMath'); warm.operation='MULTIPLY'; L(ao.outputs[0],warm.inputs[0]); warm.inputs[1].default_value=(1.9,1.7,.7)
    L(warm.outputs[0],tl.inputs['Color'])
    neg=N('ShaderNodeVectorMath'); neg.operation='SCALE'; neg.inputs['Scale'].default_value=-1; L(nn.outputs[0],neg.inputs[0])
    mx=N('ShaderNodeMixShader'); mx.inputs[0].default_value=.32; L(bs.outputs[0],mx.inputs[1]); L(tl.outputs[0],mx.inputs[2])
    tr=N('ShaderNodeBsdfTransparent'); m2=N('ShaderNodeMixShader')
    cut=N('ShaderNodeMath'); cut.operation='GREATER_THAN'; cut.inputs[1].default_value=.45; L(t.outputs['Alpha'],cut.inputs[0])
    L(cut.outputs[0],m2.inputs[0]); L(tr.outputs[0],m2.inputs[1]); L(mx.outputs[0],m2.inputs[2]); L(m2.outputs[0],out.inputs[0])
    return m

def world(sc,sun_az,sun_el=17):
    w=bpy.data.worlds.new('w'); sc.world=w; w.use_nodes=True; nt=w.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    tc=N('ShaderNodeTexCoord'); sep=N('ShaderNodeSeparateXYZ'); L(tc.outputs['Generated'],sep.inputs[0])
    ramp=N('ShaderNodeValToRGB'); e=ramp.color_ramp.elements
    e[0].position=0; e[0].color=(.78,.55,.36,1); e[1].position=.14; e[1].color=(.6,.64,.68,1)
    n=ramp.color_ramp.elements.new(.6); n.color=(.2,.34,.6,1)
    L(sep.outputs['Z'],ramp.inputs[0])
    bg=N('ShaderNodeBackground'); L(ramp.outputs[0],bg.inputs['Color']); bg.inputs['Strength'].default_value=.85
    o=N('ShaderNodeOutputWorld'); L(bg.outputs[0],o.inputs[0])
    s=bpy.data.lights.new('s','SUN'); s.energy=4.6; s.color=(1,.74,.46); s.angle=math.radians(1)
    so=bpy.data.objects.new('s',s); sc.collection.objects.link(so)
    a=math.radians(sun_az); el=math.radians(sun_el)
    d=Vector((math.sin(a)*math.cos(el),-math.cos(a)*math.cos(el),math.sin(el)))  # az 0 = od kamery
    so.rotation_euler=d.to_track_quat('Z','Y').to_euler()

def ground(sc,size=400):
    me=bpy.data.meshes.new('g'); s=size
    me.from_pydata([(-s,-s,0),(s,-s,0),(s,s,0),(-s,s,0)],[],[[0,1,2,3]])
    m=bpy.data.materials.new('g'); m.use_nodes=True
    bs=m.node_tree.nodes['Principled BSDF']; t=tex(m.node_tree,TEX+'/g_grass_d.jpg')
    tc=m.node_tree.nodes.new('ShaderNodeTexCoord'); mp=m.node_tree.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(s/1.5,)*3
    m.node_tree.links.new(tc.outputs['Generated'],mp.inputs[0]); m.node_tree.links.new(mp.outputs[0],t.inputs[0])
    m.node_tree.links.new(t.outputs['Color'],bs.inputs['Base Color']); bs.inputs['Roughness'].default_value=.95; bs.inputs['Specular IOR Level'].default_value=.1
    me.materials.append(m); o=bpy.data.objects.new('g',me); sc.collection.objects.link(o)

def load(files):
    """zwraca {nazwa_wezla: obiekt-wzorzec}"""
    protos={}
    for f in files:
        before=set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f'{OUT}/{f}.glb')
        for o in set(bpy.data.objects)-before:
            if o.type=='MESH':
                protos[o.name]=o
                for slot in o.material_slots:
                    n=slot.material.name.split('.')[0]
                    slot.material=bpy.data.materials.get('r_'+n) or material(n)
    for o in protos.values():
        for c in list(o.users_collection): c.objects.unlink(o)
    return protos

def inst(sc,proto,loc,rot=0,scale=1):
    o=bpy.data.objects.new(proto.name+'_i',proto.data); o.location=loc; o.rotation_euler=(0,0,rot); o.scale=(scale,)*3
    sc.collection.objects.link(o); return o

def setup(res,samples=32):
    sc=bpy.context.scene
    sc.render.engine='CYCLES'; sc.cycles.samples=samples; sc.cycles.use_denoising=True; sc.cycles.transparent_max_bounces=48; sc.cycles.max_bounces=5
    sc.render.resolution_x,sc.render.resolution_y=res
    sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'; sc.view_settings.exposure=.25
    sc.render.threads_mode='FIXED'; sc.render.threads=5
    try:
        pr=bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type='METAL'; pr.get_devices()
        for d in pr.devices: d.use=True
        sc.cycles.device='GPU'
    except Exception as e: print('gpu off',e)
    return sc

def camera(sc,pos,target,lens=35):
    c=bpy.data.cameras.new('c'); c.lens=lens; o=bpy.data.objects.new('c',c); sc.collection.objects.link(o)
    o.location=pos; o.rotation_euler=(Vector(target)-Vector(pos)).to_track_quat('-Z','Y').to_euler(); sc.camera=o
    return o

def main():
    a=sys.argv[sys.argv.index('--')+1:]
    opt={}
    while len(a)>2: opt[a[-2]]=a[-1]; a=a[:-2]
    out,spec=a
    bpy.ops.wm.read_factory_settings(use_empty=True)
    items=[s.split(':') for s in spec.split(',')]
    res=tuple(map(int,opt.get('--res','480x640').split('x')))
    sc=setup(res,int(opt.get('--spp',24)))
    protos=load(sorted({f for f,_ in items}))
    world(sc,float(opt.get('--sun',125))); ground(sc,200*len(items)+600)
    base=None
    for i,(f,node) in enumerate(items):
        p=protos[node]
        h=max(v.co.z for v in p.data.vertices) if p.data.vertices else 1
        r=max(math.hypot(v.co.x,v.co.y) for v in p.data.vertices)
        o=inst(sc,p,(i*200,0,0),math.radians(float(opt.get('--az',0))))
        # kamera dopasowana do rosliny, oczy 1.65 m (male rosliny z gory)
        asp=res[0]/res[1]
        eye=1.65 if h>2.5 else max(.35,h*1.6)
        need=max(h*1.08/(36/35) , 2*r/(36/35*asp)) if asp<1 else max(h*1.08/(36/35/asp),2*r/(36/35))
        d=float(opt.get('--dist',0)) or max(need,1.2)
        tz=h*.5 if h>2.5 else h*.42
        camera(sc,(i*200,-d,eye),(i*200,0,tz),35)
        sc.render.filepath=out.replace('.png',f'_{i}.png'); bpy.ops.render.render(write_still=True)
if __name__=='__main__': main()
