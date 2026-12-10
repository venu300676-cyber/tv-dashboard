#!/usr/bin/env python3
"""One-off: motorway geometry for the Netherlands from OpenStreetMap (ODbL) -> roads.json."""
import json, math, sys, time, urllib.parse, urllib.request
Q = '[out:json][timeout:300][bbox:50.74,3.3,53.56,7.25];way["highway"~"^(motorway|trunk)$"];out geom tags;'
data = None
for url in ['https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter'] * 2:
    if data: break
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': Q}).encode(), headers={'User-Agent': 'tv-dashboard-roads/1.0'})
        data = json.load(urllib.request.urlopen(req, timeout=400)); break
    except Exception as e:
        print('overpass failed', url, e); time.sleep(10)
def perp(p, a, b):
    k = math.cos(math.radians(52))
    ax, ay, bx, by, px, py = a[1]*k, a[0], b[1]*k, b[0], p[1]*k, p[0]
    dx, dy = bx-ax, by-ay
    if dx == 0 and dy == 0: return math.hypot(px-ax, py-ay)
    t = max(0, min(1, ((px-ax)*dx+(py-ay)*dy)/(dx*dx+dy*dy)))
    return math.hypot(px-(ax+t*dx), py-(ay+t*dy))
def dp(pts, eps):
    if len(pts) < 3: return pts
    i, d = max(((i, perp(pts[i], pts[0], pts[-1])) for i in range(1, len(pts)-1)), key=lambda x: x[1])
    if d > eps: return dp(pts[:i+1], eps)[:-1] + dp(pts[i:], eps)
    return [pts[0], pts[-1]]
out = []
for w in data['elements']:
    g = w.get('geometry') or []
    if len(g) < 2: continue
    tags = w.get('tags', {})
    ref = (tags.get('ref') or '').split(';')[0].replace(' ', '')
    pts = dp([(p['lat'], p['lon']) for p in g], 0.0004)
    out.append([ref, 1 if tags.get('highway') == 'motorway' else 0, [round(c, 4) for p in pts for c in p]])
json.dump({'source': 'OpenStreetMap contributors (ODbL)', 'ways': out}, open(sys.argv[1] if len(sys.argv) > 1 else 'roads.json', 'w'), separators=(',', ':'))
print('ways', len(out), 'points', sum(len(w[2])//2 for w in out))
