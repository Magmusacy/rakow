// Potrącenie grupki na rynku prawdziwym klawiszem W: lot, wstawanie, otrzepywanie, komentarz, powrót. ~40 s
import {g,say,sleep,enterCar} from './play.mjs';
let code=0;
try{
  const T=await g.ev(()=>{const p=WORLD.G.peds.filter(p=>p.group&&!p.young&&Math.hypot(p.x-57,-p.z-169)<8)[0];return {i:WORLD.G.peds.indexOf(p),x:p.x,n:-p.z}});
  const S=await g.ev(T=>{const C=WORLD.colliders;let best=null;for(let a=0;a<6.28;a+=.1){const dx=Math.sin(a),dz=Math.cos(a);const d=Math.min(...[-.9,0,.9].map(o=>C.raycast(T.x+dz*o,WORLD.heightAt(T.x,-T.n)+.7,-T.n-dx*o,-dx,0,-dz,26)));if(!best||d>best.d)best={d,a}}return best},T);
  say('cel',T,'rozbieg',S.d.toFixed(1));const D=Math.min(S.d-4,20);
  await g.ev((T,a,D)=>{const G=WORLD.G.game;G.placeCar({x:T.x-Math.sin(a)*D,z:-T.n-Math.cos(a)*D,heading:a});G.snapshot();window.KN=[];G.on('knock',e=>KN.push([e.id,e.speed,G.car.state.speed]))},T,S.a,D);
  const c=await g.ev(()=>{const c=WORLD.G.game.car.state.position;return [c.x,-c.z]});await g.tp(c[0]+Math.cos(S.a)*2.4,c[1]+Math.sin(S.a)*2.4,...c);await sleep(500);await enterCar('test');
  await g.hold('KeyW');let v0=0;for(let i=0;i<200;i++){const k=await g.ev(()=>[KN.length,WORLD.G.game.car.state.speed]);if(k[0])break;v0=k[1];await sleep(30)}
  const phase=()=>g.ev(i=>{const p=WORLD.G.peds[i];return p.down?p.down.phase:null},T.i);
  await g.shot('K_0lot');await sleep(250);await g.shot('K_1lot');await g.hold('Space');
  // kamera testowa z boku, żeby widzieć całą postać
  await g.ev(i=>{const w=WORLD,p=w.G.peds[i],cam=w.camera,u=w.G.game.camera,old=u.update.bind(u);u.update=(...a)=>{old(...a);const q=p.down?p.down.position:p;cam.position.set(q.x+3.2,w.heightAt(q.x,q.z)+1.7,q.z+2.6);cam.lookAt(q.x,w.heightAt(q.x,q.z)+.8,q.z);cam.updateMatrixWorld(true)}},T.i);
  let last='',n=2;const t0=Date.now();while(Date.now()-t0<26000){const f=await phase();if(f!==last){say('faza',last,'->',f,((Date.now()-t0)/1000).toFixed(1));last=f;if(f===null)break;await sleep({rise:450,dust:800,talk:900}[f]??300);await g.shot('K_'+n+++f);if(f==='rise'){await sleep(420);await g.shot('K_'+n+++f)}}await sleep(40)}
  const r=await g.ev(i=>{const p=WORLD.G.peds[i];return {knocks:KN,pos:[p.c.root.position.x,-p.c.root.position.z],clip:p.c.name,err:window.MISSING}},T.i);await g.shot('K_9koniec');
  say('trafienia [id, prędkość, auto po]',r.knocks.map(k=>k.map(v=>+(+v).toFixed(2))));say('wrócił',Math.hypot(r.pos[0]-T.x,r.pos[1]-T.n).toFixed(2),'m od miejsca',r.clip);
  if(!r.knocks.length)throw new Error('nikt nie trafiony');
}catch(e){console.log('BŁĄD',e.stack);code=1}
await g.close();process.exit(code);
