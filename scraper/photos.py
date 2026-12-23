"""Downloads listing photos to data/photos/<site>/<listing id>/, one request at a time per image server."""
import logging
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import db
from scraper.fetch import Blocked, Fetcher

log = logging.getLogger(__name__)

MAX_PHOTOS = 20  # per listing; some projects carry 40+ near-identical renders
MAX_BYTES = 15 * 1024 * 1024
MIN_FREE_BYTES = 2 * 1024 ** 3  # stop before the disk fills up
TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "image/avif": ".avif"}
IMAGE_DELAY = (0.3, 1.0)  # image servers are built for galleries; still never two requests at once


def folder(data_dir, portal, listing_id) -> Path:
    safe = lambda s: re.sub(r"[^A-Za-z0-9_-]", "_", str(s))[:80] or "_"  # ids come from other sites
    return Path(data_dir) / "photos" / safe(portal) / safe(listing_id)


def disk_full(data_dir) -> bool:
    return shutil.disk_usage(Path(data_dir).resolve().anchor or ".").free < MIN_FREE_BYTES


class Hosts:
    """One paced Fetcher per image server, and the servers that refused us."""

    def __init__(self, data_dir, make=None):
        self.data_dir, self.blocked, self._fetchers = data_dir, set(), {}
        self._make = make or self._fetcher

    def _fetcher(self, host, base):
        """robots.txt read as RFC 9309 says: 4xx = no rules (storage buckets answer a missing file with 403),
        5xx = disallow all. Unlike the property sites, a 403 here is not a bot block; one on a photo still is."""
        from curl_cffi import requests
        session = requests.Session(impersonate="chrome")
        r = session.get(base + "/robots.txt", timeout=30)
        text = r.text if r.status_code == 200 else "" if r.status_code < 500 else "User-agent: *\nDisallow: /\n"
        return Fetcher(f"img_{host}", base, data_dir=self.data_dir, delay=IMAGE_DELAY, session=session, robots_text=text)

    def get(self, url):
        parts = urlsplit(url)
        if parts.netloc not in self._fetchers:
            self._fetchers[parts.netloc] = self._make(parts.netloc, f"{parts.scheme}://{parts.netloc}")
        return self._fetchers[parts.netloc].get(url)


def download(urls, dest: Path, hosts: Hosts) -> list[str] | None:
    """Saves up to MAX_PHOTOS images; returns the file names, or None when a server blocked us (try again later)."""
    dest.mkdir(parents=True, exist_ok=True)
    files, blocked = [], False
    for i, url in enumerate(urls[:MAX_PHOTOS], 1):
        host = urlsplit(url).netloc
        if not url.startswith(("https://", "http://")) or host in hosts.blocked:
            blocked |= host in hosts.blocked
            continue
        try:
            r = hosts.get(url)
        except Blocked as e:  # includes robots.txt saying no: leave that server alone from now on
            log.warning("photos: %s refused (%s), skipping its photos", host, e.reason)
            hosts.blocked.add(host)
            blocked = True
            continue
        except Exception as e:  # network or TLS error (also on the server's robots.txt): skip this photo
            log.warning("photos: %s: %s", host, e)
            continue
        ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
        if r.status_code != 200 or ctype not in TYPES or len(r.content) > MAX_BYTES:
            continue
        name = f"{i:02d}{TYPES[ctype]}"
        (dest / name).write_bytes(r.content)
        files.append(name)
    return None if blocked and not files else files


def download_loop(db_path, data_dir, portal, stop, hosts=None, idle=30) -> None:
    """Runs while the app is open: downloads photos for one site's listings, starred and newest first.
    A listing a server refused stays pending and is tried again the next time the app starts."""
    hosts, tried = hosts or Hosts(data_dir), set()
    while not stop.is_set():
        if disk_full(data_dir):
            log.warning("photos: under %d GB free, not downloading", MIN_FREE_BYTES // 1024 ** 3)
            stop.wait(idle * 20)
            continue
        conn = db.connect(db_path)
        try:
            todo = [t for t in db.photos_pending(conn, portal, limit=len(tried) + 20) if t[0] not in tried]
            for listing_id, urls in todo:
                if stop.is_set():
                    break
                tried.add(listing_id)
                files = download(urls, folder(data_dir, portal, listing_id), hosts)
                if files is not None:
                    db.save_photos(conn, portal, listing_id, files)
        except Exception:  # never let one bad listing end the loop for the session
            log.exception("photos: %s", portal)
            todo = []
        finally:
            conn.close()
        if not todo:
            stop.wait(idle)
