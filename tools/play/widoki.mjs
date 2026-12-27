// Ekran tytułowy, blaszak na podwórku i kamera w ciasnych miejscach (mysz + klawisze). ~50 s
import {g,say,sleep,walk,path,enterCar} from './play.mjs';
let code=0;
try{
  await g.ev(()=>{document.getElementById('start').classList.remove('gone')});await sleep(1200);await g.shot('W_0tytul');await g.ev(()=>document.getElementById('start').classList.add('gone'));
  const van=await g.ev(()=>{const G=WORLD.G.game,f=[G.car,...G.fleet.map(f=>f.car||f)].find(c=>/van/.test(c.kind||c.spec?.kind||c.spec?.id||''));const p=f?.state?.position;return p?[p.x,-p.z,f.state.heading]:null});say('van',van);
  // kamera na obraz: z boku i z tyłu
  const cam=(x,n,h,tx,tn,th)=>g.ev((x,n,h,tx,tn,th)=>{const w=WORLD,u=w.G.game.camera;u._u??=u.update;u.update=()=>{const c=w.camera;c.position.set(x,w.heightAt(x,-n)+h,-n);c.lookAt(tx,w.heightAt(tx,-tn)+th,-tn);c.updateMatrixWorld(true)}},x,n,h,tx,tn,th);
  const free=()=>g.ev(()=>{const u=WORLD.G.game.camera;if(u._u)u.update=u._u});
  if(van){const [x,n,h]=van,f=[Math.sin(h),-Math.cos(h)],l=[Math.cos(h),Math.sin(h)];const P=(a,b)=>[x+f[0]*a+l[0]*b,n+f[1]*a+l[1]*b];
    await g.tp(...P(6,6),x,n);await cam(...P(4.5,4.5),1.7,x,n,1);await sleep(1500);await g.shot('W_1van_przod');await cam(...P(-5,3.5),1.7,x,n,1);await sleep(900);await g.shot('W_2van_tyl');await free()}
  // skoki kamery liczone co klatkę podczas chodzenia z ruszaniem myszą
  await g.ev(()=>{const w=WORLD,u=w.G.game.camera,o=u.update.bind(u);w.J={max:0,n:0,big:0,yaw:0};let L=null;u.update=(dt,m,b,i)=>{o(dt,m,b,i);const c=w.camera.position,p=(m==='car'?w.G.game.car:w.G.game.player).state.render.position,r=[c.x-p.x,c.y-p.y,c.z-p.z];if(L&&dt<.05){const d=Math.abs(Math.hypot(...r)-Math.hypot(...L)); /* zmiana długości wysięgnika: obrót myszą się nie liczy */w.J.n++;w.J.max=Math.max(w.J.max,d);if(d>.4)w.J.big++}L=r}});
  const J=async t=>{const j=await g.ev(()=>{const j=WORLD.J;WORLD.J={max:0,n:0,big:0};return j});say('kamera',t,'max',(j.max*100|0)+' cm/klatkę','ponad 40 cm:',j.big,'z',j.n)};
  await g.tp(...(await path([[2.4,-5]]))[0],...(await path([[2.4,0]]))[0]);await sleep(900);await J('start');
  await walk(await path([[2.4,-1.2]]),{r:.5});await g.shot('W_3drzwi');await walk(await path([[2.4,1.2],[3.7,2.75]]),{r:.5});await J('drzwi Dino');await g.shot('W_4sklep');
  await walk(await path([[5.8,2.6]]),{r:.4,run:false});await g.shot('W_5kasa');await walk(await path([[8,2.75],[12,1.65],[18,1.65]]),{r:.5});await g.shot('W_6alejka');await J('alejki i kasa');
  await g.tp(14.6,-26.5,12,-33);await sleep(700);await walk([[13,-30],[12.4,-36]],{r:.6});await J('podwórko');await g.shot('W_7podworko');
  await enterCar('podwórko');await g.press('KeyC');await sleep(600);await g.shot('W_8kabina');await J('wsiadanie i kabina');await g.press('KeyC');await g.press('KeyC');await sleep(500);
}catch(e){console.log('BŁĄD',e.stack);code=1}
await g.close();process.exit(code);
