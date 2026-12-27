import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Mission, route, drivingRoute } from '../mission.js';

const store = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)) }; };
const foot = { onFoot: true, inCar: false, inShop: false };

function atShop(s = store()) {
  const m = new Mission(s);
  m.talk(); m.introDone();
  return m;
}
function paid(s = store()) {
  const m = atShop(s);
  m.pickBeer(foot); m.startPay(foot); m.payDone();
  return m;
}

const ACT2 = ['ride', 'arrive', 'cook', 'eat', 'toast', 'chase', 'tube', 'map'];
const act2 = (m) => { for (const k of ACT2) assert.ok(m.step(k), k); };

test('the whole mission in order', () => {
  const m = new Mission(store());
  assert.equal(m.state, 'offer');
  assert.ok(m.talk());
  assert.equal(m.state, 'intro');
  m.introDone();
  assert.equal(m.state, 'go');
  assert.ok(m.pickBeer(foot));
  assert.equal(m.state, 'unpaid');
  assert.equal(m.beer, 'hand');
  assert.ok(m.startPay(foot));
  m.payDone();
  assert.equal(m.state, 'return');
  assert.ok(m.deliver(foot));
  assert.equal(m.state, 'outro');
  assert.equal(m.beer, 'hand');
  m.outroDone();
  assert.equal(m.state, 'ride');
  act2(m);
  assert.equal(m.state, 'done');
  assert.equal(m.beer, null);
  assert.equal(m.completed, 1);
});

test('steps cannot be taken out of order or from the car', () => {
  const m = new Mission(store());
  assert.equal(m.pickBeer(foot), false);
  assert.equal(m.startPay(foot), false);
  assert.equal(m.deliver(foot), false);
  m.talk();
  assert.equal(m.talk(), false, 'no second talk during the cutscene');
  m.introDone();
  assert.equal(m.pickBeer({ onFoot: false }), false);
  assert.equal(m.startPay(foot), false, 'nothing to pay for');
  m.pickBeer(foot);
  assert.equal(m.pickBeer(foot), false);
  assert.equal(m.deliver(foot), false, 'unpaid beer cannot be delivered');
});

test('the car is closed to unpaid beer', () => {
  const m = atShop();
  assert.equal(m.canEnterCar(), true);
  m.pickBeer(foot);
  assert.equal(m.canEnterCar(), false);
  m.startPay(foot); m.payDone();
  assert.equal(m.canEnterCar(), true);
});

test('leaving the shop without paying: called back once per exit, objective stays at the till', () => {
  const m = atShop();
  m.shop(true);
  m.pickBeer(foot);
  assert.equal(m.shop(true), null);
  assert.equal(m.shop(false), 'callback');
  assert.equal(m.shop(false), null);
  assert.equal(m.state, 'unpaid');
  assert.match(m.objective(foot).text, /kas/i);
  assert.equal(m.objective(foot).target, 'till');
  m.shop(true);
  assert.equal(m.shop(false), 'callback');
});

test('paid beer sits on the passenger seat while driving and returns to the hand', () => {
  const m = paid();
  assert.equal(m.beer, 'hand');
  m.drive(true);
  assert.equal(m.beer, 'seat');
  assert.equal(m.deliver({ onFoot: false }), false);
  m.drive(false);
  assert.equal(m.beer, 'hand');
});

test('objectives follow the context', () => {
  const m = new Mission(store());
  assert.equal(m.objective(foot).target, 'wojt');
  m.talk();
  assert.equal(m.objective(foot), null, 'nothing during a cutscene');
  m.introDone();
  assert.match(m.objective({ onFoot: false, inCar: true, atDino: false }).text, /Dino/);
  assert.equal(m.objective({ onFoot: false, inCar: true, atDino: false }).target, 'parking');
  assert.equal(m.objective({ ...foot, atDino: true }).target, 'door');
  assert.equal(m.objective({ ...foot, inShop: true, atDino: true }).target, 'beer');
  m.pickBeer(foot); m.startPay(foot); m.payDone();
  assert.equal(m.objective(foot).target, 'wojt');
});

test('abandoning and restarting', () => {
  const m = paid();
  m.abandon();
  assert.equal(m.state, 'offer');
  assert.equal(m.beer, null);
  assert.ok(m.talk());
});

test('a finished mission can be played again', () => {
  const m = paid();
  m.deliver(foot); m.outroDone(); act2(m);
  assert.equal(m.objective(foot).target, 'wojt', 'the quest stays on the map');
  assert.ok(m.talk());
  assert.equal(m.state, 'intro');
  assert.equal(m.completed, 1);
});

