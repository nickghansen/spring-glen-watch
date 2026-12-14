"""Address normalization, Census geocoding, and Spring Glen classification."""
import json
import math
import re
import time
import urllib.parse
import urllib.request

from shapely.geometry import Point, shape

from .config import BORDER_DIST_M, DATA, DOCS, INSIDE_MARGIN_M

ABBR = {
    "avenue": "ave", "av": "ave", "street": "st", "road": "rd", "drive": "dr", "lane": "ln",
    "turnpike": "tpke", "tpk": "tpke", "highway": "hwy", "place": "pl", "court": "ct",
    "boulevard": "blvd", "parkway": "pkwy", "terrace": "ter", "circle": "cir",
    "north": "n", "south": "s", "east": "e", "west": "w",
}
CACHE = DATA / "geocode-cache.json"
_cache = None
_poly = None
_streets = None


def normalize(addr):
    """'1795 Paradise Avenue' -> '1795 paradise ave'. Ranges keep the first number."""
    a = addr.lower().split(",")[0]
    a = re.sub(r"^(\d+)[a-z]?\s*[-–&]\s*\d+[a-z]?\b", r"\1", a.strip())
    a = re.sub(r"[^a-z0-9 ]", " ", a)
    return " ".join(ABBR.get(w, w) for w in a.split())


def street_of(norm):
    return re.sub(r"^\d+\s+", "", norm)


def _load():
    global _cache, _poly, _streets
    if _cache is None:
        _cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
        _poly = shape(json.loads((DOCS / "spring-glen.geojson").read_text())["geometry"])
        p = DOCS / "sg-streets.json"
        _streets = set(json.loads(p.read_text())) if p.exists() else set()


def geocode(addr, town, state="CT"):
    """(lat, lon) or None, via the free US Census geocoder. Cached."""
    _load()
    key = f"{normalize(addr)}|{town}"
    if key not in _cache:
        url = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?" + urllib.parse.urlencode(
            {"address": f"{addr.split(',')[0]}, {town}, {state}", "benchmark": "Public_AR_Current", "format": "json"})
        req = urllib.request.Request(url, headers={"User-Agent": "spring-glen-watch/0.1"})
        for i in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    m = json.load(r)["result"]["addressMatches"]
                break
            except Exception:
                if i == 2:
                    raise
                time.sleep(2 * (i + 1))
        _cache[key] = [m[0]["coordinates"]["y"], m[0]["coordinates"]["x"]] if m else None
        CACHE.write_text(json.dumps(_cache, indent=0, sort_keys=True))
    return _cache[key]


def _metres(lat):
    return 111320 * math.cos(math.radians(lat)), 110540  # per degree lon, lat


def classify(addr, town):
    """Return (class, lat, lon). class: in / border / check / out."""
    _load()
    ll = geocode(addr, town) if re.match(r"\s*\d", addr) else None
    if ll is None:
        # No point: fall back to the street name.
        return ("check" if street_of(normalize(addr)) in _streets else "out"), None, None
    lat, lon = ll
    mx, my = _metres(lat)
    pt = Point(lon, lat)
    # Distance in metres (approximate local scaling is fine at this size).
    d_deg = _poly.exterior.distance(pt) if _poly.geom_type == "Polygon" else _poly.boundary.distance(pt)
    d_m = d_deg * (mx + my) / 2
    if _poly.contains(pt) and d_m >= INSIDE_MARGIN_M:
        return "in", lat, lon
    if d_m <= BORDER_DIST_M:
        return "border", lat, lon
    return "out", lat, lon
