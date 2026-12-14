"""Build the Spring Glen boundary polygon from Census TIGERweb geometry.

Boundary (per neighborhood description): Hartford Tpke (east) from Waite St
north to Skiff St; Skiff St (north) west to the Mill River bridge; Lake
Whitney / Mill River (west); Waite St (south), including Doren Ave.

Writes docs/spring-glen.geojson and docs/town-line.geojson. Run once; the
outputs are committed. Re-run only if the boundary definition changes.
"""
import json
import urllib.parse
import urllib.request
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, mapping
from shapely.ops import polygonize, unary_union

ROOT = Path(__file__).resolve().parent.parent
BBOX = "-72.93,41.33,-72.86,41.39"
TIGER = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb"
INTERIOR = Point(-72.8985, 41.3600)  # Ridge Rd, mid-neighborhood
DOREN_BUFFER_DEG = 0.0006  # ~50 m, to pull Doren Ave lots inside


def query(service, layer, where):
    p = dict(where=where, geometry=BBOX, geometryType="esriGeometryEnvelope",
             inSR=4326, outSR=4326, spatialRel="esriSpatialRelIntersects",
             outFields="NAME", returnGeometry="true", f="json")
    url = f"{TIGER}/{service}/MapServer/{layer}/query?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)["features"]


def paths(features, key="paths"):
    return [g for f in features for g in f["geometry"][key]]


def main():
    roads = {}
    for layer in (8, 6):  # local roads, secondary roads
        for f in query("Transportation", layer,
                       "NAME IN ('Skiff St','Hartford Tpke','Waite St','Doren Ave')"):
            roads.setdefault(f["attributes"]["NAME"], []).extend(f["geometry"]["paths"])
    lake = paths(query("Hydro", 1, "NAME IN ('Lk Whitney','Whitney Lk')"), "rings")
    river = paths(query("Hydro", 0, "NAME LIKE 'Mill R%'"))
    towns = query("Places_CouSub_ConCity_SubMCD", 1, "NAME IN ('Hamden town','North Haven town')")

    lines = [LineString(p) for k in ("Skiff St", "Hartford Tpke", "Waite St") for p in roads[k]]
    lines += [Polygon(r).exterior for r in lake] + [LineString(p) for p in river]
    face = next(f for f in polygonize(unary_union(lines)) if f.contains(INTERIOR))
    doren = unary_union([LineString(p) for p in roads["Doren Ave"]]).buffer(DOREN_BUFFER_DEG)
    sg = unary_union([face, doren]).simplify(0.00003)

    docs = ROOT / "docs"
    (docs / "spring-glen.geojson").write_text(json.dumps(
        {"type": "Feature", "properties": {"name": "Spring Glen"}, "geometry": mapping(sg)}))

    # Hamden / North Haven shared line, for display only.
    polys = {f["attributes"]["NAME"]: Polygon(f["geometry"]["rings"][0]) for f in towns}
    shared = polys["Hamden town"].boundary.intersection(polys["North Haven town"].boundary)
    (docs / "town-line.geojson").write_text(json.dumps(
        {"type": "Feature", "properties": {"name": "Hamden / North Haven line"},
         "geometry": mapping(shared)}))
    # Streets running through Spring Glen: fallback when an address won't geocode.
    import sys
    sys.path.insert(0, str(ROOT))
    from sgw.geo import normalize
    streets = set()
    for layer in (8, 6):
        for f in query("Transportation", layer, "1=1"):
            name = f["attributes"]["NAME"]
            if name and any(sg.intersects(LineString(p)) for p in f["geometry"]["paths"]):
                streets.add(normalize(name))
    (docs / "sg-streets.json").write_text(json.dumps(sorted(streets), indent=0))
    print("bounds", sg.bounds, "area_deg2", round(sg.area, 7), "streets", len(streets))


if __name__ == "__main__":
    main()
