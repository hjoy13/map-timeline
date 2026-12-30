"""Timeline export -> cleaned trips per day.
  1. drops GPS / Wi-Fi jumps that nobody could have travelled
  2. joins what is left into trips
  3. moves everything near the places where you sleep, before any later step sees a point
usage: clean.py <timeline.json> <out.json> [--from 2026-01-01] [--to 2026-12-31] [--vmax 160] [--privacy 250] [-v]"""
import argparse, collections, json, math, zlib
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta
import numpy as np
import timeline
from timeline import T, ll, point

ap = argparse.ArgumentParser(); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('--from', dest='d0', default='0'); ap.add_argument('--to', dest='d1', default='9')
ap.add_argument('--vmax', type=float, default=160); ap.add_argument('--privacy', type=float, default=250); ap.add_argument('-v', action='store_true'); o = ap.parse_args()
EVERYTHING = timeline.load(o.src); S = [s for s in EVERYTHING if o.d0 <= s['startTime'][:10] <= o.d1]
RAIL, MIN = {'IN_TRAIN', 'IN_SUBWAY', 'IN_TRAM', 'IN_FUNICULAR'}, timedelta(minutes=1)

def hav(a, b):
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    h = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(math.radians(b[1]-a[1])/2)**2
    return 2*6371.0088*math.asin(min(1, math.sqrt(h)))
hrs = lambda a, b: (b-a).total_seconds()/3600
def speed(a, b): return hav(a[1], b[1])/(hrs(a[0], b[0]) + 1/60)                     # km/h between two fixes, 1 min clock tolerance
ACT = sorted((T(s['startTime']), T(s['endTime']), s['activity']['topCandidate']['type']) for s in S if 'activity' in s); AS = [a[0] for a in ACT]
around = lambda a, b: [x for x in ACT[max(0, bisect_left(AS, a)-3):bisect_right(AS, b)] if x[0] < b-2*MIN and x[1] > a+2*MIN]

# ---------- 1a) the longest chain of fixes that can be travelled ----------
def chain(P, LOOK=60, LAM=.02):                            # LAM per km: between equally long chains, prefer the one without detours
    n = len(P); la, lo = np.array([p[1] for p in P]).T; tm = np.array([p[0].timestamp()/3600 for p in P]); score = np.ones(n); prev = np.full(n, -1); cap = np.full(n, o.vmax); fly = np.zeros(n, bool)
    TS = [p[0] for p in P]
    for a, b, m in ACT:                                    # labelled trains and flights may go faster than a car; cap[k] is for the gap between fix k-1 and k
        if m == 'FLYING' or m in RAIL and o.vmax > 100: i, j = max(1, bisect_right(TS, a)), bisect_left(TS, b)+1; cap[i:j] = np.maximum(cap[i:j], 1100 if m == 'FLYING' else 330); fly[i:j] |= m == 'FLYING'
    for j in range(1, n):
        i = np.arange(max(0, j-LOOK), j); dt = tm[j]-tm[i]; dd = np.hypot((la[i]-la[j])*111.19, ((lo[i]-lo[j]+180) % 360-180)*111.19*math.cos(math.radians((la[j]))))
        top = np.maximum.accumulate(cap[i+1][::-1])[::-1]; air = np.maximum.accumulate(fly[i+1][::-1])[::-1]
        far = np.minimum(LAM*dd, 10); v = np.where((dd < 1) | (dd/(dt+1/60) <= top), score[i]+1-np.where(air, .9, far), -1e9)
        kmh = dd/np.maximum(dt, .01); v = np.where((dd > 250) & (dt > .5) & (kmh > 1.5*top) & (kmh < 950), score[i]+1-far-6, v)      # a flight Google did not notice: only if enough fixes follow at the far end
        v = np.maximum(v, score[i]+1-40); k = int(v.argmax())                                                                      # last resort, so that a broken clock never costs half the year
        if v[k] > 1: score[j] = v[k]; prev[j] = i[k]
    j = int(score.argmax()); keep = []
    while j >= 0: keep.append(j); j = prev[j]
    return keep[::-1]
