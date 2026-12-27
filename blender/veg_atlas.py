"""Atlasy lisci/igiel/traw: geometria liscia i galazek modelowana w Blenderze, renderowana ortograficznie
(albedo+alfa oraz normalne). Uruchomienie: Blender -b -P veg_atlas.py -- <nazwa> [...]
Wynik surowy (2x nadprobkowany PNG) w VEG_TMP/raw, obrobka: veg_post.py"""
import bpy, math, random, sys, os
import numpy as np
from mathutils import Vector, Matrix
TMP = os.environ.get('VEG_TMP', '/private/tmp/claude-502/s/508928195874/scratchpad/veg')

def lin(c):
    return tuple(((v/255)/12.92 if v/255 <= .04045 else (((v/255)+.055)/1.055)**2.4) for v in c)
def mix(a, b, t): return tuple(a[i]*(1-t)+b[i]*t for i in range(3))

class M:
    def __init__(s): s.v=[]; s.f=[]; s.c=[]
    def add(s, pts, cols):
        n=len(s.v); s.v+= [tuple(p) for p in pts]; s.c+=cols; s.f.append(list(range(n,n+len(pts))))
    def tube(s, pts, r0, r1, col, sides=5):
        rings=[]
        for i,p in enumerate(pts):
            d=(Vector(pts[min(i+1,len(pts)-1)])-Vector(pts[max(i-1,0)])).normalized()
            a=d.orthogonal().normalized(); b=d.cross(a)
            r=r0+(r1-r0)*i/max(1,len(pts)-1)
            rings.append([Vector(p)+(a*math.cos(k/sides*6.2832)+b*math.sin(k/sides*6.2832))*r for k in range(sides)])
        for i in range(len(rings)-1):
            for k in range(sides):
                q=[rings[i][k],rings[i][(k+1)%sides],rings[i+1][(k+1)%sides],rings[i+1][k]]
                s.add(q,[col]*4)

R=random.Random(1)
def U(a,b): return R.uniform(a,b)

def leaf(m, base, direction, length, width, col, shape='ovate', tilt=None, roll=None, fold=.25, curl=.15, rib=1.35, serr=0.0, n=9):
    """lisc: os od base w kierunku direction (w plaszczyznie XY), losowy przechyl i obrot."""
    d=Vector((direction[0],direction[1],0)).normalized(); side=Vector((-d.y,d.x,0)); up=Vector((0,0,1))
    tilt=U(-.45,.45) if tilt is None else tilt; roll=U(-.7,.7) if roll is None else roll
    d2=(d*math.cos(tilt)+up*math.sin(tilt)).normalized()
    nrm=d2.cross(side)*-1
    if nrm.z<0: nrm=-nrm
    s2=(side*math.cos(roll)+nrm*math.sin(roll)).normalized(); nn=d2.cross(s2).normalized()
    if nn.z<0: nn=-nn
    def prof(t):
        if shape=='ovate': w=math.sin(math.pi*min(1,t**.75))**.9*(1-.25*t)
        elif shape=='heart': w=(math.sin(math.pi*min(1,t*.86+.14))**.7)*(1-t**3*.8)*1.05 if t<.999 else 0
        elif shape=='round': w=math.sin(math.pi*min(1,t*.9+.05))**.55*(.75+.35*t)*(1 if t<.93 else .55)
        elif shape=='lance': w=math.sin(math.pi*min(1,t**.85))**1.1
        elif shape=='tri': w=(math.sin(math.pi*min(1,t*.8+.1))**.8)*(1.15-t)*1.35 if t<.999 else 0
        elif shape=='maple': w=max(0,math.sin(math.pi*min(1,t*.85+.1)))*(.55+.45*abs(math.sin(t*9.2)))*1.15
        elif shape=='nettle': w=math.sin(math.pi*min(1,t*.85+.1))*(1.1-t)*1.3 if t<.999 else 0
        else: w=math.sin(math.pi*t)
        if serr: w*=1-serr*((t*11)%1)
        return max(0,w)*width*.5
    v=1+U(-.16,.16); hue=U(-.12,.12)
    c=(col[0]*v*(1+hue),col[1]*v,col[2]*v*(1-hue*.5))
    cm=(min(1,c[0]*rib*1.15),min(1,c[1]*rib),c[2]*rib*.9)
    ce=(c[0]*.9,c[1]*.9,c[2]*.9)
    def mid(t): return Vector(base)+d2*(t*length)+nn*(curl*length*(t-t*t)*2-curl*length*t*t*.5)
    prev=None
    for i in range(n+1):
        t=i/n; p=mid(t); w=prof(t); lift=nn*w*fold
        row=(p+s2*w+lift, p+s2*w*.06, p-s2*w*.06, p-s2*w+lift)
        if prev:
            m.add([prev[0],row[0],row[1],prev[1]],[ce,ce,c,c])
            m.add([prev[1],row[1],row[2],prev[2]],[cm]*4)
            m.add([prev[2],row[2],row[3],prev[3]],[c,c,ce,ce])
        prev=row
    # nerwy boczne
    if width>length*.35:
        for k in range(1,5):
            t=k*.18; w=prof(t+.12)
            for sg in (1,-1):
                a=mid(t); b=mid(t+.12)+s2*sg*w*.8+nn*w*fold*.8
                o=d2*length*.008
                z=nn*.002
                m.add([a-o+z,a+o+z,b+z],[mix(c,cm,.6)]*3)

