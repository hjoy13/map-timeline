"""Original background track for the travel video: plucked strings, a flute-like melody, pads, bass and a soft beat.
Everything is synthesised here from scratch (no samples, no outside music) and timed to the video: a 2.7 s opening, whole
bars while the trips play, then a closing chord on the final zoom-out. The number of bars, the tempo and the place of the
calm parts follow the video.
usage: music.py <out.wav> <seconds> [layout]     with - as the file it only prints the bars where calm parts start
layout: a JSON file with "busy" (movement per quarter second), or a text such as 12,21 (bars where calm parts start)"""
import itertools, json, sys
import numpy as np
from scipy.signal import lfilter, lfilter_zi, butter, sosfilt, fftconvolve, resample_poly
from scipy.ndimage import minimum_filter1d, uniform_filter1d
from scipy.io import wavfile

SR, T0, TAIL = 48000, 2.7, 5.4; TRIPS = round(float(sys.argv[2])-T0-TAIL, 6)
BARS = max(4, round(TRIPS/2.025)); BAR = round(TRIPS/BARS, 9)             # about 118 beats per minute
LEN = T0 + BARS*BAR + TAIL; N = round(LEN*SR); M = N + 4*SR

# ---------- form: 4-bar phrases, 5-bar calm parts between them, and a 2-bar rise before the last phrase ----------
def form(N, how):
    K = 0 if N < 14 else 1 if N < 28 else 2 if N < 54 else round(N/20); R = N-5*K; r = R % 4; rise = r == 2 and N >= 20; p = (R-r)//4; lead = 0 if rise else r
    names = (['A', 'B', 'C'] + ['F2', 'F1']*p)[:p-1] + ['final']; first = min(2, p-K)
    def lay(gaps):                                             # gaps: after which phrases a calm part comes
        out, b = [('A', 0, lead)] if lead else [], lead
        for i, n in enumerate(names):
            if n == 'final' and rise: out.append(('rise', b, 2)); b += 2
            out.append((n, b, 4)); b += 4
            if i+1 in gaps: out.append(('calm', b, 5)); b += 5
        return out
    options = [lay(g) for g in itertools.combinations(range(first, p), K)]; starts = lambda f: [b for n, b, _ in f if n == 'calm']
    if isinstance(how, list): return min(options, key=lambda f: sum(abs(a-b) for a, b in zip(starts(f), how)))
    if how is None: return min(options, key=lambda f: sum(abs((b+2.5)/N-(i+1.25)/(K+1.6)) for i, b in enumerate(starts(f))))
    q = np.sqrt(np.interp(np.linspace(0, len(how['busy'])-1, N*8), np.arange(len(how['busy'])), how['busy'])).reshape(N, 8).mean(1); q = q/q.mean()          # calm parts go where little happens, just before something big
    return min(options, key=lambda f: sum(q[b:b+4].mean()-.6*q[b+5:b+9].mean() for b in starts(f)))
how = sys.argv[3] if len(sys.argv) > 3 else ''; how = None if not how else json.load(open(how)) if how.endswith('.json') else [int(x) for x in how.split(',')]
FORM = form(BARS, how); starts = lambda *names: [b for n, b, _ in FORM if n in names]; assert sum(n for _, _, n in FORM) == BARS
CALMS, RISE, FINAL = starts('calm'), starts('rise'), starts('final')[0]; FULL = [(b, n) for n, b, _ in FORM if n in ('F1', 'F2')]; AFTER = [b+5 for b in CALMS]      # AFTER: where the music opens up again
if sys.argv[1] == '-': print(','.join(map(str, CALMS))); sys.exit()      # only asked where the calm parts are
rng = np.random.default_rng(2026)
hz = lambda m: 440*2**((np.asarray(m, float)-69)/12)
at = lambda bar, s16=0: T0 + bar*BAR + s16*BAR/16
smooth = lambda u: (lambda v: v*v*(3-2*v))(np.clip(u, 0, 1))
tm = lambda sec: np.arange(int(sec*SR))/SR
noise = lambda n: rng.standard_normal(n)
def bp(x, lo, hi, o=2): return sosfilt(butter(o, [lo, hi], 'bandpass', fs=SR, output='sos'), x)
def hp(x, f, o=2): return sosfilt(butter(o, f, 'highpass', fs=SR, output='sos'), x)
def lp(x, f, o=2): return sosfilt(butter(o, f, 'lowpass', fs=SR, output='sos'), x)
def peak(x, f, db, q=1.0):                                   # one EQ bell
    A, w = 10**(db/40), 2*np.pi*f/SR; al = np.sin(w)/(2*q); b = np.array([1+al*A, -2*np.cos(w), 1-al*A]); a = np.array([1+al/A, -2*np.cos(w), 1-al/A]); return lfilter(b/a[0], a/a[0], x)