P = timeline.fixes(S); keep = chain(P) if P else []; have = set(keep); dropped = [(P[i], 'speed') for i in range(len(P)) if i not in have]; K = [P[i] for i in keep]
# ---------- 1b) fast out-and-back spikes of 1-3 fixes with no stop at the far end ----------
F = o.vmax/95
def usual(i, j):                                           # median speed in the 20 minutes before fix i and after fix j
    v = [speed(x, y) for x, y in zip(K[max(0, i-6):i+1], K[max(0, i-6)+1:i+1]) if hrs(x[0], K[i][0]) < 1/3]+[speed(x, y) for x, y in zip(K[j:j+7], K[j+1:j+7]) if hrs(K[j][0], y[0]) < 1/3]; return float(np.median(v)) if v else 0
for run in (1, 2, 3):
    i = 1
    while i + run < len(K):
        a, b, mid = K[i-1], K[i+run], K[i:i+run]; seq = [a]+mid+[b]; L = sum(hav(x[1], y[1]) for x, y in zip(seq, seq[1:])); D = hav(a[1], b[1])
        if L-D <= 4: i += 1; continue
        trip = around(a[0], b[0]); hop = max((speed(x, y) for x, y in zip(seq, seq[1:]) if hav(x[1], y[1]) > 20), default=0)
        lone = run == 1 and D/L < .25 and not trip                                       # Google never logged it as a trip
        drive = F > 1 and trip and L/(hrs(a[0], b[0])+1/60) < 1.4*usual(i-1, i+run)                 # as fast as before and after: a real way in and out, such as a road around a fjord
        if not any(m == 'FLYING' or m in RAIL and F > 1.1 for _, _, m in trip) and not drive and (D/L < .4 and L/(hrs(a[0], b[0])+1/60) > 32*F or L-D > 15 and hop > 70*F and D/L < .7 or lone):
            dropped += [(m, 'spike') for m in mid]; del K[i:i+run]; i = max(1, i-2)
        else: i += 1

# ---------- 2) trips: what Google logged, plus real moves (> 1.5 km) it left out ----------
KT = [t for t, _ in K]; BAD = [f[0] for f, _ in dropped]; legs = []; say = print if o.v else lambda *a: None
for s in sorted((s for s in S if 'activity' in s), key=lambda s: s['startTime']):
    a = s['activity']; t0, t1 = T(s['startTime']), T(s['endTime']); m = timedelta(seconds=59); pts = K[bisect_left(KT, t0-m):bisect_right(KT, t1+m)]
    own = len(pts) < 2
    if own:                                                # too few clean fixes: use the activity's own end points, unless a fix here was rejected
        if any(t0-m <= t <= t1+m for t in BAD): continue
        pts = [(t0, ll(point(a['start']))), (t1, ll(point(a['end'])))]
        if speed(*pts) > (1100 if a['topCandidate']['type'] == 'FLYING' else max(330 if a['topCandidate']['type'] in RAIL and F > 1.1 else 0, o.vmax*1.3)): continue
    legs.append(dict(t0=t0, t1=t1, mode=a['topCandidate']['type'], pts=pts, km=sum(hav(x[1], y[1]) for x, y in zip(pts, pts[1:])), google=a['distanceMeters']/1000, own=own))
done = {(x[0], y[0]) for l in legs for x, y in zip(l['pts'], l['pts'][1:])}              # every real move is drawn exactly once
OWN = sorted((l for l in legs if l['own']), key=lambda l: l['t0'])
def add(x, y):
    d = hav(x[1], y[1])
    if d <= 1.5: return
    ov = [(max(0, (min(l['t1'], y[0])-max(l['t0'], x[0])).total_seconds()), l['mode']) for l in legs if l['t0'] < y[0] and l['t1'] > x[0]]; mode = max(ov)[1] if ov and max(ov)[0] > .3*(y[0]-x[0]).total_seconds() else 'UNLABELLED'
    if mode == 'WALKING' and speed(x, y) > 8: mode = 'UNLABELLED'
    if d > 250 and speed(x, y) > 950 or speed(x, y) > 1100: say('jump that is not a trip', x[0], '->', y[0], round(d), 'km'); return
    if mode == 'UNLABELLED' and d > 250 and (speed(x, y) > 200 or d > 600): mode = 'FLYING'
    legs.append(dict(t0=x[0], t1=y[0], mode=mode, pts=[x, y], km=d, google=0, own=False)); say('between activities', x[0].strftime('%m-%d %H:%M'), '->', y[0].strftime('%m-%d %H:%M'), round(d, 1), 'km', mode)
