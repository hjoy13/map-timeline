"""Trips + place names -> data.json for the page that draws the video (normalised Web Mercator).
usage: build.py <trips.json> <osm.json> <data.json> <title> [length of the video in seconds]"""
import collections, json, math, sys
import numpy as np
import timeline
from scipy.spatial import cKDTree
TRIPS, OSMF, OUT, TITLE = sys.argv[1:5]; SECONDS = float((sys.argv[5:] or [0])[0]); C = json.load(open(TRIPS)); O = json.load(open(OSMF)); homes = C['homes']              # already moved by clean.py
def merc(a, b): return [(b+180)/360, (1-math.asinh(math.tan(math.radians(max(-85, min(85, a)))))/math.pi)/2]
def km(a, b): return math.hypot(((a[1]-b[1]+180) % 360-180)*111.32*math.cos(math.radians(a[0])), (a[0]-b[0])*110.9)
def ball(P): P = np.radians(np.asarray(P, float).reshape(-1, 2)); return 6371*np.stack([np.cos(P[:, 0])*np.cos(P[:, 1]), np.cos(P[:, 0])*np.sin(P[:, 1]), np.sin(P[:, 0])], 1)     # km, so nearest-neighbour search works anywhere on Earth
def simp(p, tol):                                          # Douglas-Peucker, in mercator units
    if len(p) < 3: return p
    keep = [False]*len(p); keep[0] = keep[-1] = True; st = [(0, len(p)-1)]
    while st:
        i, j = st.pop(); (x1, y1), (x2, y2) = p[i], p[j]; L = math.hypot(x2-x1, y2-y1); m, mi = 0, -1
        for k in range(i+1, j):
            x, y = p[k]; q = abs((x2-x1)*(y1-y)-(x1-x)*(y2-y1))/L if L > 1e-12 else math.hypot(x-x1, y-y1)
            if q > m: m, mi = q, k
        if m > tol: keep[mi] = True; st += [(i, mi), (mi, j)]
    return [q for q, k in zip(p, keep) if k]
LAB = dict(WALKING='Walking', RUNNING='Running', HIKING='Hiking', IN_PASSENGER_VEHICLE='Car / Bus', IN_VEHICLE='Car / Bus', MOTORCYCLING='Motorcycle', IN_BUS='Bus', CYCLING='Bicycle', IN_TRAIN='Train', IN_SUBWAY='Metro', IN_TRAM='Tram', IN_FUNICULAR='Cable car',
    IN_GONDOLA_LIFT='Cable car', IN_FERRY='Boat', SAILING='Boat', BOATING='Boat', KAYAKING='Kayak', FLYING='Flight', SKIING='Skiing')

# ---------- place names ----------
latin = lambda s: all(ord(c) < 0x250 or 0x1e00 <= ord(c) < 0x1f00 or c in '\u2018\u2019\u2013' for c in s)
num = lambda s: int(''.join(c for c in str(s or '').split('.')[0] if c.isdigit()) or 0)
PL = [dict(n=n.replace('-E-', '-e-'), k=k, p=(a, b), pop=num(pop)) for n, k, a, b, pop in O['places'] if latin(n)]
PL += timeline.settings()['place']                         # own places; 'star' keeps a label on the map, 'side' is where it goes
for p in PL: p['big'] = int(p['k'] == 'city' and p['pop'] >= 300000); p['mega'] = int(p['k'] == 'city' and p['pop'] >= 5000000)
class Near:
    def __init__(s, L): s.L = L; s.t = cKDTree(ball([p['p'] for p in L])) if L else None
    def __call__(s, q, n=24):                              # -> [(km, place)], nearest first
        if not s.L: return []
        d, i = s.t.query(ball([q])[0], k=min(n, len(s.L))); return [(float(x), s.L[int(k)]) for x, k in zip(np.atleast_1d(d), np.atleast_1d(i))]
