"""Drzewa, krzewy i roslinnosc niska -> game/assets/veg/<gatunek>.glb (lod0, lod1) + meta JSON.
Blender -b -P blender/veg_trees.py -- [gatunek ...]
Uklad w Blenderze: Z w gore; zapis GLB z +Y w gore (x, z, -y)."""
import bpy, math, random, sys, os, json, struct
import numpy as np
from mathutils import Vector, Matrix, noise
ROOT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
OUT=ROOT+'/game/assets/veg'
TMP=os.environ.get('VEG_TMP','/private/tmp/claude-502/s/508928195874/scratchpad/veg')
R=random.Random(1)
def U(a,b): return R.uniform(a,b)
Z=Vector((0,0,1))
def V(*a): return Vector(a)
def sm(a,b,x):
    t=min(1,max(0,(x-a)/(b-a))); return t*t*(3-2*t)

# ---------------------------------------------------------------- bufory i GLB
class Buf:
    def __init__(s): s.P=[];s.N=[];s.T=[];s.C=[];s.I=[]
    def v(s,p,n,uv,c):
        s.P.append(tuple(p)); s.N.append(tuple(n)); s.T.append(uv); s.C.append(c); return len(s.P)-1
class Model:
    def __init__(s): s.m={}
    def buf(s,mat): return s.m.setdefault(mat,Buf())
    def tris(s): return sum(len(b.I)//3 for b in s.m.values())

def write_glb(path,nodes):
    bin=bytearray(); views=[]; acc=[]; mats=[]; meshes=[]; nds=[]
    def view(data,target,stride=None):
        while len(bin)%4: bin.append(0)
        v={'buffer':0,'byteOffset':len(bin),'byteLength':len(data),'target':target}
        if stride: v['byteStride']=stride
        bin.extend(data); views.append(v); return len(views)-1
    def accessor(view_,ctype,count,typ,**kw):
        a={'bufferView':view_,'componentType':ctype,'count':count,'type':typ}; a.update(kw); acc.append(a); return len(acc)-1
    def mat(name):
        for i,m in enumerate(mats):
            if m['name']==name: return i
        m={'name':name,'pbrMetallicRoughness':{'metallicFactor':0,'roughnessFactor':.85}}
        if name.startswith('leaf_'): m.update(alphaMode='MASK',alphaCutoff=.5,doubleSided=True)
        mats.append(m); return len(mats)-1
    for name,model in nodes:
        prims=[]
        for mname,b in model.m.items():
            if not b.I: continue
            P=np.array(b.P,np.float32)[:,[0,2,1]]*np.array([1,1,-1],np.float32)
            N=np.array(b.N,np.float32)[:,[0,2,1]]*np.array([1,1,-1],np.float32)
            N/=np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-6)
            Ni=np.zeros((len(N),4),np.int8); Ni[:,:3]=np.round(N*127)
            T=np.array(b.T,np.float32); T[:,1]=1-T[:,1] if mname.startswith('leaf_') else T[:,1]
            C=np.round(np.clip(np.array(b.C,np.float32),0,1)*255).astype(np.uint8)
            I=np.array(b.I,np.uint16 if len(P)<65535 else np.uint32)
            a={'POSITION':accessor(view(P.tobytes(),34962),5126,len(P),'VEC3',min=P.min(0).tolist(),max=P.max(0).tolist()),
               'NORMAL':accessor(view(Ni.tobytes(),34962,4),5120,len(P),'VEC3',normalized=True),
               'TEXCOORD_0':accessor(view(T.tobytes(),34962),5126,len(P),'VEC2'),
               'COLOR_0':accessor(view(C.tobytes(),34962),5121,len(P),'VEC4',normalized=True)}
            ii=accessor(view(I.tobytes(),34963),5123 if I.dtype==np.uint16 else 5125,len(I),'SCALAR')
            prims.append({'attributes':a,'indices':ii,'material':mat(mname)})
        meshes.append({'name':name,'primitives':prims}); nds.append({'name':name,'mesh':len(meshes)-1})
    while len(bin)%4: bin.append(0)
    g={'asset':{'version':'2.0','generator':'rakow veg_trees'},'extensionsUsed':['KHR_mesh_quantization'],'extensionsRequired':['KHR_mesh_quantization'],
       'scene':0,'scenes':[{'nodes':list(range(len(nds)))}],'nodes':nds,'meshes':meshes,'materials':mats,'accessors':acc,'bufferViews':views,'buffers':[{'byteLength':len(bin)}]}
    j=json.dumps(g,separators=(',',':')).encode(); j+=b' '*((-len(j))%4)
    with open(path,'wb') as f:
        f.write(struct.pack('<III',0x46546C67,2,28+len(j)+len(bin)))
        f.write(struct.pack('<II',len(j),0x4E4F534A)); f.write(j)
        f.write(struct.pack('<II',len(bin),0x004E4942)); f.write(bytes(bin))

# ---------------------------------------------------------------- prymitywy
def tube(model,mat,pts,radii,sides,wind=(0,0),phase=0,ao=(1,1),v0=0.0,cap=True):
    b=model.buf(mat); n=len(pts)
    ur=max(1,round(2*math.pi*radii[0]))
    prev=None; s=v0
    a=None
    for i,p in enumerate(pts):
        d=(pts[min(i+1,n-1)]-pts[max(i-1,0)]).normalized()
        if a is None: a=d.orthogonal().normalized()
        else: a=(a-d*a.dot(d)).normalized()
        c=d.cross(a)
        if i: s+=(p-pts[i-1]).length
        t=i/(n-1)
        col=(ao[0]+(ao[1]-ao[0])*t, wind[0]+(wind[1]-wind[0])*t, phase,1)
        ring=[]
        for k in range(sides+1):
            an=k/sides*2*math.pi
            nr=a*math.cos(an)+c*math.sin(an)
            ring.append(b.v(p+nr*radii[i],nr,(k/sides*ur,s),col))
        if prev:
            for k in range(sides):
                b.I+= [prev[k],prev[k+1],ring[k+1], prev[k],ring[k+1],ring[k]]
        prev=ring

def card(model,mat,base,up,face,w,h,uv,segs,bend,crown,wind,phase,normal_fn):
    """karta lisciowa: zaczep w base, rosnie wzdluz up; bend = wygiecie (m) wzdluz normalnej."""
    b=model.buf(mat)
    up=up.normalized(); face=(face-up*face.dot(up))
    face=face.normalized() if face.length>1e-4 else up.orthogonal().normalized()
    side=up.cross(face).normalized()
    u0,v0,u1,v1=uv
    if R.random()<.5: u0,u1=u1,u0
    prev=None
    for i in range(segs+1):
        t=i/segs
        c=base+up*(h*t)+face*(bend*(math.sin(math.pi*t*.9)))
        row=[]
        for k,(sx,uu) in enumerate(((-.5,u0),(.5,u1))):
            p=c+side*(w*sx)
            n,ao=normal_fn(p,face)
            row.append(b.v(p,n,(uu,v0+(v1-v0)*t),(ao,min(1,wind[0]+(wind[1]-wind[0])*t),phase,1)))
        if prev: b.I+=[prev[0],prev[1],row[1], prev[0],row[1],row[0]]
        prev=row

