"""Réseau de transport (lignes 400 kV et 225 kV, postes) en France métropolitaine,
d'après OpenStreetMap (Overpass), simplifié pour la carte -> data/reseau.json.
ODRÉ ne diffuse pas le tracé géographique des lignes RTE."""
import json, math, sys, time, urllib.parse, urllib.request

OVERPASS = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter']
BB = (-5.3, 41.3, 9.7, 51.2)
Q_LINES = '[out:json][timeout:900];area["ISO3166-1"="FR"][admin_level=2]->.fr;(way["power"~"^(line|cable)$"]["voltage"~"(^|;)(400000|225000)(;|$)"](area.fr););out geom qt;'
Q_SUBS = '[out:json][timeout:600];area["ISO3166-1"="FR"][admin_level=2]->.fr;(nwr["power"="substation"]["voltage"~"(^|;)(400000|225000)(;|$)"](area.fr););out center tags qt;'

def overpass(q):
    for k in range(6):
        url = OVERPASS[k % len(OVERPASS)]
        try:
            req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(), headers={'User-Agent': 'france-energy-map/1.0'})
            with urllib.request.urlopen(req, timeout=1200) as r:
                return json.load(r)
        except Exception as e:
            print('overpass', url, e, file=sys.stderr)
            time.sleep(30 * (k + 1))
    raise SystemExit('Overpass indisponible')

def dp(pts, eps):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True; st = [(0, len(pts) - 1)]
    while st:
        a, b = st.pop(); (x1, y1), (x2, y2) = pts[a], pts[b]; L = math.hypot(x2 - x1, y2 - y1) or 1e-12
        i, dm = 0, 0
        for j in range(a + 1, b):
            x, y = pts[j]; d = abs((y2 - y1) * (x - x1) - (x2 - x1) * (y - y1)) / L
            if d > dm: i, dm = j, d
        if dm > eps:
            keep[i] = True; st += [(a, i), (i, b)]
    return [p for p, k in zip(pts, keep) if k]

inbb = lambda x, y: BB[0] < x < BB[2] and BB[1] < y < BB[3]
def kv(tags):
    v = [int(x) for x in str(tags.get('voltage', '')).replace(' ', '').split(';') if x.isdigit()]
    return 400 if 400000 in v else 225 if 225000 in v else None

MINLEN = 0.02  # ~1,5 à 2 km
SEEN = set()

def seglen(s):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(s, s[1:]))

def main(out):
    L = {'400': [], '225': []}
    for el in overpass(Q_LINES).get('elements', []):
        g = el.get('geometry'); k = kv(el.get('tags', {}))
        if not g or not k: continue
        pts = [(p['lon'], p['lat']) for p in g]
        if not all(inbb(*p) for p in pts): continue
        s = dp(pts, 0.003)
        if seglen(s) < MINLEN: continue  # jeux de barres et raccords internes aux postes
        f = [c for p in s for c in (round(p[0], 3), round(p[1], 3))]
        key = tuple(f) if f[:2] <= f[-2:] else tuple(c for i in range(len(f) - 2, -1, -2) for c in f[i:i + 2])
        if key in SEEN: continue  # circuits parallèles au même tracé
        SEEN.add(key); L[str(k)].append(f)
    P = []
    for el in overpass(Q_SUBS).get('elements', []):
        c = el.get('center') or ({'lon': el['lon'], 'lat': el['lat']} if 'lon' in el else None); k = kv(el.get('tags', {}))
        if not c or not k or not inbb(c['lon'], c['lat']): continue
        P.append([round(c['lon'], 3), round(c['lat'], 3), k, el.get('tags', {}).get('name', '')])
    data = {'src': '© contributeurs OpenStreetMap (ODbL)', 'l400': L['400'], 'l225': L['225'], 'postes': P}
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f"{len(L['400'])} lignes 400 kV, {len(L['225'])} lignes 225 kV, {len(P)} postes")

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/reseau.json')
