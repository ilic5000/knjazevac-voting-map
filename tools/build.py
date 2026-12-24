#!/usr/bin/env python3
"""Turn source/stations.txt + source/config.json + work/osm.json into map-data.js, and put the texts into index.html.

    pip install "shapely>=2.1"
    python3 tools/build.py            build and print the report
    python3 tools/build.py --check    print the report only

Read the report: it is how mistakes in the transcription and gaps in OpenStreetMap show up. See SKILL.md.
"""
import collections, difflib, html, json, math, pathlib, random, re, sys, unicodedata
from shapely import maximum_inscribed_circle
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import polygonize, unary_union, voronoi_diagram
from shapely.strtree import STRtree

for _s in (sys.stdout, sys.stderr):              # Windows consoles may not default to UTF-8
    _s.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "source/config.json").read_text(encoding="utf-8"))
OSM = json.loads((ROOT / "work/osm.json").read_text(encoding="utf-8"))["elements"]
MAIN = CFG["main"]

# ---------- names: Cyrillic, Latin and missing accents all compare equal ----------
CYR = dict(zip("абвгдђежзијклљмнњопрстћуфхцчџш",
               "a b v g d dj e z z i j k l lj m n nj o p r s t c u f h c c dz s".split()))


def norm(s):
    s = "".join(CYR.get(c, c) for c in str(s or "").lower()).replace("đ", "dj")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


is_cyr = lambda s: bool(re.search("[Ѐ-ӿ]", s))
is_hamlet = lambda s: norm(s).startswith("zaselak")
ALIAS = {norm(k): norm(v) for k, v in CFG.get("street_aliases", {}).items()}
key = lambda s: ALIAS.get(norm(s), norm(s))

# ---------- OpenStreetMap elements ----------
E = {}
for e in OSM:                                    # a later bare copy must not wipe the tags of an earlier one
    k = e["type"], e["id"]
    if k not in E or (not E[k].get("tags") and e.get("tags")):
        E[k] = e
rel = E.get(("relation", CFG["osm_relation"])) or sys.exit("work/osm.json does not hold relation %s" % CFG["osm_relation"])
way_ll = lambda w: [(E["node", n]["lat"], E["node", n]["lon"]) for n in w["nodes"] if ("node", n) in E]
rel_ll = [p for m in rel["members"] if m["type"] == "way" and ("way", m["ref"]) in E for p in way_ll(E["way", m["ref"]])]
LA, LO = CFG.get("base") or [round((min(c) + max(c)) / 2, 1) for c in zip(*rel_ll)]
KY = 1.112                                       # metres per 0.00001 degree
KX = KY * math.cos(math.radians(LA))
q5 = lambda la, lo: (round((la - LA) * 1e5), round((lo - LO) * 1e5))


def geo(w):                                      # flat [lat, lon, lat, lon...] in 0.00001 degree from the base point
    out = []
    for la, lo in way_ll(w):
        p = q5(la, lo)
        if tuple(out[-2:]) != p:
            out += p
    return out


