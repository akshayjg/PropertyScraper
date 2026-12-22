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

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import analysis
import db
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
    if not any(j.property_type in SITES[s].SUPPORTS.get(j.mode, ()) for s in j.sites):
        bad(f"none of the chosen sites list {j.property_type} for {j.mode}")


def create_app(db_path: str = "data/listings.db", spawn=None) -> FastAPI:
    spawn = spawn or _spawn
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    db.connect(db_path).close()
    app = FastAPI(title="India Property Scraper")
    job_lock = threading.Lock()  # check-then-create must be atomic, or two clicks start two runners
    app.mount("/static", StaticFiles(directory=WEB, check_dir=False), name="static")

    def conn():
        return db.connect(db_path)

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/api/meta")
    def meta():
        return {"cities": {k: {"label": v["label"], "center": v["center"], "localities": v["localities"]}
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

    def _analysed(c, city, mode):
        """Every stored row of this city+mode, with deal score and duplicate group filled in."""
        population = db.query_listings(c, city=city, mode=mode, limit=100000)
        localities = CITIES.get(city, {}).get("localities", [])
        analysis.add_deal_scores(population, population, localities)
        analysis.add_groups(population, localities)
        analysis.add_listing_age(population)
        if mode == "buy":
            analysis.add_rental_yield(population, db.query_listings(c, city=city, mode="rent", limit=100000), localities)
        for r in population:
            r["paperwork"] = analysis.paperwork_flags(r)
        return {f"{r['portal']}/{r['listing_id']}": r for r in population}

    def _with_analysis(c, rows, city, mode):
        known = _analysed(c, city, mode)
        return [known.get(f"{r['portal']}/{r['listing_id']}", r) for r in rows]

    @app.get("/api/listings")
    def listings(city: str, mode: str, property_type: str | None = None, bhk: list[int] = Query(None),
                 localities: list[str] = Query(None), budget_min: int | None = None, budget_max: int | None = None,
                 sites: list[str] = Query(None)):
        c = conn()
        rows = db.query_listings(c, **_filters(city, mode, property_type, bhk, localities, budget_min, budget_max, sites))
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
            "first_seen", "last_seen", "price_history_count", "deal_pct", "deal_median", "deal_n", "deal_flag",
            "group_id", "group_size", "days_listed", "stale", "est_rent", "gross_yield", "paperwork"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "amenities": "; ".join(r["amenities"]), "paperwork": "; ".join(r.get("paperwork") or [])})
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
        return {**row, "duplicates": duplicates, "price_history": db.price_history_for(c, portal, listing_id)}

    @app.get("/api/health")
    def health():
        return [dict(r) for r in conn().execute("SELECT * FROM site_health ORDER BY site")]

    return app


app = create_app()
