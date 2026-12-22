"""Commute and metro helpers using free OpenStreetMap services (Nominatim, Overpass, OSRM demo server).

All three ask for light, identified use: one request at a time, a descriptive User-Agent, results cached.
"""
import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

UA = "PropertyScraper/1.0 (personal, local tool)"
NOMINATIM = "https://nominatim.openstreetmap.org/search?"
OVERPASS = "https://overpass-api.de/api/interpreter?data="
OSRM = "https://router.project-osrm.org/table/v1/driving/"
METRO_RADIUS_DEG = 0.35  # search box around the city centre (~35-40 km)


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-IN"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(query, get=get_json):
    hits = get(NOMINATIM + urllib.parse.urlencode({"q": query, "format": "json", "limit": 1, "countrycodes": "in"}))
    if not hits:
        return None
    h = hits[0]
    return float(h["lat"]), float(h["lon"]), h.get("display_name", query)


def metro_stations(city, center, data_dir="data", get=get_json):
    cache = Path(data_dir) / f"metro_{city}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    lat, lng, d = center[0], center[1], METRO_RADIUS_DEG
    q = (f'[out:json][timeout:60];(node["railway"="station"]["station"="subway"]({lat-d},{lng-d},{lat+d},{lng+d});'
         f'node["railway"="station"]["subway"="yes"]({lat-d},{lng-d},{lat+d},{lng+d}););out;')
    stations, seen = [], set()
    for e in get(OVERPASS + urllib.parse.quote(q)).get("elements", []):
        name = (e.get("tags") or {}).get("name")
        if name and name not in seen:
            seen.add(name)
            stations.append({"name": name, "lat": e["lat"], "lng": e["lon"]})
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
