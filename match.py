"""Snap trips to the OpenStreetMap road, rail or street network, all on this computer.
Long trips prefer main roads; trips under 12 km and walks use any street or path; flights become arcs.
usage: match.py <clean.json> <osm.json> <trips.json> [-v]"""
import collections, gc, heapq, json, math, multiprocessing as mp, os, sys, time
from datetime import datetime
import numpy as np
import timeline
t00 = time.time(); CIN, OIN, OUT = sys.argv[1:4]; say = print if '-v' in sys.argv else lambda *a: None
C = json.load(open(CIN)); O = json.load(open(OIN)); T = datetime.fromisoformat
RAIL, WATER = {'IN_TRAIN', 'IN_SUBWAY', 'IN_TRAM', 'IN_FUNICULAR'}, {'IN_FERRY', 'SAILING', 'BOATING', 'KAYAKING', 'ROWING', 'SURFING', 'SWIMMING'}
KX = [math.cos(math.radians(i/10-90))*111320 for i in range(1801)]; KY = 110900              # metres per degree
def dist(a, b): return math.hypot((a[1]-b[1])*KX[int(a[0]*10+900)], (a[0]-b[0])*KY)
F = dict(motorway=1.0, trunk=1.0, primary=1.08, secondary=1.25, tertiary=1.5, unclassified=1.9, residential=2.2, living_street=2.4, ferry=1.6)
FL = dict(service=1.15, pedestrian=1.15, cycleway=1.2, footway=1.35, path=1.35, track=1.3, steps=2)     # short trips: all streets count nearly the same, footpaths a little less
# metres of penalty: em per metre off the network, raw for leaving it at a point, far(a, b) = a*distance+b for a straight line; em under 2 means a detour towards a stray point never pays off
LONG = dict(em=2, raw=900, far=(3, 1500), spur=700, snap=1500, extra=6500); LOCAL = dict(em=1.8, raw=300, far=(1.9, 150), spur=120, snap=400, extra=0)

