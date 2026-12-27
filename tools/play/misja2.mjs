// Akt II prawdziwymi klawiszami, w niezależnych etapach (każdy ok. minuty):
//   node tools/play/misja2.mjs jazda | grill | wybuch | poscig | mapa
const stage=process.argv[2]||'grill', saved={jazda:'ride',grill:'cook',wybuch:'cook',poscig:'chase',mapa:'chase'}[stage];
globalThis.STORE={'rakow.mission':JSON.stringify({s:saved,n:0})};
const {g,say,walk,drive,enterCar,sleep}=await import('./play.mjs');
const act=()=>g.ev(()=>{const m=WORLD.G.mission,a=m.act2,c=a?.cut;return {state:m.mission.state,aboard:m.mission.aboard,cut:c,sub:document.getElementById('subs').textContent,van:a&&[a.van.s,a.van.v,a.van.on,a.path.len],obj:document.getElementById('quest').textContent,prompt:WORLD.G.game.prompt,miss:window.MISSING}});
const need=(a,b)=>{if(a!==b)throw new Error(`oczekiwano ${b}, jest ${a}`)};
// ogląda przerywnik: zrzut każdego kroku
async function watch(tag,kinds,max=75000,each){let last='',i=0;const t0=Date.now();while(Date.now()-t0<max){const a=await act();if(!a.cut||!kinds.includes(a.cut.kind))return a;const k=a.cut.kind+a.cut.i;if(k!==last){last=k;await sleep(Math.min(850,a.cut.dur*450));const b=await act();await g.shot(tag+'_'+String(i++).padStart(2,'0'));say(' ',tag,a.cut.kind,a.cut.i,a.cut.step,'|',b.sub)}await each?.(a);await sleep(60)}throw new Error('przerywnik wisi')}
const put=(x,n,h)=>g.ev((x,n,h)=>{const G=WORLD.G.game;G.placeCar({x,z:-n,heading:h});G.snapshot()},x,n,h);
let code=0;
try{
  let a=await act();if(!await g.ev(()=>!!WORLD.G.mission.act2))throw new Error('brak aktu II: '+JSON.stringify(a.miss));say('start',a.state,a.obj);
  if(stage==='jazda'){
    await put(88,208,2.4);await g.tp(90.5,206,88,208);await sleep(500);await enterCar('rynek');await sleep(900);need((await act()).aboard,true);await g.shot('J_wojt');
    const lines=new Set();const spy=setInterval(async()=>{try{const s=(await act()).sub;if(s&&!lines.has(s)){lines.add(s);say('  wójt:',s)}}catch{}},400);
    const d=drive([97,-76],{stopR:22,label:'polana',limit:95,shotAt:120});while(!(await act()).cut&&!(await Promise.race([d.then(()=>true),sleep(150)])));await d;clearInterval(spy);
    a=await act();if(!a.cut)throw new Error('nie dojechał');await g.shot('J_przyjazd');say('dojazd, przerywnik',a.cut.kind);
  }
  if(stage==='grill'){
    await g.tp(97,-79.6,99.3,-77);await sleep(900);await g.shot('G_polana');await walk([[99.3,-77.6]],{r:.7,run:false,until:s=>s.prompt.includes('kiełbas')});
    await g.press('KeyE');for(let k=0;k<2;k++){for(let i=0;i<200;i++){const h=await g.ev(()=>WORLD.G.mission.act2.cook?.heat);if(h>.66)break;await sleep(60)}await g.shot('G_ruszt'+k);await g.press('KeyE')}
    a=await watch('Gv',['verdict'],20000);need(a.state,'eat');await walk([[95.8,-76.6]],{r:.5,run:false,until:s=>s.prompt.includes('usiądź')});await g.press('KeyE');
    let n=0;const t0=Date.now();await watch('Ge',['eat'],60000,async()=>{if(Date.now()-t0>4000*(n+1)&&n<5){n++;await g.press(n===2?'KeyG':'KeyE');if(n<3)await g.shot('G_kes'+n)}});need((await act()).cut?.kind,'toast');
  }
  if(stage==='wybuch'){
    await g.tp(97,-79.6,99.3,-77);await sleep(500);await g.ev(()=>{const m=WORLD.G.mission;m.mission.step('cook')});await walk([[95.8,-76.6]],{r:.5,run:false,until:s=>s.prompt.includes('usiądź')});await g.press('KeyE');await sleep(900);await g.press('Space');await sleep(300);
    a=await watch('X',['toast'],60000);need(a.state,'chase');await sleep(500);await g.shot('X_po');await enterCar('polana');await sleep(900);a=await act();need(a.aboard,true);say('w aucie',a.obj);await g.shot('X_auto');
  }
  if(stage==='poscig'||stage==='mapa'){
    await put(90,-83.6,-1.45);await g.tp(91,-80.5,90,-83.6);await sleep(500);await enterCar('polana');await sleep(700);need((await act()).aboard,true);
    if(stage==='mapa')await g.ev(()=>{const a=WORLD.G.mission.act2,s=a.path.off-30,p=a.path.p[a.path.p.length-6];a.van.s=s;a.van.me=s-20;a.van.next=1e9;WORLD.G.game.placeCar({x:-440,z:-846,heading:-.8})});
    // kierowca w środku gry: ten sam drążek co na telefonie/padzie, prawdziwa fizyka auta
    const lim=stage==='mapa'?25000:140000,t0=Date.now();let shots=0;
    if(stage==='poscig')await g.ev(()=>{const G=WORLD.G.game,a=WORLD.G.mission.act2,L=a.path,I=G.input;let ps=0,jam=0,rev=0;window.BOT={max:0,jams:0};const wr=x=>Math.atan2(Math.sin(x),Math.cos(x)),yw=(a,b)=>Math.atan2(b[0]-a[0],-(b[1]-a[1]));
      window.PILOT=setInterval(()=>{const c=G.car.state,x=c.position.x,n=-c.position.z;let i=0,b=1e9;L.p.forEach((q,k)=>{if(L.s[k]<ps-15||L.s[k]>ps+60)return;const d=Math.hypot(q[0]-x,q[1]-n);if(d<b){b=d;i=k}});ps=L.s[i];BOT.s=ps;BOT.off=b;const v=c.speed;BOT.max=Math.max(BOT.max,v*3.6);const at=m=>{let j=i;while(j<L.p.length-1&&L.s[j]<ps+m)j++;return j},j=at(5+Math.abs(v)*.45),e=wr(yw([x,n],L.p[j])-c.heading);
        let bend=0;for(let m=4;m<10+v*2;m+=4){const k=at(m);if(k>0)bend=Math.max(bend,Math.abs(wr(yw(L.p[k-1],L.p[k])-c.heading))/(1+m*.035))}const gap=a.van.s-ps,want=gap<12?4:Math.min(20,20-Math.min(1,Math.max(bend,Math.abs(e))/.75)*15);
        if(rev>0){rev-=.016;I.stick.y=-1;I.stick.x=Math.sign(e);return}jam=Math.abs(v)<.8&&gap>14?jam+.016:0;if(jam>1.6){jam=0;rev=1.3;BOT.jams++;(BOT.at??=[]).push([x|0,n|0])}
        I.stick.x=Math.max(-1,Math.min(1,-e*2.4));I.stick.y=Math.max(-1,Math.min(1,(want-v)*.6))},16)});
    while(Date.now()-t0<lim){a=await act();if(a.state!=='chase')break;if(stage==='poscig'&&(Date.now()-t0)/12000>shots){const q=await g.ev(()=>[BOT.s,BOT.off,WORLD.G.game.car.state.speed*3.6,BOT.jams]);say(`pościg ${q[0]|0}/${a.van[3]|0} m, bus ${(a.van[0]-q[0])|0} m przed, ${q[2]|0} km/h, zacięcia ${q[3]} |`,a.sub);await g.shot('P_'+shots++)}await sleep(60)}
    if(stage==='poscig')say('kierowca',await g.ev(()=>{clearInterval(PILOT);const I=WORLD.G.game.input;I.stick.x=I.stick.y=0;return JSON.stringify(BOT)}));
    if(stage==='poscig')say('kolizje na trasie busa',await g.ev(()=>{const L=WORLD.G.mission.act2.path,o=[];L.p.forEach((q,i)=>{const y=WORLD.heightAt(q[0],-q[1]),r=WORLD.colliders.resolveCircle(q[0],-q[1],.95,y+.5,y+1.6);const d=r?Math.hypot((r.x??q[0])-q[0],(r.z??-q[1])+q[1]):0;if(d>.05)o.push([L.s[i]|0,+d.toFixed(2)])});return JSON.stringify(o)}));
    await g.hold('Space');await sleep(1200);await g.hold();a=await act();say('po pościgu',a.state,a.obj);
    if(stage==='mapa'){need(a.state,'tube');await g.press('KeyE');await sleep(2500);const t=await g.ev(()=>{const t=WORLD.G.mission.act2.tubeSpot();return [t.x,t.n]});await g.tp(t[0]+2.6,t[1]+1.5,...t);await sleep(300);await walk([t],{r:.6,run:false,until:s=>s.prompt.includes('tubę')});await g.shot('M_tuba');await g.press('KeyE');await sleep(200);a=await watch('M',['map'],60000);need(a.state,'done');await sleep(900);await g.shot('M_koniec');say('zapis',await g.ev(()=>localStorage.getItem('rakow.mission')))}
    else need(a.state,'tube');
  }
  say('OK',stage,(await act()).state);
}catch(e){console.log('BŁĄD',e.stack);await g.shot('blad_'+stage);code=1}
await g.close();process.exit(code);