bus = {k: np.zeros((2, M), np.float32) for k in ('kick', 'drums', 'hats', 'bass', 'pad', 'arp', 'pluck', 'flute', 'harm', 'fx')}
def add(b, y, t, g=1.0, pan=0.0):
    i = int(round(t*SR)); y = np.asarray(y)
    if y.ndim == 1: th = (pan+1)*np.pi/4; y = np.stack([y*np.cos(th), y*np.sin(th)])
    a = max(0, -i); n = min(y.shape[1], M-i)
    if n > a: bus[b][:, i+a:i+n] += (g*y[:, a:n]).astype(np.float32)

# ---------- harmony: one chord per bar ----------
CH = {'Bm': (35, [59, 62, 66, 69], [59, 62, 66, 69, 71, 74]), 'G': (31, [55, 59, 62, 66], [55, 59, 62, 66, 69, 71]), 'D': (38, [57, 62, 64, 66], [57, 62, 64, 66, 69, 74]),
      'A': (33, [57, 61, 64, 71], [57, 61, 64, 69, 71, 73]), 'Em': (28, [55, 59, 62, 64], [55, 59, 62, 64, 67, 71])}
LOOP, CALM = ['Bm', 'G', 'D', 'A'], ['G', 'D', 'Em', 'G', 'A']
chords = [c for n, _, k in FORM for c in (CALM if n == 'calm' else ['G', 'A'] if n == 'rise' else LOOP[-k:])]

# ---------- instruments ----------
def kick():
    t = tm(.40); f = 47 + 115*np.exp(-t/.020) + 38*np.exp(-t/.085); y = np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t/.15)*np.minimum(1, t/.0012)
    return (np.tanh(1.7*y)/np.tanh(1.7) + .10*hp(noise(len(t)), 2500)*np.exp(-t/.0035))*smooth((.40-t)/.05)
def clap():
    t = tm(.32); e = sum(np.where(t >= d, np.exp(-(t-d)/.0045), 0) for d in (0, .011, .021)) + np.where(t >= .030, .75*np.exp(-(t-.030)/.062), 0)
    c = noise(len(t)); return np.stack([bp(.8*c + .6*noise(len(t)), 850, 5200)*e for _ in 'LR'])*smooth((.32-t)/.05)
def hat(tau, lo=7500):
    t = tm(min(.45, tau*7)); mt = sum(np.sign(np.sin(2*np.pi*f*t + rng.uniform(0, 6))) for f in (3127, 4211, 5333, 6047, 7411, 8963))/6
    return hp(.75*noise(len(t)) + .5*mt, lo, 4)*np.exp(-t/tau)*np.minimum(1, t/.0006)*smooth((t[-1]-t)/.01)
def shaker(): t = tm(.11); return bp(noise(len(t)), 4800, 11000)*smooth(t/.014)*np.exp(-np.maximum(0, t-.014)/.022)
def drum(f0, tau=.16):                                       # hand drum: falling tone and a soft skin slap
    t = tm(tau*5); f = f0*(1 + .55*np.exp(-t/.030)); ph = 2*np.pi*np.cumsum(f)/SR
    return (np.sin(ph) + .28*np.sin(1.59*ph)*np.exp(-t/.05))*np.exp(-t/tau)*np.minimum(1, t/.0015) + .22*bp(noise(len(t)), 700, 4200)*np.exp(-t/.010)
def crash(tau=1.0):
    t = tm(tau*4.2); return np.stack([hp(noise(len(t)), 3600, 2)*(.35*np.exp(-t/.05) + .65*np.exp(-t/tau)) for _ in 'LR'])*np.minimum(1, t/.002)*smooth((t[-1]-t)/.3)
def pluck(m, bright=1.0, t60=None):                          # plucked string: a noise burst circulating in a tuned, damped loop
    f = float(hz(m)); P = SR/f - .5; n0 = int(P - .35); d = P - n0; a = (1-d)/(1+d); t60 = t60 or float(np.interp(m, [50, 86], [2.6, 1.1])); g = 10**(-3/(f*t60))
    ex = lp(noise(int(SR/f)), min(15000, 2600*bright + 5*f), 1); k = max(1, int(len(ex)*.19)); ex = ex - .85*np.roll(ex, k); x = np.zeros(int(min(1.9, t60*1.1)*SR)); x[:len(ex)] = ex
    A = np.zeros(n0+3); A[0] = 1; A[1] = a; A[n0] -= g*.5*a; A[n0+1] -= g*.5*(1+a); A[n0+2] -= g*.5
    y = lfilter([1, a], A, x); y = peak(peak(peak(hp(y, 110), 190, 3, 1.1), 430, 2.5, 1.2), 2900, 3, .9); t = np.arange(len(y))/SR
    return y*smooth((t[-1]-t)/.12)/np.sqrt(np.mean(y[:int(.25*SR)]**2) + 1e-12)*.12