def poly_tube(m, p0, p1, bend, n, r0, r1, col):
    p0=Vector(p0); p1=Vector(p1); side=Vector((-(p1-p0).y,(p1-p0).x,0))
    pts=[p0.lerp(p1,i/n)+side*bend*math.sin(math.pi*i/n) for i in range(n+1)]
    m.tube(pts,r0,r1,col); return pts

TWIG=lin((72,56,40))

def cl_broad(m, ox, oy, col, col2, size, wr, shape, nleaf, serr=0, twig=TWIG, extra=None, petiole=.04):
    """kisc lisci: galazka od dolu srodka komorki 1x1, boczne pedy, liscie."""
    main=poly_tube(m,(ox+.5,oy+.02,-.03),(ox+.5+U(-.08,.08),oy+.82,0),U(-.08,.08),8,.012,.004,twig)
    nodes=[(main[-1],Vector((0,1,0)))]
    for i in range(1,8):
        p=main[i]
        sg=1 if i%2 else -1
        ang=math.radians(U(38,70))*sg
        d=Vector((math.sin(ang),math.cos(ang),0))
        ln=U(.18,.36)*(1-i*.04)
        q=p+d*ln+Vector((0,0,U(-.05,.08)))
        pts=poly_tube(m,p,q,U(-.1,.1),4,.006,.0025,twig)
        nodes+= [(pts[j],d) for j in (1,2,3,4)]
    pool=list(nodes); R.shuffle(pool); k=0; tries=0
    while k<nleaf and tries<nleaf*5:
        tries+=1
        p,d=pool[tries%len(pool)]
        ang=math.atan2(d.x,d.y)+U(-1.5,1.5)
        dd=(math.sin(ang),math.cos(ang))
        L=size*U(.7,1.15)
        b=p+Vector((dd[0],dd[1],0))*petiole+Vector((0,0,U(-.02,.09)))
        tip=(b.x+dd[0]*L-ox, b.y+dd[1]*L-oy)
        if not (.03<tip[0]<.97 and .02<tip[1]<.98 and .03<b.x-ox<.97): continue
        m.tube([p,b],.0025,.002,mix(twig,col,.6),3)
        leaf(m,b,dd,L,L*wr,mix(col,col2,R.random()**1.5),shape,serr=serr)
        k+=1
    if extra: extra(m,ox,oy,nodes)

def fruit(m,p,r,col):
    p=Vector(p)
    for i in range(6):
        for k in range(10):
            def S(i,k):
                a=i/6*math.pi; b=k/10*6.2832
                return p+Vector((math.sin(a)*math.cos(b),math.cos(a),math.sin(a)*math.sin(b)))*r
            m.add([S(i,k),S(i+1,k),S(i+1,k+1),S(i,k+1)],[col]*4)

def raceme(m,ox,oy,nodes,count=8):
    for _ in range(count):
        p,_d=R.choice(nodes)
        x,y=min(.85,max(.15,p.x-ox))+ox, max(.34,p.y-oy)+oy
        L=U(.18,.3)
        for i in range(34):
            t=i/34
            q=Vector((x+U(-1,1)*.068*(1-t*.7),y-t*L+U(-.015,.015),.1+U(0,.05)))
            c=lin((240,236,218)) if R.random()<.8 else lin((226,220,170))
            leaf(m,q,(U(-1,1),U(-1,.3)),U(.03,.048),.034,c,'ovate',fold=.4,rib=1.0,n=4)
def cherries(m,ox,oy,nodes):
    for _ in range(9):
        p,_d=R.choice(nodes[1:])
        x=min(.9,max(.1,p.x-ox))+ox; y=max(.15,p.y-oy)+oy
        q=Vector((x+U(-.04,.04),y-U(.05,.11),.12))
        m.tube([p,q],.0022,.0022,lin((110,140,50)),3)
        fruit(m,q,U(.02,.028),lin(R.choice([(150,22,22),(185,40,28),(120,14,20),(200,90,40)])))
def apples(m,ox,oy,nodes):
    for _ in range(4):
        p,_d=R.choice(nodes[1:])
        x=min(.85,max(.15,p.x-ox))+ox; y=max(.15,p.y-oy)+oy
        fruit(m,(x,y,.11),U(.028,.042),lin(R.choice([(128,150,52),(150,160,60),(160,120,52)])))
def umbels(m,ox,oy,nodes):
    for _ in range(3):
        p,_d=R.choice(nodes)
        x=min(.82,max(.18,p.x-ox))+ox; y=min(.82,max(.25,p.y-oy))+oy
        for i in range(150):
            a=U(0,6.28); r=math.sqrt(R.random())*.13
            q=Vector((x+math.cos(a)*r,y+math.sin(a)*r*.75,.14-r*r+U(-.01,.01)))
            for k in range(3):
                leaf(m,q,(math.cos(k*2.1+i),math.sin(k*2.1+i)),.014,.012,lin((232,228,200)),'ovate',fold=.1,n=3)

