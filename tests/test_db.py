import db
from scraper.models import Listing, SearchQuery

def L(**kw):
    base = dict(portal="magicbricks", listing_id="1", url="u", mode="rent", city="bengaluru",
                property_type="flat", locality="Block 3rd Koramangala", bhk=1, price_inr=40000)
    base.update(kw); return Listing(**base)

def test_upsert_new_then_same_price_then_changed(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    assert db.upsert_listing(c, L(), "2026-12-22T10:00:00") is True
    assert db.upsert_listing(c, L(), "2026-12-22T11:00:00") is False      # repeat on another page
    db.upsert_listing(c, L(price_inr=38000), "2026-12-23T10:00:00")
    hist = db.price_history_for(c, "magicbricks", "1")
    assert [h["price_inr"] for h in hist] == [40000, 38000]
    row = db.query_listings(c, city="bengaluru", mode="rent")[0]
    assert row["first_seen"] == "2026-12-22T10:00:00" and row["last_seen"] == "2026-12-23T10:00:00"

def test_amenities_round_trip_as_list(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(amenities=["Gym", "Pool"]), "t")
    assert db.query_listings(c, city="bengaluru", mode="rent")[0]["amenities"] == ["Gym", "Pool"]

def test_query_filters_budget_and_locality_substring(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(listing_id="1", price_inr=40000), "t")
    db.upsert_listing(c, L(listing_id="2", price_inr=90000, locality="Whitefield"), "t")
    ids = [r["listing_id"] for r in db.query_listings(c, city="bengaluru", mode="rent",
           localities=("koramangala",), budget_max=50000)]
    assert ids == ["1"]

def test_query_filters_type_bhk_sites(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(listing_id="1", bhk=1), "t")
    db.upsert_listing(c, L(listing_id="2", bhk=3), "t")
    db.upsert_listing(c, L(listing_id="3", bhk=1, property_type="house_villa"), "t")
    db.upsert_listing(c, L(listing_id="4", bhk=1, portal="other"), "t")
    ids = sorted(r["listing_id"] for r in db.query_listings(c, city="bengaluru", mode="rent",
                 property_type="flat", bhk=(1,), sites=("magicbricks",)))
    assert ids == ["1"]

def test_progress_resume_returns_last_cursor(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), ["magicbricks"])
    assert db.last_progress(c, j, "magicbricks", "k") is None
    db.save_progress(c, j, "magicbricks", "k", 1, {"groupstart": "30"}, 30)
    db.save_progress(c, j, "magicbricks", "k", 2, {"groupstart": "60"}, 30)
    assert db.last_progress(c, j, "magicbricks", "k") == (2, {"groupstart": "60"})

def test_job_status_and_running_job(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    assert db.running_job(c) is None
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), ["magicbricks"])
    assert db.running_job(c)["status"] == "queued"   # a queued job blocks a second start
    db.set_job_status(c, j, "running", pid=123)
    r = db.running_job(c)
    assert r["id"] == j and r["pid"] == 123
    db.set_job_status(c, j, "done")
    assert db.running_job(c) is None

def test_health(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.set_health(c, "magicbricks", "blocked", error="429", now="t1")
    db.set_health(c, "magicbricks", "ok", count=30, now="t2")
    row = c.execute("select * from site_health").fetchone()
    assert row["status"] == "ok" and row["last_count"] == 30 and row["last_run"] == "t2"

def test_connect_adds_missing_listing_columns_to_old_database(tmp_path):
    import sqlite3
    p = str(tmp_path / "old.db")
    old = sqlite3.connect(p)
    old.execute("CREATE TABLE listings (portal, listing_id, url, mode, city, property_type, first_seen, last_seen, PRIMARY KEY (portal, listing_id))")
    old.execute("INSERT INTO listings VALUES ('mb','1','u','rent','bengaluru','flat','t','t')")
    old.commit(); old.close()
    c = db.connect(p)
    cols = {r[1] for r in c.execute("PRAGMA table_info(listings)")}
    assert set(db.LISTING_COLS) <= cols
    db.upsert_listing(c, L(portal="mb", listing_id="1", geo_approx=True), "t2")
    assert db.query_listings(c, city="bengaluru", mode="rent")[0]["geo_approx"] == 1

def test_query_listings_returns_previous_price(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(price_inr=40000), "2026-12-01")
    db.upsert_listing(c, L(price_inr=38000), "2026-12-05")
    db.upsert_listing(c, L(listing_id="2", price_inr=10000), "2026-12-05")
    rows = {r["listing_id"]: r for r in db.query_listings(c, city="bengaluru", mode="rent")}
    assert rows["1"]["prev_price"] == 40000 and rows["2"]["prev_price"] is None

def test_shortlist_star_note_status_and_filter(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(listing_id="1"), "t"); db.upsert_listing(c, L(listing_id="2"), "t")
    db.set_shortlist(c, "magicbricks", "1", starred=True, status="visited", note="nice light")
    rows = {r["listing_id"]: r for r in db.query_listings(c, city="bengaluru", mode="rent")}
    assert rows["1"]["starred"] == 1 and rows["1"]["status"] == "visited" and rows["1"]["note"] == "nice light"
    assert rows["2"]["starred"] in (None, 0)
    assert [r["listing_id"] for r in db.query_listings(c, city="bengaluru", mode="rent", starred_only=True)] == ["1"]
    db.set_shortlist(c, "magicbricks", "1", starred=False)
    assert db.query_listings(c, city="bengaluru", mode="rent", starred_only=True) == []
    assert db.query_listings(c, city="bengaluru", mode="rent")[0]["note"] in ("nice light", None)

def test_saved_searches_and_settings(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    sid = db.save_search(c, "1BHK Kora", {"city": "bengaluru", "mode": "rent", "property_type": "flat", "bhk": [1]},
                         ["magicbricks"], "daily")
    s = db.saved_searches(c)[0]
    assert s["id"] == sid and s["schedule"] == "daily" and s["filters"]["bhk"] == [1] and s["sites"] == ["magicbricks"]
    db.update_saved_search(c, sid, schedule="weekly", last_run="2026-12-22T00:00:00+00:00", last_job_id=7)
    assert db.saved_searches(c)[0]["schedule"] == "weekly" and db.saved_searches(c)[0]["last_job_id"] == 7
    db.delete_saved_search(c, sid)
    assert db.saved_searches(c) == []
    db.set_setting(c, "telegram_chat_id", "123")
    assert db.get_settings(c) == {"telegram_chat_id": "123"}

def test_schema_setup_runs_once_per_database_file(tmp_path):
    import sqlite3
    p = str(tmp_path / "t.db")
    db.connect(p)
    raw = sqlite3.connect(p); raw.execute("DROP TABLE settings"); raw.commit(); raw.close()
    c = db.connect(p)          # same file, same process: setup is skipped
    assert c.execute("select count(*) from sqlite_master where name='settings'").fetchone()[0] == 0