def string(m, v):                                            # double course: two strings a few cents apart, left and right
    key = (round(m*100), round(v*4))
    if key not in string.c: string.c[key] = [np.stack([a[:n], b[:n]]) for a, b in [(pluck(m-.035, .55+.75*v), pluck(m+.035, .55+.75*v)) for _ in range(2)] for n in [min(len(a), len(b))]]
    return string.c[key][rng.integers(2)]
string.c = {}
def saw(f, n, p0):
    dt = f/SR; p = (p0 + dt*np.arange(n)) % 1.0; y = 2*p-1; m = p < dt; x = p[m]/dt; y[m] -= x+x-x*x-1; m = p > 1-dt; x = (p[m]-1)/dt; y[m] -= x*x+x+x+1; return y
def pad(notes, sec):
    t = tm(sec); out = np.zeros((2, len(t)))
    for m, g in [(m, 1) for m in notes] + [(m+12, .33) for m in notes[-2:]]:
        for c in (-13, -8, -3, 3, 8, 13):
            for ch in (0, 1): out[ch] += g*saw(float(hz(m + (c + rng.uniform(-1.5, 1.5))/100)), len(t), rng.uniform())
    return out/24
def bassnote(m, sec):
    t = tm(sec + .04); ph = 2*np.pi*float(hz(m))*t; y = np.sin(ph) + .50*np.sin(2*ph)*(.35+.65*np.exp(-t/.22)) + .26*np.sin(3*ph)*(.25+.75*np.exp(-t/.16)) + .14*np.sin(4*ph)*np.exp(-t/.12)
    return np.tanh(1.25*y)*(.72+.28*np.exp(-t/.10))*np.minimum(1, t/.006)*smooth((sec+.04-t)/.045)
def flute(notes, breath=1.0):                                # notes: (time, length, pitch, loudness, ornament)
    notes = sorted(notes); pit = np.full(M, notes[0][2], np.float64); env = np.zeros(M); dep = np.zeros(M); chf = np.zeros(M)
    for k, (t, d, m, v, o) in enumerate(notes):
        i = int(t*SR); e = int(notes[k+1][0]*SR) if k+1 < len(notes) else M; pit[i:e] = m
        if o == 's': pit[i:i+int(.050*SR)] = m-1.3           # slide up into the note
        if o == 'g': pit[i:i+int(.055*SR)] = m+2             # quick note from above
        leg = k > 0 and t - (notes[k-1][0]+notes[k-1][1]) < .03; n = int((d+.30)*SR); u = np.arange(n)/SR
        ev = v*(np.maximum(.62, smooth(u/.045)) if leg else smooth(u/.075))*(.86+.14*np.sin(np.pi*np.clip(u/max(d, .3), 0, 1)))*np.where(u < d, 1, np.exp(-(u-d)/.055)); n = min(n, M-i); env[i:i+n] = np.maximum(env[i:i+n], ev[:n])
        if d > .42: q = min(int(d*SR), M-i); dep[i:i+q] = .17*smooth((np.arange(q)/SR-.20)/.40)
        c = tm(.09); q = min(len(c), M-i); chf[i:i+q] += (v*(.35 if leg else 1)*np.exp(-c/.020)*np.minimum(1, c/.004))[:q]
    def ease(x, tau, times=1):
        a = np.exp(-1/(tau*SR)); b, A = [1-a], [1, -a]
        for _ in range(times): x = lfilter(b, A, x, zi=lfilter_zi(b, A)*x[0])[0]
        return x
    pit, env, dep = ease(pit, .011, 2), ease(env, .006), ease(dep, .03); tt = np.arange(M)/SR
    vib = np.sin(2*np.pi*np.cumsum(5.25 + .35*np.sin(2*np.pi*.31*tt+1))/SR); f = hz(pit + dep*vib); ph = 2*np.pi*np.cumsum(f)/SR; e2 = np.sqrt(np.clip(env, 0, 1.2))
    y = sum(a*np.sin(h*ph + p)*env*e2**(.45*(h-1)) for h, a, p in ((1, 1, 0), (2, .40, .6), (3, .19, 1.1), (4, .075, .2), (5, .035, 2), (6, .016, 1)))
    y *= 1 + .9*dep*np.sin(2*np.pi*5.25*tt)*.25; air = bp(noise(M), 1500, 7500)
    return hp(y + breath*air*(.045*env*(1+.5*lp(noise(M), 9, 1)*20) + .10*chf), 260)