def cl_compound(m,ox,oy,col,col2,nleaf,leaflet,wr,shape,pairs,twig=TWIG,extra=None,rl=(.3,.46)):
    main=poly_tube(m,(ox+.5,oy+.02,-.03),(ox+.5+U(-.08,.08),oy+.68,0),U(-.08,.08),8,.012,.004,twig)
    nodes=[(main[i],Vector((0,1,0))) for i in range(1,9)]
    for i in range(nleaf):
        p=main[1+i%8]; sg=1 if i%2 else -1
        ang=math.radians(U(25,95))*sg if i<nleaf-1 else U(-.2,.2)
        L=U(*rl)
        d=Vector((math.sin(ang),math.cos(ang),U(-.1,.15)))
        # przytnij do komorki
        for _ in range(8):
            q=p+d.normalized()*L
            if .07<q.x-ox<.93 and .05<q.y-oy<.93: break
            L*=.85
        pts=[p+d.normalized()*L*t+Vector((0,-.08*L*t*t,.1*L*math.sin(math.pi*t))) for t in [j/6 for j in range(7)]]
        m.tube(pts,.0035,.0015,mix(twig,col,.7),3)
        lc=mix(col,col2,R.random()**1.3)
        for k in range(pairs):
            t=(k+.8)/(pairs+.6); j=t*6; a=int(j); q=pts[a].lerp(pts[min(a+1,6)],j-a)
            for s2 in (1,-1):
                aa=math.atan2(d.x,d.y)+s2*U(.9,1.35)
                leaf(m,q,(math.sin(aa),math.cos(aa)),leaflet*U(.8,1.1),leaflet*wr,lc,shape,tilt=U(-.3,.3),roll=U(-.4,.4),n=6)
        leaf(m,pts[6],(d.x,d.y),leaflet,leaflet*wr,lc,shape,n=6)
    if extra: extra(m,ox,oy,nodes)

def cl_hanging(m,ox,oy,w,h,col,col2,nshoot,size,wr,shape,twig,step):
    """zwisajace pedy (wierzba, brzoza). Konwencja: punkt zaczepienia u dolu komorki (karta w grze jest odwrocona)."""
    for s in range(nshoot):
        x0=ox+w*(.5+U(-.06,.06)); x1=ox+w*(.04+.92*(s+.5+U(-.4,.4))/nshoot)
        y1=oy+h*U(.55,.97) if s!=2 else oy+h*.97
        pts=[Vector((x0+(x1-x0)*math.sin(t*1.57)+U(-.006,.006), oy+.01+(y1-oy)*t, U(-.02,.02)+(s%3)*.03)) for t in [i/14 for i in range(15)]]
        m.tube(pts,.006,.0015,twig,3)
        total=(y1-oy)
        k=int(total/step)
        for i in range(k):
            t=(i+1)/(k+1); j=t*14; a=int(j); p=pts[a].lerp(pts[min(a+1,14)],j-a)
            sg=1 if i%2 else -1
            ang=sg*U(.25,.95)
            d=(math.sin(ang),math.cos(ang))
            L=size*U(.75,1.15)
            if not (ox+.015<p.x+d[0]*L<ox+w-.015) : d=(-d[0],d[1])
            if p.y+d[1]*L>oy+h-.01: L=max(.02,(oy+h-.01-p.y)/max(.2,d[1]))
            leaf(m,p,d,L,L*wr,mix(col,col2,R.random()),shape,tilt=U(-.4,.4),roll=U(-1,1),fold=.2,curl=U(-.1,.2),n=6)

def needles(m,p,axis,length,spread,n,col,col2,wd=.0035):
    axis=Vector(axis).normalized()
    a=axis.orthogonal().normalized(); b=axis.cross(a)
    for i in range(n):
        ph=U(0,6.283); sp=spread*U(.6,1.15)
        d=(axis*math.cos(sp)+(a*math.cos(ph)+b*math.sin(ph)*.6)*math.sin(sp)).normalized()
        L=length*U(.75,1.15)
        side=d.cross(Vector((0,0,1)))
        if side.length<.1: side=Vector((1,0,0))
        side.normalize()
        c=mix(col,col2,R.random())
        p0=Vector(p); p1=p0+d*L*.55+Vector((0,0,.002)); p2=p0+d*L
        m.add([p0-side*wd*.8,p0+side*wd*.8,p1+side*wd,p1-side*wd],[c]*4)
        m.add([p1-side*wd,p1+side*wd,p2],[c,c,mix(c,(1,1,.7),.12)])

def cl_pine(m,ox,oy):
    col=lin((52,82,42)); col2=lin((104,128,62)); tw=lin((110,70,40))
    main=poly_tube(m,(ox+.5,oy+.02,-.05),(ox+.5+U(-.05,.05),oy+.62,0),U(-.08,.08),6,.018,.01,tw)
    tips=[(main[-1],Vector((0,1,.2)))]
    for i,sg,y in [(2,1,0),(2,-1,0),(3,1,0),(4,-1,0),(5,1,0),(5,-1,0),(1,-1,0)]:
        p=main[i]; ang=sg*U(.55,1.15); d=Vector((math.sin(ang),math.cos(ang),U(-.15,.25)))
        q=p+d.normalized()*U(.18,.3)
        q.x=min(ox+.8,max(ox+.2,q.x)); q.y=max(oy+.2,q.y)
        poly_tube(m,p,q,U(-.1,.1),4,.01,.006,tw); tips.append((q,(q-p).normalized()))
    for p,d in tips:
        # szczoteczki igiel: rzadkie, dlugie, ostre - nie zlewaja sie w plame
        for t,sp,cnt in ((.0,.55,34),(.3,1.0,30),(.65,1.25,22)):
            pp=p-d*t*.15
            needles(m,pp,d+Vector((0,0,U(-.2,.4))),U(.16,.215),sp,cnt,col,col2,.0033)
        needles(m,p+d*.01,d,.055,.3,10,lin((150,140,80)),lin((120,135,70)),.005)

