"""Najkrótsza trasa po drogach z map.json: python tools/route.py x,n x,n [x,n ...] -> JSON [[x,n],...] (prawa strona jezdni)"""
import json,sys,heapq,math,os
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)));m=json.load(open(R+'/game/world/map.json'))
bad={'path','footway','steps'};N={};E={}
def key(p):
    for dx in(0,-1,1):
        for dn in(0,-1,1):
            for q in N.get((round(p[0]/3)+dx,round(p[1]/3)+dn),[]):
                if math.dist(p[:2],q)<1.6:return q
    q=(p[0],p[1]);N.setdefault((round(p[0]/3),round(p[1]/3)),[]).append(q);return q
for r in m['roads']:
    if r.get('hw') in bad or r['w']<2.4:continue
    k=[key(p) for p in r['p']]
    for a,b in zip(k,k[1:]):
        if a!=b:
            d=math.dist(a,b);E.setdefault(a,{})[b]=(d,r['w'])
            if not r.get('oneway'):E.setdefault(b,{})[a]=(d,r['w'])
own={}
for i,r in enumerate(m['roads']):
    if r.get('hw') in bad or r['w']<2.4:continue
    for p in r['p']:own.setdefault(key(p),set()).add(i)
for i,r in enumerate(m['roads']):  # koniec drogi w środku odcinka innej: połącz z jej najbliższym węzłem
    if r.get('hw') in bad or r['w']<2.4:continue
    for p in (r['p'][0],r['p'][-1]):
        a=key(p)
        if len(own[a])>1:continue
        c=[q for q in own if i not in own[q] and math.dist(q,a)<9]
        if c:
            b=min(c,key=lambda q:math.dist(q,a));d=math.dist(a,b);E.setdefault(a,{})[b]=(d,4);E.setdefault(b,{})[a]=(d,4)
pts=[tuple(map(float,a.split(','))) for a in sys.argv[1:]];snap=[min(E,key=lambda q:math.dist(q,p)) for p in pts];out=[]
for a,b in zip(snap,snap[1:]):
    D={a:0};P={};h=[(0,a)]
    while h:
        d,u=heapq.heappop(h)
        if u==b:break
        if d>D[u]:continue
        for v,(w,_) in E.get(u,{}).items():
            if d+w<D.get(v,1e18):D[v]=d+w;P[v]=u;heapq.heappush(h,(d+w,v))
    if b not in D:sys.exit(f'brak trasy {a}->{b}')
    s=[b]
    while s[-1]!=a:s.append(P[s[-1]])
    s=s[::-1]
    for i,p in enumerate(s):
        q=s[min(i+1,len(s)-1)];o=s[max(i-1,0)];dx,dn=q[0]-o[0],q[1]-o[1];l=math.hypot(dx,dn)or 1;w=E.get(o,{}).get(p,(0,4))[1];k=max(0,w/4-.4) if w>4.4 else 0
        out.append([round(p[0]+dn/l*k,2),round(p[1]-dx/l*k,2)])
f=[out[0]]
for p in out[1:]:
    if math.dist(p,f[-1])>3.5:f.append(p)
print(json.dumps(f))