# ---------- arrangement ----------
#          bars        kick clap  hat  shaker bass  pad-brightness  strings  busy
A, B, C_, UP_, FIN = (.88, 0, 0, .60, 'long', .56, 1.45, 0), (1, .85, .55, .75, 'push', .58, 1.15, 0), (1, 1, .85, 1, 'push', .62, .92, 1), (1, .9, .8, 1, 'push', .72, .95, 1), (1, 1, 1, 1, 'push', .90, 1.0, 1)
CALM1 = [(0, 0, 0, .35, 'soft', .30, .85, 0)]*4 + [(0, 0, 0, .6, 'soft', .55, .90, 1)]; CALM2 = [(.5, 0, 0, .40, 'soft', .32, .55, 0)]*4 + [(0, 0, 0, .6, 'soft', .55, .80, 1)]      # flute calm, strings calm; the fifth bar leads out
plan = [x for n, b, k in FORM for x in ((CALM1, CALM2)[CALMS.index(b) % 2] if n == 'calm' else [dict(A=A, B=B, C=C_, rise=UP_, final=FIN).get(n) or (1, 1, 1, 1, 'push', .75 if b in AFTER[:1] else .82, .95, 1)]*k)]
BUILD = {b+4 for b in CALMS} | {b+1 for b in RISE} | {BARS-1}      # bars that lead into a big moment
kicks = []; K = kick(); CL = [clap() for _ in range(3)]; HC = [hat(.016) for _ in range(6)]; HO = [hat(.075, 7000) for _ in range(3)]; SH = [shaker() for _ in range(8)]
hum = lambda s=.003: rng.normal(0, s)
for b, (k, c, h, s, bs, br, st, busy) in enumerate(plan):
    root, tones, arp = CH[chords[b]]; last = b in BUILD
    for q in range(4):                                       # kick on every beat (every other one in the calm part), with a breath before big moments
        if k and not (last and q >= 2) and not (k < .6 and q % 2): kicks.append((at(b, 4*q), k)); add('kick', K, at(b, 4*q), k)
    if c:
        for q in (1, 3):
            if not (last and q == 3): add('drums', CL[rng.integers(3)], at(b, 4*q), .55*c)
    for i in range(16):
        if last and i >= 12: break
        if s: add('hats', SH[rng.integers(8)], at(b, i)+hum(.002), s*(.95, .34, .62, .42)[i % 4]*rng.uniform(.85, 1.1)*.55, .35)
        if h and i % 4 == 2: add('hats', HO[rng.integers(3)], at(b, i), h*.42, -.15)
        if h and i % 2 == 0 and i % 4 != 2 or (busy and h and i in (7, 13)): add('hats', HC[rng.integers(6)], at(b, i)+hum(.0015), h*.40*rng.uniform(.8, 1.1), -.30)
    if bs == 'push':
        for i, l in ((0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)):
            if not (last and i >= 11): add('bass', bassnote(root + (12 if busy and i == 14 else 0), l*BAR/16*.92), at(b, i), (1, .82, .8, .95, .82, .75)[(0, 3, 6, 8, 11, 14).index(i)])
    else: add('bass', bassnote(root, BAR*(.72 if last else .97)), at(b), .9 if bs == 'long' else .62)
    order = [0, 2, 3, 4, 5, 4, 3, 2] if b % 2 == 0 else [0, 2, 4, 3, 5, 3, 4, 2]; acc = [1, .55, .62, .9, .55, .62, .95, .58]      # picked strings
    for i in range(8):
        if last and i == 7: break
        add('arp', string(arp[order[i]], acc[i]), at(b, 2*i)+hum(), st*acc[i])
        if busy and i in (1, 4, 6): add('arp', string(arp[order[(i+3) % 8]]+12*(b % 4 == 3), .45), at(b, 2*i+1)+hum(), st*.42)
    v = pad.c[chords[b]] if chords[b] in getattr(pad, 'c', {}) else pad(tones, BAR+.55); pad.c = {**getattr(pad, 'c', {}), chords[b]: v}
    t = np.arange(v.shape[1])/SR; add('pad', v*smooth(t/.10)*smooth((BAR+.50-t)/.48), at(b)-.03)