class Net:
    def __init__(s, ways, step=150):                       # ways: [(factor, [(ref, lat, lon) ...])]
        s.xy, s.adj, s.cls = {}, collections.defaultdict(dict), {}
        for wi, (f, g) in enumerate(ways):
            g = [(str(r), y, x) for r, y, x in g]; pts = [g[0]]                               # one id type, so ties in the queue can be compared
            for a, b in zip(g, g[1:]):                     # add points so that every road has one near any fix
                k = int(dist(a[1:], b[1:])//step); pts += [(f'{a[0]}_{b[0]}_{i}', a[1]+(b[1]-a[1])*i/(k+1), a[2]+(b[2]-a[2])*i/(k+1)) for i in range(1, k+1)]+[b]
            for r, la, lo in pts: s.xy[r] = (la, lo); s.cls.setdefault(r, wi)
            for a, b in zip(pts, pts[1:]):
                w = dist(a[1:], b[1:])*f
                if a[0] != b[0] and w < s.adj[a[0]].get(b[0], 1e18): s.adj[a[0]][b[0]] = w; s.adj[b[0]][a[0]] = w
        s.grid = collections.defaultdict(list)
        for r, (la, lo) in s.xy.items(): s.grid[math.floor(la*200), math.floor(lo*200)].append(r)
        s.key = {r for r in s.adj if len(s.adj[r]) != 2}
    def bridge(s, gap):                                    # join loose ends less than <gap> metres apart (rail lines are often mapped in pieces)
        E = [r for r in s.adj if len(s.adj[r]) == 1]
        if len(E) > 1:
            P = np.array([s.xy[r] for r in E]); kx = KX[int(P[0, 0]*10+900)]
            for i in range(len(E)-1):
                q = np.hypot((P[i+1:, 1]-P[i, 1])*kx, (P[i+1:, 0]-P[i, 0])*KY)
                for j in np.flatnonzero(q < gap): a, b = E[i], E[i+1+j]; s.adj[a][b] = s.adj[b][a] = float(q[j])
        s.key = {r for r in s.adj if len(s.adj[r]) != 2}
    def cands(s, p, R, n=6):
        c = max(1, math.ceil(R/550)); cx = max(1, math.ceil(R/(KX[int(p[0]*10+900)]/200+1))); gy, gx = math.floor(p[0]*200), math.floor(p[1]*200); near = {}
        for y in range(gy-c, gy+c+1):
            for x in range(gx-cx, gx+cx+1):
                for r in s.grid.get((y, x), ()):
                    q = dist(p, s.xy[r])
                    if q <= R and (s.cls[r] not in near or q < near[s.cls[r]][0]): near[s.cls[r]] = (q, r)
        return sorted(near.values())[:n]
    def contract(s):                                       # keep only junctions and candidate points; everything between them becomes one edge
        s.g = collections.defaultdict(dict)
        for k in s.key:
            for nb in s.adj[k]:
                path, w, a, b = [k, nb], s.adj[k][nb], k, nb
                while b not in s.key:
                    nx = [x for x in s.adj[b] if x != a]
                    if not nx: break
                    a, b = b, nx[0]; w += s.adj[a][b]; path.append(b)
                if b in s.key and b != k and w < s.g[k].get(b, (1e18,))[0]: s.g[k][b] = (w, path)
    def routes(s, src, dst, cut):
        D, P, done, want, h = {src: 0}, {}, set(), set(dst), [(0, src)]
        while h and want:
            d, u = heapq.heappop(h)
            if u in done: continue
            done.add(u); want.discard(u)
            if d > cut: break
            for v, (w, _) in s.g[u].items():
                if d+w < D.get(v, 1e18): D[v] = d+w; P[v] = u; heapq.heappush(h, (d+w, v))
        out = {}
        for t in dst:
            if t in done:
                seq = [t]
                while seq[-1] != src: seq.append(P[seq[-1]])
                seq = seq[::-1]; path = [src]
                for a, b in zip(seq, seq[1:]): path += s.g[a][b][1][1:]
                out[t] = (D[t], path)
        return out

road = Net([(F[c], g) for c, _, g in O['roads']]); town = Net([(FL.get(c, 1), g) for c, g in O['local']], 40); rail = Net([(1.0, g) for g in O['rails']]); rail.bridge(2000)

# ---------- what kind of trip is it really? ----------
for d in C['days']:
    prev = None
    for l in d['legs']:
        h = (T(l['t1'])-T(l['t0'])).total_seconds()/3600
        if l['mode'] == 'WALKING' and h > 0 and l['km'] > 2 and l['km']/h > 8: say('   fast "walk"', l['t0'], f"{l['km']:.1f} km at {l['km']/h:.0f} km/h -> vehicle"); l['mode'] = 'IN_PASSENGER_VEHICLE'
        if l['mode'] == 'UNLABELLED': l['mode'] = prev['mode'] if prev and prev['mode'] in RAIL | WATER and (T(l['t0'])-T(prev['t1'])).total_seconds() < 300 else 'IN_PASSENGER_VEHICLE'
        prev = l
def arc(a, b):                                             # great circle, a point every 50 km
    v = lambda p: np.array([math.cos(math.radians(p[0]))*math.cos(math.radians(p[1])), math.cos(math.radians(p[0]))*math.sin(math.radians(p[1])), math.sin(math.radians(p[0]))]); u, w = v(a), v(b); om = math.acos(max(-1, min(1, float(u@w)))); n = max(1, min(200, int(om*6371/50))); out = []
    for k in range(n+1): q = (math.sin((1-k/n)*om)*u+math.sin(k/n*om)*w)/math.sin(om) if om > 1e-6 else u; out.append([round(math.degrees(math.atan2(q[2], math.hypot(q[0], q[1]))), 6), round(math.degrees(math.atan2(q[1], q[0])), 6)])
    return out
for d in C['days']:
    for l in d['legs']:
        if l['mode'] == 'FLYING': l['geo'] = [[l['pts'][0][1], l['pts'][0][2]]]+[q for x, y in zip(l['pts'], l['pts'][1:]) for q in arc(x[1:], y[1:])[1:]]
# phones record very little at sea, so a boat trip can follow a route from my-settings.txt
def spline(P, n=10):
    out = []
    for i in range(len(P)-1):
        a, b, c, e = P[max(0, i-1)], P[i], P[i+1], P[min(len(P)-1, i+2)]
        for k in range(n): t = k/n; out.append(tuple(.5*(2*b[j]+(c[j]-a[j])*t+(2*a[j]-5*b[j]+4*c[j]-e[j])*t*t+(3*b[j]-a[j]-3*c[j]+e[j])*t**3) for j in (0, 1)))
    return out+[P[-1]]

# ---------- candidate roads for every recorded point ----------
jobs = []; offset = lambda cs, none: sorted(c[0][0] if c else none for _, c in cs)[len(cs)//2]
for d in C['days']:
    for l in d['legs']:
        if 'geo' in l or not (l['km'] >= 12 and l['mode'] != 'WALKING' or l['km'] >= 4 and l['mode'] in WATER or l['km'] >= 1 and l['mode'] in RAIL): continue
        net = rail if l['mode'] in RAIL else road; cs = [((a, b), net.cands((a, b), (1500 if l['mode'] == 'IN_TRAIN' else 500) if net is rail else 600)) for _, a, b in l['pts']]; med = offset(cs, 9999)
        if net is rail:                                    # the first and last point may be a little away from the station
            for i in (0, -1): cs[i] = (cs[i][0], cs[i][1] or net.cands(cs[i][0], 4000))
        cs = [c for i, c in enumerate(cs) if c[1] or i in (0, len(cs)-1) or not (cs[i-1][1] and cs[i+1][1])]       # a single point far from any road or rail is a stray one
        if l['mode'] in WATER:
            if med < 50 and len(cs) >= 5 and l['km']/len(cs) < 3: say('   boat trip follows a road', l['t0'][:16], '-> vehicle'); l['mode'] = 'IN_PASSENGER_VEHICLE'
            else: say('   boat trip stays on the water', l['t0'][:16], f"{l['km']:.0f} km, median {med:.0f} m from a road"); continue
        if l['km'] < 12 and net is road: continue
        for _, c in cs: net.key |= {r for _, r in c}
        jobs.append((l, net, cs, med, LONG))
road.contract(); rail.contract(); BOATS = timeline.settings()['boat route']
for d in C['days']:
    for R in BOATS:
        lat, lon = zip(*R); my = .18; mx = my/max(.05, math.cos(math.radians(lat[0])))                                   # the whole trip lies within 20 km of the route
        sea = [l for l in d['legs'] if l['mode'] == 'IN_FERRY' and 'geo' not in l and all(min(lat)-my < p[1] < max(lat)+my and min(lon)-mx < p[2] < max(lon)+mx for p in l['pts'])]
        if sum(l['km'] for l in sea) < .4*sum(dist(p, q) for p, q in zip(R, R[1:]))/1000: continue
        a, b = tuple(sea[0]['pts'][0][1:]), tuple(sea[-1]['pts'][-1][1:]); s = sea[0]
        s['km'] = sum(l['km'] for l in sea); s['t1'] = sea[-1]['t1']; s['geo'] = [[round(x, 6), round(y, 6)] for x, y in spline([a]+(R if dist(a, R[0])+dist(b, R[-1]) <= dist(a, R[-1])+dist(b, R[0]) else R[::-1])+[b])]
        d['legs'] = [l for l in d['legs'] if l is s or not any(l is q for q in sea)]; say('   boat route', d['date'], f"{s['km']:.0f} km recorded", a, '->', b)
ids = {id(l) for d in C['days'] for l in d['legs']}; jobs = [j for j in jobs if id(j[0]) in ids and 'geo' not in j[0]]; taken = {id(j[0]) for j in jobs}
for d in C['days']:
    for l in d['legs']:
        if 'geo' in l or l['mode'] in RAIL | WATER or l['km'] < .1 or id(l) in taken: continue
        pts = [tuple(l['pts'][0][1:])]                     # drop points that did not move
        for _, a, b in l['pts'][1:-1]:
            if dist(pts[-1], (a, b)) > 25: pts.append((a, b))
        pts.append(tuple(l['pts'][-1][1:])); cs = [(p, town.cands(p, 180)) for p in pts]
        for _, c in cs: town.key |= {r for _, r in c}
        jobs.append((l, town, cs, offset(cs, 999), LOCAL))
town.contract()

# ---------- the most likely route through all points of a trip ----------
def solve(n):
    l, net, cs, med, O = jobs[n]; far = lambda D: O['far'][0]*D+O['far'][1]
    V = [{**{r: (O['em']*q, None, None) for q, r in cs[0][1]}, None: (O['raw'], None, None)}]
    for (p, c0), (q, c1) in zip(cs, cs[1:]):
        D = dist(p, q); cur = {}; em = {r: O['em']*x for x, r in c1}; em[None] = O['raw']
        for r0, (v0, _, _) in V[-1].items():
            rt = net.routes(r0, [r for _, r in c1], far(D)+O['extra']) if r0 is not None else {}
            for r1, e in em.items():
                w, path = rt.get(r1, (1e18, None)) if r1 is not None else (1e18, None)
                if far(D) < w: w, path = far(D), None      # river ferry, open sea or unmapped: straight line
                if v0+w+e < cur.get(r1, (1e18,))[0]: cur[r1] = (v0+w+e, r0, path)
        V.append(cur)
    r = min(V[-1], key=lambda k: V[-1][k][0]); chain = [r]; paths = []
    for v in reversed(V[1:]): paths.append(v[r][2]); r = v[r][1]; chain.append(r)
    chain, paths = chain[::-1], paths[::-1]; pos = lambda i: net.xy[chain[i]] if chain[i] is not None else cs[i][0]
    seq = [('n', chain[0], pos(0))]; straight = 0.0
    for i, p in enumerate(paths):
        if p: seq += [('n', r, net.xy[r]) for r in p[1:]]
        else: straight += dist(pos(i), pos(i+1)); seq.append(('n', chain[i+1], pos(i+1)) if chain[i+1] is not None else ('r', i+1, pos(i+1)))
    st, spur = [], 0.0                                     # trim tiny out-and-back spurs caused by noisy fixes
    for x in seq:
        if len(st) > 1 and st[-2][:2] == x[:2] and spur < O['spur']: spur += dist(st[-1][2], x[2]); st.pop()
        elif not st or st[-1][:2] != x[:2]: st.append(x); spur = 0.0
    g = [x[2] for x in st]; a, b = l['pts'][0][1:], l['pts'][-1][1:]
    if dist(a, g[0]) < O['snap']: g = [tuple(a)]+g
    if dist(b, g[-1]) < O['snap']: g = g+[tuple(b)]
    return n, [[round(x, 6), round(y, 6)] for x, y in g], sum(dist(x, y) for x, y in zip(g, g[1:]))/1000, straight/1000
gc.collect(); gc.freeze(); res = []
with mp.get_context('fork').Pool(min(8, os.cpu_count() or 2)) as pool:
    for r in pool.imap_unordered(solve, sorted(range(len(jobs)), key=lambda n: -jobs[n][0]['km']), 4): res.append(r)
detours = 0
for n, g, L, sl in sorted(res):
    l, net, cs, med, _ = jobs[n]
    if net is town:
        if L > 2.2*l['km']+.3: detours += 1; continue      # streets would mean a big detour: keep the recorded points
        l['local'] = True
    l['geo'] = g
    if net is not town and (l['km'] > 45 or sl > 3 or L/l['km'] > 1.45): say(l['t0'][5:16], l['mode'][:12].ljust(12), f"recorded {l['km']:6.1f}  drawn {L:6.1f} km  x{L/l['km']:.2f}  points {len(l['pts']):3d}  median offset {med:4.0f} m"+(f"  straight {sl:.1f} km" if sl > .5 else ''))
json.dump(C, open(OUT, 'w')); L = [l for d in C['days'] for l in d['legs']]
print(f"   {sum('geo' in l and not l.get('local') and l['mode'] != 'FLYING' for l in L):,} long trips follow roads or rails, {sum(bool(l.get('local')) for l in L):,} short trips follow streets, {sum(l['mode'] == 'FLYING' for l in L)} flights ({time.time()-t00:.0f} s)")
say('kept as recorded because streets were a big detour:', detours)
