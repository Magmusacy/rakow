import puppeteer from 'puppeteer-core';
import {createServer} from 'http'; import {readFile} from 'fs/promises'; import {extname, join} from 'path';
// zrzuty: katalog z OUT (domyślnie systemowy tymczasowy)
export const M=process.env.OUT||(await import('os')).tmpdir();
const ROOT=(await import('url')).fileURLToPath(new URL('../../game',import.meta.url));
export const sleep=ms=>new Promise(r=>setTimeout(r,ms));
export async function open({root=ROOT, size=[960,540], q=process.env.Q||'średnia', fresh=true,store}={}){
  const T={'.html':'text/html','.js':'text/javascript','.json':'application/json','.png':'image/png','.jpg':'image/jpeg','.glb':'model/gltf-binary','.mp3':'audio/mpeg','.wav':'audio/wav'};
  const srv=createServer(async(rq,r)=>{try{const p=join(root,decodeURIComponent(rq.url.split(/[?#]/)[0]).replace(/\/$/,'/index.html'));const b=await readFile(p);r.writeHead(200,{'content-type':T[extname(p)]||'application/octet-stream'});r.end(b)}catch{r.writeHead(404).end()}}).listen(0,'127.0.0.1');
  await new Promise(f=>srv.once('listening',f));
  const br=await puppeteer.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true,args:['--enable-unsafe-webgpu','--use-angle=metal','--ignore-gpu-blocklist','--mute-audio','--autoplay-policy=no-user-gesture-required',`--window-size=${size[0]},${size[1]}`]});
  for(const g of ['SIGTERM','SIGINT'])process.on(g,()=>{br.process()?.kill('SIGKILL');process.exit(143)});
  const pg=await br.newPage(); await pg.setViewport({width:size[0],height:size[1]}); const log=[];
  pg.on('pageerror',e=>log.push('PAGEERR '+e.message+' '+(e.stack||'').split('\n').slice(0,4).join(' | '))); pg.on('console',m=>{if(['error','warn','warning'].includes(m.type()))log.push(m.type()+' '+m.text().slice(0,300))});
  if(store)await pg.evaluateOnNewDocument(s=>{if(!sessionStorage.getItem('seeded')){for(const k in s)localStorage.setItem(k,s[k]);sessionStorage.setItem('seeded','1')}},store);
  await pg.goto(`http://127.0.0.1:${srv.address().port}/index.html#dev=1;go=1;q=${q}`);
  await pg.waitForFunction('window.WORLD&&WORLD.ready',{timeout:90000,polling:300});
  await pg.evaluate(()=>{document.getElementById('fps').style.display='none'});
  const keys=new Set();
  const api={pg,log,
    ev:(f,...a)=>pg.evaluate(f,...a),
    hold:async(...want)=>{for(const k of [...keys])if(!want.includes(k)){await pg.keyboard.up(k);keys.delete(k)}for(const k of want)if(!keys.has(k)){await pg.keyboard.down(k);keys.add(k)}},
    press:async k=>{await pg.keyboard.down(k);await sleep(120);await pg.keyboard.up(k);await sleep(60)},
    shot:async(n)=>{await pg.screenshot({path:`${M}/${n}.jpg`,type:'jpeg',quality:88})},
    st:()=>pg.evaluate(()=>{const g=WORLD.G.game,m=WORLD.G.mission,p=g.player.state.position,c=g.car.state;return{mode:g.mode,prompt:g.prompt,x:p.x,n:-p.z,y:p.y,yaw:g.player.state.yaw,camYaw:g.camera.yaw,car:[c.position.x,-c.position.z,c.heading,c.speed],state:m?.mission.state,beer:m?.mission.beer,cut:m?.cut}}),
    // test: postaw gracza w (x, n), kamera patrzy na (tx, tn)
    tp:(x,n,tx,tn)=>pg.evaluate((x,n,tx,tn)=>{const g=WORLD.G.game,yaw=Math.atan2(tx-x,-(tn-n));g.player.reset(x,-n,yaw);g.camera.setYaw(yaw);g.camera.pivot=null},x,n,tx,tn),
    close:async()=>{console.log(log.filter(l=>!/favicon|404/.test(l)).slice(0,14).join('\n'));await br.close();srv.close()}};
  return api;
}
