"""Porownanie lod0 | lod1 | impostor (billboard): -- out.png gatunek:wariant [--az st]"""
import bpy, sys, os, math, json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import veg_render as VR
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; items=[x.split(':') for x in a[1].split(',')]
man=json.load(open(VR.OUT+'/manifest.json'))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=VR.setup((1200,600),24); VR.world(sc,125); VR.ground(sc,1500)
P=VR.load([s for s,_ in items])
for i,(sp,vn) in enumerate(items):
    v=man['species'][sp]['variants'][vn]; im=v['impostor']; H=v['height']; W=max(v['maxRadius']*2,H*.45)*1.15
    x=i*300
    VR.inst(sc,P[v['lod0']],(x-W,0,0)); VR.inst(sc,P[v['lod1']],(x,0,0))
    fw,fh,cy=im['frameWidth'],im['frameHeight'],im['centerY']
    me=bpy.data.meshes.new('bb'); me.from_pydata([(-fw/2,0,cy-fh/2),(fw/2,0,cy-fh/2),(fw/2,0,cy+fh/2),(-fw/2,0,cy+fh/2)],[],[[0,1,2,3]])
    uv=me.uv_layers.new()
    for l,c in zip(uv.data,[(0,0),(1/8,0),(1/8,1),(0,1)]): l.uv=c
    m=bpy.data.materials.new('bb'); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    o=N('ShaderNodeOutputMaterial'); t=VR.tex(nt,f"{VR.OUT}/{im['albedo']}"); tn=VR.tex(nt,f"{VR.OUT}/{im['normal']}",False)
    nm=N('ShaderNodeNormalMap'); L(tn.outputs['Color'],nm.inputs['Color'])
    bs=N('ShaderNodeBsdfPrincipled'); bs.inputs['Specular IOR Level'].default_value=.2; bs.inputs['Roughness'].default_value=.7
    L(t.outputs['Color'],bs.inputs['Base Color']); L(nm.outputs[0],bs.inputs['Normal'])
    tl=N('ShaderNodeBsdfTranslucent'); w=N('ShaderNodeVectorMath'); w.operation='MULTIPLY'; L(t.outputs['Color'],w.inputs[0]); w.inputs[1].default_value=(1.9,1.7,.7); L(w.outputs[0],tl.inputs['Color'])
    mx=N('ShaderNodeMixShader'); mx.inputs[0].default_value=.25; L(bs.outputs[0],mx.inputs[1]); L(tl.outputs[0],mx.inputs[2])
    tr=N('ShaderNodeBsdfTransparent'); m2=N('ShaderNodeMixShader'); cut=N('ShaderNodeMath'); cut.operation='GREATER_THAN'; cut.inputs[1].default_value=.45
    L(t.outputs['Alpha'],cut.inputs[0]); L(cut.outputs[0],m2.inputs[0]); L(tr.outputs[0],m2.inputs[1]); L(mx.outputs[0],m2.inputs[2]); L(m2.outputs[0],o.inputs[0])
    me.materials.append(m); ob=bpy.data.objects.new('bb',me); ob.location=(x+W,0,0); sc.collection.objects.link(ob)
    ob.visible_shadow=False
    d=max(H*1.25, W*3*1.15)
    VR.camera(sc,(x,-d,1.65),(x,0,H*.45),45)
    sc.render.filepath=out.replace('.png',f'_{i}.png'); bpy.ops.render.render(write_still=True)
