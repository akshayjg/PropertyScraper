import os, subprocess, sys
from fastapi.testclient import TestClient
import db
from app.main import create_app, pid_alive
from scraper.models import Listing

def client(tmp_path, spawned):
    p = str(tmp_path / "t.db"); db.connect(p)
    return TestClient(create_app(p, spawn=lambda j, d: spawned.append(j)), base_url="http://127.0.0.1"), p

BODY = {"city": "bengaluru", "mode": "rent", "property_type": "flat", "bhk": [1],
        "localities": ["Koramangala"], "depth": "quick", "refresh": "full", "sites": ["magicbricks"]}

def seed(p):
    conn = db.connect(p)
    for i, price in ((1, 30000), (2, 90000)):
        db.upsert_listing(conn, Listing(portal="magicbricks", listing_id=str(i), url="u", mode="rent",
                          city="bengaluru", property_type="flat", locality="Koramangala", bhk=1, price_inr=price,
                          amenities=["Gym", "Lift"]), "t")
    return conn

def test_meta(tmp_path):
    c, _ = client(tmp_path, [])
    m = c.get("/api/meta").json()
    assert "bengaluru" in m["cities"] and m["depths"]["quick"] == 3
    assert "Koramangala" in m["cities"]["bengaluru"]["localities"]
    assert m["sites"][0]["name"] == "magicbricks" and "pg_room" in m["sites"][0]["supports"]["rent"]

def test_pid_alive():
    assert pid_alive(os.getpid())
    p = subprocess.Popen([sys.executable, "-c", "pass"]); p.wait()
    assert not pid_alive(p.pid)

def test_create_job_and_409_when_running(tmp_path):
    spawned = []; c, p = client(tmp_path, spawned)
    r = c.post("/api/jobs", json=BODY); assert r.status_code == 200 and spawned == [r.json()["job_id"]]
    conn = db.connect(p); db.set_job_status(conn, r.json()["job_id"], "running", pid=os.getpid())
    assert c.post("/api/jobs", json=BODY).status_code == 409

def test_stale_running_job_with_dead_pid_does_not_block(tmp_path):
    spawned = []; c, p = client(tmp_path, spawned)
    j = c.post("/api/jobs", json=BODY).json()["job_id"]
    dead = subprocess.Popen([sys.executable, "-c", "pass"]); dead.wait()
    db.set_job_status(db.connect(p), j, "running", pid=dead.pid)
    assert c.post("/api/jobs", json={**BODY, "depth": "standard"}).status_code == 200   # a different search
    assert db.connect(p).execute("select status from jobs where id=?", (j,)).fetchone()[0] == "failed"

def test_rejects_unknown_site_and_unsupported_type(tmp_path):
    c, _ = client(tmp_path, [])
    assert c.post("/api/jobs", json={**BODY, "sites": ["nope"]}).status_code == 422
    assert c.post("/api/jobs", json={**BODY, "sites": []}).status_code == 422
    assert c.post("/api/jobs", json={**BODY, "mode": "rent", "property_type": "plot"}).status_code == 422
    assert c.post("/api/jobs", json={**BODY, "localities": ["Atlantis"]}).status_code == 422
    assert c.post("/api/jobs", json={**BODY, "depth": "forever"}).status_code == 422

def test_job_status(tmp_path):
    c, p = client(tmp_path, [])
    j = c.post("/api/jobs", json=BODY).json()["job_id"]
    conn = db.connect(p)
    db.save_progress(conn, j, "magicbricks", "k", 1, {"x": 1}, 30)
    db.save_progress(conn, j, "magicbricks", "k", 2, None, 12)
    db.set_health(conn, "magicbricks", "ok", count=42)
    s = c.get(f"/api/jobs/{j}").json()
    assert s["status"] == "queued" and s["sites"]["magicbricks"] == {"pages_done": 2, "listings": 42, "health": "ok"}
    assert c.get("/api/jobs/999").status_code == 404