def cl_spruce(m,ox,oy,col,col2):
    tw=lin((92,66,44))
    main=poly_tube(m,(ox+.5,oy+.02,0),(ox+.5,oy+.95,0),U(-.04,.04),14,.012,.003,tw)
    def brush(a,b,L):
        n=int((b-a).length/.011)+1; d=(b-a).normalized()
        for i in range(n):
            p=a.lerp(b,i/n)
            needles(m,p+Vector((0,0,U(-.012,.012))),d,L*(1-.35*(i/n)),.9,9,col,col2,.0034)
        needles(m,b,d,L*.7,.4,14,mix(col2,(.3,.4,.1),.4),col2,.0034)
    brush(main[0],main[-1],.075)
    for i in range(1,13):
        p=main[i]
        for sg in (1,-1):
            ang=sg*U(.75,1.05)
            L=(.46*(1-i/15.5)+.03)*U(.85,1.1)
            d=Vector((math.sin(ang),math.cos(ang),0))
            q=p+d*L+Vector((0,0,U(-.07,.04)))
            q.x=min(ox+.95,max(ox+.05,q.x)); q.y=min(oy+.95,q.y)
            poly_tube(m,p,q,U(-.06,.06),3,.005,.002,tw); brush(p,q,.06)
            if L>.2:
                for t in (.35,.65):
                    a=p.lerp(q,t); aa=ang+R.choice((-.7,.7))
                    b=a+Vector((math.sin(aa),math.cos(aa),0))*L*.3
                    brush(a,b,.045)

def cl_scale(m,ox,oy,col,col2,col3,fern=True,dense=1.0,plume=False):
    """luskowate galazki tui / jalowca-cyprysika: wielokrotnie rozgalezione paski."""
    def frond(p,ang,L,w,depth,z):
        d=Vector((math.sin(ang),math.cos(ang),0))
        q=p+d*L+Vector((0,0,z))
        if not (ox+.03<q.x<ox+.97 and oy+.02<q.y<oy+.98):
            if L<.04: return
            return frond(p,ang,L*.72,w,depth,z)
        c=mix(col,col2,R.random())
        if R.random()<.07: c=col3
        side=Vector((-d.y,d.x,0))
        nseg=max(3,int(L/.014))
        for i in range(nseg):
            t=i/nseg; a=p.lerp(q,t); b=p.lerp(q,(i+1.35)/nseg)
            ww=w*(1-.4*t)*U(.8,1.2)
            tilt=Vector((0,0,U(-.008,.008)))
            cc=mix(c,col2,t*.5)
            m.add([a-side*ww*.35+tilt,a.lerp(b,.5)-side*ww-tilt,b,a.lerp(b,.5)+side*ww+tilt],[cc]*4)
        if depth>0:
            n=int(L/(.04/dense))
            for i in range(n):
                t=(i+.7)/(n+.7); sg=1 if i%2 else -1
                frond(p.lerp(q,t),ang+sg*U(.55,.95),L*U(.3,.55)*(1-t*.55),w*.82,depth-1,U(-.03,.04))
    base=Vector((ox+.5,oy+.02,0))
    frond(base,0,.93,.012,2,0)
    for sg in (1,-1):
        for k in range(3):
            frond(base+Vector((0,.08+k*.14,0)),sg*U(.45,.9),U(.42,.62)*(1-k*.12),.01,2,U(-.05,.08))

def cl_box(m,ox,oy):
    for i in range(520):
        a=U(0,6.28); r=math.sqrt(R.random())*.42
        p=(ox+.5+math.cos(a)*r,oy+.5+math.sin(a)*r*1.05,U(-.1,.1))
        leaf(m,p,(math.cos(a+U(-1,1)),math.sin(a+U(-1,1))),U(.05,.075),.042,mix(lin((40,74,28)),lin((100,138,50)),R.random()**2),'ovate',n=5,fold=.35)

