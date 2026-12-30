"""Read a Google Maps Timeline export, whichever phone it came from."""
import json, os, re, sys
from datetime import datetime, timedelta, timezone

T = datetime.fromisoformat
def ll(s): return tuple(float(x.strip().rstrip('°')) for x in s.split(',')[:2])

HOW = ('Export it from the phone instead:\n'
       '  Android: Settings > Location > Location services > Timeline > Export Timeline data\n'
       '  iPhone:  Google Maps > your picture > Settings > Personal content > Export Timeline data')

def load(path):
    """-> list of segments with startTime, endTime and one of activity / visit / timelinePath"""
    try: d = json.load(open(path, encoding='utf-8-sig'))
    except ValueError as e: sys.exit(f'This file is not complete JSON, so it may be a broken download or copy ({e}).')
    if isinstance(d, dict) and 'semanticSegments' in d: S = [s for s in d['semanticSegments'] if 'startTime' in s and 'endTime' in s]
    elif isinstance(d, list) and any(isinstance(s, dict) and 'startTime' in s for s in d[:100]): S = [iphone(s) for s in d if isinstance(s, dict) and 'startTime' in s and 'endTime' in s]
    elif isinstance(d, dict) and ('timelineObjects' in d or 'locations' in d): sys.exit('This is the older Google Takeout format, which this tool cannot read. ' + HOW)
    else: sys.exit('This does not look like a Google Maps Timeline export. ' + HOW)
    for s in S:
        if 'activity' in s: a = s['activity']; a['distanceMeters'] = float(a.get('distanceMeters') or 0); a.setdefault('topCandidate', {}).setdefault('type', 'UNKNOWN')
    S = [s for s in S if 'activity' not in s or (point(s['activity'].get('start')) and point(s['activity'].get('end')))]
    return [local(s) for s in S] if any(s['startTime'].endswith('Z') for s in S[:200]) else S

def point(p): return p.get('latLng') if isinstance(p, dict) else p

def iphone(s):
    """location-history.json from an iPhone -> the Android layout"""
    deg = lambda g: '%s°, %s°' % tuple(g.replace('geo:', '').split(',')[:2]); name = lambda t: str(t or 'unknown').upper().replace(' ', '_'); s = dict(s)
    if 'activity' in s: a = dict(s['activity']); c = a.get('topCandidate') or {}; s['activity'] = dict(start={'latLng': deg(a['start'])}, end={'latLng': deg(a['end'])}, distanceMeters=a.get('distanceMeters'), topCandidate={'type': name(c.get('type'))}) if a.get('start') and a.get('end') else {}
    if 'visit' in s: c = s['visit'].get('topCandidate') or {}; s['visit'] = dict(hierarchyLevel=s['visit'].get('hierarchyLevel', 0), topCandidate=dict(semanticType=name(c.get('semanticType')), placeLocation={'latLng': deg(c['placeLocation'])} if c.get('placeLocation') else None))
    if 'timelinePath' in s: t0 = T(s['startTime']); s['timelinePath'] = [dict(point=deg(p['point']), time=(t0+timedelta(minutes=float(p.get('durationMinutesOffsetFromStartTime') or 0))).isoformat()) for p in s['timelinePath'] if p.get('point')]
    return s

def local(s):
    """times written in UTC -> local time, estimated from the longitude, so that days are cut at local midnight"""
    q = (s.get('timelinePath') or [{}])[0].get('point') or point((s.get('activity') or {}).get('start')) or point((s.get('visit') or {}).get('topCandidate', {}).get('placeLocation'))
    local.tz = timezone(timedelta(hours=round(ll(q)[1]/15))) if q else getattr(local, 'tz', timezone.utc); f = lambda x: T(x).astimezone(local.tz).isoformat(); s = dict(s, startTime=f(s['startTime']), endTime=f(s['endTime']))
    if 'timelinePath' in s: s['timelinePath'] = [dict(p, time=f(p['time'])) for p in s['timelinePath']]
    return s

def settings():
    """the optional my-settings.txt next to the Timeline file: own places, boat routes and top speeds"""
    out = {'top speed': {}, 'place': [], 'boat route': []}; f = os.environ.get('SETTINGS', '')
    for n, line in enumerate(open(f, encoding='utf-8-sig') if os.path.isfile(f) else [], 1):
        line = line.split('#')[0].strip(); key, _, v = line.partition(':'); key, v = key.strip().lower(), [x.strip() for x in v.split(',')]
        if not line: continue
        try:
            if key == 'top speed': code, kmh = v[0].split(); out[key][code.upper()] = float(kmh)
            elif key == 'place': side = [w[0] for w in v[3:] if w in ('left', 'right', 'above', 'below')]; out[key].append(dict(n=v[0], k='town', p=(float(v[1]), float(v[2])), pop=0, star=int('always' in v[3:]), **({'side': side[0]} if side else {})))
            elif key == 'boat route': out[key].append([tuple(map(float, re.split(r'\s+', q))) for q in v]); assert len(v) > 1 and all(len(q) == 2 for q in out[key][-1])
            else: raise ValueError
        except (ValueError, IndexError, AssertionError): sys.exit(f'{os.path.basename(f)}, line {n} cannot be understood: "{line}". The README shows how these lines look.')
    return out

def fixes(S):
    """all recorded points, in time order: [(time, (lat, lon))]"""
    return sorted({T(p['time']): ll(p['point']) for s in S for p in s.get('timelinePath', []) if p.get('point')}.items())