def test_listings_budget_filter_detail_and_csv(tmp_path):
    c, p = client(tmp_path, [])
    seed(p)
    rows = c.get("/api/listings", params={"city": "bengaluru", "mode": "rent", "budget_max": 50000}).json()
    assert [r["listing_id"] for r in rows] == ["1"]
    rows = c.get("/api/listings", params=[("city", "bengaluru"), ("mode", "rent"), ("bhk", 1), ("bhk", 2),
                                          ("localities", "koramangala"), ("sites", "magicbricks")]).json()
    assert len(rows) == 2
    d = c.get("/api/listings/magicbricks/1").json()
    assert d["price_inr"] == 30000 and d["price_history"][0]["price_inr"] == 30000
    assert c.get("/api/listings/magicbricks/nope").status_code == 404
    csv = c.get("/api/listings.csv", params={"city": "bengaluru", "mode": "rent"})
    assert csv.headers["content-disposition"].startswith("attachment") and "listing_id" in csv.text
    assert "Gym; Lift" in csv.text

def test_health(tmp_path):
    c, p = client(tmp_path, [])
    db.set_health(db.connect(p), "magicbricks", "blocked", error="HTTP 429")
    assert c.get("/api/health").json()[0]["status"] == "blocked"

def _dead_pid():
    d = subprocess.Popen([sys.executable, "-c", "pass"]); d.wait(); return d.pid

def test_interrupted_job_with_same_search_is_resumed_not_restarted(tmp_path):
    spawned = []; c, p = client(tmp_path, spawned)
    j = c.post("/api/jobs", json=BODY).json()["job_id"]
    conn = db.connect(p)
    db.set_job_status(conn, j, "running", pid=_dead_pid())
    db.save_progress(conn, j, "magicbricks", "k", 1, {"groupstart": "30"}, 30)
    r = c.post("/api/jobs", json=BODY).json()
    assert r == {"job_id": j, "resumed": True} and spawned == [j, j]
    row = db.connect(p).execute("select status, pid from jobs where id=?", (j,)).fetchone()
    assert row["status"] == "queued" and row["pid"] is None
    assert c.post("/api/jobs", json=BODY).status_code == 409      # the resumed job now blocks

def test_failed_job_with_different_search_starts_fresh(tmp_path):
    spawned = []; c, p = client(tmp_path, spawned)
    j = c.post("/api/jobs", json=BODY).json()["job_id"]
    db.set_job_status(db.connect(p), j, "running", pid=_dead_pid())
    r = c.post("/api/jobs", json={**BODY, "bhk": [2]}).json()
    assert r["job_id"] != j and not r.get("resumed")

def test_status_of_dead_runner_becomes_failed(tmp_path):
    c, p = client(tmp_path, [])
    j = c.post("/api/jobs", json=BODY).json()["job_id"]
    db.set_job_status(db.connect(p), j, "running", pid=_dead_pid())
    assert c.get(f"/api/jobs/{j}").json()["status"] == "failed"

