"""Relais : télécharge la production réalisée par groupe publiée par RTE
et écrit data/reacteurs.json (réacteurs nucléaires, 30 dernières heures)."""
import http.cookiejar, io, json, re, sys, time, urllib.request, zipfile
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

BASE = 'https://www.services-rte.com/cms/history/v1/'
PARIS = ZoneInfo('Europe/Paris')
UA = {
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'fr-FR,fr;q=0.9',
    'Referer': 'https://www.services-rte.com/fr/telechargez-les-donnees-publiees-par-rte.html?category=generation&type=actual_generations_per_unit',
}
HOURS = 30

# RTE refuse le téléchargement sans cookie de session (JSESSIONID) : on ouvre d'abord la page
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

def session():
    OPENER.open(urllib.request.Request('https://www.services-rte.com/fr/telechargez-les-donnees-publiees-par-rte.html', headers=UA), timeout=60).read()
    OPENER.open(urllib.request.Request('https://www.services-rte.com/modules/CsrfServlet', headers=UA), timeout=60).read()

def get(url, tries=4):
    for k in range(tries):
        try:
            with OPENER.open(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except Exception as e:
            print(f'essai {k + 1} : {url[:110]} -> {e}', file=sys.stderr)
            if k == tries - 1:
                raise
            time.sleep(10 * (k + 1))
            session()

def year_urls():
    lst = json.loads(get(BASE + 'archiveddata?category_id=generation&type_id=actual_generations_per_unit&sort=date&desc=date'))
    return [x['url'] for x in lst[:2]]  # année en cours, puis précédente

WIND = set()  # groupes des parcs éoliens en mer
NUC = set()  # réacteurs nucléaires

def parse(raw):
    rows = {}
    pmax = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in z.namelist():
            txt = z.read(name).decode('cp1252', errors='replace')
            lines = [l for l in txt.splitlines() if l.strip()]
            if len(lines) < 3:
                continue
            fil = lines[0].split('\t'); nm = lines[1].split('\t')
            idx = [i for i, f in enumerate(fil) if i > 0 and f.strip()]
            for i in idx:
                if 'olien en mer' in fil[i].lower():
                    WIND.add(nm[i].strip())
                elif 'nucl' in fil[i].lower():
                    NUC.add(nm[i].strip())
            for l in lines[2:]:
                c = l.split('\t')
                m = re.match(r'(\d+)/(\d+)/(\d+) (\d+):', c[0])
                if not m:
                    continue
                d, mo, y, h = map(int, m.groups())
                vals = {}
                for i in idx:
                    s = c[i].strip() if i < len(c) else ''
                    try:
                        vals[nm[i].strip()] = float(s)
                    except ValueError:
                        pass
                for k, v in vals.items():
                    pmax[k] = max(pmax.get(k, 0), v)
                if not vals:
                    continue
                t = datetime(y, mo, d, h, tzinfo=PARIS)
                # heure d'été/hiver : les deux heures 02:00 du changement d'heure tombent sur la même clé, la dernière gagne
                rows[int(t.timestamp() * 1000)] = vals
    return rows, pmax

FXC = [('IFA2', 'IFA2'), ('IFA', 'IFA'), ('ES', 'ES'), ('DE', 'DE'), ('BE', 'BE'), ('SUI', 'CH'), ('IT', 'IT')]
FXORDER = ['ES', 'IT', 'CH', 'DE', 'BE', 'IFA', 'IFA2']

def flux():
    """Flux physiques par interconnexion (pas 15 min, heure de Paris). Positif = import vers la France."""
    lst = json.loads(get(BASE + 'archiveddata?category_id=exchange&type_id=physical_flow&sort=date&desc=date'))
    rows = {}
    for x in lst[:2]:
        with zipfile.ZipFile(io.BytesIO(get(x['url']))) as z:
            for name in z.namelist():
                txt = z.read(name).decode('cp1252', errors='replace')
                m = re.search(r'Flux physiques de (\d{4})', txt)
                if not m:
                    continue
                year = int(m.group(1))
                lines = txt.splitlines()
                hi = next(i for i, l in enumerate(lines) if l.startswith('Date\t'))
                head = lines[hi].split('\t')
                cols = []
                for j, h in enumerate(head[2:], 2):
                    code = next(c for k, c in FXC if k in h)
                    cols.append((j, code, 1 if h.strip().endswith('-FR') else -1))
                for l in lines[hi + 1:]:
                    c = l.split('\t')
                    mm = re.match(r'(\d\d)/(\d\d)$', c[0].strip())
                    if not mm or len(c) < 3:
                        continue
                    hh, mi = map(int, c[1].split(':'))
                    vals = {}
                    for j, code, sg in cols:
                        s_ = c[j].strip() if j < len(c) else ''
                        try:
                            vals[code] = vals.get(code, 0) + sg * float(s_)
                        except ValueError:
                            pass
                    if vals:
                        t = datetime(year, int(mm.group(2)), int(mm.group(1)), hh, mi, tzinfo=PARIS)
                        rows[int(t.timestamp() * 1000)] = vals
        if len(rows) >= 4 * HOURS:
            break
    ts = sorted(rows)[-4 * HOURS:]
    return {'cols': FXORDER, 't': ts, 'v': [[(round(rows[t][c]) if c in rows[t] else None) for c in FXORDER] for t in ts]}

def main(out):
    session()
    rows, pmax = {}, {}
    for i, u in enumerate(year_urls()):
        r, p = parse(get(u))
        rows.update(r)
        for k, v in p.items():
            pmax[k] = max(pmax.get(k, 0), v)
        if len(rows) >= HOURS:
            break
    if not rows:
        sys.exit('aucune donnée RTE')
    ts = sorted(rows)[-HOURS:]
    recent = {k for t in ts for k in rows[t]}  # seulement les groupes présents sur la période
    names = sorted(recent & NUC)
    wnames = sorted(recent & WIND)
    gnames = sorted(recent - NUC - WIND)
    data = {
        'src': 'RTE · Production réalisée par groupe',
        'generated': datetime.now(PARIS).isoformat(timespec='minutes'),
        'names': names,
        'pmax': [round(pmax.get(n, 0)) for n in names],
        't': ts,
        'v': [[(round(rows[t][n]) if n in rows[t] else None) for n in names] for t in ts],
        'wnames': wnames,
        'wpmax': [round(pmax.get(n, 0)) for n in wnames],
        'wv': [[(round(rows[t][n]) if n in rows[t] else None) for n in wnames] for t in ts],
        'gnames': gnames,
        'gpmax': [round(pmax.get(n, 0)) for n in gnames],
        'gv': [[(round(rows[t][n]) if n in rows[t] else None) for n in gnames] for t in ts],
    }
    try:
        data['fx'] = flux()
        lt = datetime.fromtimestamp(data['fx']['t'][-1] / 1000, PARIS)
        print(f'flux physiques : {len(data["fx"]["t"])} quarts d\'heure, dernier {lt:%d/%m %H:%M}')
    except Exception as e:
        print('flux physiques indisponibles :', e, file=sys.stderr)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    last = datetime.fromtimestamp(ts[-1] / 1000, PARIS)
    print(f'{len(names)} réacteurs, dernière heure {last:%d/%m %H:%M}, {sum(1 for v in data["v"][-1] if v and v > 50)} en production, {len(wnames)} groupes éoliens en mer, {len(gnames)} autres groupes')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/reacteurs.json')
