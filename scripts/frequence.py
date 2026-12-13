"""Fréquence du réseau (Europe continentale synchrone), mesure à la seconde du Fraunhofer ISE à Fribourg (Energy-Charts, CC BY 4.0).
Usage : frequence.py sortie.json [span_s=1200] [essais=4]
Écrit {"src", "t0": seconde du 1er point, "f": [écart à 50 Hz en mHz, ou null], "gen"}.
Source principale : fichier horaire du graphique Energy-Charts (retard ~15 s) ; secours : api.energy-charts.info (retard de quelques minutes)."""
import json, sys, time, urllib.request
out = sys.argv[1]
span = int(sys.argv[2]) if len(sys.argv) > 2 else 1200
tries = int(sys.argv[3]) if len(sys.argv) > 3 else 4
now = int(time.time())
UA = {'User-Agent': 'france-energy-relay (+https://7shwy.github.io/france_energy/)'}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.load(r)

def chart():
    pts = {}
    for h in (1, 0, -1):
        name = time.strftime('day_%Y_%m_%d_%H.json', time.gmtime(now + h * 3600))
        try:
            s = get('https://www.energy-charts.info/charts/frequency/data/de/' + name)[0]
        except Exception:
            continue
        for x, f in zip(s.get('xAxisValues') or [], s.get('data') or []):
            if f is not None:
                pts[int(x // 1000)] = f
    return pts

def api():
    d = get(f'https://api.energy-charts.info/frequency?region=DE-Freiburg&start={now-span}&end={now}')
    return {t: f for t, f in zip(d.get('unix_seconds') or [], d.get('data') or []) if f is not None}

pts = {}
for i in range(tries):
    for fn in (chart, api):
        try:
            p = fn()
        except Exception as e:
            print(fn.__name__, e); p = {}
        if p and (not pts or max(p) > max(pts)):
            pts = p
        if pts and now - max(pts) < 120:
            break
    if pts:
        break
    time.sleep(2 * (i + 1))
pts = {t: f for t, f in pts.items() if t > now - span}
if not pts:
    print('aucune valeur'); sys.exit(1)
t0, t1 = min(pts), max(pts)
f = [round((pts[t] - 50) * 1000, 1) if t in pts else None for t in range(t0, t1 + 1)]
json.dump({'src': 'Fraunhofer ISE · Energy-Charts (Fribourg, DE)', 't0': t0, 'f': f, 'gen': now}, open(out, 'w'), separators=(',', ':'))
print('fréquence', len(f), 'points, dernier', time.strftime('%H:%M:%S', time.gmtime(t1)), 'UTC', round(50 + f[-1] / 1000, 4), 'Hz, retard', now - t1, 's')