test('progress survives a reload in a stable state', () => {
  const s = store();
  const m = new Mission(s);
  m.talk();
  assert.equal(new Mission(s).state, 'offer', 'reload during the intro: not yet accepted');
  m.introDone();
  assert.equal(new Mission(s).state, 'go');
  m.pickBeer(foot);
  assert.equal(new Mission(s).state, 'go', 'unpaid beer goes back on the shelf');
  m.startPay(foot);
  assert.equal(new Mission(s).state, 'go');
  m.payDone();
  const r = new Mission(s);
  assert.equal(r.state, 'return');
  assert.equal(r.beer, 'hand');
  m.deliver(foot);
  assert.equal(new Mission(s).state, 'return');
  m.outroDone(); act2(m);
  const d = new Mission(s);
  assert.equal(d.state, 'done');
  assert.equal(d.completed, 1);
});

test('broken or missing storage does not break the mission', () => {
  assert.equal(new Mission({ getItem: () => '{oops', setItem() {} }).state, 'offer');
  assert.equal(new Mission({ getItem: () => '{"s":"nonsense"}', setItem() {} }).state, 'offer');
  const m = new Mission({ getItem() { throw new Error('no'); }, setItem() { throw new Error('no'); } });
  assert.ok(m.talk());
});

test('route follows the roads and ends at the goal', () => {
  const roads = [{ p: [[0, 0], [100, 0]] }, { p: [[100, 0], [100, 100]] }, { p: [[0, 0], [0, 40]] }];
  const r = route(roads, [2, 5], [105, 98]);
  assert.deepEqual(r[0], [2, 5]);
  assert.deepEqual(r.at(-1), [105, 98]);
  assert.ok(r.some(([x, n]) => x === 100 && n === 0), 'turns at the junction');
  assert.ok(route(roads, [1, 1], [2, 2]).length >= 2);
  assert.deepEqual(route([], [0, 0], [5, 5]), [[0, 0], [5, 5]]);
});

test('napisy i obwiednie obu wersji głosu odpowiadają scenariuszowi', async () => {
  const { readFile, stat } = await import('node:fs/promises');
  const root = new URL('../../../', import.meta.url);
  const json = async path => JSON.parse(await readFile(new URL(path, root), 'utf8'));
  const lines = await json('tools/voice_lines.json');
  const voice = await json('game/assets/voice/voice.json');
  assert.deepEqual(Object.keys(voice.lines).sort(), Object.keys(lines).sort());
  for (const [id, [who, text]] of Object.entries(lines)) {
    const line = voice.lines[id];
    assert.deepEqual([line.who, line.text], [who, text]);
    for (const mode of ['mowa', 'bla']) {
      const { dur, env } = line[mode];
      assert.match(env, /^\d+$/);
      assert.match(env, /[1-9]/);
      assert.ok(Math.abs(env.length - dur * voice.fps) <= 1.02, id);
      assert.ok((await stat(new URL(`game/assets/voice/${mode}_${id}.mp3`, root))).size > 0);
    }
  }
});

test('powrót autem kończy się przy jezdni, dalej gracz idzie pieszo', () => {
  const roads = [{w: 6, p: [[0,0],[80,0]]}, {w: 1.6, p: [[80,0],[80,30]]}];
  const drive = drivingRoute(roads, [0,0], [80,32], true);
  assert.deepEqual(drive.at(-1), [80,0]);
  assert.ok(drive.every(([, n]) => n === 0));
  assert.deepEqual(route(roads, [80,0], [80,32]).at(-1), [80,32]);
  assert.match(paid().objective({inCar:true, atSquare:true}).text, /Zaparkuj/);
});

test('act II: steps only in order, a goal in every playable state, safe resume', () => {
  const s = store(), m = paid(s);
  m.deliver(foot); m.outroDone();
  assert.ok(m.act2 && m.active);
  assert.equal(m.step('cook'), false, 'no skipping ahead');
  assert.equal(m.objective({ inCar: false, atSquare: true }).target, 'auto');
  m.aboard = true;
  assert.equal(m.objective({ inCar: true }).target, 'polana');
  const back = { ride: 'ride', arrive: 'ride', cook: 'cook', eat: 'cook', toast: 'cook', chase: 'chase', tube: 'chase', map: 'chase' };
  for (const k of ACT2) {
    assert.equal(m.state, k);
    const r = new Mission(s);
    assert.equal(r.state, back[k], `reload in ${k}`);
    assert.equal(r.aboard, false);
    if (!['arrive', 'toast', 'map'].includes(k)) assert.ok(m.objective({ inCar: false }).text, k);
    assert.ok(m.step(k));
  }
  assert.equal(m.state, 'done');
  assert.equal(m.completed, 1);
  assert.equal(m.step('done'), false);
});
