"""Runs one scrape job: each site in its own thread, one request at a time per site, resumable page by page.

CLI: python -m scraper.runner --job ID [--db data/listings.db]
"""
import argparse
import json
import logging
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

import db
from scraper.fetch import Blocked, Fetcher, RobotsDisallowed, purge_old_raw, save_raw
from scraper.models import SearchQuery

log = logging.getLogger("runner")
MAX_EMPTY_PAGES = 3  # this many empty pages in a row ends a search (layout change or soft block)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _add_detail_photos(mod, listing, fetcher, conn, lock, may_fetch) -> bool:
    """For sites whose photos are only on the listing's own page: one extra request, once per listing.
    Returns False when robots.txt forbids those pages, so the site stops asking (stored photos are still kept)."""
    with lock:
        known = db.stored_image_urls(conn, mod.NAME, listing.listing_id)
    if known is not None:
        listing.image_urls = known
        return may_fetch
    if not may_fetch:
        return False
    try:
        listing.image_urls = mod.detail_photos(listing, fetcher)
    except RobotsDisallowed as e:
        log.warning("%s: listing pages not allowed (%s), no photo galleries", mod.NAME, e.reason)
        return False
    except Blocked:
        raise  # a block on a listing page is a block: stop the site
    except Exception as e:  # stays None, so the next scrape tries again
        log.warning("%s %s: photos not read (%s)", mod.NAME, listing.listing_id, e)
    return True


def _run_site(mod, query, job_id, conn, lock, fetcher, data_dir) -> str:
    warned = False
    photo_pages = True  # turned off for the run if robots.txt forbids listing pages
    defaults = getattr(mod, "default_localities", lambda q: ())(query)  # e.g. split a capped city-wide search
    for locality in query.localities or tuple(defaults) or (None,):
        key = mod.search_key(query, locality)
        with lock:
            prev = db.last_progress(conn, job_id, mod.NAME, key)
        if prev is not None and prev[1] is None:
            continue  # this search already finished in an earlier run of the job
        start = (prev[0] + 1, prev[1]) if prev else None
        empty_run, seen_here = 0, set()
        for page_no, page in mod.iter_pages(query, fetcher, start, locality):
            parsed, new, ids = 0, 0, []
            for rec in page.records:
                try:
                    listing = mod.parse(rec, query)
                except Exception as e:  # layout/field change: keep the record for debugging, carry on
                    log.warning("%s page %s: parse failed (%s)", mod.NAME, page_no, e)
                    save_raw(data_dir, mod.NAME, f"parse_fail_p{page_no}", rec, getattr(mod, "PERSON_SELECTORS", ()))
                    continue
                if listing.image_urls is None and hasattr(mod, "detail_photos"):
                    photo_pages = _add_detail_photos(mod, listing, fetcher, conn, lock, photo_pages)
                with lock:
                    new += db.upsert_listing(conn, listing, _now())
                    db.mark_seen(conn, job_id, mod.NAME, listing.listing_id)  # distinct, and survives resumes
                parsed += 1
                ids.append(listing.listing_id)
            with lock:
                db.save_progress(conn, job_id, mod.NAME, key, page_no, page.cursor, parsed)
            log.info("%s %s page %s: %s listings (new %s)", mod.NAME, locality or "", page_no, parsed, new)
            stop = None
            if parsed == 0 and page.total != 0:  # site says there are results (or can't tell) but we got none
                warned, empty_run = True, empty_run + 1
                log.warning("%s page %s: 0 listings parsed, site reports %s - layout change or soft block?",
                            mod.NAME, page_no, page.total)
                save_raw(data_dir, mod.NAME, "zero_results", page.raw, getattr(mod, "PERSON_SELECTORS", ()))
                if empty_run >= MAX_EMPTY_PAGES:  # one empty area in a city walk is fine; a run of them is not
                    stop = f"{MAX_EMPTY_PAGES} empty pages in a row"
            else:
                empty_run = 0
            if ids and all(i in seen_here for i in ids):  # e.g. a site sending page 1 again for every page number
                stop = "the page repeats earlier listings"
            seen_here.update(ids)
            if (stop is None and query.refresh == "quick" and getattr(mod, "NEWEST_FIRST", False)
                    and parsed and new == 0):
                stop = "quick refresh: everything on this page is already known"
            if stop:
                log.info("%s %s: stopping at page %s (%s)", mod.NAME, locality or "", page_no, stop)
                with lock:  # a deliberate stop is final: a resume must not page past it
                    db.save_progress(conn, job_id, mod.NAME, key, page_no, None, parsed)
                break
    status = "zero_results" if warned else "ok"  # one broken area is worth reporting even if others worked
    with lock:
        db.set_health(conn, mod.NAME, status, count=db.seen_count(conn, job_id, mod.NAME))
    return status


def run_job(job_id: int, db_path: str, *, data_dir="data", fetcher_factory=None, sites_registry=None) -> dict:
    if sites_registry is None:
        from scraper.sites import SITES as sites_registry
    if fetcher_factory is None:
        fetcher_factory = lambda mod: Fetcher(mod.NAME, mod.BASE_URL, data_dir=data_dir)
    purge_old_raw(data_dir)
    conn, lock = db.connect(db_path), threading.Lock()
    row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    q = json.loads(row["query_json"])
    query = SearchQuery(**{**q, "bhk": tuple(q["bhk"]), "localities": tuple(q["localities"])})
    db.set_job_status(conn, job_id, "running", pid=os.getpid())
    results: dict[str, str] = {}

    def worker(name):
        mod = sites_registry[name]
        if (query.property_type not in mod.SUPPORTS.get(query.mode, ())
                or not getattr(mod, "supports_city", lambda c: True)(query.city)):
            results[name] = "skipped_unsupported"
        else:
            try:
                results[name] = _run_site(mod, query, job_id, conn, lock, fetcher_factory(mod), data_dir)
                return
            except RobotsDisallowed as e:
                results[name] = "skipped_robots"
                log.warning("%s skipped: %s", name, e.reason)
                error = e.reason
            except Blocked as e:
                results[name] = "blocked"
                log.error("%s stopped: %s", name, e.reason)
                error = e.reason
            except Exception as e:
                results[name] = "error"
                log.exception("%s failed", name)
                error = str(e)
            with lock:
                db.set_health(conn, name, results[name], error=error)
            return
        with lock:
            db.set_health(conn, name, results[name])

    threads = [threading.Thread(target=worker, args=(n,)) for n in json.loads(row["sites_json"]) if n in sites_registry]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    finished = any(s in ("ok", "zero_results") for s in results.values())
    db.set_job_status(conn, job_id, "done" if finished else "failed")
    return results


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", type=int, required=True)
    ap.add_argument("--db", default="data/listings.db")
    ap.add_argument("--data-dir", default="data")
    a = ap.parse_args(argv)
    logs = Path(a.data_dir) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(logs / f"job_{a.job}.log", encoding="utf-8"), logging.StreamHandler()]
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # Windows console chokes on ₹
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    print(json.dumps(run_job(a.job, a.db, data_dir=a.data_dir)))


if __name__ == "__main__":
    main()
