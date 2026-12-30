"""Which country are the trips in, and which OpenStreetMap files cover them? Only whole-region files are downloaded, never anything about single places."""
import json, math, shutil, subprocess, time, urllib.request
from pathlib import Path
import numpy as np

UA = {'User-Agent': 'timeline-video/1.0'}

def download(url, path, what):
    """large file, continues where it stopped if the connection drops"""
    path = Path(path); part = path.with_suffix('.part'); path.parent.mkdir(parents=True, exist_ok=True); told = 0
    for attempt in range(6):
        have = part.stat().st_size if part.exists() else 0
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **({'Range': f'bytes={have}-'} if have else {})}), timeout=60) as r:
                if have and r.status != 206: have = 0                                       # the server starts over, so do we
                size = have + int(r.headers.get('Content-Length') or 0); mark = part.with_suffix('.size')
                if have and mark.exists() and mark.read_text() != str(size): part.unlink(); continue      # a newer map came out meanwhile
                mark.write_text(str(size))
                if shutil.disk_usage(path.parent).free < 1.3*(size-have)+2e8: raise SystemExit(f'There is not enough free disk space for the {what} ({size/1e6:.0f} MB).')
                with open(part, 'ab' if have else 'wb') as f:
                    while b := r.read(1 << 20):
                        f.write(b); have += len(b)
                        if size > 3e7 and time.time()-told > 5: told = time.time(); print(f'   {what}: {have/1e6:.0f} of {size/1e6:.0f} MB', flush=True)
            if not size or have == size: part.rename(path); mark.unlink(missing_ok=True); return path
        except Exception as e:
            if getattr(e, 'code', 0) == 416: part.unlink(missing_ok=True)
            print(f'   {what}: connection problem ({e}), trying again', flush=True); time.sleep(3*(attempt+1))
    raise SystemExit(f'Could not download the {what}. Check the internet connection and run the same command again; it continues where it stopped.')

class Regions:
    def __init__(s, cache):
        p = Path(cache)/'regions.json'
        if not p.exists() or time.time()-p.stat().st_mtime > 180*86400: p.unlink(missing_ok=True); download('https://download.geofabrik.de/index-v1.json', p, 'list of maps')
        F = json.load(open(p))['features']; s.P = {f['properties']['id']: f['properties'] for f in F}; parents = {q.get('parent') for q in s.P.values()}
        s.G = {f['properties']['id']: [[np.array(r, float)[:, :2] for r in poly] for poly in (f['geometry']['coordinates'] if f['geometry']['type'] == 'MultiPolygon' else [f['geometry']['coordinates']])] for f in F if f['properties']['id'] not in parents and f['properties']['urls'].get('pbf')}
        s.area = {k: sum(abs(np.sum((r[0][:-1, 0]*r[0][1:, 1] - r[0][1:, 0]*r[0][:-1, 1])))/2*max(.05, math.cos(math.radians(r[0][:, 1].mean()))) for r in g) for k, g in s.G.items()}
    def cover(s, P):                                          # P: lat, lon rows -> {region: which points lie in it}
        x, y = P[:, 1], P[:, 0]; out = {}
        for k, g in s.G.items():
            c = np.zeros(len(P), bool)
            for poly in g:
                a, b = poly[0].min(0), poly[0].max(0); w = np.flatnonzero((x >= a[0]) & (x <= b[0]) & (y >= a[1]) & (y <= b[1]))
                if not len(w): continue
                n = np.zeros(len(w), int)
                for r in poly: X, Y = r[:-1, 0], r[:-1, 1]; U, V = r[1:, 0], r[1:, 1]; hit = (Y > y[w, None]) != (V > y[w, None]); n += (hit & (x[w, None] < (U-X)*(y[w, None]-Y)/np.where(V == Y, 1e-12, V-Y)+X)).sum(1)
                c[w] |= n % 2 == 1
            if c.any(): out[k] = c
        return out
    def country(s, k):                                        # -> (name, code); regions that join several countries have no single name
        while (p := s.P[k].get('parent')) and s.P[p].get('parent'): k = p
        iso = s.P[k].get('iso3166-1:alpha2') or []; return (None if len(iso) > 1 else s.P[k]['name'], iso[0] if len(iso) == 1 else None)
    def pick(s, P, km):
        """the smallest set of region files that covers (almost) all travelled km"""
        C = s.cover(P); left = km.astype(float).copy(); out = []
        while C and left.sum() > .003*km.sum() and len(out) < 8:
            gain = {k: (left*c).sum() for k, c in C.items()}; ok = [k for k in C if gain[k] > max(3, .003*km.sum())]
            if not ok: break
            k = max(ok, key=lambda k: gain[k]/s.area[k]); out.append((k, gain[k])); left[C.pop(k)] = 0
        return sorted(out, key=lambda x: -x[1])
    def fetch(s, k, cache):
        """downloads a map once, and keeps only its roads, rails and place names (about a sixth of it, which also saves memory later)"""
        small = Path(cache)/'maps'/(k.replace('/', '_')+'.roads.osm.pbf'); raw = small.with_name(k.replace('/', '_')+'.osm.pbf'); tmp = small.with_name('tmp-'+small.name)
        if small.exists(): return small
        if not raw.exists(): download(s.P[k]['urls']['pbf'], raw, f'map of {s.P[k]["name"]}')
        if subprocess.run(['osmium', 'tags-filter', '--no-progress', '--overwrite', '-o', tmp, raw, 'w/highway', 'w/railway', 'w/route=ferry', 'n/place']).returncode: tmp.unlink(missing_ok=True); return raw
        tmp.rename(small); raw.unlink(); return small