for x, y in zip(K, K[1:]):
    if (x[0], y[0]) in done: continue
    stops = [x]+[q for l in OWN if l['t0'] >= x[0]-MIN and l['t1'] <= y[0]+MIN for q in (l['pts'][0], l['pts'][-1])]+[y]       # trips already drawn from Google's end points fill part of the way
    for a, b in zip(stops[::2], stops[1::2]): add(a, b)
legs.sort(key=lambda l: l['t0']); days = collections.OrderedDict()
for l in legs: days.setdefault(l['t0'].strftime('%Y-%m-%d'), []).append(l)

# ---------- 3) home privacy ----------
# Places where nights are spent come from the whole file, not only the chosen dates. Everything within FULL km of one is moved by the same amount; further out the move fades away.
FULL, OUTER, SHIFT = .25, 1.0, o.privacy/1000; OUTER = max(OUTER, FULL+3*SHIFT)
def km(a, b): return math.hypot(((a[1]-b[1]+180) % 360-180)*111.32*math.cos(math.radians(a[0])), (a[0]-b[0])*110.9)
def sleeping_places():
    C, cell = [], collections.defaultdict(lambda: collections.defaultdict(list)); span = {s['startTime'][:10] for s in EVERYTHING}; short = len(span) < 30       # C: [place, nights, is it called home]
    for s in EVERYTHING:
        if 'visit' not in s or int(s['visit'].get('hierarchyLevel') or 0): continue
        c = s['visit'].get('topCandidate') or {}; q = point(c.get('placeLocation')); a, b = T(s['startTime']), T(s['endTime']); home = 'HOME' in str(c.get('semanticType')).upper(); nights = set(); n = a.replace(hour=1, minute=0, second=0, microsecond=0)
        if not q: continue
        while n < b:                                       # the night counts if at least two hours between 1 and 5 am are spent here
            if min(b, n+timedelta(hours=4))-max(a, n) >= timedelta(hours=2): nights.add(n.date())
            n += timedelta(days=1)
        if nights or home:
            q = ll(q); c = next((c for c in C if km(c[0], q) < .06), None)
            if c: c[1] |= nights; c[2] += home
            else: C.append([q, nights, int(home)])
    C = [c for c in C if c[2] or len(c[1]) >= (1 if short else 2)]
    for t, q in timeline.fixes(EVERYTHING):
        if 1 <= t.hour < 5: cell[round(q[0]*250), round(q[1]*250)][t.date()].append(q)
    for v in cell.values():
        if len(v) >= (2 if short else 4):
            q = tuple(np.median([x for w in v.values() for x in w], axis=0))
            if all(km(c[0], q) > .06 for c in C): C.append([q, set(v), 0])
    return sorted(C, key=lambda c: -len(c[1]))
