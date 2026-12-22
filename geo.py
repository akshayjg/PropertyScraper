"""Commute and metro helpers using free OpenStreetMap services (Nominatim, Overpass, OSRM demo server).

All three ask for light, identified use: one request at a time, a descriptive User-Agent, results cached.
"""
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path

UA = "PropertyScraper/1.0 (personal, local tool)"
NOMINATIM = "https://nominatim.openstreetmap.org/search?"
OVERPASS_MIRRORS = ("https://overpass-api.de/api/interpreter?data=", "https://overpass.kumi.systems/api/interpreter?data=",
                    "https://overpass.private.coffee/api/interpreter?data=")  # the main server sometimes refuses with 406
OSRM = "https://router.project-osrm.org/table/v1/driving/"
METRO_RADIUS_DEG = 0.35  # search box around the city centre (~35-40 km)


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-IN"})
    with urllib.request.urlopen(req, timeout=60 if "/interpreter" in url else 20) as r:  # Overpass is slow
        return json.loads(r.read().decode("utf-8"))


def geocode(query, get=get_json):
    """Nominatim is strict about long addresses, so retry with the first part alone (1 s apart, per its usage policy)."""
    parts = [p.strip() for p in query.split(",") if p.strip()]
    tries = [query] + ([parts[0]] if len(parts) > 1 else [])
    for i, q in enumerate(tries):
        if i:
            time.sleep(1.1)
        hits = get(NOMINATIM + urllib.parse.urlencode({"q": q, "format": "json", "limit": 1, "countrycodes": "in"}))
        if hits:
            h = hits[0]
            return float(h["lat"]), float(h["lon"]), h.get("display_name", q)
    return None


def metro_stations(city, center, data_dir="data", get=get_json):
    cache = Path(data_dir) / f"metro_{city}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    lat, lng, d = center[0], center[1], METRO_RADIUS_DEG
    q = (f'[out:json][timeout:60];(node["railway"="station"]["station"="subway"]({lat-d},{lng-d},{lat+d},{lng+d});'
         f'node["railway"="station"]["subway"="yes"]({lat-d},{lng-d},{lat+d},{lng+d}););out;')
    result, last_error = None, None
    for mirror in OVERPASS_MIRRORS:
        try:
            result = get(mirror + urllib.parse.quote(q))
            break
        except OSError as e:  # HTTPError and URLError are OSErrors
            last_error = e
    if result is None:
        raise last_error
    stations, seen = [], set()
    for e in result.get("elements", []):
        name = (e.get("tags") or {}).get("name")
        if name and name not in seen:
            seen.add(name)
            stations.append({"name": name, "lat": e["lat"], "lng": e["lon"]})
    if stations:  # an empty answer (e.g. a server timeout) is retried next time instead of cached
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(stations, ensure_ascii=False), encoding="utf-8")
    return stations


def km(lat1, lng1, lat2, lng2):
    p1, p2, dl = map(math.radians, (lat1, lat2, lng2 - lng1))
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def nearest_station(lat, lng, stations):
    if lat is None or lng is None or not stations:
        return None, None
    best = min(stations, key=lambda s: km(lat, lng, s["lat"], s["lng"]))
    return best["name"], round(km(lat, lng, best["lat"], best["lng"]), 2)


def drive_minutes(origin, points, get=get_json):
    """Driving minutes from origin (lat, lng) to each point, one OSRM table request (keep points <= 99)."""
    coords = ";".join(f"{lng},{lat}" for lat, lng in [origin, *points])
    res = get(f"{OSRM}{coords}?sources=0")
    if res.get("code") != "Ok":
        return [None] * len(points)
    return [None if d is None else round(d / 60) for d in res["durations"][0][1:]]