# melodies: (sixteenth, length, note, ornament) per bar
E5, D5, B4, A4, Cs5, Fs5, G5, A5, B5, Cs6, D6 = 76, 74, 71, 69, 73, 78, 79, 81, 83, 85, 86
M0 = [[(8, 8, Fs5, 's')], [(0, 4, E5, ''), (4, 11, D5, '')], [(8, 4, A4, ''), (12, 4, B4, '')], [(0, 4, B4, ''), (4, 8, Cs5, ''), (12, 2, D5, ''), (14, 2, E5, '')]]
M1 = [[(0, 6, Fs5, 's'), (6, 2, E5, ''), (8, 4, D5, 'g'), (12, 4, B4, '')], [(0, 6, D5, ''), (6, 2, E5, ''), (8, 7, Fs5, 'g')], [(0, 6, A5, 's'), (6, 2, Fs5, ''), (8, 4, E5, 'g'), (12, 4, D5, '')], [(0, 11, E5, ''), (12, 2, Cs5, ''), (14, 2, D5, '')]]
M2 = [[(0, 6, Fs5, 's'), (6, 2, A5, ''), (8, 4, B5, 'g'), (12, 4, A5, '')], [(0, 6, B5, 's'), (6, 2, A5, ''), (8, 7, Fs5, 'g')], [(0, 6, A5, ''), (6, 2, B5, ''), (8, 4, D6, 's'), (12, 4, B5, '')], [(0, 6, A5, 'g'), (6, 2, Fs5, ''), (8, 7, E5, 'g')]]
M3 = [[(0, 8, B4, 's'), (8, 8, D5, '')], [(0, 8, A4, ''), (8, 4, D5, ''), (12, 4, E5, '')], [(0, 6, G5, 's'), (6, 2, Fs5, ''), (8, 8, E5, 'g')], [(0, 8, D5, ''), (8, 4, E5, ''), (12, 4, Fs5, '')], [(0, 13, E5, 'g')]]
M4 = [[(0, 2, B4), (2, 2, D5), (4, 4, E5), (8, 2, D5), (10, 2, B4), (12, 4, D5)], [(0, 2, A4), (2, 2, D5), (4, 4, Fs5), (8, 2, E5), (10, 2, D5), (12, 4, E5)], [(0, 2, G5), (2, 2, Fs5), (4, 4, E5), (8, 2, D5), (10, 2, E5), (12, 4, B4)], [(0, 2, D5), (2, 2, E5), (4, 4, Fs5), (8, 2, A5), (10, 2, Fs5), (12, 4, E5)], [(0, 4, E5), (4, 4, Fs5), (8, 5, E5)]]
UP = [[(0, 4, B5, 's'), (4, 4, A5, ''), (8, 4, B5, ''), (12, 4, D6, '')], [(0, 6, Cs6, ''), (6, 2, B5, ''), (8, 5, A5, 'g')]]
line = lambda bar, mel, v: [(at(bar+i, s), l*BAR/16, m, v, o) for i, x in enumerate(mel) for s, l, m, o in x]
END = at(BARS)
lead = [x for n, b, k in FORM for x in ({'B': lambda: line(b, M0, .72), 'C': lambda: line(b, M1, .88), 'rise': lambda: line(b, UP, .95), 'final': lambda: line(b, M1, 1.0)}.get(n, lambda: [])())]
lead += [x for b, n in FULL for x in line(b, M2 if n == 'F2' else M1, .95 if n == 'F1' or b in AFTER[:1] else 1.0)] + [(END, 1.50, Fs5, .92, 's'), (END+1.50, .52, E5, .80, ''), (END+2.02, 2.1, D5, .74, 'g')]
lead += [(.34, .50, B4, .62, 's'), (.84, .50, D5, .66, ''), (1.34, 1.16, E5, .78, 'g')]            # opening call
for i, b in enumerate(CALMS): lead += line(b, M3, .74) if i % 2 == 0 else [(at(b+2, 8), BAR*.97, D5, .42, 's'), (at(b+3, 8), BAR*.48, E5, .50, ''), (at(b+4), BAR*.80, E5, .66, '')]
def below(m, chord): c = [x+12*o for x in CH[chord][1] for o in range(-1, 3)]; return max(x for x in c if m-9 <= x <= m-3)
def harmony(notes): return [(t, d, below(m, chords[min(BARS-1, int((t-T0+.01)/BAR))]), v*.9, '') for t, d, m, v, _ in notes]
bus['flute'][:] = (flute(lead)*.5).astype(np.float32); second = harmony([x for b, n in FULL for x in (line(b+2, M2[2:], .9) if b in AFTER[:1] and n == 'F2' else line(b, M2 if n == 'F2' else M1, .95 if n == 'F1' else 1))] + [x for b in RISE for x in line(b, UP, .95)] + line(FINAL, M1, 1)); bus['harm'][:] = (flute(second, .7)*.5).astype(np.float32)
HOOK = [[(0, Fs5), (3, E5), (6, D5), (8, B4), (11, D5), (14, E5)], [(0, D5), (3, B4), (6, D5), (8, E5), (11, D5), (14, B4)], [(0, Fs5), (3, E5), (6, D5), (8, A4), (11, D5), (14, E5)], [(0, E5), (3, Cs5), (6, A4), (8, B4), (11, Cs5), (14, E5)]]
for n, b0, k in FORM:                                         # plucked hook over the first trips
    for b in range(b0, b0+k) if n in 'AB' else []:
        for s, m in HOOK[(b-b0-k) % 4]: add('pluck', string(m, .9), at(b, s)+hum(), (1.0 if s in (0, 6, 14) else .82)*(1.9 if n == 'A' else 1.15))