def zones(C):
    """places less than two outer circles apart form one zone, which is moved as a whole. Direction and distance are chosen so that neither these places nor other busy spots end up on a real sleeping place"""
    Z = []
    for q, n, _ in C:
        near = [z for z in Z if any(km(p, q) < 2*OUTER for p in z)]; Z = [z for z in Z if z not in near]+[sum(near, [])+[q]]
    ends = np.array([ll(point(s['activity'][k])) for s in EVERYTHING if 'activity' in s for k in ('start', 'end')] or [(0, 0)]); out = []
    for z in Z:
        kx = 111.32*math.cos(math.radians(z[0][0])); xy = lambda P: (np.asarray(P, float).reshape(-1, 2)-z[0])[:, ::-1]*(kx, 110.9); H = xy(z); E = xy(ends); gap = lambda A: np.hypot(A[:, None, 0]-H[None, :, 0], A[:, None, 1]-H[None, :, 1]).min(1)
        E = E[np.hypot(*E.T) < 9]; q = gap(E); E, u = E[q < OUTER], np.clip((OUTER-q[q < OUTER])/(OUTER-FULL), 0, 1); w = (u*u*(3-2*u))[:, None]
        a0 = zlib.crc32(('%.6f %.6f' % z[0]).encode())/2**32*2*math.pi; best = None                      # the first direction tried depends on the exact place, so nobody can work it out from the video
        for r in (1, 1.2, 1.4, 1.6):
            for k in range(72):
                v = SHIFT*r*np.array([math.cos(a0+k*math.pi/36), math.sin(a0+k*math.pi/36)]); far = float(gap(H+v).min()); q = gap(E+w*v) if len(E) else np.ones(1)
                cost = (max(0, .9*SHIFT-far)*40+float((q < .5*SHIFT).mean())*4+float((q < .75*SHIFT).mean())+.02*r, k)        # km too close, share of all trip ends that would be drawn beside a sleeping place
                if best is None or cost < best[0]: best = (cost, v, far)
        out.append((z, *map(float, best[1]), best[2]))
    return out
C = sleeping_places() if SHIFT > 0 else []; Z = zones(C)
def warp(p):
    for z, x, y, _ in Z:
        q = min(km(h, p) for h in z)
        if q < OUTER: u = min(1, max(0, (OUTER-q)/(OUTER-FULL))); w = u*u*(3-2*u); return p[0]+w*y/110.9, p[1]+w*x/(111.32*math.cos(math.radians(p[0])))
    return p
used = [(z, x, y, m) for z, x, y, m in Z if any(min(km(h, p) for h in z) < OUTER for l in legs for _, p in (l['pts'][0], l['pts'][-1]))]
nights = lambda h: sum(1 for c in C if c[0] == h for d in c[1] if o.d0 <= str(d) <= o.d1)
homes = [warp(h) for h in sorted({h for z in used for h in z[0]}, key=lambda h: -nights(h)) if nights(h) >= 4][:12]           # already moved; only used to tell trips around home from trips far away

json.dump(dict(first=min(s['startTime'] for s in S) if S else None, last=min(max(s['endTime'] for s in S), o.d1+'T24') if S else None, homes=homes, 
    days=[dict(date=k, km=sum(l['km'] for l in v), legs=[dict(t0=l['t0'].isoformat(), t1=l['t1'].isoformat(), mode=l['mode'], km=l['km'], pts=[[t.isoformat(), *warp(p)] for t, p in l['pts']]) for l in v]) for k, v in days.items()]), open(o.out, 'w'))
print(f"   {len(P):,} recorded points, {len(dropped)} impossible ones dropped; {len(days)} days with trips, {sum(l['km'] for l in legs):,.1f} km")
if used: n = sum(len(z[0]) for z in used); m = sorted(round(1000*math.hypot(z[1], z[2])) for z in used); print(f"   home privacy: trails near {n} place{'s' if n > 1 else ''} where you slept are moved by {m[0]}{f' to {m[-1]}' if m[-1] > m[0] else ''} m")
else: print('   home privacy: '+('off' if not SHIFT else 'no place where you slept is near these trips'))
if o.v:
    for (t, p), why in sorted(dropped): print('dropped', t.strftime('%Y-%m-%d %H:%M'), p, why)
    for l in legs:
        if abs(l['km']-l['google']) > 1.5: print('  changed', l['t0'].strftime('%m-%d %H:%M'), l['mode'][:12], f"google {l['google']:.1f} -> {l['km']:.1f} km")
    for x, y in zip(K, K[1:]):
        if hav(x[1], y[1]) > 2 and speed(x, y) > 50*F: print('  fast', x[0].strftime('%Y-%m-%d %H:%M'), '->', y[0].strftime('%H:%M'), f'{hav(x[1], y[1]):.1f} km {speed(x, y):.0f} km/h')
