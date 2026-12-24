#!/usr/bin/env python3
"""Download the OpenStreetMap data for the municipality in source/config.json into work/osm.json.

    python3 tools/fetch_osm.py                 one Overpass query (preferred)
    python3 tools/fetch_osm.py --source api    openstreetmap.org API, one small box per settlement, with pauses

Standard library only. Both sources give the same {"elements": [...]} format, which tools/build.py reads.
"""
import argparse, json, pathlib, sys, time, urllib.error, urllib.parse, urllib.request

for _s in (sys.stdout, sys.stderr):              # Windows consoles may not default to UTF-8
    _s.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parent.parent
UA = "voting-map-builder/1.0 (static polling station map; one-off download)"


def get(url, data=None, timeout=900):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))["elements"]


def overpass(rel, level, url):
    q = f"""[out:json][timeout:600][maxsize:1073741824];
rel({rel})->.m;
.m map_to_area->.a;
(.m; rel(r.m:"subarea"); rel(area.a)["boundary"="administrative"]["admin_level"="{level}"];)->.b;
.b out body;
way(r.b)->.bw;
node(r.b)->.bn;
(.bw;
 way(area.a)["building"]; way(area.a)["highway"]; way(area.a)["waterway"]; way(area.a)["railway"="rail"];
 way(area.a)["natural"]; way(area.a)["landuse"]; way(area.a)["leisure"]; way(area.a)["amenity"="school"];)->.w;
.w out body;
(.bn; node(area.a)["addr:street"]; node(area.a)["addr:place"];);
out body;
node(w.w);
out skel qt;"""
    return get(url, urllib.parse.urlencode({"data": q}).encode())


def api(rel, level, base):
    """The OSM editing API: fine for one municipality at this pace, not for bulk use. Stops if asked to slow down."""
    out, pause = {}, 1.2

    def put(es):
        for e in es:
            out[e["type"], e["id"]] = e

    def many(kind, ids):
        ids = sorted(set(ids))
        for i in range(0, len(ids), 500):
            put(get(f"{base}/{kind}s.json?{kind}s=" + ",".join(map(str, ids[i:i + 500]))))
            time.sleep(pause)

    def box(w, s, e, n, depth=0):
        try:
            put(get(f"{base}/map.json?bbox={w:.5f},{s:.5f},{e:.5f},{n:.5f}"))
            time.sleep(pause)
        except urllib.error.HTTPError as err:
            if err.code != 400 or depth > 3:
                raise
            x, y = (w + e) / 2, (s + n) / 2          # over 50,000 nodes: split in four
            for b in ((w, s, x, y), (x, s, e, y), (w, y, x, n), (x, y, e, n)):
                box(*b, depth + 1)

    put(get(f"{base}/relation/{rel}.json"))
    subs = [m["ref"] for m in out["relation", rel]["members"] if m["type"] == "relation" and m["role"] == "subarea"]
    if not subs:
        sys.exit("This relation has no 'subarea' members, so the API route cannot find its settlements. Use Overpass.")
    many("relation", subs)
    rels = [out["relation", rel]] + [out["relation", i] for i in subs if ("relation", i) in out]
    many("way", [m["ref"] for r in rels for m in r["members"] if m["type"] == "way"])
    many("node", [n for (t, _), w in list(out.items()) if t == "way" for n in w["nodes"]]
         + [m["ref"] for r in rels for m in r["members"] if m["type"] == "node"])
    for i, r in enumerate(rels[1:], 1):
        c = next((out.get(("node", m["ref"])) for m in r["members"] if m["type"] == "node"), None)
        ns = [out["node", n] for m in r["members"] if m["type"] == "way" and ("way", m["ref"]) in out
              for n in out["way", m["ref"]]["nodes"] if ("node", n) in out]
        w, e = min(n["lon"] for n in ns), max(n["lon"] for n in ns)
        s, n_ = min(n["lat"] for n in ns), max(n["lat"] for n in ns)
        if c and r["id"] != MAIN.get("id") and r["tags"].get("name") != MAIN["name"]:   # villages: about 1.9 km around the centre
            w, e = max(w, c["lon"] - .0115), min(e, c["lon"] + .0115)
            s, n_ = max(s, c["lat"] - .0085), min(n_, c["lat"] + .0085)
        print(f"  {i}/{len(rels) - 1} {r['tags'].get('name')}", flush=True)
        box(w, s, e, n_)
    return list(out.values())


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--source", choices=["overpass", "api"], default="overpass")
    a.add_argument("--overpass-url", default="https://overpass-api.de/api/interpreter")
    a.add_argument("--api-url", default="https://api.openstreetmap.org/api/0.6")
    o = a.parse_args()
    cfg = json.loads((ROOT / "source/config.json").read_text(encoding="utf-8"))
    MAIN = {"name": cfg["main"]}
    level = str(cfg.get("settlement_level", 9))
    try:
        es = overpass(cfg["osm_relation"], level, o.overpass_url) if o.source == "overpass" else api(cfg["osm_relation"], level, o.api_url)
    except urllib.error.HTTPError as err:
        sys.exit(f"{err.url.split('?')[0]} answered {err.code} {err.reason}. "
                 "429, 504 or 509 mean the server is busy: wait before trying again. "
                 "406 or 403 mean it refuses this client: use the other --source, do not disguise the request.")
    kinds = {k: sum(e["type"] == k for e in es) for k in ("node", "way", "relation")}
    if not kinds["relation"] or not kinds["way"]:
        sys.exit(f"The answer looks incomplete: {kinds}")
    (ROOT / "work").mkdir(exist_ok=True)
    (ROOT / "work/osm.json").write_text(json.dumps({"fetched": time.strftime("%Y-%m-%d"), "elements": es}, ensure_ascii=False), encoding="utf-8")
    print("work/osm.json:", kinds)
