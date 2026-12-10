#!/usr/bin/env python3
"""Build traffic.json for the TV dashboard from NDW open data (stdlib only).

Sources (opendata.ndw.nu, open licence):
  ndw_msi_shapefiles_latest.zip  - position of every matrix sign (MSI)
  Matrixsignaalinformatie.xml.gz - what every matrix sign shows right now
  actueel_beeld.xml.gz           - current incidents, accidents and closures
"""
import gzip, io, json, math, re, struct, sys, time, urllib.request, zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

BASE = 'https://opendata.ndw.nu/'
OUT = sys.argv[1] if len(sys.argv) > 1 else 'traffic.json'

def get(name):
    req = urllib.request.Request(BASE + name, headers={'User-Agent': 'tv-dashboard/1.0'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # noqa
            if attempt == 2:
                raise
            time.sleep(5)

# Places used to name stretches ("near Vught") and directions ("towards Eindhoven").
TOWNS = [
 ("Amsterdam",52.37,4.90),("Utrecht",52.09,5.12),("Rotterdam",51.92,4.48),("Den Haag",52.07,4.30),("Eindhoven",51.44,5.47),
 ("'s-Hertogenbosch",51.69,5.30),("Nijmegen",51.84,5.85),("Arnhem",51.98,5.91),("Apeldoorn",52.21,5.97),("Tilburg",51.56,5.08),
 ("Breda",51.59,4.78),("Venlo",51.37,6.17),("Maastricht",50.85,5.69),("Weert",51.25,5.71),("Roermond",51.19,5.99),
 ("Helmond",51.48,5.66),("Oss",51.76,5.52),("Veghel",51.62,5.55),("Uden",51.66,5.62),("Son",51.51,5.49),("Best",51.51,5.39),
 ("Boxtel",51.59,5.33),("Vught",51.65,5.29),("Zaltbommel",51.81,5.25),("Culemborg",51.96,5.23),("Vianen",51.99,5.09),
 ("Ewijk",51.87,5.74),("Wijchen",51.81,5.73),("Boxmeer",51.65,5.95),("Cuijk",51.73,5.88),("Valburg",51.91,5.78),
 ("Ede",52.04,5.66),("Veenendaal",52.03,5.56),("Woerden",52.09,4.88),("Gouda",52.01,4.71),("Zwolle",52.51,6.09),
 ("Deventer",52.25,6.16),("Amersfoort",52.16,5.39),("Hilversum",52.22,5.18),("Gorinchem",51.83,4.97),("Dordrecht",51.81,4.67),
 ("Waalwijk",51.69,5.07),("Oosterhout",51.64,4.86),("Bergen op Zoom",51.49,4.29),("Roosendaal",51.53,4.46),("Veldhoven",51.42,5.40),
 ("Valkenswaard",51.35,5.46),("Geldrop",51.42,5.56),("Asten",51.40,5.75),("Oirschot",51.50,5.31),("Moergestel",51.54,5.18),
 ("Rosmalen",51.72,5.36),("Heesch",51.73,5.53),("Grave",51.76,5.74),("Druten",51.89,5.61),("Tiel",51.89,5.43),
 ("Geldermalsen",51.88,5.29),("Leerdam",51.89,5.09),("Nieuwegein",52.03,5.08),("Houten",52.03,5.17),("Breukelen",52.17,5.00),
 ("Abcoude",52.27,4.97),("Zeist",52.09,5.23),("Doorwerth",51.97,5.79),("Velp",51.99,5.98),("Duiven",51.95,6.02),
 ("Zevenaar",51.93,6.07),("Heerlen",50.89,5.98),("Sittard",51.00,5.87),("Echt",51.10,5.87),("Leeuwarden",53.20,5.80),
 ("Groningen",53.22,6.57),("Haarlem",52.38,4.64),("Leiden",52.16,4.49),("Almere",52.37,5.22),("Lelystad",52.52,5.47),
 ("Hengelo",52.27,6.79),("Enschede",52.22,6.89),("Emmen",52.79,6.90),("Assen",52.99,6.56),("Alkmaar",52.63,4.75),
 ("Schiphol",52.31,4.76),("Hoorn",52.64,5.06),("Venray",51.53,5.98),("Nuenen",51.47,5.55),("Deurne",51.46,5.79),
]

def dist(a, b):
    dy = (a[0]-b[0])*111.0; dx = (a[1]-b[1])*111.0*math.cos(math.radians(52))
    return math.hypot(dx, dy)

def near(pt):
    return min(TOWNS, key=lambda t: dist(pt, (t[1], t[2])))[0]

# ---------- 1. sign positions from the shapefile ----------
z = zipfile.ZipFile(io.BytesIO(get('ndw_msi_shapefiles_latest.zip')))
shp_name = [n for n in z.namelist() if n.lower().endswith('.shp')][0]
shp = z.read(shp_name); dbf = z.read(shp_name[:-4] + '.dbf')
nrec, hlen, rlen = struct.unpack('<IHH', dbf[4:12])
fields = []; o = 32
while dbf[o] != 0x0D:
    fields.append((dbf[o:o+11].split(b'\0')[0].decode(), dbf[o+16])); o += 32
pts = []; o = 100
while o < len(shp):
    clen = struct.unpack('>i', shp[o+4:o+8])[0] * 2
    stype = struct.unpack('<i', shp[o+8:o+12])[0]
    if stype == 1:
        x, y = struct.unpack('<2d', shp[o+12:o+28]); pts.append((y, x))
    else:
        pts.append(None)
    o += 8 + clen
signs = {}
for i in range(nrec):
    rec = dbf[hlen + i*rlen + 1: hlen + (i+1)*rlen]; row = {}; p = 0
    for name, ln in fields:
        row[name] = rec[p:p+ln].decode('latin-1').strip(); p += ln
    if i < len(pts) and pts[i] and row.get('uuid'):
        try:
            km = float(row.get('km') or 'nan')
        except ValueError:
            continue
        signs[row['uuid']] = (pts[i][0], pts[i][1], row.get('road', ''), row.get('carriagew0', ''), km)

# ---------- 2. what each sign shows ----------
xml = gzip.decompress(get('Matrixsignaalinformatie.xml.gz')).decode('utf-8')
state = {}  # uuid -> (ts, code, speed, flashing)
for ev in re.finditer(r'<event>(.*?)</event>', xml, re.S):
    e = ev.group(1)
    if '<display>' not in e:
        continue
    sid = re.search(r'<sign_id><uuid>([^<]+)</uuid>', e); ts = re.search(r'<ts_state>([^<]+)</ts_state>', e)
    if not sid:
        continue
    d = re.search(r'<display>(.*?)</display>', e, re.S).group(1)
    fl = 'flashing="true"' in d
    m = re.search(r'<speedlimit[^>]*>(\d+)</speedlimit>', d)
    if m: code, spd = 'speed', int(m.group(1))
    elif 'lane_closed_ahead' in d: code, spd = 'merge', 0
    elif 'lane_closed' in d: code, spd = 'closed', 0
    else: code, spd = 'ok', 0
    k = sid.group(1); t = ts.group(1) if ts else ''
    if k not in state or t >= state[k][0]:
        state[k] = (t, code, spd, fl)

# ---------- 3. one entry per gantry (road, carriageway, km) ----------
# level: 0 normal, 1 slow (90), 2 busy (70 or merge), 3 jam (50 or less / flashing), 4 lane closed, 5 road closed
g = {}
for uid, (lat, lon, road, cw, km) in signs.items():
    if not road or not re.match(r'^[AN]\d+$', road):
        continue
    key = (road, cw, round(km, 1))
    st = state.get(uid, ('', 'ok', 0, False))
    code, spd, fl = st[1], st[2], st[3]
    lv = 0
    if code == 'speed':
        if spd <= 50 or (fl and spd <= 70): lv = 3
        elif spd <= 70: lv = 2
        elif spd <= 90: lv = 1
        if fl and lv < 3: lv = max(lv, 2)
    elif code == 'merge': lv = 2
    elif code == 'closed': lv = 4
    e = g.setdefault(key, {'lat': 0, 'lon': 0, 'n': 0, 'lv': [], 'spd': [], 'fl': False, 'closed': 0})
    e['lat'] += lat; e['lon'] += lon; e['n'] += 1; e['lv'].append(lv)
    if code == 'speed': e['spd'].append(spd)
    if code == 'closed': e['closed'] += 1
    e['fl'] = e['fl'] or fl
roads = {}
for (road, cw, km), e in g.items():
    lv = max(e['lv'])
    if e['closed'] and e['closed'] == e['n'] and e['n'] > 1: lv = 5
    elif lv == 4 and max([l for l in e['lv'] if l != 4] or [0]) >= 3: lv = 4
    roads.setdefault(road + '|' + cw, []).append([km, round(e['lat']/e['n'], 5), round(e['lon']/e['n'], 5), lv, min(e['spd']) if e['spd'] else 0, 1 if e['fl'] else 0])
for k in roads:
    roads[k].sort(key=lambda r: r[0])

# ---------- 4. jams: runs of gantries at level >= 2 ----------
def towards(lst, i, cw):
    # look ~20 km further in the driving direction (R = km increasing)
    step = 1 if cw == 'R' else -1; j = i; start = lst[i][0]
    while 0 <= j + step < len(lst) and abs(lst[j+step][0] - start) < 20:
        j += step
    return near((lst[j][1], lst[j][2]))

jams = []
for k, lst in roads.items():
    road, cw = k.split('|')
    if cw not in ('R', 'L'):
        continue
    order = lst if cw == 'R' else lst[::-1]
    run = []
    def flush():
        if not run:
            return
        if len(run) < 2 and max(r[3] for r in run) < 4:
            return
        a, b = run[0], run[-1]
        lvl = max(r[3] for r in run)
        spds = [r[4] for r in run if r[4]]
        if lvl == 2 and not any(r[5] for r in run) and len(run) < 3:
            return
        idx = lst.index(a)
        jams.append({'road': road, 'cw': cw, 'from': near((a[1], a[2])), 'to': near((b[1], b[2])),
                     'towards': towards(lst, idx, cw), 'km': [a[0], b[0]], 'len': round(abs(b[0]-a[0]), 1),
                     'lv': lvl, 'speed': min(spds) if spds else 0, 'flash': any(r[5] for r in run),
                     'lat': a[1], 'lon': a[2]})
    prev = None
    for r in order:
        if r[3] >= 2 and (prev is None or abs(r[0]-prev[0]) < 2.5):
            run.append(r)
        else:
            flush(); run = [r] if r[3] >= 2 else []
        prev = r
    flush()
jams.sort(key=lambda j: (-j['lv'], -j['len']))

# ---------- 5. incidents ----------
NS = {'sit': 'http://datex2.eu/schema/3/situation', 'com': 'http://datex2.eu/schema/3/common', 'loc': 'http://datex2.eu/schema/3/locationReferencing'}
inc = []
try:
    ab = gzip.decompress(get('actueel_beeld.xml.gz')).decode('utf-8')
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    for m in re.finditer(r'<sit:situationRecord xsi:type="sit:(Accident|VehicleObstruction|GeneralObstruction|AbnormalTraffic|RoadOrCarriagewayOrLaneManagement)"[^>]*>(.*?)</sit:situationRecord>', ab, re.S):
        typ, body = m.group(1), m.group(2)
        st = re.search(r'<com:overallStartTime>([^<]+)', body); en = re.search(r'<com:overallEndTime>([^<]+)', body)
        if st and st.group(1)[:19] > now: continue
        if en and en.group(1)[:19] < now: continue
        sub = ''
        if typ == 'RoadOrCarriagewayOrLaneManagement':
            t = re.search(r'roadOrCarriagewayOrLaneManagementType>([^<]+)', body)
            if not t or t.group(1) not in ('carriagewayClosures', 'roadClosed'): continue
            cause = re.search(r'<sit:causeType>([^<]+)', body)
            if cause and cause.group(1) == 'roadMaintenance': sub = 'roadworks'
            typ = 'Closure'
        elif typ == 'AbnormalTraffic':
            p = re.search(r'<sit:probabilityOfOccurrence>([^<]+)', body)
            if p and p.group(1) != 'certain': continue
            t = re.search(r'abnormalTrafficType>([^<]+)', body); sub = t.group(1) if t else ''
        elif typ == 'VehicleObstruction':
            t = re.search(r'vehicleObstructionType>([^<]+)', body); sub = t.group(1) if t else ''
        elif typ == 'Accident':
            t = re.search(r'accidentType>([^<]+)', body); sub = t.group(1) if t else ''
        pl = re.search(r'<loc:posList>([^<]+)', body) or re.search(r'<loc:latitude>([^<]+)</loc:latitude>\s*<loc:longitude>([^<]+)', body)
        if not pl: continue
        if pl.re.pattern.startswith('<loc:posList'):
            nums = pl.group(1).split(); lat, lon = float(nums[0]), float(nums[1])
        else:
            lat, lon = float(pl.group(1)), float(pl.group(2))
        # nearest gantry gives road and km
        best = None
        for k, lst in roads.items():
            for r in lst[::3]:
                d = dist((lat, lon), (r[1], r[2]))
                if best is None or d < best[0]: best = (d, k.split('|')[0], r[0])
        road = best[1] if best and best[0] < 1.5 else ''
        inc.append({'type': typ, 'sub': sub, 'lat': round(lat, 5), 'lon': round(lon, 5), 'road': road,
                    'near': near((lat, lon)), 'since': st.group(1) if st else ''})
except Exception as ex:  # incidents are a bonus; keep the jam data
    print('incidents skipped:', ex)

# ---------- 6. measured speeds from road loops (all motorways, every minute) ----------
import os
SITES = os.environ.get('SITES_CACHE', 'sites.json')
def load_sites():
    try:
        d = json.load(open(SITES))
        if time.time() - d.get('t', 0) < 86400 and len(d.get('s') or {}) > 2000:
            return d['s']
    except Exception:
        pass
    print('rebuilding measurement site cache')
    raw = get('measurement_current.xml.gz')
    out = {}
    cur = None; name = ''; lat = lon = None; equip = ''; side = ''; has_speed = False
    rx = re.compile(r'<measurementSiteRecord id="([^"]+)"|<measurementSiteName><values><value[^>]*>([^<]*)|<latitude>([^<]+)</latitude>\s*<longitude>([^<]+)</longitude>|<measurementEquipmentTypeUsed><values><value[^>]*>([^<]*)|<measurementSide>([^<]+)|<specificMeasurementValueType>trafficSpeed<|</measurementSiteRecord>')
    def finish():
        if cur and lat is not None and has_speed and equip != 'fcd':
            m = re.match(r'^(?:([AN])\s?(\d+)|(\d+))\b', name.strip())
            road = (m.group(1) + m.group(2)) if m and m.group(1) else ('A' + m.group(3) if m and m.group(3) and int(m.group(3)) < 100 else '')
            out[cur] = [round(lat, 5), round(lon, 5), road, side[:1] if side else '']
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as fh:
        buf = ''
        while True:
            chunk = fh.read(8 << 20)
            if not chunk: break
            buf += chunk.decode('utf-8', 'ignore')
            cut = buf.rfind('</measurementSiteRecord>')
            if cut < 0: continue
            cut += len('</measurementSiteRecord>')
            for m in rx.finditer(buf[:cut]):
                g1, g2, g3, g4, g5, g6 = m.groups()
                if g1: cur, name, lat, lon, equip, side, has_speed = g1, '', None, None, '', '', False
                elif g2 is not None: name = g2
                elif g3:
                    if lat is None: lat, lon = float(g3), float(g4)
                elif g5 is not None: equip = g5
                elif g6: side = g6
                elif m.group(0).startswith('<specific'): has_speed = True
                else: finish(); cur = None
            buf = buf[cut:]
    print('sites with speed and position:', len(out))
    json.dump({'t': time.time(), 's': out}, open(SITES, 'w'), separators=(',', ':'))
    return out

speeds = []
try:
    sites = load_sites()
    ts = gzip.decompress(get('trafficspeed.xml.gz')).decode('utf-8')
    for m in re.finditer(r'<measurementSiteReference id="([^"]+)"(.*?)</siteMeasurements>', ts, re.S):
        sid = m.group(1)
        if sid not in sites or not sid.startswith('RWS'): continue
        tot = n = 0
        for v in re.finditer(r'<averageVehicleSpeed([^>]*)>\s*<speed>(-?[\d.]+)', m.group(2)):
            nk = re.search(r'numberOfInputValuesUsed="(\d+)"', v.group(1))
            k, sp = (int(nk.group(1)) if nk else 1), float(v.group(2))
            if k > 0 and sp >= 0: tot += sp * k; n += k
        if n:
            s = sites[sid]; speeds.append([s[0], s[1], round(tot / n), s[2]])
except Exception as ex:
    print('speeds skipped:', ex)

# slow clusters (< 50 km/h) become jams too
slow = [p for p in speeds if p[2] < 45]
used = set()
for i, p in enumerate(slow):
    if i in used: continue
    grp = [i]; used.add(i); k = 0
    while k < len(grp):
        a = slow[grp[k]]
        for j, q in enumerate(slow):
            if j not in used and dist((a[0], a[1]), (q[0], q[1])) < 1.2:
                used.add(j); grp.append(j)
        k += 1
    if len(grp) < 3: continue
    pts_ = [slow[g] for g in grp]
    ext = max(dist((x[0], x[1]), (y[0], y[1])) for x in pts_ for y in pts_)
    road = max(set(x[3] for x in pts_), key=lambda r: sum(1 for x in pts_ if x[3] == r))
    c = pts_[len(pts_)//2]
    jams.append({'road': road or '', 'cw': '', 'from': near((c[0], c[1])), 'to': near((c[0], c[1])), 'towards': '',
                 'km': [], 'len': round(ext, 1), 'lv': 3, 'speed': min(x[2] for x in pts_), 'flash': False,
                 'lat': c[0], 'lon': c[1], 'measured': True})

jams.sort(key=lambda j: (-j['lv'], -j['len']))
out = {'generated': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'roads': roads, 'jams': jams, 'speeds': speeds, 'incidents': inc,
       'source': 'NDW open data (Rijkswaterstaat matrix signs, actueel beeld)'}
with open(OUT, 'w') as f:
    json.dump(out, f, separators=(',', ':'))
print('speed blocks', len(re.findall(r'<averageVehicleSpeed', ts)) if 'ts' in dir() else -1, 'speeds', len(speeds), 'signs', len(signs), 'states', len(state), 'gantries', sum(len(v) for v in roads.values()), 'jams', len(jams), 'incidents', len(inc))
