"""Google Maps Timeline -> vertical map video.

Make a video:
  "Timeline.json" [options]
      --year 2026                          only this year
      --from 2026-03-01 --to 2026-03-31    only these days (either one alone also works)
      --music                              add the built-in music
      --song "my song.mp3"                 add your own song instead
      --title "MY TRIPS"                   heading (default: the country)
      --seconds 60                         length of the video (default: what the trips need, at most 89)
      --privacy 250                        trails near the places where you sleep are moved at least this many metres; 0 = off
      --out "name.mp4"                     name of the video

Add music to a finished video (the picture is not touched):
  add-music "video.mp4" [--song "my song.mp3"] [--out "name.mp4"]

Files are read from, and saved to, the folder shared with Docker."""
import argparse, collections, json, os, re, shutil, subprocess, sys, tempfile, threading, time
from datetime import date
from pathlib import Path
import numpy as np
import regions, timeline

APP = Path(__file__).resolve().parent; DATA = Path(os.environ.get('DATA_DIR', '/data')); CACHE = Path(os.environ.get('CACHE_DIR', '/cache')); TILES = CACHE/'tiles'
FFMPEG, FFPROBE = os.environ.get('FFMPEG', 'ffmpeg'), os.environ.get('FFPROBE', 'ffprobe'); START = time.time(); TTY = sys.stdout.isatty()
last_part = lambda name: re.split(r'[\\/]', name)[-1]

class Options(argparse.ArgumentParser):
    def error(s, text): sys.exit(f'{text}\nTo see what can be used, run: docker compose run --rm video')
def step(text): print(f'\n{text}', flush=True)
def run(*cmd):
    r = subprocess.run([str(c) for c in cmd])
    if r.returncode: sys.exit(r.returncode if r.returncode > 0 else f'Stopped: {Path(str(cmd[1])).name} was ended by the system, most likely because memory ran out.')
