"""Scena kontrolna runa i krzewow: -- out.png [--mode meadow|shrubs]"""
import bpy, sys, os, math, random
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import veg_render as VR
a=sys.argv[sys.argv.index('--')+1:]
out=a[0]; mode=a[1] if len(a)>1 else 'meadow'
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=VR.setup((1280,800),32)
R=random.Random(3)
VR.world(sc,135,14); VR.ground(sc,60)
if mode=='meadow':
    P=VR.load(['grass','reed','herbs','boxball','alder','osier','birch'])
    def sc_(n,c,x0,x1,y0,y1,s=(.8,1.2)):
        for i in range(c): VR.inst(sc,P[n],(R.uniform(x0,x1),R.uniform(y0,y1),0),R.uniform(0,6.3),R.uniform(*s))
    sc_('grass_dry_lod0',500,-6,-1.2,-1,9)
    sc_('grass_lush_lod0',650,-1,7,0,14)
    sc_('grass_lush_tall_lod0',90,1,8,4,16)
    sc_('grass_meadow_lod0',160,2.5,9,6,18)
    sc_('grass_lush_lod0',500,-8,3,9,20)
    sc_('herbs_daisy_lod0',14,-.5,3,1,7); sc_('herbs_dandelion_lod0',25,-1,3,0,6); sc_('herbs_poppy_lod0',7,1,4,4,9)
    sc_('herbs_nettle_lod0',14,-7,-3.5,7,10); sc_('herbs_dock_lod0',12,-3,3,2,9); sc_('herbs_fern_lod0',7,-7,-4,3,7)
    sc_('herbs_ivy_lod0',8,-2,1,.5,3)
    sc_('reed_a_lod0',60,5,13,14,20)
    sc_('osier_a_lod0',5,-14,14,22,28); sc_('alder_a_lod0',5,-22,20,30,45); sc_('birch_a_lod0',3,-15,15,35,50)
    VR.camera(sc,(0,-3.2,1.65),(0,6,.55),30)
else:
    P=VR.load(['lilac','forsythia','boxball','hedge','juniper','thuja','osier','grass','herbs','apple'])
    def put(n,x,y,r=0): VR.inst(sc,P[n],(x,y,0),r)
    for i in range(3): put('hedge_a_lod0',-8+i*1.95,6)
    put('thuja_a_lod0',-2.2,6); put('thuja_a_lod0',-1.2,6,2)
    put('lilac_a_lod0',1.2,7); put('lilac_b_lod0',5.4,8); put('forsythia_a_lod0',3.0,4)
    for i in range(3): put('boxball_a_lod0',-1.8+i*1.3,3,i)
    put('juniper_a_lod0',10,11); put('apple_a_lod0',-7,13); put('herbs_ivywall_lod0',-4.6,3.5)
    for i in range(600): VR.inst(sc,P['grass_lush_lod0'],(R.uniform(-9,11),R.uniform(-1,9),0),R.uniform(0,6),.45)
    VR.camera(sc,(0,-8,1.7),(.5,6,1.6),32)
sc.render.filepath=out; bpy.ops.render.render(write_still=True)