for b0 in CALMS[1::2]:                                        # in every second calm part the strings take the tune
    for i, x in enumerate(M4):
        for s, l, m in x: add('pluck', string(m, .95), at(b0+i, s)+hum(), 1.75)
for b0, mel in [(b, M1) for b in starts('C')] + [(b, M2 if n == 'F2' else M1) for b, n in FULL] + [(FINAL, M1)]:   # and double the flute an octave lower in the full parts
    for i, x in enumerate(mel):
        for s, l, m, _ in x: add('pluck', string(m-12, .7), at(b0+i, s)+hum(), .55)

# opening and closing
for t0, ch, sec in ((0, 'G', 1.40), (1.35, 'A', 1.42)):
    v = pad(CH[ch][1], sec+.4); t = np.arange(v.shape[1])/SR; add('pad', v*smooth(t/(.12 if t0 == 0 else .2))*smooth((sec+.35-t)/.4), t0, .9)
for t, m, v in ((.06, 55, .9), (.09, 62, .8), (.12, 66, .8), (.15, 71, .85), (.86, 69, .55), (1.18, 66, .5), (1.35, 57, .8), (1.38, 64, .7), (1.41, 69, .75), (1.69, 71, .6), (1.94, 73, .65), (2.19, 76, .7), (2.45, 78, .75)): add('arp', string(m, v), t, v)
v = pad([50, 57, 62, 64, 66, 69], TAIL); t = np.arange(v.shape[1])/SR; add('pad', v*smooth(t/.05)*np.exp(-np.maximum(0, t-1.2)/2.4), END-.02, 1.05)
for m, g in ((38, 1.0), (26, .5)): v = bassnote(m, 4.4); t = np.arange(len(v))/SR; add('bass', v*np.exp(-t/1.7)*smooth((4.3-t)/2.6), END, g)
for i, m in enumerate((50, 57, 62, 66, 69, 74)): add('arp', string(m, .95), END+.018*i, 1.0)
for i, m in enumerate((78, 74, 69, 76, 74, 69, 66, 74)): add('arp', string(m, .6), END+BAR/8*(i*1.35+2), .62*.88**i)
C = crash(); I = tm(1.6); boom = np.sin(2*np.pi*np.cumsum(38+42*np.exp(-I/.10))/SR)*np.exp(-I/.42)*np.minimum(1, I/.002)
HITS = {0: .75, **{b: .45 for b in starts('C')}, **{b: .5 for b, _ in FULL}, FINAL: .85, **{b: .95 if i == 0 else 1.0 for i, b in enumerate(AFTER)}, BARS: 1.1}
for b, g in sorted(HITS.items()): add('fx', C, at(b), .30*g); add('kick', boom, at(b), .42*g)
def swell(sec, g, t1):                                        # rising noise that stops dead on the downbeat
    t = tm(sec); u = t/sec; fc = np.geomspace(350, 9500, 9); out = np.zeros((2, len(t)))
    for ch in (0, 1):
        n = noise(len(t))
        for i, f in enumerate(fc): out[ch] += bp(n, f*.72, min(20000, f*1.38), 1)*np.exp(-.5*((i-u*8.2)/1.35)**2)
    add('fx', out*(np.exp(3.4*(u-1))-np.exp(-3.4))*np.minimum(1, (sec-t)/.012), t1-sec, g)
