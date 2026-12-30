// Pure timeline logic: day timing, marker path, camera, label fades. Same result in Node and in the page.
export const FPS = 30, W = 1080, H = 1920;
export const COL = ['#c98bff', '#f7c34c', '#f573b0', '#a6e84e', '#45c6ee', '#ff9350', '#4fd9b8', '#8fa2ff'];
const M = 40075016.686, lat = y => Math.atan(Math.sinh(Math.PI*(1-2*y)));
export const kmPer = y => M*Math.cos(lat(y))/1000;                       // km per mercator unit
const smooth = u => (u = Math.min(1, Math.max(0, u)), u*u*(3-2*u));
export const INTRO = 2.7, OUTRO = 5.4, LONGEST = 89.1;                   // seconds: opening, closing, and the longest video unless data.seconds asks for another length (reels stop at 90)
export function build(data, opt = {}) {
  const days = data.days, segs = [], sum = a => a.reduce((x, y) => x + y, 0);
  let t = INTRO, cum = 0, px = null;
  for (const d of days) for (const l of d.legs) {                        // one continuous x, also across the date line; on screen a flight counts as a much shorter trip than its km
    const o = px === null ? 0 : Math.round(px - l.p[0][0]); if (o) l.p = l.p.map(([x, y]) => [x + o, y]); px = l.p.at(-1)[0]; l.v = l.air ? Math.min(l.km, 40 + .08*l.km) : l.km; }
  days.forEach(d => { d.v = d.km*sum(d.legs.map(l => l.v))/(sum(d.legs.map(l => l.km)) || 1); });
  // screen time. Few trips: each gets the time it needs. Many trips: ordinary days tick by, journeys and days far from home get room, and everything is scaled to the target length
  const easy = days.map((d, i) => (d.v >= 15 ? .6 + .27*Math.sqrt(d.v) : .36 + .018*d.v)*(i < 3 ? [1.9, 1.5, 1.2][i] : 1)), tight = days.map((d, i) => (d.v >= 15 ? .30 + .078*Math.sqrt(d.v) : d.away > 40 ? .6 : .13 + .006*d.v)*(i < 3 ? [1.6, 1.3, 1.1][i] : 1));
  const TARGET = Math.max(8, data.seconds ? data.seconds - INTRO - OUTRO : Math.min(LONGEST - INTRO - OUTRO, Math.max(8, sum(easy)))), packed = sum(easy) > TARGET + .01, TIME = (packed ? tight : easy).map((x, _, a) => x*TARGET/sum(a));
  days.forEach((d, i) => {
    d.i = i; d.color = COL[i % COL.length]; d.t0 = t; d.cum0 = cum; d.long = d.km >= 15;
    const T = TIME[i];
    d.legs.forEach(l => {                                               // cumulative length along the drawn line
      l.c = [0]; for (let k = 1; k < l.p.length; k++) l.c.push(l.c[k-1] + Math.hypot(l.p[k][0]-l.p[k-1][0], l.p[k][1]-l.p[k-1][1]));
      l.L = l.c.at(-1); l.w = Math.pow(l.v + .05, .72); l.day = d; });
    const all = sum(d.legs.map(l => l.w)), gap = Math.min(d.long ? .05 : .012, .25*T/d.legs.length), free = T - gap*d.legs.length;
    let u = t + gap; d.legs.forEach(l => { l.t0 = u; l.t1 = u + free*l.w/all; l.cum0 = cum; cum += l.km; u = l.t1 + gap; segs.push(l); });
    const s = sum(d.legs.map(l => l.km)); cum = d.cum0 + d.km; d.scale = d.km/(s || 1); t += T; d.t1 = t;
  });
  const total = cum, END = t, DUR = t + OUTRO, N = Math.round(DUR*FPS);
  const at = (l, f) => { const s = f*l.L; let a = 0, b = l.c.length-1; while (b-a > 1) { const m = (a+b) >> 1; l.c[m] <= s ? a = m : b = m; }
    const q = (s-l.c[a])/((l.c[b]-l.c[a]) || 1); return {x: l.p[a][0]+(l.p[b][0]-l.p[a][0])*q, y: l.p[a][1]+(l.p[b][1]-l.p[a][1])*q, k: a}; };
  const frac = (l, t) => { const u = Math.min(1, Math.max(0, (t-l.t0)/(l.t1-l.t0))); return l.day.long ? .55*u + .45*smooth(u) : u; };
  let cur = 0;
  function mark(t) {                                                    // marker position + active leg at time t
    if (cur && t < segs[cur].t0) cur = 0;
    while (cur < segs.length-1 && t >= segs[cur+1].t0) cur++;
    const l = segs[cur];
    if (t < l.t0) return {...at(l, 0), l, f: 0, si: cur};
    if (t <= l.t1 || cur === segs.length-1) { const f = frac(l, t); return {...at(l, f), l, f, si: cur}; }
    const n = segs[cur+1], u = smooth((t-l.t1)/(n.t0-l.t1)), a = at(l, 1), b = at(n, 0);
    return {x: a.x+(b.x-a.x)*u, y: a.y+(b.y-a.y)*u, l, f: 1, si: cur};
  }
  // camera: fit what the marker does in a short window around now, then smooth
  const pos = []; for (let i = 0; i < N; i++) pos.push(mark(i/FPS));
  let X0 = 9, X1 = 0, Y0 = 9, Y1 = 0; segs.forEach(l => l.p.forEach(([x, y]) => { X0 = Math.min(X0, x); X1 = Math.max(X1, x); Y0 = Math.min(Y0, y); Y1 = Math.max(Y1, y); }));
  const all = {x: (X0+X1)/2, y: (Y0+Y1)/2, w: Math.max((X1-X0)/.8, (Y1-Y0)/(.5*H/W), 8/kmPer((Y0+Y1)/2))};
  const raw = pos.map((p, i) => {
    i = Math.min(Math.max(i, Math.round(INTRO*FPS)), Math.round(END*FPS)); p = pos[i];
    let a = 9, b = 0, c = 9, d = 0; const i0 = Math.max(0, i-Math.round(.7*FPS)), i1 = Math.min(Math.round(END*FPS), i+Math.round(1.35*FPS));
    for (let k = i0; k <= i1; k++) { const q = pos[k]; a = Math.min(a, q.x); b = Math.max(b, q.x); c = Math.min(c, q.y); d = Math.max(d, q.y); }
    const min = (packed ? 6.6 : 7.2)/kmPer(p.y);
    return {x: (a+b)/2, y: (c+d)/2, w: Math.max((b-a)/.64, (d-c)/(.44*H/W), min)};
  });
  const gauss = (arr, sig) => { const R = Math.ceil(sig*3*FPS), k = []; for (let j = -R; j <= R; j++) k.push(Math.exp(-.5*(j/(sig*FPS))**2));
    return arr.map((_, i) => { let s = 0, w = 0; for (let j = -R; j <= R; j++) { const q = arr[Math.min(arr.length-1, Math.max(0, i+j))]; s += q*k[j+R]; w += k[j+R]; } return s/w; }); };
  const S = opt.sigma ?? (packed ? .68 : .6), cx = gauss(raw.map(r => r.x), S), cy = gauss(raw.map(r => r.y), S), want = raw.map(r => Math.log(r.w));
  let lw = gauss(want, S);
  for (let pass = 0; pass < 14; pass++) {                               // never zoom in faster than the frame can keep the marker inside
    let bad = 0;
    for (let i = 0; i < N; i++) { const w = Math.exp(lw[i]), r = Math.max(Math.abs(pos[i].x-cx[i])/w/.395, Math.abs(pos[i].y-cy[i])/w/(.30*H/W)); if (r > 1) { bad++; const add = Math.log(r) + .04; for (let j = Math.max(0, i-6); j <= Math.min(N-1, i+6); j++) want[j] = Math.max(want[j], lw[i] + add*1.35); } }
    if (!bad) break; lw = gauss(want, S);
  }
  const mid = i => { const w = Math.exp(lw[i]); return {x: cx[i], y: cy[i] + w*(H/W)*.015, w}; };
  // opening / closing moves: zoom while the marker slides evenly across the frame
  const quint = u => (u = Math.min(1, Math.max(0, u)), u*u*u*(u*(u*6-15)+10));
  const blend = (a, b, u, m) => { const w = Math.exp(Math.log(a.w)*(1-u) + Math.log(b.w)*u), f = (c, k) => (m[k]-c[k])/c.w, g = k => m[k] - (f(a, k)*(1-u) + f(b, k)*u)*w; return {x: g('x'), y: g('y'), w}; };
  const wide = {x: all.x, y: all.y + all.w*(H/W)*.0, w: all.w}, iE = Math.min(N-1, Math.round(END*FPS)), iI = Math.round(INTRO*FPS);
  const cam = i => { const t = i/FPS; let c = mid(i);
    if (t < INTRO) c = blend(wide, mid(iI), quint((t-.35)/(INTRO-.35)), pos[iI]);
    else if (t > END) c = blend(mid(iE), wide, quint((t-END-.2)/2.9), pos[iE]);
    const w = Math.min(c.w, W/H), h = w*H/W/2; return {x: c.x, y: Math.min(1-h, Math.max(h, c.y)), w, km: w*kmPer(c.y)}; };       // the map cannot show more than one world
  const wrap = (c, x) => x + Math.round(c.x - x);                       // the copy of the world nearest to the camera
  const scr = (c, x, y) => [(x-c.x)/c.w*W + W/2, (y-c.y)/c.w*W + H/2];
  // HUD place: day's destination, or the nearest town while on a long journey
  const towns = data.places.filter(p => p.k === 'city' || p.k === 'town'), subs = data.places.filter(p => !p.mega && (p.k === 'suburb' || p.k === 'town' || p.k === 'city') && p.near < 3); let hold = null, since = -9;      // inside a giant city, name the part of town
  const nearest = (L, q) => L.map(o => [Math.hypot(wrap(q, o.x)-q.x, o.y-q.y)*kmPer(q.y)*(o.k === 'city' ? .8 : 1), o.n]).sort((a, b) => a[0]-b[0])[0] ?? [1e9, ''];
  const LOOK = 4;                                                       // frames: a name stays 2*LOOK frames and is the town passed in the middle of them
  const hud = pos.map((p, i) => {
    const t = i/FPS, d = p.l.day; let name = d.place;
    if (d.long && t < END) {
      if (!hold || hold.d !== d || (i-since >= 2*LOOK && pos[Math.min(i+2, N-1)].l.day === d)) {
        let j = i; while (j < N-1 && j-i <= 2*LOOK && pos[j+1].l.day === d) j++;
        if (j-i > 2*LOOK) j = i+LOOK;                                     // otherwise this is the trip's last name: show where it ended
        const q = pos[j], air = q.l.air, e = q.l.p.at(-1); let near = air ? nearest(towns, {x: e[0], y: e[1]}) : nearest(cam(i).km < 45 && subs.length ? subs : towns, q); near = near[0] > 400 ? [0, air ? 'In the air' : d.place] : air ? [0, 'To ' + near[1]] : near;
        if (!hold || hold.d !== d || near[1] !== hold.n) { hold = {n: near[1], d}; since = i; } }
      name = hold.n;
    }
    const km = t < INTRO ? 0 : t >= END ? total : d.cum0 + (p.l.cum0-d.cum0 + p.l.km*p.f)*d.scale;
    return {km: Math.min(km, total), name, d, mode: d.long ? p.l.m : d.mode, end: smooth((t-END-.5)/.6)};
  });
  // labels: greedy placement with hysteresis, then fades
  const meas = opt.measure ?? ((s, pill) => s.length*(pill ? 16.5 : 13.5));
  const few = data.places.filter(p => p.k === 'city' && p.near < 6).length < 5;      // few cities visited: towns on the way may be named in wide views too
  const labs = data.places.map(p => { const near = p.near, city = p.k === 'city', sub = p.k === 'suburb' || p.k === 'borough', vil = !city && !sub && p.k !== 'town';
    const pill = city || (p.k === 'town' && near < 2.2) || (sub && near < .45);
    return {...p, pill, tw: meas(p.n, pill), a: 0, on: false, base: (city ? 0 : p.k === 'town' ? 2 : sub ? 2.3 : 4) - (near < .6 ? 1.6 : near < 2.5 ? 1.1 : near < 6 ? .5 : 0) - (p.star ? 3 : p.big ? 1.2 : 0) - (city ? Math.max(0, Math.log10((p.pop || 1)/3e5))*.3 : 0),
      max: city ? (p.big || near < 6 ? 1e5 : 420) : p.star ? 999 : p.k === 'town' ? (near < 2.5 ? few ? 1e5 : 210 : 105) : sub ? (near < 1 ? 30 : 17) : 15, min: p.mega ? 15 : 0, vil}; });
  const T = []; segs.forEach(l => { if (l.air) return; for (let k = 1; k < l.p.length; k++) { const [a, b] = [l.p[k-1], l.p[k]], n = Math.min(400, Math.max(1, Math.ceil(Math.hypot(a[0]-b[0], a[1]-b[1])*kmPer(a[1])/.08))); for (let j = 0; j < n; j++) T.push([(a[0]+(b[0]-a[0])*j/n) % 1, a[1]+(b[1]-a[1])*j/n]); } }); T.sort((a, b) => a[0]-b[0]);
  const from = x => { let a = 0, b = T.length; while (a < b) { const m = (a+b) >> 1; T[m][0] < x ? a = m+1 : b = m; } return a; };
  const boxOf = (l, x, y, an) => { const h = l.pill ? 47 : 32, w = l.tw + (l.pill ? 30 : 6), g = l.pill ? 15 : 12;
    return an === 'a' ? [x-w/2, y-g-h, x+w/2, y-g] : an === 'b' ? [x-w/2, y+g, x+w/2, y+g+h] : an === 'r' ? [x+g, y-h/2, x+g+w, y+h/2] : [x-g-w, y-h/2, x-g, y+h/2]; };
  for (const l of labs) {
    const w = (l.k === 'city' || l.k === 'town' ? 95 : 6.2)/kmPer(l.y), R = w*.3, near = T.slice(from(l.x-R), from(l.x+R)).filter(q => Math.abs(q[1]-l.y) < R*.5); l.an = 'a';
    if (!near.length) continue; let best = 1e9;
    for (const [an, bias] of [['a', 0], ['b', 6], ['r', 10], ['l', 10]]) { const b = boxOf(l, 0, 0, an); let n = 0; for (const q of near) { const x = (q[0]-l.x)/w*W, y = (q[1]-l.y)/w*W; if (x > b[0]-6 && x < b[2]+6 && y > b[1]-6 && y < b[3]+6) n++; } if (n + bias < best) { best = n + bias; l.an = an; } }
    l.hits = best; if (l.side) l.an = l.side;
    l.local = l.k !== 'city' && l.k !== 'town' && best > 110;           // would sit on top of the busiest streets
  }
  const frames = []; 
  function labelsUpTo(n) {
    for (let i = frames.length; i <= n; i++) {
      const c = cam(i), cand = [];
      for (const l of labs) {
        l.on2 = false; const [x, y] = scr(c, wrap(c, l.x), l.y), b = boxOf(l, x, y, l.an);
        if (c.km > l.max*(l.on ? 1.12 : 1) || c.km < l.min || (l.local && c.km < 16) || b[0] < 10 || b[2] > W-10 || Math.min(y, b[1]) < 350 || Math.max(y, b[3]) > H-90) { if (l.a > 0) { l.xy = [x, y]; l.box = b; } continue; }
        l.xy = [x, y]; l.box = b; l.hit = [Math.min(b[0], x-5), Math.min(b[1], y-5), Math.max(b[2], x+5), Math.max(b[3], y+5)]; cand.push([l.base - (l.on ? .9 : 0) - (l.n === hud[i].name ? 2.5 : 0) + (c.km < 12 ? Math.min(3, (l.hits ?? 0)/60) : 0), l]);
      }
      cand.sort((a, b) => a[0]-b[0]); const put = [];
      for (const [, l] of cand) { if (put.length >= 15) break; const b = l.hit, g = 11;
        if (put.every(q => b[2]+g < q[0] || b[0]-g > q[2] || b[3]+g < q[1] || b[1]-g > q[3])) { put.push(b); l.on2 = true; } }
      const out = [];
      for (const l of labs) { l.on = l.on2; l.a = Math.min(1, Math.max(0, i === 0 ? +l.on : l.a + (l.on ? 1/8 : -1/6))); if (!(l.a > 0)) continue;
        const a = smooth(l.a)*Math.min(1, Math.max(0, (H-68-Math.max(l.xy[1]+4, l.box[3]))/20));         // while it fades out it moves with the map: gone before it reaches the map credits
        if (a > 0) out.push({n: l.n, x: l.xy[0], y: l.xy[1], a, pill: l.pill, box: l.box}); }
      frames.push(out);
    }
    return frames[n];
  }
  return {labs, days, segs, total, INTRO, END, DUR, N, pos, cam, scr, wrap, hud, labelsUpTo, at, all, packed};
}
