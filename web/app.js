import * as ml from '/ml/maplibre-gl.mjs';
import {build, FPS, W, H} from '/story.js';
ml.setWorkerUrl('/ml/maplibre-gl-worker.mjs');
const S = 2, CPU = new URLSearchParams(location.search).has('cpu'), out = document.getElementById('out'), g = out.getContext('2d', {willReadFrequently: CPU});
const data = await (await fetch('/data.json')).json();
await Promise.all(['500 20px Inter', '600 20px Inter', '700 20px Inter', '700 20px MonoB'].map(f => document.fonts.load(f, 'a\u0141\u1ea1')));       // Latin, extended Latin and Vietnamese letters
const PF = '700 28px Inter', NF = '500 24px Inter';
const st = build(data, {measure: (s, pill) => { g.font = pill ? PF : NF; return g.measureText(s).width; }});
window.info = {N: st.N, DUR: st.DUR, END: st.END, INTRO: st.INTRO, days: st.days.map(d => [d.date, d.t0, d.t1])};

// ---------- base map: darkened satellite + OSM water and roads ----------
const cache = new Map();                                                 // local tiles, retried until they arrive
ml.addProtocol('loc', async ({url}) => {
  const p = url.slice(6);
  if (!cache.has(p)) cache.set(p, (async () => { for (let k = 0; ; k++) try { const r = await fetch('/tiles/' + p); if (r.status === 204) { console.log('MISSING ' + p); return null; } if (!r.ok) throw new Error(r.status); return await r.arrayBuffer(); }
    catch (e) { if (k > 12) { console.log('GAVE UP ' + p); throw e; } await new Promise(r => setTimeout(r, 50*(k+1))); } })());
  const b = await cache.get(p); return {data: b ? b.slice(0) : new ArrayBuffer(0)};
});
const lon = x => x*360-180, lat = y => Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI;
const z = (...s) => ['interpolate', ['linear'], ['zoom'], ...s], cls = (...c) => ['match', ['get', 'class'], c, true, false];
const road = (id, c, col, w, op, extra = {}) => ({id, type: 'line', source: 'v', 'source-layer': 'transportation', filter: ['all', cls(...c), ['!=', ['get', 'brunnel'], 'tunnel']], layout: {'line-cap': 'round', 'line-join': 'round'}, paint: {'line-color': col, 'line-width': w, 'line-opacity': op}, ...extra});
const style = {version: 8, sources: {
    s: {type: 'raster', tiles: ['loc://sat/{z}/{x}/{y}.jpg'], tileSize: 512, maxzoom: 13},
    v: {type: 'vector', tiles: ['loc://vector/{z}/{x}/{y}.pbf'], maxzoom: 14}},
  layers: [
    {id: 'bg', type: 'background', paint: {'background-color': '#172523'}},
    {id: 'sat', type: 'raster', source: 's', paint: {'raster-opacity': .85, 'raster-saturation': -.3, 'raster-brightness-max': .62, 'raster-brightness-min': .0, 'raster-contrast': .22, 'raster-fade-duration': 0}},
    {id: 'tint', type: 'background', paint: {'background-color': '#10211f', 'background-opacity': .44}},
    {id: 'water', type: 'fill', source: 'v', 'source-layer': 'water', paint: {'fill-color': '#0a1a29', 'fill-opacity': .93}},
    {id: 'river', type: 'line', source: 'v', 'source-layer': 'waterway', paint: {'line-color': '#0b1c2c', 'line-width': z(8, 1, 11, 3, 14, 6), 'line-opacity': .9}},
    {id: 'border', type: 'line', source: 'v', 'source-layer': 'boundary', filter: ['all', ['==', ['get', 'admin_level'], 2]], paint: {'line-color': '#9fb3ad', 'line-width': 2.4, 'line-opacity': .35, 'line-dasharray': [4, 3]}},
    {id: 'aero', type: 'line', source: 'v', 'source-layer': 'aeroway', filter: cls('runway', 'taxiway'), paint: {'line-color': '#6f807d', 'line-width': z(11, 2, 14, 14), 'line-opacity': .4}},
    road('minor', ['minor', 'service', 'track'], '#8ea39d', z(12, .8, 14, 1.5, 16, 3), z(12, .09, 13, .15, 14.5, .2)),
    road('tert', ['tertiary'], '#93a8a2', z(9, .8, 12, 1.7, 15, 3.4), z(9, .22, 12, .34, 15, .32)),
    road('rail', ['rail'], '#7f918f', z(8, 1, 13, 2), z(8, .22, 13, .3)),
    road('sec', ['secondary'], '#97aca6', z(8, .9, 12, 2.2, 15, 4.2), z(8, .3, 12, .42, 15, .36)),
    road('prim', ['primary'], '#9fb3ad', z(7, 1, 12, 2.7, 15, 5), z(7, .4, 11, .52, 14, .4)),
    road('trunk', ['trunk', 'motorway'], '#aebfba', z(6, 1.3, 9, 2.6, 12, 3.6, 15, 6), z(6, .5, 11, .64, 14, .46))]};
