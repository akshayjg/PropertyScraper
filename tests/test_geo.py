import geo

def test_geocode_uses_nominatim_first_hit():
    calls = []
    def get_json(url):
        calls.append(url); return [{"lat": "12.97", "lon": "77.59", "display_name": "MG Road, Bengaluru"}]
    assert geo.geocode("MG Road Bengaluru", get_json) == (12.97, 77.59, "MG Road, Bengaluru")
    assert calls[0].startswith("https://nominatim.openstreetmap.org/search?") and "MG+Road" in calls[0]
    assert geo.geocode("nowhere", lambda u: []) is None

def test_metro_stations_from_overpass_and_cache(tmp_path):
    calls = []
    def get_json(url):
        calls.append(url)
        return {"elements": [{"lat": 12.976, "lon": 77.639, "tags": {"name": "Indiranagar"}},
                             {"lat": 12.98, "lon": 77.6, "tags": {}}]}
    st = geo.metro_stations("bengaluru", (12.97, 77.59), str(tmp_path), get_json)
    assert st == [{"name": "Indiranagar", "lat": 12.976, "lng": 77.639}]
    assert geo.metro_stations("bengaluru", (12.97, 77.59), str(tmp_path), get_json) == st and len(calls) == 1

def test_nearest_station_km():
    st = [{"name": "Indiranagar", "lat": 12.9784, "lng": 77.6408}, {"name": "MG Road", "lat": 12.9755, "lng": 77.6068}]
    name, km = geo.nearest_station(12.9719, 77.6412, st)
    assert name == "Indiranagar" and 0.6 < km < 0.9
    assert geo.nearest_station(None, None, st) == (None, None)

def test_drive_minutes_osrm_table():
    def get_json(url):
        assert url.startswith("https://router.project-osrm.org/table/v1/driving/77.6,12.9;77.5,12.8;77.4,12.7?sources=0")
        return {"code": "Ok", "durations": [[0, 1200, None]]}
    assert geo.drive_minutes((12.9, 77.6), [(12.8, 77.5), (12.7, 77.4)], get_json) == [20, None]

def test_metro_tries_next_overpass_mirror(tmp_path):
    calls = []
    def get_json(url):
        calls.append(url)
        if len(calls) == 1:
            raise OSError("406 Not Acceptable")
        return {"elements": [{"lat": 12.976, "lon": 77.639, "tags": {"name": "Indiranagar"}}]}
    assert geo.metro_stations("bengaluru", (12.97, 77.59), str(tmp_path), get_json)[0]["name"] == "Indiranagar"
    assert calls[0].split("?")[0] != calls[1].split("?")[0]

def test_geocode_retries_shorter_forms(monkeypatch):
    monkeypatch.setattr(geo.time, "sleep", lambda s: None)
    seen = []
    def get_json(url):
        seen.append(url)
        return [{"lat": "12.93", "lon": "77.69", "display_name": "Embassy TechVillage"}] if "Bellandur" not in url else []
    assert geo.geocode("Embassy Tech Village, Bellandur, Bengaluru", get_json)[2] == "Embassy TechVillage"
    assert len(seen) == 2
