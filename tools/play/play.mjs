// cała misja prawdziwymi klawiszami; kamera obracana jak myszą (game.camera.yaw)
import {open,sleep} from './lib.mjs';
const g=await open({store:globalThis.STORE}), t0=Date.now(), el=()=>((Date.now()-t0)/1000).toFixed(0)+'s';
const say=(...a)=>console.log(el(),...a);
const look=(tx,tn)=>g.ev((tx,tn)=>{const G=WORLD.G.game,p=G.player.state.position;G.camera.setYaw(Math.atan2(tx-p.x,-tn-p.z))},tx,tn);
async function walk(points,{run=true,r=.45,until,label='',limit=30}={}){
  const w0=Date.now();
  for(const [x,n] of points){ if(Date.now()-w0>limit*1000)break; let last=null,stuck=0;
    for(let i=0;i<900&&Date.now()-w0<limit*1000;i++){const s=await g.st(); if(until&&until(s)){await g.hold();return s} const d=Math.hypot(x-s.x,n-s.n); if(d<r)break;
      await look(x,n); await g.hold('KeyW',...(run&&d>3?['ShiftLeft']:[]));
      if(last&&Math.hypot(s.x-last.x,s.n-last.n)<.03)stuck++;else stuck=0; last=s;
      if(stuck>12){await g.hold('KeyW',i%2?'KeyA':'KeyD');await sleep(500);await g.hold('KeyS');await sleep(150);stuck=0}
      await sleep(d<1.5?30:70)}
  }
  await g.hold(); const s=await g.st(); say('walk',label,'->',s.x.toFixed(1),s.n.toFixed(1),JSON.stringify(s.prompt)); return s;
}
const roadRoute=(to)=>g.ev(async(to)=>{const {drivingRoute:route}=await import('./js/mission.js');const G=WORLD.G.game,c=G.car.state.position;return route(WORLD.map.roads,[c.x,-c.z],to)},to);
async function drive(to,{stopR=5,label='',shotAt,limit=60}={}){
  let path=await roadRoute(to); let i=0,stuck=0,resets=0,dist=0,prev=null,shot=false; const d0=Date.now();
  while(Date.now()-d0<limit*1000){const s=await g.st(); const [cx,cn,h,v]=s.car; if(prev)dist+=Math.hypot(cx-prev[0],cn-prev[1]); prev=[cx,cn];
    if(Math.hypot(to[0]-cx,to[1]-cn)<stopR)break;
    while(i<path.length-1&&Math.hypot(path[i][0]-cx,path[i][1]-cn)<6)i++;
    const [wx,wn]=path[i], dx=wx-cx, dz=-(wn-cn), e=Math.atan2(Math.sin(Math.atan2(dx,dz)-h),Math.cos(Math.atan2(dx,dz)-h));
    const near=Math.hypot(to[0]-cx,to[1]-cn); const want=near<18?8:Math.abs(e)>.5?9:Math.abs(e)>.2?18:30;
    const side=e>.06?['KeyA']:e<-.06?['KeyD']:[];
    await g.hold(...side,...(v*3.6<want?['KeyW']:v*3.6>want+4?['KeyS']:[]));
    if(shotAt&&!shot&&dist>shotAt){shot=true;await g.shot(label+'_drive')}
    if(Math.abs(v)<.4)stuck++;else stuck=0;
    if(stuck>30){ await g.hold('KeyS',e>0?'KeyD':'KeyA'); await sleep(1600); await g.hold(); stuck=0; if(++resets%3===0){say('R reset (stuck) at',cx.toFixed(0),cn.toFixed(0));await g.press('KeyR');await sleep(800);path=await roadRoute(to);i=0} if(resets>12)break}
    await sleep(60)}
  await g.hold('Space'); await sleep(1500); await g.hold();
  const s=await g.st(); say('drive',label,'car',s.car[0].toFixed(1),s.car[1].toFixed(1),'dist',dist.toFixed(0),'m, unstick',resets,JSON.stringify(s.prompt),'beer',s.beer); return s;
}
async function enterCar(label){
  // podejście do drzwi kierowcy
  for(let k=0;k<3;k++){const door=await g.ev(()=>{const p=WORLD.G.game.player.carPoint({x:1.5,y:0,z:-.75});return [p.x,-p.z]}); const s=await walk([door],{r:.6,until:s=>s.prompt.includes('wsiądź'),label:'to car'}); if(s.prompt.includes('wsiądź'))break}
  await g.press('KeyE'); for(let i=0;i<120&&(await g.st()).mode!=='car';i++)await sleep(100); const s=await g.st(); say('entered',label,s.mode,'beer',s.beer); return s;
}
async function exitCar(){await g.press('KeyE'); for(let i=0;i<120&&(await g.st()).mode!=='foot';i++)await sleep(100); await sleep(300); const s=await g.st(); say('exited',s.mode,s.x.toFixed(1),s.n.toFixed(1),'beer',s.beer)}
async function cutscene(tag,{every=1.0}={}){
  const c0=Date.now(); let i=0,last='',contact=null,when=0;
  for(;;){const s=await g.st(); if(!s.cut)break; const k=s.cut.i+':'+s.cut.step; if(k!==last){last=k; when=Date.now()+({walk:1300,five:760,give:1000,beep:100}[s.cut.step]??900)}
    if(when&&Date.now()>=when){when=0; const c=await g.st(); await g.shot(tag+'_'+String(i++).padStart(2,'0')); if(c.cut){say(' ',tag,k,c.cut.shot); contact=c.cut.contact??contact}}
    await sleep(60); if(Date.now()-c0>90000)break}
  say('cutscene',tag,((Date.now()-c0)/1000).toFixed(1),'s, hand contact distance',contact==null?'-':(contact*100).toFixed(1)+' cm'); await sleep(1000); await g.shot(tag+'_after');
}
const dino=(u,v)=>g.ev((u,v)=>WORLD.dino.layout.toWorld(u,v),u,v);
const path=async(list)=>{const out=[];for(const [u,v] of list)out.push(await dino(u,v));return out};
export {g,say,walk,drive,enterCar,exitCar,cutscene,path,look,sleep};
