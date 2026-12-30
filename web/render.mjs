// draws the video page in a headless browser
//   node render.mjs probe                              -> which way of drawing works here (graphics card or processor)
//   node render.mjs clip <out.mp4> <from> <to>         -> frames <from> up to <to> as H.264
//   node render.mjs still <folder> <second,second,..>  -> single pictures
// environment: DATA (data.json), TILES (folder), CHROME, FFMPEG, GL (the way found by probe), CRF
import http from 'http'; import fs from 'fs'; import path from 'path'; import {spawn} from 'child_process'; import puppeteer from 'puppeteer-core';
const [mode, out, a, b] = process.argv.slice(2), here = import.meta.dirname, {DATA, TILES, CHROME = '/usr/bin/chromium', FFMPEG = 'ffmpeg', CRF = '20'} = process.env;
// graphics card; Mesa on the processor; and the browser's own software drawing, which is slower but always there
const WAYS = {gpu: ['--use-angle=gl-egl'], cpu: ['--use-angle=gl-egl'], slow: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']};
const small = !fs.existsSync('/dev/shm') || (s => s.bsize*s.blocks)(fs.statfsSync('/dev/shm')) < 5e8;
const launch = way => puppeteer.launch({executablePath: CHROME, headless: true, protocolTimeout: 3600000, defaultViewport: {width: 2160, height: 3840}, env: {...process.env, ...(way === 'cpu' ? {LIBGL_ALWAYS_SOFTWARE: '1'} : {})},
  args: [...WAYS[way], '--ignore-gpu-blocklist', '--no-first-run', '--hide-scrollbars', '--disable-frame-rate-limit', '--disable-gpu-vsync', ...(process.getuid?.() === 0 ? ['--no-sandbox'] : []), ...(small ? ['--disable-dev-shm-usage'] : [])]});
if (mode === 'probe') {
  for (const way of fs.existsSync('/dev/dri') ? ['gpu', 'cpu', 'slow'] : ['cpu', 'slow']) {
    let br; try { br = await launch(way); const p = await br.newPage(); await p.setViewport({width: 64, height: 64});
      const gpu = await p.evaluate(() => { const g = document.createElement('canvas').getContext('webgl2'); if (!g) return null; const x = g.getExtension('WEBGL_debug_renderer_info'); return x ? g.getParameter(x.UNMASKED_RENDERER_WEBGL) : 'unknown'; });
      if (gpu && (way !== 'gpu' || !/swiftshader|llvmpipe|softpipe|software/i.test(gpu))) { console.log(JSON.stringify({way, gpu})); await br.close(); process.exit(0); } } catch (e) { console.error(way, e.message.split('\n')[0]); }
    await br?.close();
  }
  console.error('The browser cannot draw maps on this computer.'); process.exit(1);
}
const mime = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.pbf': 'application/x-protobuf', '.jpg': 'image/jpeg', '.ttf': 'font/ttf', '.woff2': 'font/woff2'};
let ff, missing = new Set(), next = 0, wrote = 0, told = 0; const hold = new Map();
const flush = () => { while (hold.has(next)) { ff.stdin.write(hold.get(next)); hold.delete(next); next++; wrote++; } if (Date.now()-told > 700) { told = Date.now(); console.log('drawn ' + wrote); } };
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]);
  if (q.method === 'POST' && u === '/frame') { const i = +new URL(q.url, 'http://x').searchParams.get('i'), ch = []; q.on('data', d => ch.push(d)); q.on('end', () => { if (i >= next) hold.set(i, Buffer.concat(ch)); flush(); r.end('ok'); }); return; }
  const f = u === '/data.json' ? DATA : u.startsWith('/tiles/') ? path.join(TILES, path.normalize(u.slice(6))) : u.startsWith('/ml/') ? path.join(here, 'node_modules/maplibre-gl/dist', path.normalize(u.slice(3))) : path.join(here, path.normalize(u === '/' ? '/index.html' : u));
  fs.readFile(f, (e, d) => { if (e) { if (u.startsWith('/tiles/')) missing.add(u); r.writeHead(u.startsWith('/tiles/') || u === '/favicon.ico' ? 204 : 404); r.end(); } else { r.writeHead(200, {'Content-Type': mime[path.extname(f)] || 'application/octet-stream', 'Cache-Control': 'max-age=9999'}); r.end(d); } });
}); await new Promise(k => srv.listen(0, '127.0.0.1', k)); srv.keepAliveTimeout = 0; srv.headersTimeout = 0; srv.requestTimeout = 0;
const GL = process.env.GL || 'slow', br = await launch(GL);
try {
  const p = await br.newPage(); p.on('console', m => console.log('[page]', m.text())); p.on('pageerror', e => console.log('[error]', e.message));
  await p.goto(`http://127.0.0.1:${srv.address().port}/${GL === 'gpu' ? '' : '?cpu'}`); await p.waitForFunction('window.ready===true', {timeout: 300000}); const info = await p.evaluate('window.info');
  if (mode === 'still') { fs.mkdirSync(out, {recursive: true}); for (const s of a.split(',')) { const i = Math.min(info.N-1, Math.round(+s*30)), d = await p.evaluate(i => window.still(i), i); fs.writeFileSync(`${out}/${(+s).toFixed(1).padStart(5, '0')}.jpg`, Buffer.from(d.split(',')[1], 'base64')); } }
  else {
    const to = Math.min(+b, info.N); next = +a;
    ff = spawn(FFMPEG, ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'mjpeg', '-framerate', '30', '-i', '-', '-vf', 'scale=in_color_matrix=bt601:in_range=pc:out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', CRF, '-maxrate', '14M', '-bufsize', '28M', '-g', '60', '-threads', '3', '-profile:v', 'high', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', out], {stdio: ['pipe', 'inherit', 'inherit']});
    const r = await p.evaluate((x, y) => window.run(x, y), +a, to); ff.stdin.end(); const code = await new Promise(k => ff.on('close', k)); console.log('drawn ' + wrote); console.log(`part ${path.basename(out)}: ${wrote} of ${to-a} frames, ${r}, encoder exit ${code}`); if (code || wrote !== to-a) process.exitCode = 1;
  }
} finally { if (missing.size) console.log('missing map pictures:', missing.size, [...missing].slice(0, 6).join(' ')); await br.close(); srv.close(); srv.closeAllConnections?.(); }