towns = Near([p for p in PL if p['k'] in ('city', 'town')]); areas = Near([p for p in PL if p['k'] in ('suburb', 'borough', 'town', 'city') and not p['mega']]); small = Near([p for p in PL if p['k'] == 'village'])
def name(q, away):
    c = min(((d*(1 if p['k'] == 'suburb' else .8), d, p['n']) for d, p in (towns if away else areas)(q)), default=(1e9, 1e9, 'On the road')); v = min(((d, p['n']) for d, p in small(q, 1)), default=(1e9, ''))
    return v[1] if c[1] > 15 and v[0] < 3 else c[2] if c[1] < 400 else 'On the road'                                      # a village only where no town is anywhere near

# ---------- days ----------
days = []
for d in C['days']:
    legs, modes, pts = [], collections.Counter(), [(a, b) for l in d['legs'] for _, a, b in l['pts']]
    base = min(homes, key=lambda h: min(km(h, p) for p in pts[:3])) if homes else pts[0]; far = max(pts, key=lambda p: km(base, p))
    for l in d['legs']:
        air = l['mode'] == 'FLYING'; modes[l['mode']] += l['km']; g = [merc(a, b) for a, b in (l.get('geo') or [[a, b] for _, a, b in l['pts']])]
        for k in range(1, len(g)): g[k][0] -= round(g[k][0]-g[k-1][0])                                                   # keep lines whole across the date line
        g = simp(g, (3000 if air else 12 if 'geo' in l and not l.get('local') else 4)/40075016/max(.1, math.cos(math.radians(pts[0][0]))))
        if len(g) < 2 or l['km'] < .02: continue
        legs.append(dict(m=LAB.get(l['mode'], 'Travel'), km=round(l['km'], 3), road='geo' in l and not l.get('local') and not air, st=bool(l.get('local')), air=air, p=[[round(x, 9), round(y, 9)] for x, y in g]))
    if not legs: continue
    away = min(km(h, pts[len(pts)//2]) for h in homes) if homes else 99
    days.append(dict(away=round(away), date=d['date'], km=round(d['km'], 3), place=name(far, bool(homes) and min(km(h, far) for h in homes) > 40), mode=LAB.get(modes.most_common(1)[0][0], 'Travel'), legs=legs))
if not days: sys.exit('No trips found in this period.')

# ---------- labels: towns and cities around the trips, suburbs and villages only right next to them ----------
trail = cKDTree(ball([q for d in C['days'] for l in d['legs'] if l['mode'] != 'FLYING' for q in (l.get('geo') or [p[1:] for p in l['pts']])[::3]] or [p[1:] for d in C['days'] for l in d['legs'] for p in l['pts']])); near = trail.query(ball([p['p'] for p in PL]))[0] if PL else []
places, seen = [], set()
for p, q in zip(PL, near):
    key = (p['n'], round(p['p'][0], 1), round(p['p'][1], 1))
    if key in seen or len(p['n']) > 22: continue
    if p['k'] in ('village', 'neighbourhood', 'quarter') and not (q < 1.2 and (not homes or min(km(h, p['p']) for h in homes) < 9)): continue
    if q > dict(suburb=14, borough=14, town=120, city=2500 if p['big'] else 450).get(p['k'], 99): continue
    seen.add(key); x, y = merc(*p['p']); places.append(dict(n=p['n'], k=p['k'], x=round(x, 8), y=round(y, 8), near=round(float(q), 2), pop=p['pop'], **{k: p[k] for k in ('big', 'mega', 'star', 'side') if p.get(k)}))
json.dump(dict(title=TITLE, seconds=SECONDS, days=days, places=places, first=C['first'][:10], last=C['last'][:10], total=round(sum(d['km'] for d in days), 3)), open(OUT, 'w'))
print(f"   {len(days)} days, {sum(d['km'] for d in days):,.1f} km, {len(places):,} names for the map")
