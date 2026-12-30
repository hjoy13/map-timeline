"""Download the map pictures that are still missing. usage: fetch_tiles.py <plan.json> <tiles folder>"""
import json, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
todo = json.load(open(sys.argv[1]))['missing']; T = Path(sys.argv[2]); loc = threading.local()
if not todo: sys.exit()
def web():
    if not hasattr(loc, 's'): loc.s = requests.Session(); loc.s.headers['User-Agent'] = 'timeline-video/1.0'
    return loc.s
URL = {'sat': 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg'}
if any(t.startswith('vector') for t in todo):              # address of the current map edition
    for i in range(5):
        try: r = web().get('https://tiles.openfreemap.org/planet', timeout=30); r.raise_for_status(); URL['vector'] = r.json()['tiles'][0]; break
        except Exception as e: err = e; time.sleep(2*(i+1))
    else: sys.exit(f'The map server did not answer ({err}). Check the internet connection and run the same command again.')
done, told = [0], [time.time()]
def get(t):
    k, z, x, y = t.rsplit('.', 1)[0].split('/'); p = T/t; err = None
    for i in range(5):
        try:
            r = web().get(URL[k].format(z=z, x=x, y=y), timeout=30)
            if r.status_code not in (204, 404): r.raise_for_status()
            p.parent.mkdir(parents=True, exist_ok=True); q = p.with_suffix(f'.{threading.get_ident()}'); q.write_bytes(r.content if r.ok else b''); q.rename(p); done[0] += 1
            if time.time()-told[0] > 5: told[0] = time.time(); print(f'   {done[0]:,} of {len(todo):,} map pictures', flush=True)
            return None
        except Exception as e: err = e; time.sleep(1.5*(i+1))
    return f'{t}: {err}'
with ThreadPoolExecutor(12) as ex: bad = [b for b in ex.map(get, todo) if b]
print(f'   {done[0]:,} map pictures downloaded'+(f', {len(bad)} failed ({bad[0]})' if bad else ''))
if len(bad) > .01*len(todo)+3: sys.exit('Too many map pictures are missing. Run the same command again; it continues where it stopped.')
