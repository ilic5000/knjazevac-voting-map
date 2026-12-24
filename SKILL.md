---
name: voting-map
description: Build or update an interactive "who votes where" map for a municipality in Serbia from the election commission's decision on polling stations (odluka o određivanju biračkih mesta) and OpenStreetMap. Use when someone forks this repository, provides such a decision as a PDF, scan, photo or text, or asks to change the map.
---

# Voting map from a polling-station decision

The result is a static website: every house, street and village coloured by polling station, with search, three languages (Serbian Cyrillic by default, Latin, English) and a private home-visits list. This repository holds the finished map for Knjaževac (65 stations, 86 settlements). Everything specific to it is in `source/`, so another municipality needs new `source/` files and a rebuild, not new code.

## What the person provides

1. **The decision**, titled "Одлука о одређивању бирачких места на територији општине … за гласање на изборима …". It is a table: number, name of the polling place, address, area (streets, villages, house-number ranges). PDF, scan and photos all work. Ask for every page: a crop loses rows.
2. **The municipality**, if the decision does not name it.

That is all that is needed. If they have no file, the Republic Electoral Commission lists decisions at https://www.rik.parlament.gov.rs/dokumenta/41985 (filter by election and municipality). Check that it is for the right election, and whether a later decision amended it.

## Files

| File | Purpose | For a new municipality |
|---|---|---|
| `source/stations.txt` | The decision, transcribed | Rewrite |
| `source/config.json` | Municipality, texts, corrections | Rewrite |
| `tools/fetch_osm.py` | Downloads OpenStreetMap data to `work/osm.json` (not committed) | Run |
| `tools/build.py` | Assigns houses to stations, prints a report, writes `map-data.js` and the texts in `index.html` | Run |
| `tools/check.py` | Tests the page in a browser, takes screenshots | Run |
| `map-data.js` | Generated data | Never edit by hand |
| `index.html`, `assets/` | The page, Leaflet, the Onest font | Normally unchanged |
| `README.md`, `README.en.md`, `docs/`, the decision PDF | Knjaževac's | Replace |

Needs Python 3.10+, `pip install "shapely>=2.1"`, and for the check `pip install playwright && playwright install chromium`. The website itself needs no build step.

## Steps

### 1. Transcribe the decision into `source/stations.txt`

Most decisions are scans with no text layer. Render the pages at about 200 dpi, cut each into overlapping halves and read the images; do not trust a silent text extraction. One line per station:

```
number|name of the polling place|address|settlement: street, street [1-53; 2-48] / settlement: street, street
```

```
2|Техничка школа|Књажевац, Карађорђева бр. 52|Књажевац: Цара Лазара, Карађорђева [55-69; 50-112], Шпанских бораца
22|Задружни дом|Берчиновац, Локванска бб|Берчиновац: Главна, Речка / Локва: Локванска, Сеоска
```

- `|` separates the columns, ` / ` separates settlements, `[...]` holds house-number ranges.
- Ranges follow the decision's habit: `1-53` is odd numbers, `2-48` even. Ends of mixed parity (`1-20`) mean every number. For "to the end" use `71-9999`.
- **Always write the settlement**, also for the town, where the decision usually leaves it out. Street names repeat between villages.
- The address starts with the settlement and a comma. `бб` means no number.
- Hamlets are written `Заселак …`. Lines starting with `#` are ignored.
- Watch for rows that continue on the next page, and for the station total stated in the introduction. The number of lines must match it.
- Fix obvious typing errors only when the map confirms them, and tell the person which ones.

### 2. Write `source/config.json`

Start from this, not from a copy of Knjaževac's file:

```json
{
  "municipality": "Пробинац",
  "main": "Пробинац",
  "osm_relation": 123456,
  "text": {
    "sr": {"title": "Бирачка места у Пробинцу – мапа", "description": "…", "h1": "Ко где гласа у Пробинцу",
           "n1": "Извор: одлука Општинске изборне комисије … од …. Ова мапа није званична. Ако се разликује од одлуке или бирачког списка, важе одлука и бирачки списак."},
    "en": {"title": "Probinac polling stations map", "h1": "Who votes where in Probinac", "n1": "Source: … This map is unofficial. …"}
  }
}
```

- `osm_relation`: the municipality's boundary relation (`boundary=administrative`, usually `admin_level=8`). Search the name on openstreetmap.org and take the number from the relation's address.
- `main`: the town, spelled as its settlement in OpenStreetMap.
- `n1` must name the source with its date and say the map is unofficial. Serbian text is written in Cyrillic; the page makes the Latin version. Mind the grammatical case ("у Књажевцу").
- `text.sr` and `text.en` can override any other text of the page; the keys are in `TX` in `index.html`. Use `n2` to name the split settlements.

Optional, usually added after reading the report:

