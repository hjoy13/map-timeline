// node plan.mjs <data.json> <tiles folder> : length of the video, how much moves when (for the music), and which map pictures are still missing
import fs from 'fs'; import {build, FPS, W, H} from './story.js';
const [file, T] = process.argv.slice(2), s = build(JSON.parse(fs.readFileSync(file))), need = {vector: new Set(), sat: new Set()};
for (let i = 0; i < s.N; i++) { const c = s.cam(i), z = Math.log2(W*2/c.w/512), hh = c.w*H/W;
  for (const [k, q] of [['vector', Math.min(14, Math.floor(z))], ['sat', Math.min(13, Math.round(z))]]) { const n = 2**q;
    for (let x = Math.floor((c.x-c.w/2)*n); x <= Math.floor((c.x+c.w/2)*n); x++) for (let y = Math.max(0, Math.floor((c.y-hh/2)*n)); y <= Math.min(n-1, Math.floor((c.y+hh/2)*n)); y++) need[k].add(`${q}/${(x%n+n)%n}/${y}`); } }
const missing = Object.entries(need).flatMap(([k, v]) => [...v].map(t => `${k}/${t}.${k === 'sat' ? 'jpg' : 'pbf'}`)).filter(t => !fs.existsSync(`${T}/${t}`));
let edge = 0, jump = 0; const kmAt = t => { const p = s.pos[Math.min(s.N-1, Math.max(0, Math.round(t*FPS)))].l, u = Math.min(1, Math.max(0, (t-p.t0)/(p.t1-p.t0))); return s.segs.slice(0, s.segs.indexOf(p)).reduce((a, l) => a + l.v, 0) + p.v*u; }, busy = [];
for (let t = s.INTRO; t < s.END; t += .25) busy.push(+Math.max(0, kmAt(Math.min(s.END, t+.25)) - kmAt(t)).toFixed(3));
for (let i = Math.round(s.INTRO*FPS); i < s.END*FPS; i++) { const c = s.cam(i), [x, y] = s.scr(c, s.pos[i].x, s.pos[i].y); if (x < 40 || x > W-40 || y < 340 || y > H*.9) edge++; }
console.log(JSON.stringify({frames: s.N, seconds: s.N/FPS, packed: s.packed, edge, pictures: need.vector.size + need.sat.size, missing, busy}));
