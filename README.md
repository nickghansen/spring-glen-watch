# Spring Glen land-use watch

Pulls Hamden and North Haven land-use board minutes (Planning & Zoning, ZBA,
Inland Wetlands, Economic Development), extracts each application with Claude, flags those in or
near Spring Glen, links them into projects across boards, and writes:

- `data/out/projects.csv`: one row per project (address-linked across boards)
- `data/out/actions.csv`: one row per board appearance
- `data/out/meetings.csv`: status log (minutes posted? items found? cost)
- `docs/data.json` + `docs/index.html`: the map (GitHub Pages serves `docs/`)

## Run

```bash
.venv/bin/python -m sgw fetch --since 2025-12-01          # download minutes only (free)
.venv/bin/python -m sgw run   --since 2025-12-01 --limit 5 # extract up to 5 new docs
.venv/bin/python -m sgw build --since 2025-12-01          # rebuild outputs, no API calls
```

Extraction is cached per minutes file in `data/extracted/`, so re-runs only
pay for new minutes. Credentials: `ant auth login` or `ANTHROPIC_API_KEY`.

Preview the map locally: `cd docs && python3 -m http.server 8000`.

## Sources

- Hamden: CivicClerk public API (`sgw/civicclerk.py`), minutes as plain text,
  usually posted about a week after the meeting.
- North Haven: board year pages on northhaven-ct.gov (`sgw/revize.py`), minutes
  PDFs read with pypdf. Posted only once approved, so about a month behind.

## Updating the Google Sheet

`tools/to_xlsx.py` builds `data/out/spring-glen-watch.xlsx`. To refresh the
sheet in place (same link): upload the .xlsx to Drive as a temporary Google
Sheet, copy its four tabs into the main sheet, delete the old tabs and rename
the copies. The sheet keeps applicant names; the public map does not.

## Monthly automation

A Claude desktop scheduled task ("spring-glen-monthly", 8am on the 10th) runs
`tools/monthly.py --push`, refreshes the sheet as above, and emails a
board-update draft. `monthly.py` holds back the map push if an applicant's
name shows up in `docs/data.json`; reviewed business names go in
`data/public-names-ok.txt` (local).

## How "in Spring Glen" is decided

`docs/spring-glen.geojson` is built by `tools/build_boundary.py` from Census
TIGER roads and water: Hartford Tpke (E), Skiff St (N), Lake Whitney / Mill
River (W), Waite St (S), plus Doren Ave. Addresses are geocoded with the
Census geocoder and classed:

- `in`: inside, more than 20 m from the edge
- `border`: within 300 m of the edge (boundary-street addresses land here)
- `check`: address wouldn't geocode, but the street runs through Spring Glen
- `out` / `town-wide`

## Linking across boards

Items are merged into one project when they share a normalized address or an
application number, including numbers cited in another board's minutes.
