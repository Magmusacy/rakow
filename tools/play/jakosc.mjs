// Wybór jakości na ekranie startowym:  node tools/play/jakosc.mjs   (OUT=katalog na zrzuty)
import {open, sleep} from './lib.mjs';
let bad = 0; const must = (ok, t) => { console.log(ok ? 'OK  ' : 'BŁĄD', t); if (!ok) bad++; };
const g = await open({size: [1280, 720]}), {pg} = g, url = pg.url().split('#')[0];
const look = () => pg.evaluate(() => ({on: document.querySelector('#jakosc [aria-pressed=true]')?.dataset.q, best: document.querySelector('#jakosc em')?.parentNode.dataset.q, n: document.querySelectorAll('#jakosc button').length, text: document.getElementById('jak').textContent, saved: localStorage.getItem('rakow.q'), play: document.getElementById('play').getBoundingClientRect().bottom, low: document.getElementById('jakosc').getBoundingClientRect().bottom, h: innerHeight}));
const wait = () => pg.waitForFunction('document.querySelector("#jakosc button")', {timeout: 20000}), full = () => pg.waitForFunction('window.WORLD&&WORLD.ready', {timeout: 60000, polling: 200});
const go = async (hash = '') => { await pg.goto('about:blank'); await pg.goto(url + hash); await wait(); };
const pick = async k => { await Promise.all([pg.waitForNavigation({timeout: 20000}), pg.click(`#jakosc [data-q="${k}"]`)]); await wait(); };
try {
  await go(); await full(); await sleep(1500); let a = await look(); console.log(a); must(a.n === 4 && a.on === a.best && !a.saved, 'cztery poziomy, bez wyboru działa zalecana: ' + a.best); must(a.low < a.h, 'mieści się na ekranie'); await g.shot('Q_pc');
  await pick('niska'); a = await look(); must(a.on === 'niska' && a.saved === 'niska', 'jedno kliknięcie wybiera niską'); await full(); must(await pg.evaluate(() => WORLD.res && document.querySelector('#jakosc [aria-pressed=true]').dataset.q) === 'niska', 'gra rusza na niskiej');
  await pick(a.best); a = await look(); must(a.on === a.best && !a.saved, 'zalecana kasuje własny wybór');
  await pg.evaluate(() => localStorage.setItem('rakow.ciezka', 'średnia')); await go(); a = await look(); must(a.best === 'niska' && a.on === 'niska', 'po przycinaniu na średniej zaleca niską: ' + a.text);
  await pg.evaluate(() => localStorage.clear()); await go('#q=niska'); await pick('średnia'); a = await look(); must(a.on === 'średnia', 'wybór działa także z jakością w adresie');
  await pg.evaluate(() => localStorage.clear()); await pg.setViewport({width: 844, height: 390, deviceScaleFactor: 2, isMobile: true, hasTouch: true}); await go(); await full(); await sleep(1200); a = await look(); must(a.best === 'telefon' && a.on === 'telefon', 'telefon dostaje poziom telefon'); must(a.low <= a.h, `na telefonie mieści się: ${a.low | 0}/${a.h}`); await g.shot('Q_tel');
} catch (e) { console.log('BŁĄD', e.stack); bad++; await g.shot('Q_blad'); }
await g.close(); process.exit(bad ? 1 : 0);