def test_concurrent_posts_start_only_one_job(tmp_path, monkeypatch):
    import threading
    spawned = []; c, p = client(tmp_path, spawned)
    barrier, orig = threading.Barrier(2), db.running_job
    def slow_running_job(conn):
        r = orig(conn)
        try: barrier.wait(timeout=1)          # both requests reach the check together
        except threading.BrokenBarrierError: pass
        return r
    monkeypatch.setattr(db, "running_job", slow_running_job)
    codes = []
    ts = [threading.Thread(target=lambda: codes.append(c.post("/api/jobs", json=BODY).status_code)) for _ in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(codes) == [200, 409] and len(spawned) == 1

def seed_market(p):
    conn = db.connect(p)
    for i, price in enumerate([40000, 40000, 40000, 40000, 30000]):
        db.upsert_listing(conn, Listing(portal="magicbricks", listing_id=f"m{i}", url=f"u{i}", mode="rent", city="bengaluru",
                          property_type="flat", locality="Koramangala", bhk=2, area_basis="super", super_area_sqft=1000.0,
                          price_inr=price, price_per_sqft=price / 1000, project_name=f"Tower {i}"), "t")
    db.upsert_listing(conn, Listing(portal="nobroker", listing_id="n4", url="nb4", mode="rent", city="bengaluru",
                      property_type="flat", locality="Koramangala", bhk=2, area_basis="super", super_area_sqft=1010.0,
                      price_inr=30500, price_per_sqft=30.2, project_name="Tower 4 Apartments"), "t")

def test_listings_include_deal_and_group_fields(tmp_path):
    c, p = client(tmp_path, [])
    seed_market(p)
    rows = {r["listing_id"]: r for r in c.get("/api/listings", params={"city": "bengaluru", "mode": "rent"}).json()}
    assert rows["m4"]["deal_pct"] > 20 and rows["m0"]["deal_n"] == 6
    assert rows["m4"]["group_id"] == rows["n4"]["group_id"] == "magicbricks/m4" and rows["m4"]["group_size"] == 2
    assert rows["m0"]["group_size"] == 1
    csv = c.get("/api/listings.csv", params={"city": "bengaluru", "mode": "rent"}).text
    assert "deal_pct" in csv.splitlines()[0] and "group_id" in csv.splitlines()[0]

def test_detail_lists_duplicates(tmp_path):
    c, p = client(tmp_path, [])
    seed_market(p)
    d = c.get("/api/listings/nobroker/n4").json()
    assert [(x["portal"], x["listing_id"]) for x in d["duplicates"]] == [("magicbricks", "m4")]
    assert d["deal_median"] is not None

def test_listings_include_age_yield_and_paperwork(tmp_path):
    c, p = client(tmp_path, [])
    conn = db.connect(p)
    for i in range(3):
        db.upsert_listing(conn, Listing(portal="magicbricks", listing_id=f"r{i}", url="u", mode="rent", city="bengaluru",
                          property_type="flat", locality="Koramangala", bhk=2, area_basis="super", super_area_sqft=1000.0,
                          price_inr=30000, price_per_sqft=30.0), "2026-12-20")
    db.upsert_listing(conn, Listing(portal="magicbricks", listing_id="s1", url="u", mode="buy", city="bengaluru",
                      property_type="flat", locality="Koramangala", bhk=2, area_basis="super", super_area_sqft=1200.0,
                      price_inr=9000000, price_per_sqft=7500.0, description="A khata, OC received",
                      posted_date="2026-01-01T00:00:00+00:00"), "2026-12-20")
    r = c.get("/api/listings", params={"city": "bengaluru", "mode": "buy"}).json()[0]
    assert r["est_rent"] == 36000 and r["gross_yield"] == 4.8
    assert r["paperwork"] == ["A khata", "OC"] and r["stale"] is True and r["days_listed"] > 300

# ---- phase 4 routes ----
def client2(tmp_path, **kw):
    p = str(tmp_path / "t.db"); db.connect(p)
    spawned = []
    return TestClient(create_app(p, spawn=lambda j, d: spawned.append(j), **kw), base_url="http://127.0.0.1"), p, spawned

def seed_one(p, **kw):
    base = dict(portal="magicbricks", listing_id="1", url="u", mode="rent", city="bengaluru", property_type="flat",
                locality="Indiranagar", bhk=1, price_inr=30000, lat=12.9719, lng=77.6412)
    base.update(kw)
    db.upsert_listing(db.connect(p), Listing(**base), "2026-12-22T00:00:00+00:00")

def test_shortlist_route_and_starred_filter(tmp_path):
    c, p, _ = client2(tmp_path)
    seed_one(p); seed_one(p, listing_id="2")
    assert c.put("/api/shortlist/magicbricks/1", json={"starred": True, "note": "call owner"}).status_code == 200
    rows = c.get("/api/listings", params={"city": "bengaluru", "mode": "rent", "starred_only": True}).json()
    assert [(r["listing_id"], r["note"]) for r in rows] == [("1", "call owner")]

def test_saved_searches_crud_and_run_now(tmp_path):
    c, p, spawned = client2(tmp_path)
    body = {"name": "1BHK Kora", "schedule": "daily", "sites": ["magicbricks"],
            "filters": {"city": "bengaluru", "mode": "rent", "property_type": "flat", "bhk": [1], "localities": ["Koramangala"],
                        "depth": "quick", "refresh": "quick", "budget_max": 40000}}
    sid = c.post("/api/saved-searches", json=body).json()["id"]
    assert c.get("/api/saved-searches").json()[0]["name"] == "1BHK Kora"
    assert c.patch(f"/api/saved-searches/{sid}", json={"schedule": "weekly"}).json()["schedule"] == "weekly"
    assert c.post(f"/api/saved-searches/{sid}/run").status_code == 200 and len(spawned) == 1
    assert c.post("/api/saved-searches", json={**body, "schedule": "hourly"}).status_code == 422
    assert c.delete(f"/api/saved-searches/{sid}").status_code == 200 and c.get("/api/saved-searches").json() == []

def test_settings_hide_secrets_and_office_geocode(tmp_path):
    c, p, _ = client2(tmp_path, geo_get=lambda url: [{"lat": "12.93", "lon": "77.62", "display_name": "Koramangala, Bengaluru"}])
    c.put("/api/settings", json={"telegram_token": "secret-token", "telegram_chat_id": "42"})
    s = c.get("/api/settings").json()
    assert s["telegram_token"] == "set" and s["telegram_chat_id"] == "42" and "secret-token" not in str(s)
    r = c.put("/api/settings/office", json={"query": "Koramangala"}).json()
    assert r == {"office_lat": 12.93, "office_lng": 77.62, "office_label": "Koramangala, Bengaluru"}

def test_commute_minutes_cached(tmp_path):
    calls = []
    def geo_get(url):
        calls.append(url)
        if "nominatim" in url: return [{"lat": "12.93", "lon": "77.62", "display_name": "Office"}]
        return {"code": "Ok", "durations": [[0, 900]]}
    c, p, _ = client2(tmp_path, geo_get=geo_get)
    seed_one(p)
    c.put("/api/settings/office", json={"query": "Office"})
    assert c.post("/api/commute", json={"keys": ["magicbricks/1"]}).json() == {"magicbricks/1": 15}
    assert c.post("/api/commute", json={"keys": ["magicbricks/1"]}).json() == {"magicbricks/1": 15}
    assert sum("osrm" in u for u in calls) == 1

def test_metro_distance_when_stations_cached(tmp_path):
    import json as _j
    c, p, _ = client2(tmp_path)
    (tmp_path / "metro_bengaluru.json").write_text(_j.dumps([{"name": "Indiranagar", "lat": 12.9784, "lng": 77.6408}]))
    seed_one(p)
    r = c.get("/api/listings", params={"city": "bengaluru", "mode": "rent"}).json()[0]
    assert r["metro_name"] == "Indiranagar" and 0.6 < r["metro_km"] < 0.9

def test_rera_lookup_cached(tmp_path):
    calls = []
    def lookup(name):
        calls.append(name); return [{"registration_no": "PRM/KA/RERA/1", "project_name": name, "status": "Approved"}]
    c, p, _ = client2(tmp_path, rera_lookup=lookup)
    assert c.post("/api/rera", json={"project": "Embassy Glade"}).json()[0]["registration_no"] == "PRM/KA/RERA/1"
    c.post("/api/rera", json={"project": "embassy glade "})
    assert calls == ["Embassy Glade"]

def test_metro_route_reports_unreachable_service(tmp_path):
    def down(url): raise OSError("unreachable")
    c, p, _ = client2(tmp_path, geo_get=down)
    r = c.post("/api/metro", json={"city": "bengaluru"})
    assert r.status_code == 502 and "metro" in r.json()["detail"].lower()

def test_meta_lists_sites_per_city_and_rejects_unsupported_city_site(tmp_path, monkeypatch):
    c, p, _ = client2(tmp_path)
    m = c.get("/api/meta").json()
    assert "magicbricks" in m["cities"]["bengaluru"]["sites"]
    from scraper.sites import SITES
    monkeypatch.setattr(SITES["magicbricks"], "supports_city", lambda city: False)
    assert c.post("/api/jobs", json=BODY).status_code == 422

def test_rera_lookups_run_one_at_a_time_and_errors_are_502_not_cached(tmp_path):
    import threading, time
    active, peak, calls = [0], [0], []
    def lookup(name):
        calls.append(name)
        if name == "Broken":
            raise OSError("rera down")
        active[0] += 1; peak[0] = max(peak[0], active[0]); time.sleep(0.2); active[0] -= 1
        return []
    c, p, _ = client2(tmp_path, rera_lookup=lookup)
    ts = [threading.Thread(target=lambda n=n: c.post("/api/rera", json={"project": n})) for n in ("A", "B")]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert peak[0] == 1
    assert c.post("/api/rera", json={"project": "Broken"}).status_code == 502
    c.post("/api/rera", json={"project": "Broken"})
    assert calls.count("Broken") == 2

def test_office_and_commute_service_failures_are_502(tmp_path):
    def down(url): raise OSError("unreachable")
    c, p, _ = client2(tmp_path, geo_get=down)
    assert c.put("/api/settings/office", json={"query": "Koramangala"}).status_code == 502
    db.set_setting(db.connect(p), "office_lat", "12.9"); db.set_setting(db.connect(p), "office_lng", "77.6")
    seed_one(p)
    assert c.post("/api/commute", json={"keys": ["magicbricks/1"]}).status_code == 502

def test_rejects_when_no_single_site_covers_both_city_and_type(tmp_path):
    c, p, _ = client2(tmp_path)
    body = {**BODY, "city": "pune", "localities": [], "mode": "buy", "property_type": "plot", "bhk": [],
            "sites": ["nobroker", "commonfloor"]}   # NoBroker covers Pune but not plots; CommonFloor has plots but not Pune
    assert c.post("/api/jobs", json=body).status_code == 422


def test_analysis_cached_until_data_changes(tmp_path, monkeypatch):
    import analysis
    calls = []
    orig = analysis.add_groups
    monkeypatch.setattr(analysis, "add_groups", lambda rows, locs: (calls.append(1), orig(rows, locs))[1])
    c, p, _ = client2(tmp_path)
    seed_one(p)
    q = {"city": "bengaluru", "mode": "rent"}
    c.get("/api/listings", params=q); c.get("/api/listings", params=q); c.get("/api/listings/magicbricks/1")
    assert len(calls) == 1
    seed_one(p, listing_id="2")
    c.get("/api/listings", params=q)
    assert len(calls) == 2
    c.put("/api/shortlist/magicbricks/1", json={"starred": True})
    assert c.get("/api/listings", params={**q, "starred_only": True}).json()[0]["starred"] == 1

def test_unknown_host_rejected(tmp_path):
    c, p, _ = client2(tmp_path)
    assert c.get("/api/meta", headers={"Host": "evil.example"}).status_code == 400
    assert c.get("/api/meta", headers={"Host": "127.0.0.1:8000"}).status_code == 200

def test_rera_and_metro_are_post_only(tmp_path):
    c, p, _ = client2(tmp_path, rera_lookup=lambda n: [])
    assert c.get("/api/rera", params={"project": "x"}).status_code == 405
    assert c.get("/api/metro", params={"city": "bengaluru"}).status_code == 405

def test_empty_rera_result_not_cached(tmp_path):
    calls = []
    c, p, _ = client2(tmp_path, rera_lookup=lambda n: calls.append(n) or [])
    c.post("/api/rera", json={"project": "New Tower"}); c.post("/api/rera", json={"project": "New Tower"})
    assert len(calls) == 2

def test_csv_neutralises_formulas(tmp_path):
    c, p, _ = client2(tmp_path)
    seed_one(p, title='=HYPERLINK("http://evil","x")', description="+cmd")
    text = c.get("/api/listings.csv", params={"city": "bengaluru", "mode": "rent"}).text
    assert "'=HYPERLINK" in text and "'+cmd" in text