# ---------------- trawy i ziola ----------------
def blade(m,p,ang,L,w,bend,col,col2,z=0,n=10):
    """zdzblo w plaszczyznie XY: startuje w gore z odchyleniem ang, wygina sie o bend."""
    p=Vector((p[0],p[1],z)); a=ang; seg=L/n
    c=mix(col,col2,R.random())
    cb=mix(c,(c[0]*.35,c[1]*.35,c[2]*.3),1)
    roll=U(-.9,.9)
    prev=None
    for i in range(n+1):
        t=i/n
        d=Vector((math.sin(a),math.cos(a),0)); side=Vector((-d.y,d.x,0))
        ww=w*(1-t**2.2)*.5+.0008
        rr=roll*(1-t*.4)
        s=(side*math.cos(rr)+Vector((0,0,math.sin(rr)))).normalized()
        row=(p+s*ww, p+Vector((0,0,ww*.45)), p-s*ww)
        cc=mix(cb,c,min(1,.35+t*1.4))
        if prev:
            m.add([prev[0],row[0],row[1],prev[1]],[cc]*4)
            m.add([prev[1],row[1],row[2],prev[2]],[cc]*4)
        prev=row
        p=p+d*seg
        a+=bend/n*(t*2)
    return p

def cl_grass(m,ox,oy,w,h,kind):
    cx=ox+w/2
    if kind in ('lush','dry','meadow','reed'):
        P=dict(lush=(150,(58,104,26),(134,170,56)), dry=(190,(150,124,66),(216,192,118)),
               meadow=(100,(72,108,36),(160,166,76)), reed=(46,(66,98,44),(142,150,78)))[kind]
        col,col2=lin(P[1]),lin(P[2])
        for i in range(P[0]):
            x=cx+U(-.3,.3)*w*(1 if kind!='reed' else .75)
            lean=(x-cx)/w*1.1+U(-.25,.25)
            if kind=='lush': L=h*U(.3,.92); wd=w*U(.014,.026); b=U(.2,1.5)*(1 if lean>0 else -1)
            elif kind=='dry': L=h*U(.2,.6); wd=w*U(.008,.018); b=U(.3,2.2)*(1 if lean>0 else -1)
            elif kind=='meadow': L=h*U(.22,.66); wd=w*U(.01,.022); b=U(.2,1.6)*(1 if lean>0 else -1)
            else: L=h*U(.45,.95); wd=w*U(.025,.05); b=U(0,.8)*(1 if lean>0 else -1); lean*=.6
            # przytnij tak, by koniec zostal w komorce
            for _ in range(6):
                ex=x+math.sin(lean+b*.5)*L
                if ox+w*.04<ex<ox+w*.96: break
                L*=.85; b*=.8
            c2=col2
            if kind=='lush' and R.random()<.06: c2=lin((180,160,90))
            blade(m,(x,oy+.005),lean,L,wd,b,col,c2,z=U(-.08,.08))
        if kind=='dry':
            for i in range(120):
                x=cx+U(-.42,.42)*w
                blade(m,(x,oy+U(0,.05)),U(-1.3,1.3),h*U(.06,.2),w*.012,U(-1,1),lin((170,146,88)),lin((228,208,140)),z=U(0,.1),n=5)
        if kind=='meadow':
            for i in range(34):
                x=cx+U(-.2,.2)*w; lean=(x-cx)/w*.8+U(-.12,.12); b=U(-.35,.35)
                L=h*U(.68,.94)
                e=blade(m,(x,oy+.005),lean,L,w*.009,b,lin((120,130,60)),lin((172,160,90)),z=U(-.05,.1),n=12)
                seed=lin(R.choice([(178,158,100),(150,140,84),(170,132,100),(196,180,120)]))
                for k in range(46):
                    t=R.random()
                    q=e+Vector((U(-1,1)*w*.035*(1-t*.6),-t*h*.13,U(0,.02)))
                    leaf(m,q,(U(-.6,.6),1),h*U(.012,.022),w*.011,seed,'lance',n=3,rib=1.1)
        if kind=='reed':
            for i in range(9):
                x=cx+U(-.25,.25)*w; lean=(x-cx)/w*.5+U(-.08,.08)
                e=blade(m,(x,oy+.005),lean,h*U(.66,.86),w*.016,U(-.15,.15),lin((110,124,60)),lin((168,160,96)),z=.1,n=12)
                for k in range(130):
                    t=R.random()
                    q=e+Vector((U(-1,1)*w*.045*math.sin(math.pi*min(.95,t+.05)),t*h*.11-.01,U(0,.02)))
                    leaf(m,q,(U(-.5,.9),1),h*.022,w*.016,mix(lin((150,124,88)),lin((186,160,112)),R.random()),'lance',n=3,rib=1.1)

def herb_stem(m,x0,oy,h,w,leafsize,col,col2,shape,serr,stemcol,top=None,npair=9):
    pts=[Vector((x0+U(-.02,.02)*t,oy+.01+h*t,0)) for t in [i/8 for i in range(9)]]
    m.tube(pts,.007,.003,stemcol,4)
    for i in range(npair):
        t=.12+.86*i/npair; p=pts[int(t*8)].lerp(pts[min(8,int(t*8)+1)],t*8%1)
        for sg in (1,-1):
            ang=sg*U(1.0,1.75)
            L=leafsize*(1-t*.55)*U(.85,1.15)
            leaf(m,p+Vector((0,0,U(-.03,.05))),(math.sin(ang),math.cos(ang)),L,L*w,mix(col,col2,t),shape,serr=serr,tilt=U(-.9,.5),roll=U(-1.2,1.2),curl=-.15)
    for k in range(4):
        leaf(m,pts[-1],(U(-.8,.8),1),leafsize*.4,leafsize*.4*w,col2,shape,serr=serr)

