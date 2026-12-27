// Czarna i stawy: płynąca powierzchnia, dno widoczne na płyciznach, odbicia nieba i linii drzew
import * as THREE from 'three/webgpu';
import {uv, vec2, vec3, vec4, float, Fn, positionWorld, cameraPosition, normalize, dot, max, pow, mix, time, mx_noise_float, mx_fractal_noise_float, vertexColor, reflect, smoothstep, clamp, transformNormalToView, exp, fract, sin, abs, reflector, screenUV, uniform} from 'three/tsl';
import {uSun, SUN_COLOR} from './env.js';
export function waterMaterial(airColor, skyColor) {
  const m = new THREE.MeshBasicNodeMaterial(); m.transparent = true; m.depthWrite = true; const vc = vertexColor(), P = positionWorld;
  const flow = vc.g, U = uv();
  m.colorNode = Fn(() => {
    const u = vec2(U.x.mul(7), U.y), sp = flow.mul(.9).add(.05);
    // dwie fazy przesuwania z prądem, żeby wzór się nie rozciągał
    const nz = (q, s) => mx_noise_float(vec3(q.mul(s), time.mul(.35)));
    const q1 = P.xz.sub(vec2(0, 0)), f = vec2(u.x, u.y.sub(time.mul(sp)));
    const e = .06, h = q => nz(q, 1.3).mul(.55).add(nz(q.add(11.3), 3.1).mul(.3)).add(nz(q.add(5.1), 7.7).mul(.12)).add(mx_noise_float(vec3(q1.mul(2.3), time.mul(.8))).mul(.18));
    const a = h(f), dx = h(f.add(vec2(e, 0))).sub(a).div(e), dy = h(f.add(vec2(0, e))).sub(a).div(e);
    const V = normalize(cameraPosition.sub(P)), dist = cameraPosition.sub(P).length(), k = float(.013).mul(sp.add(.35)).div(dist.mul(.018).add(1));
    const N = normalize(vec3(dx.mul(k), 1, dy.mul(k)));
    const R = reflect(V.negate(), N).toVar(); R.y.assign(max(R.y, .02)); const F = float(.02).add(pow(float(1).sub(max(dot(N, V), 0)), 5).mul(.98));
    // ciemna ściana olch odbita nisko nad horyzontem
    const tree = smoothstep(.34, .16, R.y.add(mx_noise_float(vec2(R.x, R.z).mul(9)).mul(.10))), refl = mix(skyColor(normalize(R)), vec3(.030, .036, .016).add(airColor(normalize(R)).mul(.06)), tree.mul(.92));
    const depth = vc.r.mul(2), murk = float(1).sub(exp(depth.mul(-9)));
    const body = mix(vec3(.040, .024, .012), vec3(.0105, .0062, .0036), murk);
    const sun = pow(max(dot(normalize(R), uSun), 0), 420).mul(26);
    // smugi prądu: długie pasma gładszej i pomarszczonej wody oraz drobne pasemka piany, wszystko płynie z nurtem
    const near = smoothstep(70, 12, dist), band = mx_noise_float(vec2(u.x.mul(1.1), u.y.mul(.16).sub(time.mul(sp).mul(.16)))).mul(.5).add(.5), warp = mx_noise_float(vec2(u.x.mul(.9), u.y.mul(.5).sub(time.mul(sp).mul(.5)))).mul(.9),
      lace = mx_noise_float(vec2(u.x.mul(9).add(warp.mul(5)), u.y.mul(1.6).sub(time.mul(sp).mul(1.6)))), patchy = smoothstep(.55, .85, mx_noise_float(vec2(u.x.mul(.7), u.y.mul(.22).sub(time.mul(sp).mul(.22)))).mul(.5).add(.5)),
      thread = smoothstep(.13, .0, lace.abs()).mul(patchy).mul(sp).mul(near).mul(.022);
    const foam = smoothstep(.52, .72, mx_noise_float(vec2(f.x.mul(1.2), f.y.mul(2.2)))).mul(smoothstep(.35, .0, vc.b)).mul(sp).mul(.012);
    return vec4(mix(body, refl.mul(mix(float(.82), float(1.12), band)), F).add(vec3(SUN_COLOR.r, SUN_COLOR.g, SUN_COLOR.b).mul(sun)).add(foam).add(vec3(1, .93, .82).mul(thread)), clamp(murk.mul(.3).add(F).add(.74).mul(smoothstep(0, .35, vc.b.mul(5).add(mx_noise_float(P.xz.mul(1.7)).mul(.06)))), 0, 1)); })();
  return m;
}
