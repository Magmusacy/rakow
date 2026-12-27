// Zlecenie „Zielone Audi przy cmentarzu” prawdziwymi klawiszami:  node tools/play/misja3.mjs [przejazd|zajete|pomin]
// przejazd: przyjazd, podejście, cały przerywnik; zajete: auto gracza stoi na miejscu postoju; pomin: przerywnik pominięty spacją
const stage=process.argv[2]||'przejazd',{g,say,walk,sleep}=await import('./play.mjs');
const st=()=>g.ev(()=>{const s=WORLD.G.mission.side;if(!s)return {miss:window.MISSING};const p=s.root.position;return {state:s.getaway.state,cut:s.cut,x:p.x,n:-p.z,vis:s.root.visible,quest:document.getElementById('zlecenie').textContent,sub:document.getElementById('subs').textContent,prompt:WORLD.G.game.prompt}});
const need=(a,b,t)=>{if(a!==b)throw new Error(`${t}: oczekiwano ${b}, jest ${a}`)},until=async(f,ms,t)=>{const t0=Date.now();for(;;){const a=await st();if(f(a))return a;if(Date.now()-t0>ms)throw new Error('za długo: '+t+' '+JSON.stringify(a));await sleep(100)}};
let code=0;
try{
  let a=await st();if(a.miss)throw new Error(JSON.stringify(a.miss));
  if(stage==='zajete'){await g.ev(()=>{const G=WORLD.G.game;G.placeCar({x:97,z:-667,heading:2.47});G.snapshot()})}
  await g.tp(...(stage==='zajete'?[111,656]:[104.5,663]),80,684);a=await until(a=>a.state==='arriving',5000,'przyjazd');say(a.state,a.quest);await sleep(5500);await g.shot('C_jedzie');
  a=await until(a=>a.state==='parked',40000,'postój');say('stoi',a.x.toFixed(1),a.n.toFixed(1));
  const car=await g.ev(()=>{const c=WORLD.G.game.car.state.position;return [c.x,-c.z]}),gap=Math.hypot(car[0]-a.x,car[1]-a.n);say('auto gracza',gap.toFixed(1),'m');if(gap<5)throw new Error('auta nachodzą na siebie');if(stage==='zajete'&&Math.hypot(car[0]-97,car[1]-667)>.2)throw new Error('auto gracza zepchnięte: '+car);
  const w=await g.ev(()=>{const p=WORLD.G.mission.side.root.localToWorld(WORLD.G.mission.side.root.position.clone().set(1.9,0,.3));return [p.x,-p.z]});await sleep(500);await g.shot('C_stoi');
  await walk([w],{r:.8,run:false,until:s=>s.prompt.includes('zagadaj')});a=await st();if(!a.prompt.includes('zagadaj'))throw new Error('brak podpowiedzi: '+a.prompt);await g.shot('C_podejscie');await g.press('KeyE');await sleep(300);need((await st()).cut?.kind,'cmentarz','przerywnik');
  if(stage==='pomin'){await sleep(900);await g.press('Space');await sleep(500);a=await st();need(a.cut,null,'pominięcie');need(a.state,'fled','stan');await g.shot('C_pominiete')}
  else{let last=-1;const t0=Date.now();while(Date.now()-t0<85000){a=await st();if(!a.cut)break;if(a.cut.i!==last){last=a.cut.i;await (last===1?(async()=>{await sleep(500);await g.shot('Z_01a');await sleep(900)})():sleep(Math.min(1100,a.cut.dur*450)));await g.shot('Z_'+String(last).padStart(2,'0'));const b=await st();say(' ',last,a.cut.step,'|',b.sub);if(last===15||last===19){await sleep(1000);await g.shot('Z_'+last+'b')}}await sleep(50)}need(a.cut,null,'koniec');need(a.state,'fled','stan');await sleep(700);await g.shot('C_koniec')}
  const off=await g.ev(()=>{const L=WORLD.G.mission.side.line,o=[];L.p.forEach((q,i)=>{const y=WORLD.heightAt(q[0],-q[1]),r=WORLD.colliders.resolveCircle(q[0],-q[1],.85,y+.4,y+1.4),d=r?Math.hypot((r.x??q[0])-q[0],(r.z??-q[1])+q[1]):0;if(d>.05)o.push([L.s[i]|0,+d.toFixed(2)])});return o});say('kolizje na trasie ucieczki',JSON.stringify(off));
  await until(a=>!a.vis,40000,'odjazd');await g.press('KeyW');say('zapis',await g.ev(()=>localStorage.getItem('rakow.cmentarz')));
  await g.tp(47,186,47,189);await sleep(900);a=await st();need(a.state,'away','po odejściu');say('OK',stage);
}catch(e){console.log('BŁĄD',e.stack);await g.shot('blad_'+stage);code=1}
await g.close();process.exit(code);