def cl_nettle(m,ox,oy,w,h):
    # cztery krzyzujace sie, wygiete lodygi; liscie w nieregularnych odstepach, rozmiarach i katach (bez kraty)
    for k in range(4):
        x0=U(.36,.64); x1=U(.14,.86); top=U(.55,.93); bow=U(-.16,.16)
        pts=[Vector((ox+w*(x0+(x1-x0)*t+bow*math.sin(math.pi*t)),oy+h*(.01+top*t),U(-.01,.01))) for t in [i/10 for i in range(11)]]
        m.tube(pts,.006,.0025,lin((88,112,50)),4)
        t=U(.1,.22)
        while t<.98:
            j=min(9,int(t*10)); p=pts[j].lerp(pts[j+1],t*10-j)
            for sg in ((1,-1) if R.random()<.35 else (R.choice((1,-1)),)):
                ang=sg*U(.35,2.1); L=w*U(.09,.25)*(1-t*.45)
                q=p+Vector((math.sin(ang),math.cos(ang),0))*U(.0,.05)+Vector((0,0,U(-.04,.06)))
                m.tube([p,q],.002,.0015,lin((88,112,50)),3)
                leaf(m,q,(math.sin(ang),math.cos(ang)),L,L*U(.5,.75),mix(lin((40,78,28)),lin((96,136,44)),R.random()),'nettle',serr=.16,tilt=U(-1.0,.6),roll=U(-1.3,1.3),curl=U(-.3,.1))
            t+=U(.035,.15)
        for i in range(R.randrange(3,6)):
            L=w*U(.06,.11); leaf(m,pts[-1],(U(-1,1),U(.2,1)),L,L*.6,lin((96,138,44)),'nettle',serr=.16,tilt=U(-.6,.6))

def cl_rosette(m,ox,oy,w,h):
    """widok z gory: rozeta mniszka/babki."""
    c=(ox+w/2,oy+h/2,0)
    for i in range(17):
        a=i*2.4+U(-.2,.2); L=w*U(.3,.47)
        leaf(m,c,(math.cos(a),math.sin(a)),L,L*.24,mix(lin((58,104,32)),lin((110,150,48)),R.random()),'lance',serr=.45,tilt=U(.05,.4),curl=-.2,n=14)

def cl_flower(m,ox,oy,w,h,kind):
    """pojedynczy kwiat widziany z gory."""
    c=Vector((ox+w/2,oy+h/2,0))
    if kind=='dandelion':
        for i in range(220):
            a=U(0,6.28); L=w*U(.22,.45)
            leaf(m,c+Vector((0,0,U(0,.05))),(math.cos(a),math.sin(a)),L,w*.035,mix(lin((236,186,10)),lin((255,224,36)),R.random()),'lance',tilt=U(.0,.5),n=4,rib=1.0)
    elif kind=='daisy':
        for i in range(34):
            a=i/34*6.283+U(-.06,.06)
            leaf(m,c+Vector((0,0,.02*(i%2))),(math.cos(a),math.sin(a)),w*U(.4,.46),w*.075,lin((236,234,224)),'lance',tilt=U(0,.15),n=6,rib=1.02)
        for i in range(90):
            a=U(0,6.28); r=math.sqrt(R.random())*w*.13
            fruit(m,c+Vector((math.cos(a)*r,math.sin(a)*r,.08-r*r*2)),w*.022,lin((232,180,16)))
    else:
        for i in range(5):
            a=i/5*6.283+U(-.1,.1)
            leaf(m,c+Vector((0,0,.015*i)),(math.cos(a),math.sin(a)),w*.45,w*.52,lin((204,40,22)),'round',tilt=U(.1,.35),curl=-.3,rib=1.05,n=10)
        for i in range(60):
            a=U(0,6.28); r=w*U(.0,.14)
            fruit(m,c+Vector((math.cos(a)*r,math.sin(a)*r,.12)),w*.022,lin((22,18,26)))

def cl_dock(m,ox,oy,w,h):
    poly_tube(m,(ox+w/2,oy+.005,0),(ox+w/2,oy+h*.14,0),0,3,.018,.012,lin((120,110,60)))
    leaf(m,(ox+w/2,oy+h*.12,0),(0,1),h*.86,w*.62,lin((66,110,34)),'ovate',tilt=0,roll=0,fold=.22,curl=.02,serr=.04,n=18,rib=1.55)
def cl_fern(m,ox,oy,w,h):
    cx=ox+w/2
    pts=[Vector((cx,oy+.005+h*.97*t,0)) for t in [i/20 for i in range(21)]]
    m.tube(pts,.009,.002,lin((100,110,45)),4)
    n=22
    for i in range(n):
        t=.1+.88*i/n; p=Vector((cx,oy+h*.97*t,0))
        L=w*.48*math.sin(math.pi*min(.97,.18+t*.82))**.8
        for sg in (1,-1):
            ang=sg*U(1.1,1.3); d=Vector((math.sin(ang),math.cos(ang),0))
            col=mix(lin((60,108,30)),lin((124,162,48)),t)
            leaf(m,p,(d.x,d.y),L,L*.26,col,'lance',serr=.55,tilt=U(-.15,.15),roll=U(-.3,.3),n=16,curl=.05)