def quad_uv(nx,ny,i):
    """komorka atlasu (u0,v_dol,u1,v_gora) w ukladzie z v=0 na dole."""
    cx,cy=i%nx,(i//nx)%ny
    return (cx/nx+.003, 1-(cy+1)/ny+.003, (cx+1)/nx-.003, 1-cy/ny-.003)
CELLS={'birch':(4,1),'willow':(4,1),'box':(1,1),'grass':(4,1),'herbs':(4,2)}
def rand_uv(atlas):
    nx,ny=CELLS.get(atlas,(2,2)); return quad_uv(nx,ny,R.randrange(nx*ny))

class Crown:
    def __init__(s,center,axes,ao_min=.4,up_bias=.3,face_w=.3):
        s.c=Vector(center); s.a=Vector(axes); s.ao=ao_min; s.up=up_bias; s.fw=face_w
    def fn(s,p,face):
        q=p-s.c; e=V(q.x/s.a.x,q.y/s.a.y,q.z/s.a.z); d=e.length
        out=V(q.x/s.a.x**2,q.y/s.a.y**2,q.z/s.a.z**2)
        out=out.normalized() if out.length>1e-6 else Z
        f=face if face.dot(out)>=0 else -face
        n=(out*(1-s.fw)+f*s.fw+Z*s.up).normalized()
        ao=s.ao+(1-s.ao)*sm(.25,1.0,d)
        ao*=.78+.22*sm(-1,.4,q.z/s.a.z)
        return n,ao

def bez(a,c,b,t): return a*(1-t)**2+c*2*t*(1-t)+b*t*t
def path(a,c,b,n,wob=0.0):
    pts=[bez(a,c,b,i/n) for i in range(n+1)]
    if wob:
        for i in range(1,n): pts[i]+=Vector((U(-1,1),U(-1,1),U(-.6,.6)))*wob
    return pts
def along(pts,t):
    j=t*(len(pts)-1); a=min(int(j),len(pts)-2)
    p=pts[a].lerp(pts[a+1],j-a); d=(pts[a+1]-pts[a]).normalized(); return p,d
def radial(az): return V(math.cos(az),math.sin(az),0)
def rvec(): 
    while True:
        v=V(U(-1,1),U(-1,1),U(-1,1))
        if .05<v.length<1: return v.normalized()

def trunk_path(H,lean,wob,n=10,base=(0,0,-.25)):
    a=V(*base); e=V(base[0]+U(-lean,lean),base[1]+U(-lean,lean),H)
    c=a.lerp(e,.5)+V(U(-lean,lean),U(-lean,lean),0)
    return path(a,c,e,n,wob)
def trunk_radii(pts,r0,r1,flare=1.35,pw=1.0):
    n=len(pts)-1; H=pts[-1].z-pts[0].z
    out=[]
    for i,p in enumerate(pts):
        t=max(0,(p.z-pts[0].z)/H)
        r=r1+(r0-r1)*(1-t)**pw
        h=p.z
        if h<r0*3: r*=1+(flare-1)*(1-max(0,h)/(r0*3))**2
        out.append(r)
    return out
def draw_trunk(M,mat,H,r0,r1,lean,wob,sides,lod,top=None,split=None,base=(0,0,-.25),wind_top=.3):
    # pien: gesciej przy ziemi (napływ korzeniowy)
    a=V(*base); e=V(a.x+U(-lean,lean),a.y+U(-lean,lean),H) if top is None else Vector(top)
    c=a.lerp(e,.5)+V(U(-lean,lean),U(-lean,lean),0)
    ts=[0,.02,.05,.1]+[.1+.9*i/8 for i in range(1,9)] if lod==0 else [0,.06,.35,.68,1]
    pts=[bez(a,c,e,t)+(V(U(-1,1),U(-1,1),0)*wob if 0.1<t<1 else V(0,0,0)) for t in ts]
    rad=trunk_radii(pts,r0,r1)
    if split is None: tube(M,mat,pts,rad,sides,(0,wind_top),R.random(),(.75,1))
    else:
        k=next(i for i,t in enumerate(ts) if t>=split)
        tube(M,mat,pts[:k+1],rad[:k+1],sides,(0,wind_top*.5),.3,(.75,1))
        s=sum((pts[i+1]-pts[i]).length for i in range(k))
        tube(M,split_mat,pts[k:],rad[k:],sides,(wind_top*.5,wind_top),.3,(1,1),v0=s)
    return pts,rad
split_mat='bark_pinetop'
def trunk_at(pts,rad,z):
    for i in range(len(pts)-1):
        if pts[i].z<=z<=pts[i+1].z:
            t=(z-pts[i].z)/max(1e-5,pts[i+1].z-pts[i].z)
            return pts[i].lerp(pts[i+1],t), rad[i]+(rad[i+1]-rad[i])*t
    return pts[-1].copy(), rad[-1]

def shade(crown,p):
    # losowa jasnosc karty i ciemniejsze wnetrze krzewu (R koloru wierzcholka)
    q=p-crown.c; d=V(q.x/crown.a.x,q.y/crown.a.y,q.z/crown.a.z).length
    k=U(.55,1.15)*(.45+.55*sm(.35,.95,d))
    return lambda pp,ff:(lambda n,ao:(n,min(1,ao*k)))(*crown.fn(pp,ff))

def put_cards(M,atlas,anchors,N,size,aspect,segs,crown,bend=.12,jit=.15,face_fn=None,wind=(.55,1.0),upmix=None,vary=False):
    """rozmiesc N kart na kotwicach (punkt, kierunek)."""
    if not anchors: return
    order=list(range(len(anchors))); R.shuffle(order)
    for i in range(N):
        p,d=anchors[order[i%len(order)]]
        p=p+rvec()*jit*(1 if i<len(order) else 2.5)
        h=size*U(.75,1.25)
        up=d.copy()
        if upmix: up=upmix(up,p)
        else: up=(up+rvec()*.7).normalized()
        face=face_fn(p,up) if face_fn else (rvec()+Z*.35)
        card(M,'leaf_'+atlas,p-up*h*.18,up,face,h*aspect,h,rand_uv(atlas),segs,h*bend*U(-1,1),crown,wind,R.random(),shade(crown,p) if vary else crown.fn)

# ---------------------------------------------------------------- lisciaste (parametrycznie)
def broadleaf(seed,lod,p):
    R.seed(seed); M=Model()
    H=p['H']; rad0=p['r']; bark=p.get('bark','bark')
    Rc=p['R']; z0=p['clear']*H; phase=U(0,6.28); lob=p.get('lob',.22)
    crown=Crown((0,0,z0+(H-z0)*p.get('cz',.48)),(Rc,Rc,(H-z0)*.56),p.get('ao',.38))
    stems=p.get('stems',1)
    trunks=[]
    for s in range(stems):
        base=(0,0,-.25) if stems==1 else (math.cos(s*2.1)*rad0*.8, math.sin(s*2.1)*rad0*.8,-.25)
        th=H*p.get('th',.82)*(1 if s==0 else U(.7,.9))
        top=None if stems==1 else (math.cos(s*2.1)*Rc*.35+U(-.3,.3),math.sin(s*2.1)*Rc*.35+U(-.3,.3),th)
        R.seed(seed*31+s)
        trunks.append(draw_trunk(M,bark,th,rad0*(1 if stems==1 else .72),rad0*.12,p.get('lean',.4),p.get('wob',.08),(11,6)[lod],lod,top=top,base=base))
    R.seed(seed*77+5)
    anchors=[]; nprim=p['n']
    for k in range(nprim):
        tp,tr=trunks[k%stems]
        u=(k+U(.1,.9))/nprim
        az=k*2.39996+U(-.4,.4)+phase
        zs=z0+(tp[-1].z-z0)*u*p.get('spread',.92)
        S,rs=trunk_at(tp,tr,zs)
        # koniec galezi na obwiedni korony
        ze=min(H*.98,max(z0*.8,zs+p['rise']*(H-z0)*U(.5,1.2)*(1-u*.3)))
        v=(ze-z0)/(H-z0)
        prof=p['prof'](min(1,max(0,v)))
        re=Rc*prof*U(.68,1.12)*(1+lob*math.sin(az*2+phase*3+zs))
        if p.get('dome'):
            # koniec na kopule (rozlozysta, zaokraglona korona)
            el=math.asin(min(.985,max(0,(u*1.08-.06))))+U(-.12,.12); zc=H*p['dome']
            re=Rc*max(.12,math.cos(el))*U(.72,1.08)*(1+lob*math.sin(az*2+phase*3))
            ze=zc+(H*.93-zc)*math.sin(el)*U(.85,1.08)
        E=V(math.cos(az)*re,math.sin(az)*re,ze)
        ang=math.radians(p['ang']*U(.8,1.2))
        L=(E-S).length
        d0=radial(az)*math.sin(ang)+Z*math.cos(ang)
        C=S+d0*L*.55+V(0,0,p.get('lift',0)*L)
        pts=path(S,C,E,(7,3)[lod],p.get('bwob',.12)*(lod==0))
        br=min(rs*.7,max(.02,p.get('br',.028)*L+.01))
        if lod==0 or k%2==0 or nprim<10:
            tube(M,bark,pts,[br*(1-.85*i/(len(pts)-1)) for i in range(len(pts))],(6,3)[lod],(.12,.45),R.random(),(.6,.9))
        anchors.append((pts[-1],(pts[-1]-pts[-2]).normalized()))
        ns=p.get('ns',5)
        for j in range(ns):
            t=.28+.7*(j+U(0,1))/ns
            q,d=along(pts,t)
            side=d.cross(Z); side=side.normalized() if side.length>.1 else radial(az+1.57)
            sg=1 if j%2 else -1
            dd=(d*.6+side*sg*U(.5,1.1)+Z*U(-.35,.6)*p.get('secup',1)).normalized()
            l2=L*U(.16,.36)*(1-t*.35)
            E2=q+dd*l2+V(0,0,p.get('trop',0)*l2)
            sp=path(q,q+dd*l2*.6,E2,(3,1)[lod],.05*(lod==0))
            if lod==0 and j%p.get('skip2',1)==0:
                tube(M,bark,sp,[br*.3*(1-.8*i/(len(sp)-1))+.006 for i in range(len(sp))],3,(.3,.6),R.random(),(.6,.85))
            for tt in (.45,.8,1.0):
                anchors.append((along(sp,min(.999,tt))[0],(E2-q).normalized()))
    # przewodnik / czubek
    for tp,tr in trunks:
        for i in range(5): anchors.append((tp[-1]+V(U(-.5,.5),U(-.5,.5),U(-.3,(H-tp[-1].z)*.7)),(Z+rvec()*.6).normalized()))
    N=p['cards'][lod]; size=p['cs']*(1,1.75)[lod]
    if p.get('hang'):
        hang=p['hang']
        na=int(N*hang)
        put_cards(M,p['atlas'],anchors,na,size*p['hl'],p['asp']*(1,1.25)[lod],(3,1)[lod],crown,bend=.1,jit=Rc*.07,
                  upmix=lambda d,q:(-Z+radial(math.atan2(q.y,q.x))*U(0,.35)+rvec()*.16).normalized(),
                  face_fn=lambda q,u:radial(U(0,6.28)),wind=(.5,1.0))
        put_cards(M,p['atlas'],anchors,N-na,size*.9,p['asp']*1.7,(2,1)[lod],crown,bend=.2,jit=Rc*.05,
                  upmix=lambda d,q:(d+Z*.8+rvec()*.8).normalized())
    else:
        put_cards(M,p['atlas'],anchors,N,size,p.get('asp',1.0),(2,1)[lod],crown,bend=p.get('bend',.14),jit=size*.22,
                  upmix=lambda d,q:(d*.8+radial(math.atan2(q.y,q.x))*.3+Z*p.get('cup',.15)+rvec()*.85).normalized())
    return M

# ---------------------------------------------------------------- wierzba placzaca
def willow(seed,lod,p):
    """okragla, otwarta korona: konary -> osobne kurtyny zwisajacych witek z przeswitami.
    Polozenie kurtyn nie zalezy od lod (ten sam zarys w lod0, lod1 i impostorze)."""
    M=Model(); bark='bark_willow'; C0=V(0,0,p['zc']); Rx=p['R']; Rz=p['H']-p['zc']
    crown=Crown((0,0,p['zc']-1.0),(Rx+.6,Rx+.6,Rz+1.6),.5,.45,.25)
    R.seed(seed); tp,tr=draw_trunk(M,bark,p['H']*.6,p['r'],p['r']*.16,.5,.12,(11,6)[lod],lod)
    R.seed(seed+1); clumps=[]; n=p['n']
    for k in range(n):
        u=(k+.5)/n; az=k*2.39996+U(-.25,.25)
        el=math.asin(min(.98,max(-.12,1.1*u-.1)))+U(-.08,.08)
        rr=U(.86,1.06)
        P=C0+V(math.cos(az)*math.cos(el)*Rx*rr, math.sin(az)*math.cos(el)*Rx*rr, math.sin(el)*Rz*rr*.95)
        low=U(1.7,3.6)
        ln=min(U(3.2,6.0),max(1.6,P.z-low))
        clumps.append((az,P,ln,p['zc']*U(.42,.82)))
    for k,(az,P,ln,zs) in enumerate(clumps):
        R.seed(seed*13+k)
        S0,rs=trunk_at(tp,tr,min(zs,P.z-.5))
        C=S0.lerp(P,.4)+Z*(1.6+U(0,1.0))
        pts=path(S0,C,P,(6,3)[lod],.1*(lod==0))
        br=min(rs*.6,.06+.02*(P-S0).length)
        if lod==0 or k%2==0: tube(M,bark,pts,[br*(1-.88*i/(len(pts)-1)) for i in range(len(pts))],(6,3)[lod],(.1,.4),R.random(),(.6,.9))
        R.seed(seed*29+k)
        out=radial(az); side=out.cross(Z).normalized()
        N=(34,7)[lod]
        for i in range(N):
            a=U(0,6.28); d=math.sqrt(R.random())*.85
            top=P+side*(math.cos(a)*d*1.15)+out*(math.sin(a)*d*.8)+Z*(U(-.5,.35)-d*d*.5)
            h=ln*U(.55,1.0); w=h*U(.2,.3)*(1,1.7)[lod]
            w=min(w,(1.25,2.0)[lod])
            up=(-Z+out*U(0,.14)+rvec()*.07).normalized()
            card(M,'leaf_willow',top,up,radial(U(0,6.28))+out*.6,w,h,rand_uv('willow'),(3,2)[lod],h*U(.02,.11),crown.fn,(.45,1.0),R.random(),crown.fn)
        for i in range((16,4)[lod]):   # czub kurtyny: krotkie pedy wylewajace sie lukiem na zewnatrz
            a=U(0,6.28)
            d=(out*U(.2,1.0)+side*U(-.8,.8)+Z*U(.1,.8)).normalized()
            h=U(1.0,1.8)*(1,1.3)[lod]
            card(M,'leaf_willow',P+rvec()*.6-d*h*.3,d,Z+rvec()*.5,h*.7,h,rand_uv('willow'),2,-h*.35,crown.fn,(.4,.8),R.random(),crown.fn)
    return M

def prof_egg(v): return max(.12,math.sin(math.pi*min(.97,v*.82+.12)))**.7
def prof_round(v): return max(.15,math.sin(math.pi*min(.96,v*.86+.08)))**.55
def prof_cone(v): return max(.12,1-v*.9)*min(1,.6+v*2)
def prof_column(v): return max(.15,math.sin(math.pi*min(.97,v*.8+.1)))**.45
def prof_dome(v): return max(.15,math.sqrt(max(0,1-(v*.95)**2)))*min(1,.75+v)
def prof_top(v): return max(.2,math.sin(math.pi*min(.95,v*.75+.15)))**.5

# ---------------------------------------------------------------- sosna
def pine(seed,lod,p):
    R.seed(seed); M=Model()
    H=p['H']; z0=p['clear']*H; young=p.get('young',False)
    crown=Crown((0,0,z0+(H-z0)*(.35 if young else .5)),(p['R'],p['R'],(H-z0)*(.66 if young else .55)),.42,.35)
    pts,rad=draw_trunk(M,'bark_pine',H*.95,p['r'],p['r']*(.1 if young else .22),p.get('lean',.5),.09,(11,6)[lod],lod,split=(None if young else .42))
    R.seed(seed*91)
    anchors=[]; phase=U(0,6.28); n=p['n']
    for k in range(n):
        u=(k+U(0,.9))/n
        zs=z0+(pts[-1].z-z0)*u
        az=k*2.39996+phase+U(-.5,.5)
        S,rs=trunk_at(pts,rad,zs)
        if young: L=p['R']*(1-u*.85)*U(.8,1.0)*min(1,.65+u*3); rise=U(.12,.38)+u*.5
        else:
            L=p['R']*(.5+.62*math.sin(math.pi*min(.92,u*.8+.18)))*U(.55,1.15)
            rise=U(-.16,.14)+max(0,u-.6)*1.1
        E=S+radial(az)*L+Z*L*rise
        C=S+radial(az)*L*.6+Z*L*(rise-.22 if not young else 0)
        bp=path(S,C,E,(6,3)[lod],.14*(lod==0))
        mat='bark_pine' if young else 'bark_pinetop'
        br=min(rs*.65,.022*L+.025)
        if lod==0 or k%2==0: tube(M,mat,bp,[br*(1-.8*i/(len(bp)-1)) for i in range(len(bp))],(5,3)[lod],(.15,.45),R.random(),(.6,.9))
        # poduchy igiel
        anchors.append((E+Z*.1,(E-C).normalized()))
        if young:
            for t in (.4,.7): anchors.append((along(bp,t)[0]+Z*.08,along(bp,t)[1]))
        for j in range(p.get('ns',4)):
            t=U(.45,.98); q,d=along(bp,t)
            side=d.cross(Z).normalized()
            l2=L*U(.14,.32)
            e2=q+(side*(1 if j%2 else -1)*U(.6,1)+d*U(.2,.8)+Z*U(-.05,.45)).normalized()*l2
            if lod==0: tube(M,mat,[q,q.lerp(e2,.5)-Z*.05,e2],[br*.3+.008,br*.2+.006,.008],3,(.3,.6),R.random(),(.6,.85))
            anchors.append((e2,(e2-q).normalized()))
    for i in range(6): anchors.append((pts[-1]+V(U(-.7,.7),U(-.7,.7),U(-.2,H*.05)),(Z+rvec()*.5).normalized()))
    if not young:
        for i in range(9 if lod==0 else 3):   # suche sęki pod korona
            zs=U(z0*.45,z0*1.05); S,rs=trunk_at(pts,rad,zs); az=U(0,6.28); L=U(.3,1.4)
            tube(M,'bark_pine',[S,S+radial(az)*L*.6+Z*U(-.1,.1),S+radial(az)*L+Z*U(-.35,.05)],[.045,.028,.008],(4,3)[lod],(.1,.2),.5,(.8,.8))
    N=p['cards'][lod]; size=p['cs']*(1,1.6)[lod]
    # kepki: karty wachlarzowo wokol kotwicy
    R.shuffle(anchors)
    per=max(1,N//len(anchors))
    cnt=0; i=0
    while cnt<N:
        q,d=anchors[i%len(anchors)]; i+=1
        for k in range(min(per+ (i%3==0),N-cnt)):
            up=(d*.5+Z*U(.0,.9)+radial(U(0,6.28))*U(.3,1.0)).normalized()
            h=size*U(.75,1.15)
            face=(Z*.9+rvec()) if k%2 else rvec()
            card(M,'leaf_pine',q+rvec()*size*.3-up*h*.4,up,face,h*1.05,h,rand_uv('pine'),(2,1)[lod],h*.12*U(-.3,1),crown,(.45,.85),R.random(),crown.fn)
            cnt+=1
    return M

# ---------------------------------------------------------------- swierk
def spruce(seed,lod,p):
    R.seed(seed); M=Model(); H=p['H']; Rc=p['R']; at=p['atlas']
    crown=Crown((0,0,H*.3),(Rc,Rc,H*.75),.35,.35,.35)
    pts,rad=draw_trunk(M,'bark_pine',H*.97,p['r'],.02,.15,.02,(9,5)[lod],lod)
    R.seed(seed*13)
    n=(p['n']*4//3,p['n'])[lod]; phase=U(0,6.28)
    for k in range(n):
        u=(k+U(0,.8))/n
        zs=H*(.06+.9*u)
        az=k*2.39996+phase+U(-.3,.3)
        S,rs=trunk_at(pts,rad,zs)
        L=Rc*(1-u)**.85*U(.72,1.15)+.25
        E=S+radial(az)*L+Z*L*(U(-.28,-.1)+u*.55)
        C=S+radial(az)*L*.5+Z*L*(-.3+u*.4)
        if lod==0 and k%2==0: tube(M,'bark_pine',path(S,C,E,4),[.025*(1-u)+.012,.02*(1-u)+.01,.012,.008,.004],3,(.15,.5),R.random(),(.5,.8))
        d=(E-S).normalized(); side=d.cross(Z).normalized()
        seg=(2,1)[lod]
        h=(E-S).length*1.12; w=h*.85*(1,1.3)[lod]
        base=S-Z*.02
        card(M,'leaf_'+at,base,(E-S)+Z*U(-.05,.15),Z+side*U(-.35,.35),w,h,rand_uv(at),seg,-h*.07,crown,(.25,.85),R.random(),crown.fn)
        if lod==1 and k%2==0:
            q=S.lerp(E,.45)
            card(M,'leaf_'+at,q,d-Z*.2,side*.3+Z,h*.55,h*.7,rand_uv(at),1,0,crown,(.4,.9),R.random(),crown.fn)
        if lod==0:
            # karty boczne pochylone, zeby bylo widac z poziomu oczu
            for sg in ((-1,1,0) if k%3==0 else (-1,1)):
                q=S.lerp(E,U(.2,.45))
                card(M,'leaf_'+at,q,d*.75+side*sg*U(.3,.7)-Z*U(0,.35),side*sg*.5+Z*.6+d*.2,h*.45,h*.62,rand_uv(at),1,0,crown,(.4,.9),R.random(),crown.fn)
        else:
            q=S.lerp(E,.2)
            card(M,'leaf_'+at,q,d-Z*.25,side+Z*.2,h*.6,h*.85,rand_uv(at),1,0,crown,(.4,.9),R.random(),crown.fn)
    for i in range(3):
        card(M,'leaf_'+at,V(pts[-1].x,pts[-1].y,H*.87),Z,radial(i*1.05),H*.085,H*.14,rand_uv(at),1,0,crown,(.6,.9),.5,crown.fn)
    return M

# ---------------------------------------------------------------- tuja / jalowiec
def spire(M,atlas,cx,cy,z0,H,Rmax,N,cs,lod,crown,prof,segs,out_tilt=.3,wind=(.15,.7),asp=.62):
    """gesta kolumna kart-luskowych."""
    for i in range(N):
        u=(i+R.random())/N
        # wiecej kart tam, gdzie obwod wiekszy
        u=u**1.05
        az=i*2.39996+U(-.5,.5)
        r=Rmax*prof(u)*(U(.8 if atlas=='thuja' else .55,1.0) if i%4 else U(.2,.6))
        r*=1+(.08 if atlas=='thuja' else .22)*noise.noise(V(math.cos(az)*1.7,math.sin(az)*1.7,u*H*1.1+cx*3))
        h=cs*U(.7,1.25)*(1-.35*sm(.75,1,u))
        p=V(cx+math.cos(az)*r, cy+math.sin(az)*r, z0+u*H)
        up=(Z+radial(az)*out_tilt*U(.2,1.8)+rvec()*.25).normalized()
        face=radial(az+U(-1.1,1.1))
        base=p-up*h*.6
        if base.z<z0*.2: base.z=max(0,z0*.2)
        card(M,'leaf_'+atlas,base,up,face,h*asp,h,rand_uv(atlas),segs,h*.08*U(-1,1),crown,wind,R.random(),crown.fn)

def thuja(seed,lod,p):
    R.seed(seed); M=Model(); H=p['H']; Rm=p['R']
    crown=Crown((0,0,H*.42),(Rm,Rm,H*.62),.55,.25,.15)
    tube(M,'bark',[V(0,0,-.2),V(0,0,H*.5),V(0,0,H*.85)],[.09,.05,.01],(6,4)[lod],(0,.2),.1,(.5,.5))
    pr=lambda u: (min(1,.72+u*2.2))*max(.04,1-max(0,(u-.42)/.58)**1.7)
    spire(M,'thuja',0,0,.08,H*.96,Rm,(p['cards'][0],p['cards'][1])[lod],p['cs']*(1,1.65)[lod],lod,crown,pr,(2,1)[lod],out_tilt=.07,asp=(.66,.8)[lod])
    spire(M,'thuja',0,0,0,H*.9,Rm*.45,(110,36)[lod],p['cs']*(1.4,2.0)[lod],lod,crown,pr,1,out_tilt=.08,asp=.95)
    return M

def hedge(seed,lod,p):
    R.seed(seed); M=Model(); L=p['L']; H=p['H']; W=p['W']
    crown=Crown((0,0,H*.45),(L*4,W*.7,H*.8),.45,.35,.3)
    n=int(L/.38)
    for i in range(n):
        x=-L/2+(i+.5)*L/n
        spire(M,'thuja',x+U(-.05,.05),U(-.06,.06),.05,H*U(.93,1.05),W*.55,(70,22)[lod],(.48,.85)[lod],lod,crown,
              lambda u: min(1,.75+u*2)*(1-max(0,(u-.86)/.14)**2*.4),(2,1)[lod],out_tilt=.05,asp=.9)
    for i in range(int(L/.3)):
        x=-L/2+(i+.5)*.3
        card(M,'leaf_thuja',V(x,U(-.05,.05),0),Z,radial(U(0,6.28))*.3+V(0,1,0),.55,H*.92,rand_uv('thuja'),1,0,crown,(.1,.4),R.random(),crown.fn)
    return M

def juniper(seed,lod,p):
    """stary rozlozysty cyprysik/jalowiec: kilka przewodnikow o ostrych czubkach, gesta brazowozielona masa."""
    R.seed(seed); M=Model(); H=p['H']; Rm=p['R']
    crown=Crown((0,0,H*.42),(Rm*1.05,Rm*1.05,H*.62),.34,.28,.25)
    # x,y,wysokosc,promien,udzial
    spires=[(0,0,1.0,.58,.24),(-.42,.05,.9,.5,.17),(.4,-.12,.93,.48,.17),(.12,.4,.8,.5,.14),(-.1,-.42,.72,.52,.14),(.52,.28,.6,.45,.07),(-.52,-.25,.55,.45,.07)]
    pr=lambda u: min(1,.55+u*1.9)*max(.05,1-max(0,(u-.34)/.66)**1.35)
    for i,(sx,sy,hh,rr,share) in enumerate(spires):
        top=V(sx*Rm*1.15,sy*Rm*1.15,H*hh*.94)
        tube(M,'bark',[V(sx*.2,sy*.2,-.2),V(sx*Rm*.7,sy*Rm*.7,H*hh*.45),top],[.13,.075,.012],(5,3)[lod],(0,.3),.2,(.45,.6))
        spire(M,'juniper',sx*Rm,sy*Rm,.25,H*hh-.25,Rm*rr,int(p['cards'][lod]*share),p['cs']*(1,1.75)[lod],lod,crown,pr,(2,1)[lod],out_tilt=.42,asp=(.64,.8)[lod])
    spire(M,'juniper',0,0,.1,H*.6,Rm*.55,(90,30)[lod],p['cs']*1.5*(1,1.5)[lod],lod,crown,pr,1,out_tilt=.5,asp=.9)
    return M

def junipergate(seed,lod,p):
    """jalowiec przy bramie Podole 10. Bryly zadane w pikselach zdjecia docs/ref/podole10_brama.png i przeliczone
    dopasowana kamera (-2.77, 2.97 nad gruntem, n 10.66, kurs 132, -3.4 st., fov 68.5); (0,0) = place_veg.GATE_C.
    u wzdluz wjazdu od bramy (O), v w lewo od osi."""
    R.seed(seed); M=Model()
    t=V(.746,-.666,0); nl=V(.666,.746,0); C=(-.4,2.6); F,CU,CV,ZC,DG=812.4,-9.1,1.0,2.97,.6
    def P(u,v,z): return t*(u-C[0])+nl*(v-C[1])+Z*z
    # (X, Y, rx, ry, D [m od kamery], ru [m]) w pikselach kadru 1148x1063
    px=[(262,262,80,122,8.8,1.1),(398,262,74,100,9.3,1.0),(490,358,80,96,8.7,1.1),(440,400,105,115,9.2,1.3),(330,278,75,80,9.2,1.0),(335,385,150,150,9.1,1.5),
        (250,405,90,140,8.6,1.2),(330,520,140,105,8.5,1.3),(228,555,80,95,8.3,.9),(405,520,78,88,8.8,1.0),(300,640,135,95,8.6,1.3)]
    E=[]
    for X,Y,rx,ry,D,ru in px:
        v=CV-(X-444)*D/F; z=ZC+(462-Y)*D/F-DG
        E.append((P(D+CU,v,z),(ru,rx*D/F,ry*D/F)))
    def inside(q,skip,k):
        for j,(c,(ru,rv,rz)) in enumerate(E):
            d=q-c
            if j!=skip and (d.dot(t)/ru)**2+(d.dot(nl)/rv)**2+(d.z/rz)**2<k*k: return True
        return False
    for c,(ru,rv,rz) in E[:2]+E[4:6]:
        tube(M,'bark',[V(c.x*.2,c.y*.2,-.2),V(c.x*.7,c.y*.7,c.z*.6),V(c.x,c.y,c.z+rz*.5)],[.13,.07,.02],(5,3)[lod],(0,.2),.2,(.35,.5))
    area=[(ru*rv+ru*rz+rv*rz) for _,(ru,rv,rz) in E]
    for layer,(N,cs,r0,r1) in enumerate([((8000,900)[lod],(.27,.82)[lod],.86,1.05),((1500,330)[lod],(.8,1.3)[lod],.35,.84)]):   # drugie = ciemnozielony podklad
        for j,(c,(ru,rv,rz)) in enumerate(E):
            own=Crown(c,(ru,rv,rz),.75,.95,.05)                  # wlasne swiatlocienie bryly: glebokie cienie miedzy nimi
            for i in range(int(N*area[j]/sum(area))):
                d=rvec()
                r=U(r0,r1)*(1+.2*noise.noise(d*2.6+c*.7)+.13*noise.noise(d*7+c))
                q=c+t*(d.x*ru*r)+nl*(d.y*rv*r)+Z*(d.z*rz*r)
                if q.z<.05: q.z=U(.05,.5)
                if inside(q,j,.72 if layer==0 else 0): continue
                o=(t*(d.x/ru)+nl*(d.y/rv)+Z*(d.z/rz)).normalized()
                h=cs*U(.7,1.3)
                up=(Z*U(.6,1.2)+o*U(.5,1.1)+rvec()*.25).normalized()
                # wjazd: ponizej 4 m nic blizej osi niz slupek bramy (1.35 m), wyzej galezie moga sie nad nim wychylac
                v=q.dot(nl)+C[1]; vmin=max(-.75,1.05+h*.3-max(0,q.z-3.4)*1.6)     # skosny spod nawisu
                if v<vmin: q+=nl*(vmin-v+U(0,.2))
                base=q-up*h*.55
                if base.z<0: base.z=0
                k=U(.85,1.12) if layer==0 else 1.3
                card(M,'leaf_juniperd' if layer==0 else 'leaf_juniperdin',base,up,o+rvec()*.7,h*.8,h,rand_uv('juniperd'),1,0,own,(.12,.55),R.random(),
                     lambda pp,ff,o_=own,k_=k:(lambda n,ao:(n,min(1,ao*k_)))(*o_.fn(pp,ff)))
    return M

# ---------------------------------------------------------------- krzewy
def shrub(seed,lod,p):
    R.seed(seed); M=Model(); H=p['H']; Rc=p['R']; at=p['atlas']
    crown=Crown((0,0,H*p.get('cz',.45)),(Rc,Rc,H*.62),.34,.35)
    anchors=[]; ns=p['stems']
    for s in range(ns):
        az=s*2.39996+U(-.5,.5); rr=Rc*U(.15,.9)*p.get('out',1)
        hh=H*U(.62,1.02)*(1-.25*(rr/Rc)**2)
        a=V(math.cos(az)*.15*U(0,2),math.sin(az)*.15*U(0,2),-.15)
        e=V(math.cos(az)*rr,math.sin(az)*rr,hh*(1-p.get('arch',0)*U(0,.35)))
        c=V(math.cos(az)*rr*.35,math.sin(az)*rr*.35,hh*(1+p.get('arch',0)*.5))
        pts=path(a,c,e,(6,3)[lod],.07*(lod==0))
        if lod==0 or s%2==0:
            tube(M,p.get('bark','bark'),pts,[p.get('sr',.05)*(1-.85*i/(len(pts)-1)) for i in range(len(pts))],(4,3)[lod],(0,.5),R.random(),(.5,.85))
        for t in (.42,.6,.75,.88,1.0):
            q,d=along(pts,min(t,.999))
            anchors.append((q+V(U(-1,1),U(-1,1),U(-.5,.5))*Rc*.14,d))
        for t in (.08,.2,.35): anchors.append((along(pts,t)[0]+radial(az+U(-1,1))*Rc*.45,(radial(az)+Z*.5).normalized()))
    put_cards(M,at,anchors,p['cards'][lod],p['cs']*(1,p.get('far',1.7))[lod],p.get('asp',1),(p.get('seg',2),1)[lod],crown,jit=p['cs']*.3,
              upmix=lambda d,q:(d*.7+radial(math.atan2(q.y,q.x))*.55+Z*.3+rvec()*.7).normalized(),wind=(.4,.95),vary=True)
    return M

def boxball(seed,lod,p):
    R.seed(seed); M=Model(); r=p['R']
    crown=Crown((0,0,r*.9),(r,r,r*.95),.45,.2,.15)
    N=(150,46)[lod]; s=r*(.55,.95)[lod]
    for i in range(N):
        z=1-2*(i+.5)/N*.93; rr=math.sqrt(max(0,1-z*z)); az=i*2.39996
        d=V(rr*math.cos(az),rr*math.sin(az),z)
        c=V(0,0,r*.9)+d*r*U(.82,1.0)
        up=(d.orthogonal().normalized()+rvec()*.6).normalized()
        card(M,'leaf_box',c-up*s*.5,up,d+rvec()*.5,s*U(.8,1.2),s,(0.004,0.004,.996,.996),1,0,crown,(.1,.25),R.random(),crown.fn)
    return M

# ---------------------------------------------------------------- runo
def ground_card(M,atlas,cell,base,az,lean,h,w,segs,droop,nrm_up=.75,wind=(0,1),ao=(.45,1),face=None,uvr=None):
    """karta trawy/ziela: od podstawy w gore, odchylona o lean w kierunku az, wygieta w dol o droop."""
    b=M.buf('leaf_'+atlas)
    nx,ny=CELLS[atlas]; u0,v0,u1,v1=quad_uv(nx,ny,cell)
    if uvr: v0,v1=v0+(v1-v0)*uvr[0],v0+(v1-v0)*uvr[1]
    if R.random()<.5: u0,u1=u1,u0
    out=radial(az); side=V(-out.y,out.x,0)
    if face is not None: side=Matrix.Rotation(face,3,'Z')@side
    p=Vector(base); a=lean; prev=None; ph=R.random()
    for i in range(segs+1):
        t=i/segs
        d=out*math.sin(a)+Z*math.cos(a)
        fn=d.cross(side); 
        if fn.z<0: fn=-fn
        n=(Z*nrm_up+fn*(1-nrm_up)+out*.15).normalized()
        row=[b.v(p+side*w*sx,n,(uu,v0+(v1-v0)*t),(ao[0]+(ao[1]-ao[0])*min(1,t*1.6),wind[0]+(wind[1]-wind[0])*t**1.5,ph,1)) for sx,uu in ((-.5,u0),(.5,u1))]
        if prev: b.I+=[prev[0],prev[1],row[1], prev[0],row[1],row[0]]
        prev=row
        p=p+d*(h/segs); a+=droop/segs

def flat_card(M,cell,center,size,tilt_az,tilt,ao=1,wind=.2):
    b=M.buf('leaf_herbs'); u0,v0,u1,v1=quad_uv(4,2,cell)
    n=(Z+radial(tilt_az)*math.tan(tilt)).normalized()
    a=n.orthogonal().normalized(); c=n.cross(a)
    rot=U(0,6.28); x=a*math.cos(rot)+c*math.sin(rot); y=n.cross(x)
    ids=[b.v(Vector(center)+(x*sx+y*sy)*size*.5,(n*.4+Z*.6).normalized(),(u0 if sx<0 else u1,v0 if sy<0 else v1),(ao,wind,.5,1)) for sx,sy in ((-1,-1),(1,-1),(1,1),(-1,1))]
    b.I+=[ids[0],ids[1],ids[2],ids[0],ids[2],ids[3]]

def grass(seed,lod,p):
    R.seed(seed); M=Model(); cell=p['cell']; n=p['n'] if lod==0 else max(3,p['n']//3)
    spread=p['spread']
    for i in range(n):
        az=i*2.39996+U(-.4,.4)
        rr=spread*math.sqrt((i+.5)/n)
        base=radial(az)*rr-Z*.02
        h=p['h']*U(.72,1.18); w=p['w']*U(.85,1.2)*(1 if lod==0 else 1.5)
        ground_card(M,'grass',cell,base,az,U(.0,.25)+rr/spread*p.get('lean',.3),h,w,p['segs'] if lod==0 else 1,U(.1,.8)*p.get('droop',.6),face=U(-1.2,1.2))
    return M

def herb(seed,lod,p):
    R.seed(seed); M=Model(); k=p['kind']; lo=lod==1
    if k=='nettle':
        for i in range(4 if lo else 11):
            az=i*2.39996; rr=.38*math.sqrt((i+.5)/11); h=U(.6,1.15)
            ground_card(M,'herbs',0,radial(az)*rr,az+U(-1.6,1.6),U(.05,.55),h,h*U(.6,.95)*(1 if not lo else 1.3),1 if lo else 3,U(.05,.6),nrm_up=.55,face=U(-1.5,1.5))
    elif k=='dock':
        for i in range(5 if lo else 11):
            az=i*2.39996+U(-.3,.3); h=U(.3,.62)
            ground_card(M,'herbs',1,radial(az)*.05,az,U(.25,1.0),h,h*.68*(1.3 if lo else 1),1 if lo else 3,U(.2,1.1),nrm_up=.6,wind=(0,.6),face=1.5708*0+U(-.3,.3))
    elif k=='fern':
        for i in range(5 if lo else 10):
            az=i*2.39996+U(-.3,.3); h=U(.6,.95)
            ground_card(M,'herbs',2,radial(az)*.06,az,U(.25,.65),h,h*.55*(1.3 if lo else 1),2 if lo else 4,U(.5,1.3),nrm_up=.55,wind=(0,.8))
    elif k=='ivy':
        for i in range(4 if lo else 11):
            az=i*2.39996; rr=.55*math.sqrt((i+.3)/11)
            flat_card(M,3,radial(az)*rr+Z*U(.02,.12),U(.4,.65)*(1.5 if lo else 1),U(0,6.28),U(0,.35),ao=U(.7,1),wind=.05)
    elif k=='ivywall':
        # platy bluszczu w plaszczyznie XZ (scianka 1.6 x 1.6 m), przod = -Y blender (+Z three)
        b=M.buf('leaf_herbs'); u0,v0,u1,v1=quad_uv(4,2,3)
        for i in range(8 if lo else 24):
            x=U(-.6,.6); z=U(.15,1.45)*(1-.3*abs(x)); s=U(.4,.7)*(1.5 if lo else 1); rot=U(0,6.28); y=-U(.01,.09)
            ex=V(math.cos(rot),0,math.sin(rot)); ez=V(-math.sin(rot),0,math.cos(rot))
            ids=[b.v(V(x,y,z)+(ex*sx+ez*sz)*s*.5,V(U(-.25,.25),-1,U(0,.5)).normalized(),(u0 if sx<0 else u1,v0 if sz<0 else v1),(U(.7,1),.1,R.random(),1)) for sx,sz in ((-1,-1),(1,-1),(1,1),(-1,1))]
            b.I+=[ids[0],ids[1],ids[2],ids[0],ids[2],ids[3]]
    else:
        cell={'dandelion':5,'daisy':6,'poppy':7}[k]
        nf=p['nf'] if not lo else max(3,p['nf']//3)
        hs=p['hs']
        if k=='dandelion':
            for i in range(1 if lo else 4):
                az=U(0,6.28); rr=U(0,.22)
                flat_card(M,4,radial(az)*rr+Z*.035,U(.28,.42)*(1.6 if lo else 1),az,U(0,.2),ao=.8,wind=0)
        else:
            for i in range(2 if lo else 6):
                az=i*2.39996; h=hs*U(.6,.9)
                ground_card(M,'grass',0,radial(az)*U(0,.18),az,U(0,.4),h,h*.7,1,U(0,.6))
        for i in range(nf):
            az=i*2.39996+U(-.3,.3); rr=.32*math.sqrt((i+.5)/nf); h=hs*U(.65,1.2)
            base=radial(az)*rr; top=base+Z*h+radial(az)*h*U(0,.25)
            if not lo:
                b=M.buf('leaf_grass'); u0,v0,u1,v1=quad_uv(4,1,0)
                um=(u0+u1)/2; side=V(-math.sin(az),math.cos(az),0)*.004
                ids=[b.v(q,Z,(um,v0+.02+j*.02),(.7,j*.6,.5,1)) for j,(q) in enumerate((base-side,top-side))]
                ids+=[b.v(q,Z,(um+.004,v0+.02+j*.02),(.7,j*.6,.5,1)) for j,q in enumerate((base+side,top+side))]
                b.I+=[ids[0],ids[2],ids[3],ids[0],ids[3],ids[1]]
            flat_card(M,cell,top,p['fs']*U(.75,1.2)*(1.35 if lo else 1),U(0,6.28),U(0,.5),wind=.75)
    return M

# ---------------------------------------------------------------- tabela gatunkow
def BL(**k): return (broadleaf,k)
SPECIES={
 'pine':{'a':(pine,dict(H=21,R=4.6,r=.34,clear=.58,n=24,ns=4,cs=1.08,cards=(980,470),lean=.5)),
         'b':(pine,dict(H=18,R=4.2,r=.29,clear=.5,n=24,ns=4,cs=1.0,cards=(950,470),lean=1.1)),
         'young':(pine,dict(H=8,R=2.2,r=.13,clear=.14,n=38,ns=3,cs=.66,cards=(1150,420),young=True,lean=.2))},
 'birch':{'a':BL(H=18,R=3.6,r=.19,clear=.3,n=18,ang=38,rise=.26,prof=prof_egg,cs=.66,cards=(1100,696),atlas='birch',hang=.76,hl=1.75,asp=.55,bark='bark_birch',trop=-.35,lean=.7,wob=.12,ns=5,br=.018,ao=.55,th=.93),
          'b':BL(H=15,R=3.2,r=.15,clear=.34,n=15,ang=42,rise=.24,prof=prof_egg,cs=.62,cards=(950,638),atlas='birch',hang=.74,hl=1.75,asp=.55,bark='bark_birch',trop=-.35,lean=1.2,wob=.15,ns=5,br=.018,ao=.55,th=.92)},
 'alder':{'a':BL(H=18,R=3.4,r=.27,clear=.17,n=28,ang=66,rise=.1,prof=prof_egg,cs=.92,cards=(1150,551),atlas='alder',lean=.5,ns=5,th=.94,lob=.28),
          'b':BL(H=14,R=3.9,r=.21,clear=.2,n=22,ang=52,rise=.18,prof=prof_egg,cs=.86,cards=(1150,551),atlas='alder',lean=.5,ns=5,stems=3,lob=.3)},
 'willow':{'a':(willow,dict(H=15.0,R=6.2,r=.62,zc=8.8,n=32))},
 'osier':{'a':(shrub,dict(H=4.6,R=2.7,stems=22,cs=.82,cards=(1100,520),atlas='osier',bark='bark_willow',sr=.05,arch=.3)),
          'b':(shrub,dict(H=3.2,R=2.0,stems=20,cs=.68,cards=(1000,500),atlas='osier',bark='bark_willow',sr=.05,arch=.45))},
 'robinia':{'a':BL(H=15,R=4.8,r=.3,clear=.3,n=17,ang=48,rise=.26,prof=prof_top,cs=1.15,cards=(1450,460),atlas='robinia',lean=1.2,wob=.3,bwob=.35,ns=5,th=.82,bark='bark_willow',lob=.35,cz=.52,cup=.05)},
 'lime':{'a':BL(H=13,R=4.6,r=.3,clear=.2,n=28,ang=52,rise=.22,prof=prof_egg,cs=1.0,cards=(1300,609),atlas='lime',ns=5,th=.85,lob=.12)},
 'maple':{'a':BL(H=10.5,R=3.9,r=.21,clear=.25,n=20,ang=50,rise=.24,prof=prof_round,cs=.94,cards=(1050,493),atlas='maple',ns=5,th=.82,lob=.14)},
 'poplar':{'a':BL(H=25,R=2.9,r=.42,clear=.12,n=36,ang=20,rise=.2,prof=prof_column,cs=.98,cards=(1300,609),atlas='poplar',ns=4,th=.93,lean=.4,cup=.7,br=.022,lob=.18)},
 'apple':{'a':BL(H=4.8,R=2.9,r=.17,clear=.26,n=13,ang=62,rise=.2,prof=prof_dome,cs=.66,cards=(820,480),atlas='apple',ns=5,th=.62,lean=.3,wob=.1,bwob=.18,lob=.3,br=.035,spread=1.0)},
 'cherry':{'a':BL(H=6.8,R=3.1,r=.18,clear=.27,n=15,ang=42,rise=.3,prof=prof_round,cs=.7,cards=(880,420),atlas='cherry',ns=5,th=.72,lean=.4,bwob=.12,br=.03,lob=.22)},
 'walnut':{'a':BL(H=10,R=6.0,r=.34,clear=.21,n=19,ang=58,rise=.24,prof=prof_dome,cs=1.25,cards=(900,435),atlas='walnut',ns=5,th=.6,lean=.4,br=.032,spread=1.0,lob=.2,cup=0)},
 'spruce':{'a':(spruce,dict(H=15,R=3.3,r=.24,n=150,atlas='spruce'))},
 'bluespruce':{'a':(spruce,dict(H=9.5,R=2.3,r=.17,n=135,atlas='bluespruce'))},
 'thuja':{'a':(thuja,dict(H=4.6,R=.72,cs=.46,cards=(980,340)))},
 'hedge':{'a':(hedge,dict(L=2.0,H=1.9,W=.75))},
 'juniper':{'a':(juniper,dict(H=6.1,R=2.25,cs=.82,cards=(1500,652)))},
 'junipergate':{'a':(junipergate,dict(r=.45))},
 'lilac':{'a':(shrub,dict(H=3.6,R=2.0,stems=14,cs=.45,far=2.2,seg=1,cards=(1180,320),atlas='lilac',sr=.055)),
          'b':(shrub,dict(H=3.3,R=2.1,stems=14,cs=.48,far=2.4,seg=1,cards=(1050,270),atlas='elder',sr=.05,arch=.2))},
 'forsythia':{'a':(shrub,dict(H=1.9,R=1.35,stems=20,cs=.5,cards=(420,203),atlas='forsythia',sr=.022,arch=.8,cz=.4,asp=.7))},
 'boxball':{'a':(boxball,dict(R=.48))},
 'grass':{'lush':(grass,dict(cell=0,n=12,spread=.24,h=.46,w=.3,segs=3)),
          'lush_tall':(grass,dict(cell=0,n=11,spread=.26,h=.72,w=.4,segs=3,droop=.8)),
          'dry':(grass,dict(cell=1,n=12,spread=.3,h=.2,w=.36,segs=2,droop=1.0,lean=.8)),
          'meadow':(grass,dict(cell=2,n=10,spread=.25,h=1.0,w=.52,segs=3,droop=.4,lean=.2))},
 'reed':{'a':(grass,dict(cell=3,n=13,spread=.45,h=1.95,w=.82,segs=3,droop=.35,lean=.15))},
 'herbs':{'nettle':(herb,dict(kind='nettle')),'dock':(herb,dict(kind='dock')),'fern':(herb,dict(kind='fern')),
          'ivy':(herb,dict(kind='ivy')),'ivywall':(herb,dict(kind='ivywall')),
          'dandelion':(herb,dict(kind='dandelion',nf=10,hs=.16,fs=.055)),
          'daisy':(herb,dict(kind='daisy',nf=16,hs=.3,fs=.06)),
          'poppy':(herb,dict(kind='poppy',nf=9,hs=.55,fs=.085))},
}
TREES=['pine','birch','alder','willow','osier','robinia','lime','maple','poplar','apple','cherry','walnut','spruce','bluespruce','thuja','juniper','junipergate','lilac']

def build(sp):
    nodes=[]; meta={'file':sp+'.glb','variants':{}}
    for vi,(vn,(fn,pr)) in enumerate(SPECIES[sp].items()):
        seed=sum(map(ord,sp))*10+vi+3
        models=[fn(seed,l,pr) for l in (0,1)]
        names=[f'{sp}_{vn}_lod{l}' for l in (0,1)]
        nodes+=list(zip(names,models))
        P=np.array([q for b in models[0].m.values() for q in b.P])
        rxy=np.hypot(P[:,0],P[:,1])
        meta['variants'][vn]={'lod0':names[0],'lod1':names[1],'height':round(float(P[:,2].max()),2),
            'crownRadius':round(float(np.percentile(rxy,98.5)),2),'maxRadius':round(float(rxy.max()),3),
            'trunkRadius':pr.get('r',0.0),'tris':[models[0].tris(),models[1].tris()],
            'materials':sorted(models[0].m.keys())}
        print('VEG',sp,vn,meta['variants'][vn]['tris'],meta['variants'][vn]['height'],meta['variants'][vn]['crownRadius'])
    write_glb(f'{OUT}/{sp}.glb',nodes)
    os.makedirs(TMP+'/meta',exist_ok=True)
    json.dump(meta,open(f'{TMP}/meta/{sp}.json','w'))

if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    for sp in (args or SPECIES): build(sp)
