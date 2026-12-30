"""OpenStreetMap files -> the roads, rails and streets near the trips, and place names for the labels.
usage: extract_osm.py <clean.json> <out.json> <map.osm.pbf> [more maps ...]"""
import json, math, os, sys, time
import osmium
CLEAN, OUT, MAPS = sys.argv[1], sys.argv[2], sys.argv[3:]; t0 = time.time(); days = json.load(open(CLEAN))['days']
RAIL = {'IN_TRAIN', 'IN_SUBWAY', 'IN_TRAM', 'IN_FUNICULAR'}
# area masks (0.05 degree cells): main roads anywhere near a hop, small roads only close to the recorded points
wide, fine, track, nearc = set(), set(), set(), set()
def disc(m, la, lo, km):
    r = km/5.55; kx = max(.05, math.cos(math.radians(la))); R = int(r)+1; Rx = int(r/kx)+1; y, x = math.floor(la*20), math.floor(lo*20)
    for i in range(-R, R+1):
        for j in range(-Rx, Rx+1):
            if i*i+(j*kx)**2 <= (r+.7)**2: m.add((y+i, x+j))
for d in days:
    for l in d['legs']:
        if l['mode'] == 'FLYING': continue
        rail = l['mode'] in RAIL or l['mode'] == 'UNLABELLED'; far = l['km'] >= 12 and l['mode'] != 'WALKING'
        for (_, a, b), (_, c, e) in zip(l['pts'], l['pts'][1:]):
            L = math.hypot((a-c)*111, (b-e)*111*math.cos(math.radians(a))); n = max(1, int(L/8)); at = [(a+(c-a)*k/n, b+(e-b)*k/n) for k in range(n+1)]
            if rail:                                       # an unlabelled hop right after a train ride counts as a train later on
                for p in at: disc(track, *p, min(110, 5+.27*L))
            if l['km'] >= 4 and (far or l['mode'] != 'WALKING'):
                disc(fine, a, b, 4); disc(fine, c, e, 4)
                for p in at: disc(wide, *p, min(110, 5+.27*L)); L < 15 and disc(fine, *p, 3)
        if l['km'] < 12 and l['mode'] not in RAIL and l['mode'] != 'IN_FERRY':        # short trips and walks: every street and path within about 1 km
            for (_, a, b), (_, c, e) in zip(l['pts'], l['pts'][1:]):
                n = max(1, int(math.hypot((a-c)*111, (b-e)*111))); w = range(-math.ceil(1/max(.05, math.cos(math.radians(a)))), math.ceil(1/max(.05, math.cos(math.radians(a))))+1)
                for k in range(n+1): y, x = math.floor((a+(c-a)*k/n)*100), math.floor((b+(e-b)*k/n)*100); nearc |= {(y+i, x+j) for i in (-1, 0, 1) for j in w}
MAIN = {'motorway', 'trunk', 'primary', 'secondary'}
ROAD = MAIN | {'tertiary', 'unclassified', 'residential', 'living_street'}; ROAD |= {r+'_link' for r in ROAD}
PATHS = {'service', 'footway', 'path', 'pedestrian', 'track', 'cycleway', 'steps'}
TRACKS = {'rail', 'light_rail', 'subway', 'tram', 'narrow_gauge', 'monorail', 'funicular'}
PLACES = {'city', 'town', 'suburb', 'quarter', 'neighbourhood', 'village', 'borough'}
cell = lambda n, k: (math.floor(n.location.lat*k), math.floor(n.location.lon*k))
roads, rails, places, local, seen = [], [], [], [], set()
for src in MAPS:
    fp = osmium.FileProcessor(src).with_locations(os.environ.get('NODE_INDEX', 'flex_mem')).with_filter(osmium.filter.KeyFilter('highway', 'railway', 'place', 'route'))
    for o in fp:
        t = o.tags
        if o.is_node():
            if t.get('place') in PLACES:
                nm = t.get('name:en') or t.get('int_name') or t.get('name')
                if nm: places.append([nm, t.get('place'), round(o.location.lat, 6), round(o.location.lon, 6), t.get('population')])
        elif o.is_way():
            h, r = t.get('highway'), t.get('railway'); ferry = t.get('route') == 'ferry'; c = (h or '').replace('_link', ''); rail = r in TRACKS and t.get('service') is None
            if not (h in ROAD or h in PATHS or ferry or rail) or o.id in seen: continue
            v = [n for n in o.nodes if n.location.valid()]
            if len(v) < 2: continue
            g = None; geo = lambda: [(n.ref, round(n.location.lat, 6), round(n.location.lon, 6)) for n in v]; probe = (v[0], v[len(v)//2], v[-1])
            if (h in ROAD or h in PATHS) and any(cell(n, 100) in nearc for n in probe): g = geo(); local.append([c, g])
            if rail:
                if any(cell(n, 20) in track for n in probe): rails.append(g or geo()); seen.add(o.id)
            elif (h in ROAD or ferry) and (cell(v[0], 20) in fine or (c in MAIN or ferry) and cell(v[0], 20) in wide):
                roads.append(['ferry' if ferry else c, t.get('oneway') or ('yes' if t.get('junction') == 'roundabout' else 'no'), g or geo()]); seen.add(o.id)
            if g: seen.add(o.id)
json.dump(dict(roads=roads, rails=rails, places=places, local=local), open(OUT, 'w'))
print(f'   {len(roads):,} roads, {len(rails):,} rail lines and {len(local):,} streets near the trips, {len(places):,} place names ({time.time()-t0:.0f} s)')