RISES = {0: (2.4, .30), **{b: (1.0, .18) for b in starts('C')}, FINAL: (1.5*BAR, .40), **{b: (2*BAR, .42 if i == 0 else .45) for i, b in enumerate(AFTER)}, BARS: (2*BAR, .42)}
for b, (sec, g) in sorted(RISES.items()): swell(sec, g, at(b))
RC = C[:, ::-1][:, -int(1.3*SR):]*np.linspace(0, 1, int(1.3*SR))**2
for b in sorted({0, *AFTER, FINAL, BARS}): add('fx', RC, at(b)-1.3, .26)
def roll(b, g):                                              # hand-drum roll that speeds up into the next bar
    steps = [0, 4, 8, 10, 12, 13, 14] if b != BARS-1 else [8, 10, 11, 12, 13, 14]
    for j, s in enumerate(steps): add('drums', drum((98, 110, 98, 123, 147, 165, 196)[j], .13), at(b, s), g*(.45+.55*j/len(steps)), (-.25, .25)[j % 2])
for b, g in [(b+4, .85) for b in CALMS] + [(b+1, .8) for b in RISE] + [(BARS-1, .75)]: roll(b, g)
for b in [b+k-1 for n, b, k in FORM if n in ('A', 'B', 'C', 'F1', 'F2')]:                              # short fills at the end of a phrase
    for j, s in enumerate((11, 13, 14, 15)): add('drums', drum((147, 123, 147, 98)[j], .12), at(b, s)+hum(.002), (.40, .45, .5, .6)[j], (-.3, .3, -.2, .2)[j])
for b in [b+i for b in CALMS for i in range(4)] + [b for b in range(min(3, FINAL))]:   # light hand drum under the calm parts
    for s, f, g in ((0, 82, .75), (3, 165, .32), (6, 147, .42), (8, 98, .55), (11, 165, .30), (14, 147, .42)): add('drums', drum(f, .15), at(b, s)+hum(.003), g*.62, .12 if f > 120 else 0)

# ---------- mix ----------
KB = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, .73248077421585]); KH = ([1, -2, 1], [1, -1.99004745483398, .99007225036621])
def loud(x, gate=True):                                       # loudness in LUFS (ITU-R BS.1770)
    y = lfilter(*KH, lfilter(*KB, x.astype(np.float64), axis=1), axis=1); p = uniform_filter1d((y**2).sum(0), int(.4*SR))[int(.2*SR)::int(.1*SR)]
    p = p[p > 10**((-70+.691)/10)]
    if gate and len(p): p = p[p > p.mean()*.1]
    return -.691 + 10*np.log10(p.mean()) if len(p) else -99
duck = np.ones(M)                                             # everything breathes with the kick
for t, k in kicks: i = int(t*SR); u = tm(.34); s = 1 - k*np.where(u < .004, u/.004, 1)*(1-smooth(u/.30)); duck[i:i+len(u)] = np.minimum(duck[i:i+len(u)], s)
D = lambda x, a: x*(1-a+a*duck)
br = np.interp(np.arange(M)/SR, [0, 2.6] + [at(b)+.5*BAR for b in range(BARS)] + [END, END+1, LEN+4], [.25, .42] + [p[5] for p in plan] + [.95, .8, .25]); br = uniform_filter1d(br, int(.6*SR))
pd = bus['pad'].astype(np.float64); dark, mid, bri = lp(pd, 520), lp(pd, 1700), lp(pd, 6500); w = np.clip(br*2, 0, 1), np.clip(br*2-1, 0, 1); bus['pad'] = hp(dark*(1-w[0]) + mid*w[0]*(1-w[1]) + bri*w[0]*w[1], 170)
bus['arp'], bus['pluck'] = hp(bus['arp'], 150), hp(bus['pluck'], 170); bus['bass'] = lp(hp(bus['bass'], 32), 2200, 1)
LV = dict(kick=-18.0, drums=-22.5, hats=-29.5, bass=-20.0, pad=-22.5, arp=-20.5, pluck=-22.0, flute=-18.8, harm=-25.5, fx=-25.5)      # how loud each part is while it plays
for k in bus: bus[k] = np.asarray(bus[k], np.float64)*10**((LV[k]-loud(bus[k]))/20)
def ir(rt, bands, pre):                                       # smooth stereo reverb tail, highs fading first
    t = tm(rt*1.15); out = np.zeros((2, len(t)))
    for ch in (0, 1):
        n = noise(len(t))
        for lo, hi, k in bands: out[ch] += (bp(n, lo, hi, 1) if lo else lp(n, hi, 1))*np.exp(-6.9*t/(rt*k))
    out *= np.minimum(1, t/.006); out = np.concatenate([np.zeros((2, int(pre*SR))), out], 1); return out/np.sqrt((out**2).sum()/2)