const map = new ml.Map({container: 'map', style, interactive: false, attributionControl: false, fadeDuration: 0, pixelRatio: 1/S, maxCanvasSize: [8192, 8192],
  canvasContextAttributes: {preserveDrawingBuffer: true, antialias: !CPU}, center: [lon(st.cam(0).x), lat(st.cam(0).y)], zoom: Math.log2(W*S/st.cam(0).w/512)});
map.on('error', e => console.log('map error', e.error?.message));
await new Promise(r => map.once('load', r));
function base(c) {
  return new Promise(res => {
    map.jumpTo({center: [lon(c.x), lat(c.y)], zoom: Math.log2(W*S/c.w/512)});
    const f = () => { if (map.loaded() && map.areTilesLoaded()) { map.off('render', f); res(); } else map.triggerRepaint(); };
    map.on('render', f); map.triggerRepaint();
  });
}
// ---------- trails ----------
const rgba = (h, a) => `rgba(${parseInt(h.slice(1, 3), 16)},${parseInt(h.slice(3, 5), 16)},${parseInt(h.slice(5, 7), 16)},${a})`;
const smooth = u => (u = Math.min(1, Math.max(0, u)), u*u*(3-2*u));
let spread = 1;                                                         // widens the bundle of repeated routes in the finale
function path(c, l, upto) {                                             // polyline in screen px; trips on roads and streets get a small side offset so repeats stay visible
  const k = W/c.w, wx = l.air ? 0 : Math.round(c.x-l.p[0][0]), net = l.road || l.st, off = net ? (((l.day.i*.618)%1)-.5)*7*spread : 0, P = [], end = upto ? upto.k+1 : l.p.length; let lx = 1e9, ly = 1e9;
  const add = (x, y, last) => { const X = (x+wx-c.x)*k+W/2, Y = (y-c.y)*k+H/2; if (last || Math.hypot(X-lx, Y-ly) > (net ? 2.2 : .4)) { P.push([X, Y]); lx = X; ly = Y; } };
  for (let i = 0; i < end; i++) add(l.p[i][0], l.p[i][1], i === 0 || (!upto && i === end-1));
  if (upto) add(upto.x, upto.y, true);
  if (!off || P.length < 2) return P;
  return P.map((q, i) => { const a = P[Math.max(0, i-2)], b = P[Math.min(P.length-1, i+2)], L = Math.hypot(b[0]-a[0], b[1]-a[1]) || 1, m = off*Math.min(1, i/6, (P.length-1-i)/6); return [q[0]-(b[1]-a[1])/L*m, q[1]+(b[0]-a[0])/L*m]; });
}
function stroke(P, col, w, dots) { if (P.length < 2) return; g.setLineDash(dots ? [.1, w*2.3+3] : []); g.beginPath(); g.moveTo(P[0][0], P[0][1]); for (let i = 1; i < P.length; i++) g.lineTo(P[i][0], P[i][1]); g.strokeStyle = col; g.lineWidth = w; g.stroke(); if (dots) g.setLineDash([]); }
function trails(i, c) {
  const t = i/FPS, now = st.pos[i], fin = smooth((t-st.END-.6)/1.6); g.lineCap = g.lineJoin = 'round';
  const hot = []; spread = 1 + .9*fin;
  st.segs.forEach((l, si) => {
    if (t < l.t0) return; const live = si === now.si && t <= l.t1, age = Math.max(0, t-l.day.t1), h = Math.exp(-age/(l.day.long ? 1.5 : .8));
    const P = path(c, l, live ? now : null), col = l.day.color;
    if (P.length < 2) return; let on = false; for (const q of P) if (q[0] > -60 && q[0] < W+60 && q[1] > -60 && q[1] < H+60) { on = true; break; } if (!on) return;
    if (h > .12) hot.push([P, col, h, l.air]); else stroke(P, rgba(col, .62+.33*fin), (l.air ? 3.2 : l.road ? 2.8 : 2.5)+(l.road ? (st.packed ? .7 : 1.9) : .8)*fin, l.air);
  });
  g.globalCompositeOperation = 'lighter';
  if (fin > 0) st.segs.forEach(l => { if (l.road) stroke(path(c, l, null), rgba(l.day.color, (st.packed ? .022 : .12)*fin), 15); });
  for (const [P, col, h, air] of hot) if (!air) { stroke(P, rgba(col, .10*h), 24); stroke(P, rgba(col, .17*h), 13); }
  g.globalCompositeOperation = 'source-over';
  for (const [P, col, h, air] of hot) stroke(P, rgba(col, .5+.5*h), 2.4+3.6*h, air);       // flights are dotted arcs
}
function marker(i, c) {
  const p = st.pos[i], [x, y] = st.scr(c, p.x, p.y), col = p.l.day.color, t = i/FPS, pul = .5+.5*Math.sin(t*5.2);
  const r = g.createRadialGradient(x, y, 6, x, y, 52+8*pul); r.addColorStop(0, rgba(col, .6)); r.addColorStop(.45, rgba(col, .2)); r.addColorStop(1, rgba(col, 0)); g.fillStyle = r; g.beginPath(); g.arc(x, y, 62, 0, 7); g.fill();
  g.beginPath(); g.arc(x, y, 12.5, 0, 7); g.fillStyle = col; g.fill(); g.lineWidth = 4.2; g.strokeStyle = '#fff'; g.stroke();
}
// ---------- labels ----------
function rr(x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r); }
function labels(i) {
  g.textAlign = 'center'; g.textBaseline = 'alphabetic';
  for (const l of st.labelsUpTo(i)) {
    g.globalAlpha = l.a; g.fillStyle = '#fff';
    g.save(); g.shadowColor = 'rgba(0,0,0,.7)'; g.shadowBlur = 5; g.beginPath(); g.arc(l.x, l.y, l.pill ? 4 : 3.4, 0, 7); g.fill(); g.restore();
    const [x0, y0, x1, y1] = l.box, mx = (x0+x1)/2;
    if (l.pill) { rr(x0, y0, x1-x0, y1-y0, 9); g.fillStyle = 'rgba(12,17,31,.84)'; g.fill(); g.lineWidth = 1.2; g.strokeStyle = 'rgba(140,165,190,.16)'; g.stroke(); g.font = PF; g.fillStyle = '#fff'; g.fillText(l.n, mx, y0+33.5); }
    else { g.font = NF; g.lineJoin = 'round'; g.lineWidth = 5; g.strokeStyle = 'rgba(9,17,20,.78)'; g.strokeText(l.n, mx, y0+25); g.fillStyle = '#e8edf2'; g.fillText(l.n, mx, y0+25); }
  }
  g.globalAlpha = 1;
}
// ---------- HUD ----------
const MON = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'], day = s => `${MON[+s.slice(5, 7)-1]} ${s.slice(8)}`;
const Y0 = data.first.slice(0, 4), Y1 = data.last.slice(0, 4), M0 = MON[+data.first.slice(5, 7)-1], M1 = MON[+data.last.slice(5, 7)-1], one = Y0 === Y1, full = one && M0 === 'JAN' && M1 === 'DEC';
const head = full && !data.title.includes(Y0) ? `${Y0} ${data.title}` : data.title, span = full ? '' : one ? `${M0 === M1 ? '' : M0 + '\u2013'}${M1} ${Y1}` : `${Y0}\u2013${Y1}`;
const covered = Math.round((Date.parse(data.last)-Date.parse(data.first))/864e5)+1;
g.font = '700 26px MonoB'; const headRoom = 999-81-66-22-g.measureText(one ? 'JAN 01 \u2013 DEC 31' : 'JAN 2000 \u2013 DEC 2000').width; let headSize = 26.5;       // heading: always clear of the date
while (headSize > 14 && (g.font = `700 ${headSize}px Inter`, g.measureText(head).width > headRoom)) headSize -= .5;
function hud(i) {
  const h = st.hud[i], t = i/FPS, d = h.d, e = h.end, a = 1; g.save(); g.globalAlpha = a; g.textBaseline = 'alphabetic';
  g.save(); g.shadowColor = 'rgba(0,0,0,.45)'; g.shadowBlur = 26; g.shadowOffsetY = 8; rr(47, 111, 986, 215, 27); g.fillStyle = 'rgba(9,19,32,.9)'; g.fill(); g.restore();
  rr(47, 111, 986, 215, 27); g.lineWidth = 1.6; g.strokeStyle = 'rgba(128,156,184,.3)'; g.stroke();
  g.textAlign = 'left'; const [int, dec] = h.km.toFixed(1).split('.'), num = (+int).toLocaleString('en-US')+'.'+dec; g.font = '700 70px MonoB'; g.fillStyle = '#fff'; g.fillText(num, 78, 254); const nw = g.measureText(num).width;
  g.font = '700 35px Inter'; g.fillStyle = d.color; g.fillText('km', 78+nw+9, 254);
  const before = t < st.INTRO, at = before ? data.first : d.date, txt = e > .5 && data.first !== data.last ? (one ? `${day(data.first)} \u2013 ${day(data.last)}` : `${M0} ${Y0} \u2013 ${M1} ${Y1}`) : `${day(at)}, ${at.slice(0, 4)}`;
  g.font = '700 26px MonoB'; const pw = g.measureText(txt).width+66, px = 999-pw;
  rr(px, 134, pw, 50, 25); g.fillStyle = rgba(d.color, .2); g.fill(); g.lineWidth = 1.7; g.strokeStyle = rgba(d.color, .55); g.stroke();
  g.beginPath(); g.arc(px+25, 159, 7.2, 0, 7); g.fillStyle = d.color; g.fill(); g.fillStyle = '#fff'; g.fillText(txt, px+43, 168.5);
  g.font = `700 ${headSize}px Inter`;
  g.fillStyle = '#8fa2b6'; g.fillText(head, 81, 164); const tw = g.measureText(head).width; g.font = '600 22px Inter'; if (span && tw+16+g.measureText(span).width < headRoom) { g.fillStyle = '#64788d'; g.fillText(span, 81+tw+16, 163); }
  g.textAlign = 'right'; const line = (A, B, al) => { g.globalAlpha = a*al; g.font = '700 33px Inter'; g.fillStyle = '#fff'; g.fillText(A, 999, 231); g.font = '500 23.5px Inter'; g.fillStyle = '#93a4b6'; g.fillText(B, 999, 268); g.globalAlpha = a; };
  if (e < 1) line(h.name, before ? `${st.days.length} trip${st.days.length > 1 ? 's' : ''} \u2022 ${covered} day${covered > 1 ? 's' : ''}` : `Trip ${d.i+1}/${st.days.length} \u2022 +${d.km.toFixed(1)} km \u2022 ${h.mode}`, 1-Math.min(1, e*2));
  if (e > 0) line(`${st.days.length} day${st.days.length > 1 ? 's' : ''} on the move`, `out of ${covered} day${covered > 1 ? 's' : ''} recorded`, Math.max(0, e*2-1));
  rr(81, 292, 918, 8, 4); g.fillStyle = 'rgba(148,166,186,.2)'; g.fill(); const f = Math.max(0, Math.min(1, h.km/st.total)); if (f > .004) { rr(81, 292, 918*f, 8, 4); g.fillStyle = d.color; g.fill(); }
  g.restore();
}
function shade() {
  let q = g.createLinearGradient(0, 0, 0, 420); q.addColorStop(0, 'rgba(4,9,12,.62)'); q.addColorStop(1, 'rgba(4,9,12,0)'); g.fillStyle = q; g.fillRect(0, 0, W, 420);
  q = g.createLinearGradient(0, H-420, 0, H); q.addColorStop(0, 'rgba(4,9,12,0)'); q.addColorStop(1, 'rgba(4,9,12,.6)'); g.fillStyle = q; g.fillRect(0, H-420, W, 420);
}
function credit() {
  g.textAlign = 'center'; g.fillStyle = 'rgba(206,218,226,.62)'; g.font = '500 20px Inter'; g.fillText('Map data \u00a9 OpenStreetMap contributors \u2022 OpenMapTiles \u2022 OpenFreeMap', W/2, H-48);
  g.font = '500 16px Inter'; g.fillStyle = 'rgba(206,218,226,.46)'; g.fillText('Satellite: EOxCloudless by EOX (contains modified Copernicus Sentinel data 2016), CC BY 4.0', W/2, H-24);
}
async function draw(i) {
  const c = st.cam(i); await base(c); g.globalCompositeOperation = 'copy'; g.drawImage(map.getCanvas(), 0, 0, W, H); g.globalCompositeOperation = 'source-over';
  trails(i, c); shade(); labels(i); marker(i, c); hud(i); credit();
}
{ const x = map.getCanvas().getContext('webgl2')?.getExtension('WEBGL_debug_renderer_info'); window.gpu = x ? map.getCanvas().getContext('webgl2').getParameter(x.UNMASKED_RENDERER_WEBGL) : 'unknown'; }
window.still = async i => { await draw(i); return out.toDataURL('image/jpeg', .93); };
window.run = async (from, to) => {                                       // frames go out as max-quality JPEG, up to 5 in flight, reordered by the server
  const fly = new Set(), t0 = performance.now();
  for (let i = from; i < to; i++) {
    await draw(i); const blob = new Promise(r => out.toBlob(r, 'image/jpeg', 1));
    const job = blob.then(async b => { for (let k = 0; ; k++) try { const r = await fetch('/frame?i=' + i, {method: 'POST', body: b}); if (r.ok) return; throw new Error(r.status); } catch (e) { if (k > 8) throw e; await new Promise(r => setTimeout(r, 80)); } }).then(() => fly.delete(job));
    fly.add(job); if (fly.size >= 5) await Promise.race(fly);
  }
  await Promise.all(fly); return ((performance.now()-t0)/(to-from)).toFixed(0)+' ms/frame';
};
window.ready = true;