xy = lambda g: [(g[i + 1] * KX, g[i] * KY) for i in range(0, len(g), 2)]
back = lambda x, y: (round(y / KY), round(x / KX))
parts = lambda g: [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"]


def boundary(r):
    ring = lambda inner: unary_union(list(polygonize(unary_union([
        LineString(xy(g)).simplify(5) for m in r["members"]
        if m["type"] == "way" and (m["role"] == "inner") == inner and ("way", m["ref"]) in E
        for g in [geo(E["way", m["ref"]])] if len(g) > 2]))))
    shape = ring(False).difference(ring(True))
    big = [p for p in parts(shape) if p.area > 5000]
    return unary_union(big) if big else None


MUN = boundary(rel) or sys.exit("The municipality boundary does not close. Is the download complete?")
P, CENT = {}, {}
subs = {m["ref"] for m in rel["members"] if m["type"] == "relation"}
for (t, i), r in E.items():
    tags = r.get("tags", {})
    if t != "relation" or i == rel["id"] or "name" not in tags:
        continue
    if i not in subs and not (tags.get("boundary") == "administrative" and tags.get("admin_level") == str(CFG.get("settlement_level", 9))):
        continue
    g = boundary(r)
    if g is None or not MUN.buffer(50).contains(g.representative_point()):
        continue
    n = tags["name"]
    P[n] = g
    c = next((E["node", m["ref"]] for m in r["members"] if m["type"] == "node" and ("node", m["ref"]) in E), None)
    CENT[n] = list(q5(c["lat"], c["lon"])) if c else list(back(*g.representative_point().coords[0]))
if not P:                                         # a city municipality without mapped settlements: treat it as one
    P[MAIN], CENT[MAIN] = MUN, list(back(*MUN.representative_point().coords[0]))
if MAIN not in P:
    sys.exit(f"'main' in config.json is '{MAIN}', but the settlements in OpenStreetMap are: {', '.join(sorted(P))}")
NAMES = list(P)
SETT = {norm(n): n for n in NAMES}

# ---------- the decision ----------
problems = []
ST = []
for ln, l in enumerate((ROOT / "source/stations.txt").read_text(encoding="utf-8").splitlines(), 1):
    if not l.strip() or l.startswith("#"):
        continue
    f = [x.strip() for x in l.split("|")]
    if len(f) != 4 or not f[0].isdigit():
        sys.exit(f"stations.txt line {ln}: expected  number|name|address|settlement: street, street")
    ST.append((int(f[0]), f[1], f[2], f[3]))
nums = [s[0] for s in ST]
if nums != list(range(1, len(nums) + 1)):
    problems.append(f"station numbers are not 1..{len(nums)} in order: {nums}")

look = collections.defaultdict(lambda: collections.defaultdict(list))   # settlement -> street -> [(station, ranges, name, text)]
SP = {}
for k, _, _, body in ST:
    SP[k] = []
    for part in body.split(" / "):
        pl, _, streets = part.partition(":")
        name = SETT.get(norm(pl))
        if not name:
            problems.append(f"station {k}: settlement '{pl.strip()}' has no boundary in OpenStreetMap; close: {difflib.get_close_matches(norm(pl), SETT, 3)}")
            continue
        items = []
        for x in re.split(r",\s*(?![^\[]*\])", streets.strip()):
            if not x:
                continue
            m = re.match(r"(.+?)\s*\[(.+)\]$", x)
            nm, txt = (m[1], m[2]) if m else (x, None)
            rng = None
            if txt:
                rng = []
                for a in re.split(r"[;,]\s*", txt):
                    v = [int(n) for n in re.findall(r"\d+", a)]
                    rng.append((v[0], v[-1]))
            look[name][key(nm)].append((k, rng, nm, txt))
            items.append((nm, txt))
        SP[k].append((name, items))
PLST = {n: sorted({k for k in SP for p, _ in SP[k] if p == n}) for n in NAMES}
for n in NAMES:
    if not PLST[n]:
        problems.append(f"settlement '{n}' is on the map but in no station")
SPLIT = {n for n in NAMES if len(PLST[n]) > 1}


def num(h):
    m = re.match(r"\d+", str(h or ""))
    return int(m[0]) if m else None


def in_range(n, a, b):                           # 1-53 means odd numbers, 2-48 even, 1-20 (mixed ends) every number
    return a <= n <= b and (a % 2 != b % 2 or n % 2 == a % 2)


def station(pl, s, h):
    if pl is None or not PLST[pl]:
        return 0
    if len(PLST[pl]) == 1:                       # the whole settlement votes in one place
        return PLST[pl][0]
    c = look[pl].get(key(s), []) if s else []
    if len(c) == 1 and not c[0][1]:
        return c[0][0]
    n = num(h)
    if n is not None:
        for k, r, _, _ in c:
            if r and any(in_range(n, a, b) for a, b in r):
                return k
    return next((k for k, r, _, _ in c if r is None), 0) if n is not None else 0


# ---------- houses ----------
ptree = STRtree([P[n] for n in NAMES])


def place(p):
    i = ptree.query(p, "within")
    return NAMES[min(i)] if len(i) else None


blds, loose, roads, base = [], [], [], []
for (t, _), e in E.items():
    tg = e.get("tags") or {}
    if not tg:
        continue
    s, h = tg.get("addr:street") or tg.get("addr:place") or "", tg.get("addr:housenumber") or ""
    if t == "way":
        if "building" in tg:
            g = geo(e)
            if len(g) >= 6:
                q = Polygon(xy(g))
                q = q if q.is_valid else q.buffer(0)
                if not q.is_empty:
                    blds.append([s, h, g, q])
        elif "highway" in tg:
            roads.append((tg["highway"], tg.get("name", ""), geo(e)))
        else:
            for c in ("waterway", "natural", "railway", "landuse", "leisure"):
                if c in tg:
                    base.append((tg[c], c, tg.get("name", ""), geo(e)))
                    break
            else:
                if tg.get("amenity") == "school":
                    base.append(("school", "landuse", tg.get("name", ""), geo(e)))
    elif t == "node" and (tg.get("addr:street") or (tg.get("addr:place") and h)):
        g = q5(e["lat"], e["lon"])
        loose.append([s, h, list(g), Point(g[1] * KX, g[0] * KY)])
btree, rest = STRtree([b[3] for b in blds]), []
for s, h, g, p in loose:                         # an address point inside a building without an address names that building
    done = False
    for i in btree.query(p, "within"):
        if not blds[i][0]:
            blds[i][0], blds[i][1], done = s, h, True
        elif blds[i][0] == s:
            done = True
    if not done:
        rest.append([s, h, g, p])

CANON = {}                                       # one spelling per street: Cyrillic road name, else the decision's, else what there is
for n in [r[1] for r in roads] + [v[2] for d in look.values() for l in d.values() for v in l]:
    if n and (key(n) not in CANON or (is_cyr(n) and not is_cyr(CANON[key(n)]))):
        CANON[key(n)] = n
canon = lambda s: CANON.get(key(s), s) if s else ""
F = []
for kind, L in (("b", blds), ("p", rest)):
    for s, h, g, q in L:
        c = q.representative_point()
        pl = place(c)
        F.append((kind, canon(s), str(h), pl, station(pl, s, h), g, c))

# ---------- streets, cut where the station changes ----------
near = collections.defaultdict(list)
for f in F:
    if f[4] and f[1]:
        near[f[3], key(f[1])].append((f[6], f[4]))
keep_tracks = CFG.get("track_distance", 400)     # metres from a building; null keeps every footpath and track
allb = STRtree([b[3] for b in blds])
R = []
for h, n, g in roads:
    if len(g) < 4:
        continue
    pts = xy(g)
    if not n:
        if h in ("track", "path", "footway", "steps", "cycleway", "bridleway") and keep_tracks is not None \
                and not len(allb.query(LineString(pts), "dwithin", keep_tracks)):
            continue
        R.append((h, "", None, 0, g))
        continue
    n, d = canon(n), [pts[0]]
    for a, b in zip(pts, pts[1:]):
        k = max(1, int(math.dist(a, b) // 25))
        d += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(1, k + 1)]
    lab = []
    for a, b in zip(d, d[1:]):
        c = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        pl, s = place(c), 0
        if pl and len(PLST[pl]) == 1:
            s = PLST[pl][0]
        elif pl:
            o = look[pl].get(key(n), [])
            if len(o) == 1:
                s = o[0][0]
            elif o and near[pl, key(n)]:
                s = min(near[pl, key(n)], key=lambda z: z[0].distance(c))[1]
        lab.append((pl, s))
    i = 0
    while i < len(lab):
        j = i
        while j + 1 < len(lab) and lab[j + 1] == lab[i]:
            j += 1
        gg = []
        for x, y in LineString(d[i:j + 2]).simplify(.6).coords:
            q = back(x, y)
            if tuple(gg[-2:]) != q:
                gg += q
        if len(gg) >= 4:
            R.append((h, n, lab[i][0], lab[i][1], gg))
        i = j + 1

# ---------- areas: whole settlements, or cells around houses where a settlement is split ----------
rs = [(PLST[n][0], n, parts(P[n])) for n in NAMES if len(PLST[n]) == 1]
for pl in sorted(SPLIT):
    PS = {}
    for f in F:
        if f[1] and f[3] and P[pl].distance(f[6]) < 60:
            PS.setdefault((round(f[6].x, 1), round(f[6].y, 1)), (f[4] if f[3] == pl else -1, f[6]))
    PS = list(PS.values())
    if len(PS) < 3:
        problems.append(f"'{pl}' is split between stations but has almost no addresses in OpenStreetMap, so it cannot be coloured")
        continue
    V = list(voronoi_diagram(MultiPoint([p for _, p in PS]), envelope=P[pl].buffer(300)).geoms)
    vt, cells = STRtree(V), collections.defaultdict(list)
    for s, p in PS:
        cells[s].append(V[vt.query(p, "intersects")[0]].intersection(p.buffer(42)))
    no = unary_union(cells[0] + cells[-1])
    prev = []
    for s in sorted(k for k in cells if k > 0):
        a = unary_union(cells[s]).buffer(7).buffer(-11).buffer(4).simplify(1.2).intersection(P[pl]).difference(no)
        for q in prev:
            a = a.difference(q)
        prev.append(a)
        rs.append((s, pl, [x for x in parts(a) if x.area > 250]))

# ---------- colours: neighbours must differ (index into the palette in index.html) ----------
PAL = ["#c94f00", "#0062a8", "#007a57", "#7a3fb0", "#b0122f", "#6f6a00", "#c02a86", "#74421a", "#00808a"]
A = collections.defaultdict(list)
for s, _, gs in rs:
    A[s] += gs
U = {k: unary_union(v) for k, v in A.items() if v}
W = {}
for i in U:
    for j in U:
        if i < j:
            d = U[i].distance(U[j])
            w = 1 if d < 60 else .5 if d < 250 else .25 if d < 1800 else .08 if d < 4000 else 0
            if w:
                W[i, j] = w
COL = {int(k): v for k, v in CFG.get("colors", {}).items()}
if set(COL) != set(nums):
    def lab_(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]
        X, Y, Z = (.4124 * c[0] + .3576 * c[1] + .1805 * c[2]) / .9505, .2126 * c[0] + .7152 * c[1] + .0722 * c[2], (.0193 * c[0] + .1192 * c[1] + .9505 * c[2]) / 1.089
        f = lambda t: t ** (1 / 3) if t > .008856 else 7.787 * t + 16 / 116
        return 116 * f(Y) - 16, 500 * (f(X) - f(Y)), 200 * (f(Y) - f(Z))
    LB = [lab_(h) for h in PAL]
    sim = [[1000 if i == j else (30 / max(8, math.dist(a, b))) ** 2 for j, b in enumerate(LB)] for i, a in enumerate(LB)]
    nb = collections.defaultdict(list)
    for (i, j), w in W.items():
        nb[i].append((j, w))
        nb[j].append((i, w))
    random.seed(4)
    best = None
    for _ in range(12):
        c = {k: random.randrange(len(PAL)) for k in nums}
        T = 30
        for _ in range(600 * len(nums)):
            k, n = random.choice(nums), random.randrange(len(PAL))
            e = sum(w * (sim[n][c[j]] - sim[c[k]][c[j]]) for j, w in nb[k])
            if e < 0 or random.random() < math.exp(-e / T):
                c[k] = n
            T = max(.01, T * .9997)
        cost = sum(w * sim[c[i]][c[j]] for (i, j), w in W.items())
        if not best or cost < best[0]:
            best = cost, c
    COL = best[1]

# ---------- polling places ----------
ADDR = {norm(k): v for k, v in CFG.get("address_aliases", {}).items()}
at, approx = {}, []
for k, nm, ad, _ in ST:
    if str(k) in CFG.get("pins", {}):
        at[k] = [*q5(*CFG["pins"][str(k)]), 0]
        continue
    pl, _, r = ad.partition(",")
    pl = SETT.get(norm(pl), SP[k][0][0] if SP[k] else MAIN)
    m = re.match(r"(.+?)[\s,]*(?:бр\.?|br\.?|број|broj)?\s*(\d+\s*\w?|бб|bb|б\.б\.)$", r.strip(), re.I)
    s, no = (m[1], m[2]) if m else (r.strip(), "бб")
    s = key(ADDR.get(norm(s), s))
    hs = [f for f in F if f[3] == pl and key(f[1]) == s]
    hit = [f for f in hs if norm(f[2]).replace(" ", "") == norm(no).replace(" ", "")]
    if hit:
        at[k] = [*back(hit[0][6].x, hit[0][6].y), 0]
        continue
    ce = Point(CENT[pl][1] * KX, CENT[pl][0] * KY)
    ls = [LineString(xy(r_[4])) for r_ in R if r_[2] == pl and key(r_[1]) == s]
    if ls:
        q = min(ls, key=ce.distance)
        p = q.interpolate(q.project(ce))
    else:
        p = min((f[6] for f in hs), key=ce.distance, default=ce)
    at[k] = [*back(p.x, p.y), 1]
    approx.append(f"{k} ({ad})" + ("" if ls or hs else " AT THE CENTRE OF THE SETTLEMENT"))

# ---------- report ----------
cnt, unlisted, notin = collections.defaultdict(set), collections.defaultdict(set), collections.Counter()
for _, s, h, pl, st, _, _ in F:
    if st and s:
        cnt[st].add((pl, s, h))
    elif pl in SPLIT and s:
        (unlisted[pl, s].add(h) if key(s) in look[pl] else notin.update([(pl, s)]))
have = collections.defaultdict(set)
for _, s, _, pl, _, _, _ in F:
    if s and pl:
        have[pl].add(key(s))
for _, n, pl, _, _ in R:
    if n and pl:
        have[pl].add(key(n))
missing = []
for k in SP:
    for pl, items in SP[k]:
        for nm, _ in items:
            if key(nm) not in have[pl] and not is_hamlet(nm):
                free = [x for x in have[pl] if x not in look[pl]]
                near_ = difflib.get_close_matches(key(nm), free, 2, .7)
                missing.append(f"{k} {pl}: {nm}" + (f"   <- maybe OSM's '{', '.join(CANON.get(x, x) for x in near_)}'?" if near_ else ""))
twice = [(pl, v[0][2], [x[0] for x in v]) for pl in look for v in look[pl].values() if len({x[0] for x in v}) > 1 and any(x[1] is None for x in v)]
clash = [(i, j) for (i, j), w in W.items() if w == 1 and COL[i] == COL[j]]
total = sum(len(i) for k in SP for _, i in SP[k])
say = lambda t, l: print(f"\n{t}: {len(l)}" + "".join(f"\n  - {x}" for x in l))
print(f"{len(ST)} stations, {len(NAMES)} settlements, {len(SPLIT)} of them split: {', '.join(sorted(SPLIT)) or 'none'}")
print(f"{total} listed streets and hamlets, {sum(len(v) for v in cnt.values())} house numbers matched")
say("PROBLEMS to fix first", problems)
say("Listed streets not found in OpenStreetMap (misread, spelled differently, or not mapped)", missing)
say("The same street in one settlement under two stations without house numbers (check the decision)", twice)
say("Street is listed but these numbers are not (shown grey)", [f"{p}: {s} {', '.join(sorted(v, key=lambda x: (num(x) or 0, x)))}" for (p, s), v in unlisted.items()])
say("Streets with houses in a split settlement that no station lists (shown grey)", [f"{p}: {s} ({c})" for (p, s), c in notin.most_common()])
say("Stations with no matched house", [k for k in nums if not cnt[k]])
say("Polling places placed only approximately", approx)
say("Neighbouring stations with the same colour", clash)
if "--check" in sys.argv:
    sys.exit()

# ---------- write ----------
def delta(g):
    return list(g[:2]) + [g[i] - g[i - 2] for i in range(2, len(g))]


ring = lambda r: delta([c for x, y in r.coords for c in back(x, y)])
pi = {n: i for i, n in enumerate(NAMES)}
ll = lambda x, y: [round(LA + y / KY / 1e5, 5), round(LO + x / KX / 1e5, 5)]
box = lambda b: [ll(b[0], b[1]), ll(b[2], b[3])]
hx = sorted(f[6].x for f in F if f[3] == MAIN and f[1]) or [P[MAIN].centroid.x]
hy = sorted(f[6].y for f in F if f[3] == MAIN and f[1]) or [P[MAIN].centroid.y]
cut = lambda v: (v[int(len(v) * .03)], v[int(len(v) * .97)])
town = [k for k in nums if SP[k] and all(p == MAIN for p, _ in SP[k])]
length = collections.Counter()
for ty, c, n, g in base:
    if ty == "river" and n and len(g) > 2:
        length[n] += LineString(xy(g)).intersection(MUN).length
some = lambda ok: next((f"{f[1]} {f[2]}" + ("" if f[3] == MAIN else ", " + f[3]) for f in F if f[4] and f[1] and num(f[2]) and ok(f[3])), "")
cfg = {
    "main": MAIN, "n": len(ST), "base": [LA, LO], "town_stations": town,
    "home": CFG.get("home") or box(MUN.bounds),
    "town": CFG.get("town") or box((cut(hx)[0], cut(hy)[0], cut(hx)[1], cut(hy)[1])),
    "rivers": CFG.get("rivers") or [n for n, _ in length.most_common(3)],
    "examples": CFG.get("examples") or [x for x in (some(lambda p: p == MAIN), some(lambda p: p != MAIN)) if x],
    # Visitors' lists live under this prefix. Two maps on one domain must not share it, and changing it on a live map loses people's lists.
    "storage": CFG["storage_prefix"] if CFG.get("storage_prefix") is not None and (CFG["storage_prefix"] or CFG["osm_relation"] == 2869101) else f"r{CFG['osm_relation']}-",
    "text": CFG["text"],
    "author": CFG.get("author"),
}
rows = [["config", cfg], ["places", [[n, CENT[n], PLST[n]] for n in NAMES]],
        ["stations", [[k, nm, ad, at[k], COL[k],
                       [[pi[p], [[nm2 if is_hamlet(nm2) else canon(nm2), t.replace("-", "–").replace("; ", ", ") if t else 0] for nm2, t in items]] for p, items in SP[k]]]
                      for k, nm, ad, _ in ST]]]
for s, pl, gs in rs:
    rows.append(["area", s, pi[pl], [[ring(r) for r in [g.exterior, *[i for i in g.interiors if Polygon(i).area > 250]]] for g in gs]])
for s, pl, gs in rs:
    if pl in SPLIT:
        for i, g in enumerate(sorted(gs, key=lambda g: -g.area)[:4]):
            if not i or g.area >= 9000:
                rows.append(["tag", s, i, *back(*maximum_inscribed_circle(g).coords[0])])
for pl in sorted(SPLIT):
    rows += [["border", pi[pl], ring(g.exterior)] for g in parts(P[pl])]
rows += [["border", -1, ring(g.exterior)] for g in parts(MUN.simplify(15))]
SAME = {"forest": "wood", "orchard": "wood", "scrub": "wood", "grass": "park", "meadow": "park", "grassland": "park"}
simp = lambda g: delta([c for x, y in LineString(xy(g)).simplify(1.5).coords for c in back(x, y)])
for ty, c, n, g in base:
    if len(g) < 4:
        continue
    if c in ("natural", "landuse", "leisure"):
        if g[:2] == g[-2:] and len(g) >= 8 and SAME.get(ty, ty) in ("wood", "park", "water", "cemetery", "pitch", "school", "residential", "industrial"):
            rows.append(["z", SAME.get(ty, ty), n, simp(g)])
    elif ty in ("river", "stream", "rail"):
        rows.append(["l", ty, n, simp(g)])
rows += [["r", h, n, pi.get(pl, -1), s, delta(g)] for h, n, pl, s, g in R]
rows += [[k, s, h, pi.get(pl, -1), st, delta(g)] for k, s, h, pl, st, g, _ in F]
out = ROOT / "map-data.js"
out.write_text("window.MAP_DATA=[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n];\n", encoding="utf-8", newline="\n")

page = (ROOT / "index.html").read_text(encoding="utf-8")
sr = CFG["text"]["sr"]
esc = lambda s: html.escape(s, quote=True)
for pat, val in ((r"(<title>).*?(</title>)", sr["title"]), (r'(<meta name="description" content=").*?(">)', sr["description"]),
                 (r'(data-t="h1">).*?(</h1>)', sr["h1"]), (r'(data-t="n1">).*?(</p>)', sr["n1"]), (r'(data-t="n2">).*?(</p>)', sr.get("n2"))):
    if val:
        page, n = re.subn(pat, lambda m: m[1] + esc(val) + m[2], page, count=1, flags=re.S)
        if not n:
            print("index.html: could not find", pat)
(ROOT / "index.html").write_text(page, encoding="utf-8", newline="\n")
print(f"\nWrote map-data.js ({out.stat().st_size / 1e6:.1f} MB) and the texts in index.html.")
if "colors" not in CFG:
    print('To keep these colours in later builds, add to source/config.json:\n  "colors": ' + json.dumps({str(k): COL[k] for k in nums}))