| Key | Use |
|---|---|
| `author` | `{"name": "…", "links": {"GitHub": "https://…"}}`, shown at the bottom of the panel and in the map corner. Use the new owner's details, never the previous author's; leave it out to show nothing |
| `street_aliases` | `{"name in OpenStreetMap": "name in the decision"}` when they differ |
| `address_aliases` | The same for the street in a polling place's address |
| `pins` | `{"3": [lat, lon]}` to place a polling place exactly |
| `colors` | Keeps station colours stable between builds; `build.py` prints it |
| `home`, `town`, `rivers`, `examples` | Override the automatic views, river labels and example addresses |
| `settlement_level` | `admin_level` of settlements, 9 by default |
| `track_distance` | Drops nameless tracks further than this many metres from a building (400); `null` keeps all |
| `storage_prefix` | Leave out. The empty value belongs to the live Knjaževac map only |

### 3. Download the map data

```
python3 tools/fetch_osm.py
```

It sends one Overpass query. If that server is busy, wait; if it refuses (406 or 403), use `--source api`, which asks openstreetmap.org for one small area per settlement with pauses. Never hide what the client is, run requests in parallel or retry in a loop. If the environment blocks both hosts, ask the person to allow them, or use a browser tool the person has provided to read `https://www.openstreetmap.org/api/0.6/…` and save the elements as `{"elements": [...]}` in `work/osm.json`.

### 4. Build, and work through the report

```
python3 tools/build.py --check
```

The report is the proofreading. Repeat steps 1, 2 and 4 until each item is fixed or understood:

- **Problems to fix first**: station numbers out of order, or settlements that match nothing. Every settlement on the map should be in some station; one left over usually means a missed row.
- **Listed streets not found**: go back to the scan first, since it may be a misreading. Then consider a different spelling (add an alias) or a street OpenStreetMap lacks. In Knjaževac 28 of 677 remained.
- **Same street under two stations without numbers**: look at the decision again.
- **Numbers not listed** and **streets no station lists**: shown grey. Do not guess a station; report them to the person.
- **Polling places placed approximately**: normal for `бб`. Use `pins` if the building is known.

Then run it without `--check`.

### 5. Test

```
python3 tools/check.py --shots "Street 12"
```

Also open the page and compare at least ten addresses with the decision by eye: both sides of every street split by numbers, streets on settlement borders, and one address in each split settlement.

### 6. Make the repository theirs

Replace the README files, `docs/` images (delete `demo.gif` or record a new one) and the PDF. Keep the credit to OpenStreetMap contributors, both on the map and in the README: its licence (ODbL) requires it. Keep the licence files in `assets/`. The code is MIT (`LICENSE`): keep that notice; a fork may add its own copyright line.

### 7. Publish

Any static host works. For Netlify, connect the repository or drag the folder in; `netlify.toml` is ready. `index.html` also opens with a double-click. Commit, push and publish only when the person asks.

## How a house gets its station

1. Its settlement is found from the **boundary it lies in**, not from its street name.
2. If the whole settlement votes in one place, that is the station, even without an address.
3. In a split settlement the station comes from the street, and from the house number where the street is divided.
4. Anything else stays grey, with the reason shown when it is clicked.

Rule 1 matters. The first Knjaževac version matched street names only. Првомајска and Видовданска appear under both station 18 (the town) and station 55 (Trgovište), and 36 houses were wrong until the boundary was used. Tell the person when a boundary decides something the decision leaves open, so they can check it in the voter register.

Streets are coloured in pieces by the nearest house of the same street. Shaded areas are the settlement itself, or in split settlements cells drawn around houses up to 42 m away. Those are an estimate, and the page says so.

## Rules

- **Accuracy over completeness.** People use this to find where they vote. Never invent a station, street or number. Grey is a correct answer.
- **Say it is unofficial** and that the decision and the voter register take priority.
- **Stay neutral.** No parties, candidates or calls to vote a certain way.
- **Home visits are private.** The list holds addresses of people who are ill. It stays in the visitor's own browser (`localStorage`). Never add a server, analytics, address in the URL or sample list with real addresses, and never commit someone's list.
- **Do not rename the storage keys on a live map**, or change `storage_prefix`: people lose their saved lists.
- Load nothing from other servers; the page works offline.

## How the page works

`index.html` has no framework. `map-data.js` holds one row per line: `config`, `places`, `stations`, then `area`, `border`, `tag`, `z` (land and water), `l` (rivers and railways), `r` (street pieces), `b` (buildings) and `p` (address points). Coordinates are whole steps of 0.00001 degree from `base`, each stored as the difference from the one before. Leaflet handles moving and zooming, and the map tiles are drawn on canvas from this data, so no outside map images are used.

Search ignores case, accents and script: "karadjordjeva 60" finds Карађорђева 60. Texts are in `TX`, with Serbian only in Cyrillic.

## Known limits

- It depends on OpenStreetMap. Knjaževac has house numbers for nearly every street; other places may have few. A split settlement without addresses cannot be coloured, and the report says so.
- The Knjaževac data was downloaded through openstreetmap.org, because Overpass refused that session. The Overpass query in `fetch_osm.py` has only been tested against a stand-in server, so check its first real result.
- Decisions written differently (by local community, or with only a description of the area) need judgement in step 1.
- Names are matched for Serbian. Other languages in official use may need aliases.
