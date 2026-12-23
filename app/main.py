"""Local web app: serves the page in web/ and a small JSON API. Run with `python run.py` (binds 127.0.0.1 only)."""
import csv
import io
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

import alerts
import analysis
import db
import geo
from scraper import photos
from scraper.cities import CITIES
from scraper.models import DEPTH_PAGES, PROPERTY_TYPES, SearchQuery
from scraper.sites import SITES

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
QUEUED_GRACE = timedelta(minutes=2)  # a job still 'queued' after this never started


def pid_alive(pid) -> bool:
    if not pid:
        return False
    if os.name == "nt":  # os.kill(pid, 0) would *terminate* the process on Windows
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _spawn(job_id: int, db_path: str) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, "-m", "scraper.runner", "--job", str(job_id), "--db", db_path],
                     cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)


def runner_dead(row) -> bool:
    """True when a queued/running job has no live runner process behind it."""
    if row["pid"] is None:
        return datetime.now(timezone.utc) - datetime.fromisoformat(row["started"]) > QUEUED_GRACE
    return not pid_alive(row["pid"])


def _cell(v):
    """Spreadsheet-safe CSV cell: text starting with = + - @ would run as a formula in Excel."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v


class JobIn(BaseModel):
    city: str
    mode: str
    property_type: str
    bhk: list[int] = []
    localities: list[str] = []
    depth: str = "standard"
    refresh: str = "full"
    sites: list[str]


def _validate(j: JobIn) -> None:
    def bad(msg):
        raise HTTPException(422, msg)
    if j.city not in CITIES:
        bad(f"unknown city {j.city}")
    if j.mode not in ("buy", "rent"):
        bad("mode must be buy or rent")
    if j.property_type not in PROPERTY_TYPES:
        bad(f"unknown property type {j.property_type}")
    if any(not 1 <= n <= 10 for n in j.bhk):
        bad("bhk must be 1-10")
    unknown = set(j.localities) - set(CITIES[j.city]["localities"])
    if unknown:
        bad(f"unknown localities: {', '.join(sorted(unknown))}")
    if j.depth not in DEPTH_PAGES:
        bad(f"depth must be one of {', '.join(DEPTH_PAGES)}")
    if j.refresh not in ("full", "quick"):
        bad("refresh must be full or quick")
    if not j.sites or any(s not in SITES for s in j.sites):
        bad("choose at least one known site")
    if not any(SITES[s].supports_city(j.city) for s in j.sites):
        bad(f"none of the chosen sites cover {CITIES[j.city]['label']}")
    if not any(j.property_type in SITES[s].SUPPORTS.get(j.mode, ()) for s in j.sites):
        bad(f"none of the chosen sites list {j.property_type} for {j.mode}")
    if not any(SITES[s].supports_city(j.city) and j.property_type in SITES[s].SUPPORTS.get(j.mode, ()) for s in j.sites):
        bad(f"none of the chosen sites list {j.property_type} for {j.mode} in {CITIES[j.city]['label']}")


SECRET_SETTINGS = {"telegram_token", "smtp_password"}
SETTING_KEYS = {"telegram_token", "telegram_chat_id", "smtp_host", "smtp_port", "smtp_user", "smtp_password", "email_to"}
SCHEDULES = ("off", "daily", "weekly")
SCHEDULER_EVERY_S = 60


class SavedSearchIn(BaseModel):
    name: str
    filters: dict
    sites: list[str]
    schedule: str = "daily"


def create_app(db_path: str = "data/listings.db", spawn=None, scheduler=False, geo_get=None, rera_lookup=None,
               photo_downloads=False) -> FastAPI:
    spawn = spawn or _spawn
    data_dir = Path(db_path).parent
    data_dir.mkdir(parents=True, exist_ok=True)
    db.connect(db_path).close()
    geo_get = geo_get or geo.get_json
    rera_lock, osrm_lock = threading.Lock(), threading.Lock()  # one request at a time to RERA and to OSRM
    if rera_lookup is None:
        from scraper import rera
        from scraper.fetch import Fetcher
        rera_fetcher = Fetcher(rera.NAME, rera.BASE_URL, data_dir=str(data_dir))  # one fetcher: one pacing clock

        def rera_lookup(name):
            return rera.lookup_project(name, rera_fetcher)

    @asynccontextmanager
    async def lifespan(_app):
        stop = threading.Event()
        if scheduler:  # saved searches run on their schedule while the app is open
            threading.Thread(target=_scheduler_loop, args=(stop,), daemon=True, name="scheduler").start()
        if photo_downloads:  # one downloader per site, so each image server sees one request at a time
            for name in SITES:
                threading.Thread(target=photos.download_loop, args=(db_path, str(data_dir), name, stop),
                                 daemon=True, name=f"photos-{name}").start()
        yield
        stop.set()

    app = FastAPI(title="India Property Scraper", lifespan=lifespan)
    # only this machine's own names: blocks "DNS rebinding" pages that point a hostile domain at 127.0.0.1
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    analysed_cache = {}  # (city, mode) -> (data stamp, rows by key)
    job_lock = threading.Lock()  # check-then-create must be atomic, or two clicks start two runners
    app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")
    app.mount("/photos", StaticFiles(directory=data_dir / "photos", check_dir=False), name="photos")

    def _with_photos(r):
        """photos: downloaded copies when there are any, else the sites' own full-size links."""
        files = r.get("photo_files") or []
        base = "/" + photos.folder("", r["portal"], r["listing_id"]).as_posix()
        return {**r, "photos": [f"{base}/{f}" for f in files] if files else (r.get("image_urls") or [])}

    def conn():
        return db.connect(db_path)

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/api/meta")
    def meta():
        return {"cities": {k: {"label": v["label"], "center": v["center"], "localities": v["localities"],
                               "sites": [m.NAME for m in SITES.values() if m.supports_city(k)]}
                           for k, v in CITIES.items()},
                "sites": [{"name": m.NAME, "label": m.LABEL, "supports": m.SUPPORTS} for m in SITES.values()],
                "property_types": PROPERTY_TYPES, "depths": DEPTH_PAGES}

    @app.post("/api/jobs")
    def create_job(body: JobIn):
        _validate(body)
        q = SearchQuery(body.city, body.mode, body.property_type, tuple(body.bhk), tuple(body.localities),
                        body.depth, body.refresh)
        with job_lock:
            c = conn()
            running = db.running_job(c)
            if running is not None and not runner_dead(running):
                raise HTTPException(409, "a scrape is already running")
            # an interrupted or failed run of the very same search continues from its saved pages
            last = running or c.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 1").fetchone()
            if (last is not None and last["status"] in ("queued", "running", "failed")
                    and last["query_json"] == db.query_json(q) and last["sites_json"] == json.dumps(body.sites)):
                db.requeue_job(c, last["id"])
                spawn(last["id"], db_path)
                return {"job_id": last["id"], "resumed": True}
            if running is not None:
                db.set_job_status(c, running["id"], "failed")  # crashed or never started: don't block forever
            job_id = db.create_job(c, q, body.sites)
            spawn(job_id, db_path)
            return {"job_id": job_id}

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: int):
        c = conn()
        row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such job")
        if row["status"] in ("queued", "running") and runner_dead(row):
            db.set_job_status(c, job_id, "failed")  # the runner crashed; don't let the page poll forever
            row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        sites = {}
        for s in json.loads(row["sites_json"]):
            pages = c.execute("SELECT count(*) FROM job_progress WHERE job_id=? AND site=?", (job_id, s)).fetchone()[0]
            h = c.execute("SELECT * FROM site_health WHERE site=?", (s,)).fetchone()
            sites[s] = {"pages_done": pages, "listings": h["last_count"] if h else None,
                        "health": h["status"] if h else None}
        return {"status": row["status"], "sites": sites}

    def _filters(city, mode, property_type, bhk, localities, budget_min, budget_max, sites):
        return dict(city=city, mode=mode, property_type=property_type, bhk=tuple(bhk or ()),
                    localities=tuple(localities or ()), budget_min=budget_min, budget_max=budget_max,
                    sites=tuple(sites or ()))

    def _stamp(c, city):
        """Changes whenever anything the analysis reads changes: listings, shortlist, metro stations."""
        n, newest = c.execute("SELECT count(*), max(last_seen) FROM listings WHERE city=?", (city,)).fetchone()
        starred = c.execute("SELECT count(*), max(updated) FROM shortlist").fetchone()
        stations = data_dir / f"metro_{city}.json"
        return n, newest, tuple(starred), stations.stat().st_mtime if stations.exists() else None

    def _analysed(c, city, mode):
        """Every stored row of this city+mode with deal score, duplicates, yield etc.; recomputed only after changes."""
        stamp = _stamp(c, city)
        hit = analysed_cache.get((city, mode))
        if hit and hit[0] == stamp:
            return hit[1]
        result = _analyse(c, city, mode)
        analysed_cache[(city, mode)] = (stamp, result)
        return result

    def _analyse(c, city, mode):
        population = db.query_listings(c, city=city, mode=mode, limit=100000)
        localities = CITIES.get(city, {}).get("localities", [])
        analysis.add_deal_scores(population, population, localities)
        analysis.add_groups(population, localities)
        analysis.add_listing_age(population)
        if mode == "buy":
            analysis.add_rental_yield(population, db.query_listings(c, city=city, mode="rent", limit=100000), localities)
        stations_file = data_dir / f"metro_{city}.json"
        stations = json.loads(stations_file.read_text(encoding="utf-8")) if stations_file.exists() else []
        for r in population:
            r["paperwork"] = analysis.paperwork_flags(r)
            r["metro_name"], r["metro_km"] = geo.nearest_station(r.get("lat"), r.get("lng"), stations)
        return {f"{r['portal']}/{r['listing_id']}": r for r in population}

    def _with_analysis(c, rows, city, mode):
        known = _analysed(c, city, mode)
        return [_with_photos({**known.get(f"{r['portal']}/{r['listing_id']}", r),
                              **{k: r[k] for k in ("starred", "status", "note", "photo_files")}}) for r in rows]

    @app.get("/api/listings")
    def listings(city: str, mode: str, property_type: str | None = None, bhk: list[int] = Query(None),
                 localities: list[str] = Query(None), budget_min: int | None = None, budget_max: int | None = None,
                 sites: list[str] = Query(None), starred_only: bool = False):
        c = conn()
        rows = db.query_listings(c, **_filters(city, mode, property_type, bhk, localities, budget_min, budget_max, sites),
                                 starred_only=starred_only)
        return _with_analysis(c, rows, city, mode)

    @app.get("/api/listings.csv")
    def listings_csv(city: str, mode: str, property_type: str | None = None, bhk: list[int] = Query(None),
                     localities: list[str] = Query(None), budget_min: int | None = None, budget_max: int | None = None,
                     sites: list[str] = Query(None)):
        c = conn()
        rows = _with_analysis(c, db.query_listings(c, **_filters(city, mode, property_type, bhk, localities, budget_min,
                                                                  budget_max, sites), limit=100000), city, mode)
        buf = io.StringIO()
        w = csv.DictWriter(buf, extrasaction="ignore", fieldnames=db.LISTING_COLS + [
            "first_seen", "last_seen", "deal_pct", "deal_median", "deal_n", "deal_flag",
            "group_id", "group_size", "days_listed", "stale", "est_rent", "gross_yield", "paperwork"])
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(v) for k, v in {**r, "amenities": "; ".join(r["amenities"]),
                                                 "image_urls": " ".join(r.get("image_urls") or []),
                                                 "paperwork": "; ".join(r.get("paperwork") or [])}.items()})
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",  # BOM so Excel shows ₹
                        headers={"Content-Disposition": "attachment; filename=listings.csv"})

    @app.get("/api/listings/{portal}/{listing_id}")
    def listing_detail(portal: str, listing_id: str):
        c = conn()
        r = c.execute("SELECT * FROM listings WHERE portal=? AND listing_id=?", (portal, listing_id)).fetchone()
        if r is None:
            raise HTTPException(404, "no such listing")
        known = _analysed(c, r["city"], r["mode"])
        row = known.get(f"{portal}/{listing_id}", db._row(r))
        group = [m for m in known.values() if m.get("group_id") == row.get("group_id")]
        duplicates = [{k: m.get(k) for k in ("portal", "listing_id", "url", "price_inr")} for m in group
                      if (m["portal"], m["listing_id"]) != (portal, listing_id)]
        ph = c.execute("SELECT files_json FROM photos WHERE portal=? AND listing_id=?", (portal, listing_id)).fetchone()
        row = _with_photos({**row, "photo_files": json.loads(ph[0]) if ph else []})
        return {**row, "duplicates": duplicates, "price_history": db.price_history_for(c, portal, listing_id)}

    @app.get("/api/health")
    def health():
        return [dict(r) for r in conn().execute("SELECT * FROM site_health ORDER BY site")]

    # ---- shortlist --------------------------------------------------------------------------------
    @app.put("/api/shortlist/{portal}/{listing_id}")
    def shortlist(portal: str, listing_id: str, body: dict):
        if body.get("status") not in (None, "", "to visit", "visited", "contacted", "rejected"):
            raise HTTPException(422, "unknown status")
        db.set_shortlist(conn(), portal, listing_id, starred=body.get("starred"), status=body.get("status"),
                         note=body.get("note"))
        return {"ok": True}

    # ---- saved searches and the scheduler -----------------------------------------------------------
    def _check_saved(body: SavedSearchIn):
        if body.schedule not in SCHEDULES:
            raise HTTPException(422, f"schedule must be one of {', '.join(SCHEDULES)}")
        f = body.filters
        _validate(JobIn(city=f.get("city", ""), mode=f.get("mode", ""), property_type=f.get("property_type", ""),
                        bhk=f.get("bhk") or [], localities=f.get("localities") or [], depth=f.get("depth", "standard"),
                        refresh=f.get("refresh", "quick"), sites=body.sites))

    @app.get("/api/saved-searches")
    def list_saved():
        return db.saved_searches(conn())

    @app.post("/api/saved-searches")
    def create_saved(body: SavedSearchIn):
        _check_saved(body)
        return {"id": db.save_search(conn(), body.name.strip() or "My search", body.filters, body.sites, body.schedule)}

    @app.patch("/api/saved-searches/{search_id}")
    def patch_saved(search_id: int, body: dict):
        if "schedule" in body and body["schedule"] not in SCHEDULES:
            raise HTTPException(422, "bad schedule")
        c = conn()
        db.update_saved_search(c, search_id, **{k: v for k, v in body.items() if k in ("name", "schedule")})
        found = [s for s in db.saved_searches(c) if s["id"] == search_id]
        if not found:
            raise HTTPException(404, "no such saved search")
        return found[0]

    @app.delete("/api/saved-searches/{search_id}")
    def delete_saved(search_id: int):
        db.delete_saved_search(conn(), search_id)
        return {"ok": True}

    @app.post("/api/saved-searches/{search_id}/run")
    def run_saved(search_id: int):
        found = [s for s in db.saved_searches(conn()) if s["id"] == search_id]
        if not found:
            raise HTTPException(404, "no such saved search")
        s, f = found[0], found[0]["filters"]
        job = create_job(JobIn(city=f["city"], mode=f["mode"], property_type=f["property_type"], bhk=f.get("bhk") or [],
                               localities=f.get("localities") or [], depth=f.get("depth", "standard"),
                               refresh=f.get("refresh", "quick"), sites=s["sites"]))
        db.update_saved_search(conn(), search_id, last_run=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               last_job_id=job["job_id"])
        return job

    def _scheduler_loop(stop):
        c = conn()
        while not stop.wait(SCHEDULER_EVERY_S):
            try:
                with job_lock:
                    alerts.tick(c, spawn=lambda j: spawn(j, db_path),
                                now=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                analyse=lambda city, mode: list(_analysed(c, city, mode).values()),
                                notify=lambda text: alerts.send(db.get_settings(c), text), alive=pid_alive,
                                dead=runner_dead)
            except Exception:  # a failed alert must not stop future runs
                import logging
                logging.getLogger("scheduler").exception("scheduler tick failed")

    # ---- settings: alert channels and office location -------------------------------------------------
    @app.get("/api/settings")
    def get_settings():
        s = db.get_settings(conn())
        return {k: ("set" if k in SECRET_SETTINGS and v else v) for k, v in s.items()}

    @app.put("/api/settings")
    def put_settings(body: dict):
        c = conn()
        for k, v in body.items():
            if k in SETTING_KEYS and not (k in SECRET_SETTINGS and v == "set"):  # "set" = unchanged secret
                db.set_setting(c, k, str(v).strip())
        return get_settings()

    @app.post("/api/settings/test-alert")
    def test_alert():
        used = alerts.send(db.get_settings(conn()), "Test alert from Property Scraper. Alerts are working.")
        if not used:
            raise HTTPException(422, "no alert channel is set up yet")
        return {"sent": used}

    @app.put("/api/settings/office")
    def set_office(body: dict):
        try:
            hit = geo.geocode(str(body.get("query", "")).strip(), geo_get) if str(body.get("query", "")).strip() else None
        except (OSError, ValueError) as e:
            raise HTTPException(502, f"the map search service isn't answering right now ({e})")
        if hit is None:
            raise HTTPException(422, "couldn't find that place; try adding the area and city")
        c = conn()
        for k, v in zip(("office_lat", "office_lng", "office_label"), hit):
            db.set_setting(c, k, str(v))
        return {"office_lat": hit[0], "office_lng": hit[1], "office_label": hit[2]}

    @app.post("/api/commute")
    def commute(body: dict):
        c, s = conn(), db.get_settings(conn())
        if not s.get("office_lat"):
            raise HTTPException(422, "set your office location first")
        office = (float(s["office_lat"]), float(s["office_lng"]))
        okey = f"{office[0]:.5f},{office[1]:.5f}"
        out, todo = {}, []
        for k in list(body.get("keys") or [])[:300]:
            portal, _, lid = k.partition("/")
            hit = c.execute("SELECT minutes FROM commute WHERE portal=? AND listing_id=? AND office=?", (portal, lid, okey)).fetchone()
            if hit:
                out[k] = hit["minutes"]
                continue
            row = c.execute("SELECT lat, lng FROM listings WHERE portal=? AND listing_id=?", (portal, lid)).fetchone()
            if row and row["lat"] is not None:
                todo.append((k, portal, lid, (row["lat"], row["lng"])))
            else:
                out[k] = None
        with osrm_lock:
            for i in range(0, len(todo), 90):  # OSRM's public server takes ~100 points per request
                batch = todo[i:i + 90]
                try:
                    mins_list = geo.drive_minutes(office, [b[3] for b in batch], geo_get)
                except (OSError, ValueError) as e:
                    raise HTTPException(502, f"the routing service isn't answering right now ({e})")
                for (k, portal, lid, _), mins in zip(batch, mins_list):
                    out[k] = mins
                    if mins is not None:
                        c.execute("INSERT OR REPLACE INTO commute VALUES (?,?,?,?)", (portal, lid, okey, mins))
                c.commit()  # keep what's done even if a later batch fails
        return out

    @app.post("/api/metro")  # POST: a page on another site can't trigger it with an <img> tag
    def metro(body: dict):
        city = str(body.get("city", ""))
        if city not in CITIES:
            raise HTTPException(422, "unknown city")
        try:
            return {"stations": len(geo.metro_stations(city, CITIES[city]["center"], str(data_dir), geo_get))}
        except (OSError, ValueError) as e:
            raise HTTPException(502, f"couldn't load metro stations from OpenStreetMap right now ({e})")

    # ---- RERA ------------------------------------------------------------------------------------------
    @app.post("/api/rera")  # POST: each lookup downloads MBs, so other sites mustn't be able to trigger it
    def rera_check(body: dict):
        name = " ".join(str(body.get("project", "")).split())
        if not name:
            raise HTTPException(422, "project name needed")
        c = conn()
        hit = c.execute("SELECT result_json FROM rera_cache WHERE name=?", (name.lower(),)).fetchone()
        if hit:
            return json.loads(hit["result_json"])
        with rera_lock:
            try:
                result = rera_lookup(name)
            except Exception as e:  # network trouble or a block: tell the page, cache nothing
                raise HTTPException(502, f"couldn't check RERA right now ({e})")
        if result:  # "not found" isn't cached: the project may be registered later
            c.execute("INSERT OR REPLACE INTO rera_cache VALUES (?,?,?)",
                      (name.lower(), json.dumps(result), datetime.now(timezone.utc).isoformat(timespec="seconds")))
            c.commit()
        return result

    return app


app = create_app(scheduler=True, photo_downloads=True)
