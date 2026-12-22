"""SQLite storage: listings (upserted), price history, jobs, resume progress, site health."""
import json
import sqlite3
from dataclasses import asdict, fields
from datetime import datetime, timezone

from scraper.models import Listing, SearchQuery

LISTING_COLS = [f.name for f in fields(Listing)]

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS listings (
  {", ".join(LISTING_COLS)}, first_seen, last_seen,
  PRIMARY KEY (portal, listing_id));
CREATE INDEX IF NOT EXISTS ix_listings_search ON listings(city, mode, property_type);
CREATE TABLE IF NOT EXISTS price_history (portal, listing_id, price_inr, seen_at);
CREATE INDEX IF NOT EXISTS ix_ph ON price_history(portal, listing_id);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY, query_json, sites_json, status, pid, started, finished);
CREATE TABLE IF NOT EXISTS job_progress (
  job_id, site, search_key, page, cursor_json, count, done,
  PRIMARY KEY (job_id, site, search_key, page));
CREATE TABLE IF NOT EXISTS job_seen (job_id, site, listing_id, PRIMARY KEY (job_id, site, listing_id));
CREATE TABLE IF NOT EXISTS site_health (site PRIMARY KEY, last_run, last_count, status, last_error);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    have = {r[1] for r in conn.execute("PRAGMA table_info(listings)")}
    for col in LISTING_COLS:  # databases from older versions get new Listing fields added
        if col not in have:
            conn.execute(f"ALTER TABLE listings ADD COLUMN {col}")
    conn.commit()
    return conn


def upsert_listing(conn, l: Listing, now: str) -> bool:
    row = asdict(l)
    row["amenities"] = json.dumps(row["amenities"], ensure_ascii=False)
    old = conn.execute("SELECT price_inr FROM listings WHERE portal=? AND listing_id=?",
                       (l.portal, l.listing_id)).fetchone()
    if old is None:
        cols = LISTING_COLS + ["first_seen", "last_seen"]
        conn.execute(f"INSERT INTO listings ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                     [row[c] for c in LISTING_COLS] + [now, now])
    else:
        sets = ",".join(f"{c}=?" for c in LISTING_COLS) + ",last_seen=?"
        conn.execute(f"UPDATE listings SET {sets} WHERE portal=? AND listing_id=?",
                     [row[c] for c in LISTING_COLS] + [now, l.portal, l.listing_id])
    if old is None or old["price_inr"] != l.price_inr:
        conn.execute("INSERT INTO price_history VALUES (?,?,?,?)", (l.portal, l.listing_id, l.price_inr, now))
    conn.commit()
    return old is None


def query_json(query: SearchQuery) -> str:
    return json.dumps(asdict(query))


def create_job(conn, query: SearchQuery, sites: list[str]) -> int:
    cur = conn.execute("INSERT INTO jobs (query_json, sites_json, status, started) VALUES (?,?,?,?)",
                       (query_json(query), json.dumps(sites), "queued", _now()))
    conn.commit()
    return cur.lastrowid


def set_job_status(conn, job_id: int, status: str, pid: int | None = None) -> None:
    finished = _now() if status in ("done", "failed") else None
    conn.execute("UPDATE jobs SET status=?, pid=COALESCE(?, pid), finished=? WHERE id=?",
                 (status, pid, finished, job_id))
    conn.commit()


def requeue_job(conn, job_id: int) -> None:
    """Put an interrupted job back in the queue; its saved progress lets the runner continue."""
    conn.execute("UPDATE jobs SET status='queued', pid=NULL, started=?, finished=NULL WHERE id=?", (_now(), job_id))
    conn.commit()


def running_job(conn):
    return conn.execute("SELECT * FROM jobs WHERE status IN ('queued','running') ORDER BY id DESC LIMIT 1").fetchone()


def save_progress(conn, job_id, site, search_key, page, cursor, count) -> None:
    conn.execute("INSERT OR REPLACE INTO job_progress VALUES (?,?,?,?,?,?,1)",
                 (job_id, site, search_key, page, json.dumps(cursor), count))
    conn.commit()


def last_progress(conn, job_id, site, search_key):
    r = conn.execute("SELECT page, cursor_json FROM job_progress WHERE job_id=? AND site=? AND search_key=? "
                     "AND done=1 ORDER BY page DESC LIMIT 1", (job_id, site, search_key)).fetchone()
    return None if r is None else (r["page"], json.loads(r["cursor_json"]))


def mark_seen(conn, job_id, site, listing_id) -> None:
    conn.execute("INSERT OR IGNORE INTO job_seen VALUES (?,?,?)", (job_id, site, listing_id))


def seen_count(conn, job_id, site) -> int:
    return conn.execute("SELECT count(*) FROM job_seen WHERE job_id=? AND site=?", (job_id, site)).fetchone()[0]


def set_health(conn, site, status, count=None, error=None, now=None) -> None:
    conn.execute("INSERT OR REPLACE INTO site_health VALUES (?,?,?,?,?)", (site, now or _now(), count, status, error))
    conn.commit()


def _row(r) -> dict:
    d = dict(r)
    if "amenities" in d:
        d["amenities"] = json.loads(d["amenities"] or "[]")
    return d


def query_listings(conn, *, city, mode, property_type=None, bhk=(), localities=(), budget_max=None,
                   budget_min=None, sites=(), limit=2000) -> list[dict]:
    where, args = ["city=?", "mode=?"], [city, mode]
    if property_type:
        where.append("property_type=?"); args.append(property_type)
    if bhk:
        where.append(f"bhk IN ({','.join('?' * len(bhk))})"); args += list(bhk)
    if localities:
        where.append("(" + " OR ".join("lower(locality) LIKE ?" for _ in localities) + ")")
        args += [f"%{x.lower()}%" for x in localities]
    if budget_max is not None:
        where.append("price_inr <= ?"); args.append(budget_max)
    if budget_min is not None:
        where.append("price_inr >= ?"); args.append(budget_min)
    if sites:
        where.append(f"portal IN ({','.join('?' * len(sites))})"); args += list(sites)
    sql = (f"SELECT l.*, (SELECT count(*) FROM price_history p WHERE p.portal=l.portal AND p.listing_id=l.listing_id)"
           f" AS price_history_count, (SELECT p.price_inr FROM price_history p WHERE p.portal=l.portal AND"
           f" p.listing_id=l.listing_id ORDER BY p.seen_at DESC, p.rowid DESC LIMIT 1 OFFSET 1) AS prev_price"
           f" FROM listings l WHERE {' AND '.join(where)} ORDER BY last_seen DESC LIMIT ?")
    return [_row(r) for r in conn.execute(sql, args + [limit])]


def price_history_for(conn, portal, listing_id) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT price_inr, seen_at FROM price_history WHERE portal=? AND listing_id=? ORDER BY seen_at, rowid",
        (portal, listing_id))]
