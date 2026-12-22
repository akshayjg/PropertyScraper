"""Local web app: serves the page in web/ and a small JSON API. Run with `python run.py` (binds 127.0.0.1 only)."""
import csv
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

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
        c = conn()
        running = db.running_job(c)
        if running is not None:
            started = datetime.fromisoformat(running["started"])
            never_started = running["pid"] is None and datetime.now(timezone.utc) - started > QUEUED_GRACE
            if never_started or (running["pid"] is not None and not pid_alive(running["pid"])):
                db.set_job_status(c, running["id"], "failed")  # crashed or never started: don't block forever
            else:
                raise HTTPException(409, "a scrape is already running")
        q = SearchQuery(body.city, body.mode, body.property_type, tuple(body.bhk), tuple(body.localities),
                        body.depth, body.refresh)
        job_id = db.create_job(c, q, body.sites)
        spawn(job_id, db_path)
        return {"job_id": job_id}

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: int):
        c = conn()
        row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such job")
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

    @app.get("/api/listings")
    def listings(city: str, mode: str, property_type: str | None = None, bhk: list[int] = Query(None),
                 localities: list[str] = Query(None), budget_min: int | None = None, budget_max: int | None = None,
                 sites: list[str] = Query(None)):
        return db.query_listings(conn(), **_filters(city, mode, property_type, bhk, localities, budget_min,
                                                    budget_max, sites))

    @app.get("/api/listings.csv")
    def listings_csv(city: str, mode: str, property_type: str | None = None, bhk: list[int] = Query(None),
                     localities: list[str] = Query(None), budget_min: int | None = None, budget_max: int | None = None,
                     sites: list[str] = Query(None)):
        rows = db.query_listings(conn(), **_filters(city, mode, property_type, bhk, localities, budget_min,
                                                    budget_max, sites), limit=100000)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=db.LISTING_COLS + ["first_seen", "last_seen", "price_history_count"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "amenities": "; ".join(r["amenities"])})
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",  # BOM so Excel shows ₹
                        headers={"Content-Disposition": "attachment; filename=listings.csv"})

    @app.get("/api/listings/{portal}/{listing_id}")
    def listing_detail(portal: str, listing_id: str):
        c = conn()
        r = c.execute("SELECT * FROM listings WHERE portal=? AND listing_id=?", (portal, listing_id)).fetchone()
        if r is None:
            raise HTTPException(404, "no such listing")
        return {**db._row(r), "price_history": db.price_history_for(c, portal, listing_id)}

    @app.get("/api/health")
    def health():
        return [dict(r) for r in conn().execute("SELECT * FROM site_health ORDER BY site")]

    return app


app = create_app()