hall = ir(2.5, [(180, 700, 1), (700, 2500, .92), (2500, 6000, .62), (6000, 12000, .36)], .024); room = ir(.55, [(200, 1500, 1), (1500, 7000, .8)], .008)
def echo(x, g=.36, n=6, d=3*BAR/16):                          # ping-pong delay, three sixteenths apart
    o = np.zeros_like(x); m = x.mean(0)
    for i in range(1, n): k = int(i*d*SR); o[i % 2, k:] += m[:-k]*g**i; o[1-i % 2, k:] += .25*m[:-k]*g**i
    return lp(hp(o, 350), 5200)
sidechained = dict(kick=bus['kick'], drums=bus['drums'], hats=bus['hats'], bass=D(bus['bass'], .72), pad=D(bus['pad'], .55), arp=D(bus['arp'], .22), pluck=D(bus['pluck'], .15), flute=bus['flute'], harm=bus['harm'], fx=D(bus['fx'], .2))
fe, ae, pe = echo(bus['flute']), echo(bus['arp'], .30, 5), echo(bus['pluck'], .34, 5)
send = .30*bus['flute'] + .30*bus['harm'] + .20*bus['arp'] + .24*bus['pluck'] + .16*bus['pad'] + .10*bus['drums'] + .16*bus['fx'] + .25*fe + .12*ae
wet = np.stack([fftconvolve(hp(send[c], 220), hall[c])[:M] for c in (0, 1)]); rm = np.stack([fftconvolve(bus['drums'][c]*.35 + bus['hats'][c]*.12, room[c])[:M] for c in (0, 1)])
parts = {**sidechained, 'echo': .62*fe + .45*ae + .5*pe, 'reverb': D(wet, .25), 'room': rm}
ride = [(0, .5), (T0-.05, .5), (T0, 0)]; lev = 0               # loudness over time, in dB
for n, b, k in FORM:
    new = 1.1 if n == 'final' else (.8 if b in AFTER[:1] else .9) if n in ('F1', 'F2', 'rise') else 0
    if n == 'calm': ride += [(at(b)-.05, lev), (at(b)+.1, -3.6), (at(b+4), -3.6 if CALMS.index(b) % 2 == 0 else -3.4), (at(b+5)-.3, -1.6)]
    elif n == 'rise': ride += [(at(b), .9), (at(b+1), .3), (at(b+2)-.2, -.6)]
    else: ride += [(at(b), new)]; lev = .5 if new == .8 else new
ride += [(END-.2, .6), (END, .6), (LEN, .6)]
mix = sum(parts.values())[:, :N]; mix = hp(mix, 27)*10**(np.interp(np.arange(N)/SR, *zip(*ride))/20)      # calm parts sit back so the big trips can open up
env = np.sqrt(uniform_filter1d((mix**2).mean(0), int(.06*SR)) + 1e-12); th = 10**(-19/20); g = np.where(env > th, (env/th)**(1/1.8-1), 1); mix *= uniform_filter1d(g, int(.05*SR))        # gentle glue
fade = smooth(np.arange(N)/SR/.02)*smooth((LEN-.03-np.arange(N)/SR)/2.1); mix *= fade
def limit(x, ceil):                                           # look-ahead limiter that also catches peaks between samples
    up = np.abs(resample_poly(x, 4, 1, axis=1)).max(0)[:4*N].reshape(-1, 4).max(1); g = np.minimum(1, ceil/np.maximum(up, 1e-9)); w = int(.004*SR); g = minimum_filter1d(g, 2*w+1); return x*uniform_filter1d(uniform_filter1d(g, w), w)
raw, G = mix, 10**((-14-loud(mix))/20)
for _ in range(3):                                            # find the level that lands on -14 LUFS with peaks below -1.6 dBTP; always starting from the untouched mix
    mix = limit(np.tanh(raw*G*.8)/.8, 10**(-1.6/20)); G *= 10**((-14-loud(mix))/20)
print('   %d bars at %.0f beats per minute%s; loudness %.1f LUFS, peak %.1f dB, %.2f s' % (BARS, 240/BAR, ', calm parts from bar '+', '.join(map(str, CALMS)) if CALMS else '', loud(mix), 20*np.log10(np.abs(mix).max()), mix.shape[1]/SR))
wavfile.write(sys.argv[1], SR, (np.clip(mix.T, -1, 1)*32767 + rng.uniform(-.5, .5, mix.T.shape) + rng.uniform(-.5, .5, mix.T.shape)).round().clip(-32768, 32767).astype(np.int16))
