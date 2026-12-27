// Pierwsza część misji, prawdziwymi klawiszami, w niezależnych etapach (każdy ok. minuty):
//   node tools/play/misja1.mjs rozmowa | dino | powrot | oddanie
const stage=process.argv[2]||'rozmowa', saved={dino:'go',powrot:'return',oddanie:'return'}[stage];
if(saved)globalThis.STORE={'rakow.mission':JSON.stringify({s:saved,n:0})};
const {g,say,walk,drive,enterCar,exitCar,cutscene,path,sleep}=await import('./play.mjs');
const need=(s,w)=>{if(s.state!==w)throw new Error('oczekiwano stanu '+w+', jest '+s.state)};
const putCar=(x,n,h)=>g.ev((x,n,h)=>{const G=WORLD.G.game;G.placeCar({x,z:-n,heading:h});G.snapshot()},x,n,h);
let code=0;
try{
  if(stage==='rozmowa'){
    await g.tp(44,183,47,189);await sleep(1200);
    await walk([[46.2,187.4]],{run:false,r:.35,until:s=>s.prompt.includes('wójtem'),label:'do wójta'});
    await g.press('KeyE');await sleep(500);await cutscene('A');need(await g.st(),'go');
  }
  if(stage==='dino'){
    await g.tp(...(await path([[2.4,-4]]))[0],...(await path([[2.4,0]]))[0]);await sleep(800);
    await walk(await path([[2.4,-1.2],[2.4,1.2],[3.7,2.75],[8,2.75],[12,1.65],[24,1.65],[27.9,1.55]]),{r:.5,label:'piwo',until:s=>s.prompt.includes('weź piwo')});
    await g.press('KeyE');await sleep(700);need(await g.st(),'unpaid');
    await walk(await path([[24,1.65],[8,2.75],[3.6,2.75],[2.4,1.0],[2.4,-2.2]]),{r:.5,label:'bez płacenia'});await sleep(300);need(await g.st(),'unpaid');
    await walk(await path([[2.4,1.0],[3.7,2.75],[5.8,2.6]]),{r:.4,label:'kasa',run:false,until:s=>s.prompt.includes('zapłać')});
    await g.press('KeyE');await sleep(500);await cutscene('P');const s=await g.st();need(s,'return');if(s.beer!=='hand')throw new Error('brak piwa w ręce');
  }
  if(stage==='powrot'){ // auto stoi na parkingu Dino, tam gdzie dojeżdża się po piwo
    // alejka parkingu, przodem do wyjazdu
    await putCar(421.5,404.6,.84);await g.tp(424.4,405.6,421.5,404.6);await sleep(600);
    await enterCar('dino');await g.shot('C_auto');const s=await drive([47,189],{stopR:48,label:'na rynek',limit:110});if(s.beer!=='seat')throw new Error('piwo nie jedzie');
    if(Math.hypot(s.car[0]-47,s.car[1]-189)>50)throw new Error('nie dojechał');
  }
  if(stage==='oddanie'){
    await putCar(88,208,-2.2);await g.tp(90.5,206,88,208);await sleep(600);await enterCar('rynek');await exitCar();
    await walk([[70,197],[52,189],[48,188]],{label:'plac'});await walk([[46.3,187.3]],{run:false,r:.35,until:s=>s.prompt.includes('oddaj'),label:'do wójta'});
    await g.press('KeyE');await sleep(500);await cutscene('B');const s=await g.st();if(s.state==='outro')throw new Error('zakończenie wisi');
    say('zapis',await g.ev(()=>localStorage.getItem('rakow.mission')));
  }
  say('OK',stage,(await g.st()).state);
}catch(e){console.log('BŁĄD',e.stack);code=1}
await g.close();process.exit(code);