def cl_ivy(m,ox,oy,w,h):
    for s in range(7):
        a=s/7*6.28+U(-.3,.3); p=Vector((ox+w/2,oy+h/2,0))
        for i in range(10):
            q=p+Vector((math.cos(a),math.sin(a),0))*w*.043; a+=U(-.5,.5)
            m.tube([p,q],.004,.003,lin((90,90,50)),3)
            L=w*U(.07,.11); aa=a+U(-2,2)
            if .1<(q.x-ox)/w<.9 and .1<(q.y-oy)/h<.9:
                leaf(m,q+Vector((0,0,U(0,.04))),(math.cos(aa),math.sin(aa)),L,L*.95,mix(lin((36,72,28)),lin((92,128,44)),R.random()),'maple',tilt=U(-.2,.4))
            p=q

def grid(nx,ny,cw,ch): return [(i*cw,(ny-1-j)*ch) for j in range(ny) for i in range(nx)]

ATLAS={}
def atlas(name,size,world,fn): ATLAS[name]=(size,world,fn)
def four(f):
    def go(m):
        for i,(x,y) in enumerate(grid(2,2,1,1)): R.seed(100+i*7); f(m,x,y,i)
    return go
def tall4(f,w=.5,h=1.6):
    def go(m):
        for i in range(4): R.seed(300+i*11); f(m,i*w,0,i,w,h)
    return go
A=lin
def D(c): r,g,b=lin(c); return (r*.54,g*.66,b*.8)      # krzewy: ok. 35% ciemniej i mniej zolto
atlas('pine',(1024,1024),(2,2),four(lambda m,x,y,i: cl_pine(m,x,y)))
atlas('spruce',(1024,1024),(2,2),four(lambda m,x,y,i: cl_spruce(m,x,y,A((30,58,30)),A((74,106,48)))))
atlas('bluespruce',(1024,1024),(2,2),four(lambda m,x,y,i: cl_spruce(m,x,y,A((86,122,118)),A((150,180,170)))))
def birch_go(m):
    for i in range(4):
        R.seed(500+i); cl_hanging(m,i*.5,0,.5,1.6,A((84,128,38)),A((150,176,56)),5,.085,.78,'tri',A((74,52,40)),.052)
atlas('birch',(1024,820),(2,1.6),birch_go)
def willow_go(m,c1=(80,108,92),c2=(122,150,130),tw=(120,112,70),seed=700):   # srebrzystozielona
    for i in range(4):
        R.seed(seed+i); cl_hanging(m,i*.5,0,.5,1.6,lin(c1),lin(c2),6,.1,.17,'lance',A(tw),.017)
atlas('willow',(1024,820),(2,1.6),willow_go)
atlas('osier',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,D((96,128,66)),D((150,172,112)),.13,.19,'lance',260,twig=A((128,108,56)),petiole=.01)))
atlas('alder',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((34,68,24)),A((80,116,36)),.095,.86,'round',145,serr=.05,twig=A((60,46,38)))))
atlas('lime',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((62,104,28)),A((132,162,48)),.095,.84,'heart',155,serr=.06)))
atlas('maple',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((56,96,28)),A((118,148,40)),.17,.98,'maple',58,petiole=.06)))
atlas('poplar',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((52,94,30)),A((120,156,48)),.11,.82,'tri',100,petiole=.055)))
atlas('apple',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((56,92,34)),A((118,144,62)),.135,.6,'ovate',78,serr=.04,extra=apples if i%2 else None)))
atlas('cherry',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((48,92,26)),A((112,146,40)),.17,.48,'ovate',62,serr=.07,extra=cherries if i<3 else None,twig=A((86,44,34)))))
atlas('robinia',(1024,1024),(2,2),four(lambda m,x,y,i: cl_compound(m,x,y,A((78,120,40)),A((146,172,64)),11,.058,.6,'ovate',6,extra=(raceme if i<2 else (lambda *a: raceme(*a,count=16)) if i==2 else None))))
atlas('walnut',(1024,1024),(2,2),four(lambda m,x,y,i: cl_compound(m,x,y,A((70,108,30)),A((142,162,48)),9,.1,.46,'ovate',4,rl=(.34,.5))))
atlas('thuja',(1024,1024),(2,2),four(lambda m,x,y,i: cl_scale(m,x,y,A((42,72,28)),A((108,132,46)),A((150,136,56)))))
atlas('juniper',(1024,1024),(2,2),four(lambda m,x,y,i: cl_scale(m,x,y,A((68,76,36)),A((142,132,58)),A((148,108,50)),dense=1.15)))
atlas('juniperd',(768,768),(2,2),four(lambda m,x,y,i: cl_scale(m,x,y,A((43,46,32)),A((59,60,36)),A((80,59,36)),dense=1.25)))
atlas('lilac',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,D((52,96,34)),D((112,148,52)),.14,.68,'heart',84)))
atlas('elder',(1024,1024),(2,2),four(lambda m,x,y,i: cl_compound(m,x,y,D((52,90,28)),D((116,146,46)),11,.115,.46,'ovate',3)))
atlas('forsythia',(1024,1024),(2,2),four(lambda m,x,y,i: cl_broad(m,x,y,A((72,118,32)),A((160,180,54)),.13,.4,'lance',110,serr=.08,twig=A((124,100,56)),petiole=.015)))
atlas('box',(512,512),(1,1),lambda m: (R.seed(9),cl_box(m,0,0)))
def grass_go(m):
    for i,k in enumerate(('lush','dry','meadow','reed')): R.seed(900+i); cl_grass(m,i*.5,0,.5,1,k)