def ask(*cmd, quiet=False): return subprocess.run([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if quiet else None, text=True, check=True).stdout
def py(script, *a): run(sys.executable, APP/script, *a)

def find(name, kinds, what):
    for p in (DATA/name, DATA/last_part(name)):
        if p.is_file(): return p
    there = sorted(p.name for p in DATA.iterdir() if p.suffix.lower() in kinds and not p.name.startswith('.'))
    sys.exit(f'Cannot find "{name}" in the shared folder.\n'+(f'{what} there: '+', '.join(f'"{n}"' for n in there) if there else f'There are no {what.lower()} in it. Put the file in the folder above the one with compose.yaml.'))
def target(name):                                          # never overwrites anything: a number is added when the name is taken
    name += '' if name.lower().endswith('.mp4') else '.mp4'; p = DATA/name if (DATA/name).parent.is_dir() and not Path(name).is_absolute() else DATA/last_part(name); q, n = p, 2
    while q.exists(): q = p.with_name(f'{p.stem} ({n}).mp4'); n += 1
    return q
def check_writable():
    try: t = DATA/f'.write-test-{os.getpid()}'; t.touch(); t.unlink()
    except OSError as e: sys.exit(f'Cannot save files in the shared folder ({e.strerror}).')
def deliver(tmp, out):                                     # into the shared folder, owned by whoever owns that folder
    part = out.with_name(f'.{out.name}.part'); shutil.copyfile(tmp, part); s = DATA.stat()
    try: os.chown(part, s.st_uid, s.st_gid)
    except OSError: pass
    part.rename(out); t = time.time()-START; print(f'\nDone in {int(t//60)} min {int(t%60)} s: "{out.relative_to(DATA)}" ({seconds(out):.0f} seconds, {out.stat().st_size/1e6:.0f} MB)')
def probe(f, what): return ask(FFPROBE, '-v', 'error', '-show_entries', what, '-of', 'default=nw=1:nk=1', f, quiet=True).strip()
def seconds(f): return float(probe(f, 'format=duration'))

# ---------- music ----------
def put_music(video, song, out, work, calm=None):
    D = seconds(video)
    if song: src, fx = song, f'loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,afade=t=in:d=0.05,afade=t=out:st={max(0, D-2.5):.3f}:d=2.5,apad'
    else: src, fx = work/'music.wav', 'apad' if D >= 16 else f'afade=t=out:st={max(0, D-2):.3f}:d=2,apad'; py('music.py', src, max(D, 16.2), *([calm] if calm else []))
    run(FFMPEG, '-y', '-loglevel', 'error', '-i', video, *(['-stream_loop', '-1'] if song else []), '-i', src, '-map', '0:v:0', '-map', '1:a:0', '-map_metadata', '0', '-c:v', 'copy', '-af', fx, '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2', '-t', f'{D:.6f}', '-movflags', '+faststart', out)

def add_music(argv):
    ap = Options(add_help=False); ap.add_argument('video'); ap.add_argument('--song'); ap.add_argument('--out'); o = ap.parse_args(argv); check_writable()
    v = find(o.video, {'.mp4', '.mov', '.m4v'}, 'Videos'); song = find(o.song, {'.mp3', '.m4a', '.wav', '.ogg', '.flac', '.aac', '.opus'}, 'Songs') if o.song else None; out = target(o.out or v.stem+' with music')
    step(f'Adding {"your song" if song else "the built-in music"} to "{v.name}"')
    try: calm = re.search(r'calm=([\d,]+)', probe(v, 'format_tags=comment')); calm = calm and calm[1]; seconds(v)
    except (subprocess.CalledProcessError, ValueError): sys.exit(f'"{v.name}" is not a video that can be read.')
    with tempfile.TemporaryDirectory() as W: put_music(v, song, Path(W)/'out.mp4', Path(W), calm); deliver(Path(W)/'out.mp4', out)

# ---------- drawing ----------
def draw(data, frames, work, comment):
    way = json.loads(ask('node', APP/'web/render.mjs', 'probe').strip().splitlines()[-1]); gpu = way['way'] == 'gpu'; cpus = len(os.sched_getaffinity(0)); free = int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text())[1])/1e6
    n = int(os.environ.get('WORKERS') or max(1, min(4, cpus//(2 if gpu else 3), int(free/1.1), frames//60))); step(f'Drawing {frames:,} pictures with the '+('graphics card' if gpu else 'processor'))
    cut = [round(frames*k/n) for k in range(n+1)]; drawn = [0]*n; parts = [work/f'part{k}.mp4' for k in range(n)]; t0 = time.time(); env = {**os.environ, 'DATA': str(data), 'TILES': str(TILES), 'GL': way['way'], 'FFMPEG': FFMPEG}; logs = [collections.deque(maxlen=30) for _ in parts]
    def part(k):
        for attempt in range(2):                           # a part that fails is tried once more
            p = subprocess.Popen(['node', str(APP/'web/render.mjs'), 'clip', str(parts[k]), str(cut[k]), str(cut[k+1])], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); drawn[k] = 0
            for line in p.stdout:
                if line.startswith('drawn '): drawn[k] = int(line[6:])
                else: logs[k].append(line.rstrip())
            if p.wait() == 0: return
        drawn[k] = -1
    T = [threading.Thread(target=part, args=(k,)) for k in range(n)]; [t.start() for t in T]; told = -1
    while any(t.is_alive() for t in T):
        time.sleep(1); d, el = sum(max(0, x) for x in drawn), time.time()-t0
        if d > 20 and el > 6 and d < .99*frames:
            left = el*(frames-d)/d; pc = 100*d//frames; text = f'   {pc:3d}%  about '+(f'{left/60:.0f} min' if left > 90 else f'{left:.0f} s')+' left'
            if TTY: print(f'\r{text}      ', end='', flush=True)
            elif pc//10 > told: told = pc//10; print(text, flush=True)
    if TTY: print('\r'+' '*40+'\r', end='')
    if -1 in drawn: k = drawn.index(-1); sys.exit('Drawing failed. Last messages:\n  '+'\n  '.join(logs[k]))
    bad = [x for l in logs for x in l if 'missing map pictures' in x or 'error' in x.lower() and 'exit 0' not in x]
    if bad: print('   note:', bad[0])
    (work/'list.txt').write_text(''.join(f"file '{p}'\n" for p in parts)); out = work/'silent.mp4'
    run(FFMPEG, '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', work/'list.txt', '-c', 'copy', '-metadata', f'comment={comment}', '-movflags', '+faststart', out)
    got = int(probe_packets(out)); print(f'   {got:,} pictures in {time.time()-t0:.0f} s')
    if got != frames: sys.exit(f'Something went wrong: the video has {got} pictures instead of {frames}.')
    return out
def probe_packets(f): return ask(FFPROBE, '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries', 'stream=nb_read_packets', '-of', 'csv=p=0', f).strip().strip(',')

# ---------- the whole way ----------
def day(s):
    try: return date.fromisoformat(s).isoformat()
    except ValueError: raise argparse.ArgumentTypeError(f'"{s}" is not a date like 2026-01-31')
def make(argv):
    os.environ['SETTINGS'] = str(DATA/'my-settings.txt'); own = timeline.settings(); ap = Options(add_help=False); ap.add_argument('file'); ap.add_argument('--year', type=int); ap.add_argument('--from', dest='d0', type=day); ap.add_argument('--to', dest='d1', type=day); ap.add_argument('--music', action='store_true'); ap.add_argument('--song')
    ap.add_argument('--title'); ap.add_argument('--seconds', type=float); ap.add_argument('--privacy', type=float, default=250); ap.add_argument('--out'); o = ap.parse_args(argv); check_writable()
    src = find(o.file, {'.json'}, 'Timeline files'); song = find(o.song, {'.mp3', '.m4a', '.wav', '.ogg', '.flac', '.aac', '.opus'}, 'Songs') if o.song else None
    if o.year: o.d0, o.d1 = max(o.d0 or '0', f'{o.year}-01-01'), min(o.d1 or '9', f'{o.year}-12-31')
    if o.d0 and o.d1 and o.d0 > o.d1: sys.exit('The first day is later than the last day.')
    if o.seconds and not 17 <= o.seconds <= 600: sys.exit('--seconds can be from 17 to 600.')
    if not 0 <= o.privacy <= 1000: sys.exit('--privacy can be from 0 to 1000 metres.')
    step(f'Reading "{src.name}"'); S = timeline.load(src); has = sorted(s['startTime'][:10] for s in S); S = [s for s in S if (o.d0 or '0') <= s['startTime'][:10] <= (o.d1 or '9')]
    if not has: sys.exit('There are no trips in this file.')
    if not S: sys.exit(f'Nothing was recorded in this period. The file goes from {has[0]} to {has[-1]}.')
    first, last = min(s['startTime'] for s in S)[:10], min(max(s['endTime'] for s in S)[:10], o.d1 or '9'); print(f'   {first} to {last}')
    a, b = o.d0 or first, o.d1 or last; base = f'Timeline {o.year}' if o.year else f'Timeline {a}'+(f' to {b}' if a != b else '') if o.d0 or o.d1 else 'Timeline' if src.stem == 'location-history' else src.stem
    out = target(o.out or base+(' with music' if o.music or song else ''))
    with tempfile.TemporaryDirectory() as W:
        W = Path(W); R = regions.Regions(CACHE); P = np.array([p for _, p in timeline.fixes(S)] or [(0, 0)], float)
        C = R.cover(P[::max(1, len(P)//3000)]); here = R.country(max(C, key=lambda k: C[k].sum()))[1] if C else None                   # where most points are: decides how fast people can travel
        py('clean.py', src, W/'clean.json', '--from', o.d0 or '0', '--to', o.d1 or '9', '--vmax', own['top speed'].get(here, 160), '--privacy', o.privacy); C = json.load(open(W/'clean.json'))
        if not C['days']: sys.exit('No trips are left in this period.')
        L = [l for d in C['days'] for l in d['legs']]; land = [l for l in L if l['mode'] != 'FLYING'] or L; P = np.array([p[1:] for l in land for p in l['pts']]); km = np.array([l['km']/len(l['pts']) for l in land for _ in l['pts']]); pick = R.pick(P, km)
        by = collections.Counter(); [by.update({R.country(k)[0]: g}) for k, g in pick]; top = by.most_common(1)[0] if by else (None, 0)
        title = o.title or ({'United States of America': 'USA', 'United Kingdom': 'UK', 'Ireland and Northern Ireland': 'Ireland'}.get(top[0], top[0]) if top[0] and top[1] >= .75*sum(by.values()) else 'Travel')+' Timeline'
        step('Map: '+(', '.join(R.P[k]['name'] for k, _ in pick) or 'none for this area'))
        maps = [R.fetch(k, CACHE) for k, _ in pick]; py('extract_osm.py', W/'clean.json', W/'osm.json', *maps); py('match.py', W/'clean.json', W/'osm.json', W/'trips.json'); py('build.py', W/'trips.json', W/'osm.json', W/'data.json', title.upper(), o.seconds or 0)
        plan = lambda: (W/'plan.json').write_text(ask('node', APP/'web/plan.mjs', W/'data.json', TILES)); plan(); p = json.load(open(W/'plan.json'))
        if p['missing']: step(f'Downloading map pictures ({len(p["missing"]):,} new, kept for next time)'); py('fetch_tiles.py', W/'plan.json', TILES)
        v = draw(W/'data.json', p['frames'], W, 'timeline-video calm='+ask(sys.executable, APP/'music.py', '-', p['seconds'], W/'plan.json').strip())
        if o.music or song: step('Adding '+('your song' if song else 'the built-in music')); put_music(v, song, W/'out.mp4', W, W/'plan.json'); v = W/'out.mp4'
        if os.environ.get('KEEP'): shutil.copy(W/'data.json', DATA/f'{out.stem}.data.json')                         # for checking
        deliver(v, out)

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help', 'help'):
        print(__doc__); there = sorted(p.name for p in DATA.glob('*.json')) if DATA.is_dir() else []; print('\nTimeline files in the shared folder: '+(', '.join(f'"{n}"' for n in there) or 'none yet')); sys.exit()
    try: add_music(a[1:]) if a[0] == 'add-music' else make(a)
    except KeyboardInterrupt: sys.exit('\nStopped.')