atlas('grass',(2048,1024),(2,1),grass_go)
def herbs_go(m):
    # gora: pokrzywa, lisc szczawiu, paproc, bluszcz ; dol: rozeta, mniszek, stokrotka, mak
    R.seed(11); cl_nettle(m,0,1,1,1)
    R.seed(12); cl_dock(m,1,1,1,1)
    R.seed(13); cl_fern(m,2,1,1,1)
    R.seed(14); cl_ivy(m,3,1,1,1)
    R.seed(15); cl_rosette(m,0,0,1,1)
    R.seed(16); cl_flower(m,1,0,1,1,'dandelion')
    R.seed(17); cl_flower(m,2,0,1,1,'daisy')
    R.seed(18); cl_flower(m,3,0,1,1,'poppy')
atlas('herbs',(2048,1024),(4,2),herbs_go)

def render(name):
    size,world,fn=ATLAS[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene
    m=M(); fn(m)
    me=bpy.data.meshes.new('a'); me.from_pydata(m.v,[],m.f)
    at=me.color_attributes.new('c','FLOAT_COLOR','POINT')
    at.data.foreach_set('color',np.array([(c[0],c[1],c[2],1) for c in m.c],np.float32).ravel())
    ob=bpy.data.objects.new('a',me); sc.collection.objects.link(ob)
    mat=bpy.data.materials.new('m'); mat.use_nodes=True; me.materials.append(mat)
    nt=mat.node_tree; nt.nodes.clear(); N=nt.nodes.new; L=nt.links.new
    out=N('ShaderNodeOutputMaterial'); em=N('ShaderNodeEmission'); L(em.outputs[0],out.inputs[0])
    att=N('ShaderNodeAttribute'); att.attribute_name='c'
    tc=N('ShaderNodeNewGeometry'); noi=N('ShaderNodeTexNoise'); noi.inputs['Scale'].default_value=38; noi.inputs['Detail'].default_value=4
    L(tc.outputs['Position'],noi.inputs['Vector'])
    mr=N('ShaderNodeMapRange'); mr.inputs['From Min'].default_value=.32; mr.inputs['From Max'].default_value=.68
    mr.inputs['To Min'].default_value=.78; mr.inputs['To Max'].default_value=1.22
    L(noi.outputs['Fac'],mr.inputs['Value'])
    mul=N('ShaderNodeVectorMath'); mul.operation='SCALE'; L(att.outputs['Color'],mul.inputs[0]); L(mr.outputs[0],mul.inputs['Scale'])
    # lekkie przyciemnienie warstw spodnich (samozaslanianie)
    sep=N('ShaderNodeSeparateXYZ'); L(tc.outputs['Position'],sep.inputs[0])
    mz=N('ShaderNodeMapRange'); mz.inputs['From Min'].default_value=-.09; mz.inputs['From Max'].default_value=.07
    mz.inputs['To Min'].default_value=.72; mz.inputs['To Max'].default_value=1.0; L(sep.outputs['Z'],mz.inputs['Value'])
    mul2=N('ShaderNodeVectorMath'); mul2.operation='SCALE'; L(mul.outputs[0],mul2.inputs[0]); L(mz.outputs[0],mul2.inputs['Scale'])
    L(mul2.outputs[0],em.inputs['Color'])
    cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=max(world); co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co)
    co.location=(world[0]/2,world[1]/2,10); sc.camera=co
    sc.render.engine='CYCLES'; sc.cycles.samples=12; sc.cycles.use_denoising=False; sc.cycles.filter_width=1.2
    sc.cycles.use_adaptive_sampling=False
    sc.render.resolution_x=size[0]*2; sc.render.resolution_y=size[1]*2; sc.render.film_transparent=True
    sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_mode='RGBA'; sc.render.image_settings.color_depth='8'
    sc.view_settings.view_transform='Standard'; sc.render.dither_intensity=0.5
    sc.render.threads_mode='FIXED'; sc.render.threads=4
    sc.render.filepath=f'{TMP}/raw/{name}_d.png'; bpy.ops.render.render(write_still=True)
    # normalne (przestrzen styczna = swiat, kamera z gory)
    geo=N('ShaderNodeNewGeometry')
    ma=N('ShaderNodeVectorMath'); ma.operation='MULTIPLY_ADD'; L(geo.outputs['Normal'],ma.inputs[0])
    ma.inputs[1].default_value=(.5,.5,.5); ma.inputs[2].default_value=(.5,.5,.5)
    L(ma.outputs[0],em.inputs['Color'])
    sc.view_settings.view_transform='Raw'
    sc.render.filepath=f'{TMP}/raw/{name}_n.png'; bpy.ops.render.render(write_still=True)
    print('ATLAS',name,len(m.f))

if __name__=='__main__':
    names=sys.argv[sys.argv.index('--')+1:]
    for n in names: render(n)
