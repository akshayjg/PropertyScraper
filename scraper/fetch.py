"""The only way adapters touch the network: pacing, one session per site, robots, block detection, raw dumps."""
import json
import logging
import random
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from scraper.robots import RobotsRules
from scraper.scrub import scrub_html, scrub_json, scrub_text

log = logging.getLogger(__name__)

BLOCK_STATUSES = (401, 403, 406, 429, 451)
BLOCK_PAGE_MARKERS = ("Request Blocked", "detected suspicious activity", "The requested URL was rejected")  # specific: a listing text must not trip these
CAPTCHA_MARKERS = ("g-recaptcha", "h-captcha", "cf-turnstile", "captcha-delivery", "px-captcha",
                   "/cdn-cgi/challenge-platform", "sec-if-cpt-container")
SILENT_CHALLENGE_MARKERS = ("Just a moment...", "_abck", "Checking your browser")


class Blocked(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class RobotsDisallowed(Blocked):
    """The site's robots.txt says no: skip the site, it isn't blocking us."""


def classify_response(status: int, body: str) -> str:
    if status in BLOCK_STATUSES:
        return "blocked"
    if any(m in body for m in CAPTCHA_MARKERS) or any(m in body for m in BLOCK_PAGE_MARKERS):
        return "blocked"
    if status in (200, 503) and any(m in body for m in SILENT_CHALLENGE_MARKERS):
        return "challenge"
    return "ok"


def save_raw(data_dir, site, label, content, person_selectors=()) -> Path:
    d = Path(data_dir) / "raw" / site
    d.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except ValueError:
            pass
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    if isinstance(content, (dict, list)):
        p = d / f"{stamp}_{label}.json"
        p.write_text(json.dumps(scrub_json(content), ensure_ascii=False), encoding="utf-8")
    else:
        p = d / f"{stamp}_{label}.html"
        p.write_text(scrub_html(str(content), person_selectors), encoding="utf-8")
    return p


def purge_old_raw(data_dir, days=14) -> int:
    root, cutoff, n = Path(data_dir) / "raw", time.time() - days * 86400, 0
    if root.exists():
        for f in root.rglob("*"):
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
                n += 1
    return n


class Fetcher:
    def __init__(self, site, base_url, *, data_dir="data", delay=(3.0, 8.0), sleep=time.sleep, session=None,
                 robots_text=None):
        self.site, self.base_url, self.data_dir, self.delay, self.sleep = site, base_url.rstrip("/"), data_dir, delay, sleep
        self._lock = threading.Lock()
        # last request time per site is kept on disk, so a job started right after another is still paced
        self._stamp = Path(data_dir) / "state" / f"last_request_{site}.txt"
        try:
            self._last = float(self._stamp.read_text())
        except (OSError, ValueError):
            self._last = None
        if session is None:
            from curl_cffi import requests
            session = requests.Session(impersonate="chrome")
            session.headers.update({"Accept-Language": "en-IN,en;q=0.9"})
        self.session = session
        self._robots = RobotsRules.parse(robots_text) if robots_text is not None else None

    def _wait(self):
        if self._last is not None:
            gap = random.uniform(*self.delay) - (time.time() - self._last)
            if gap > 0:
                self.sleep(gap)

    def _mark(self):
        self._last = time.time()
        try:
            self._stamp.parent.mkdir(parents=True, exist_ok=True)
            self._stamp.write_text(repr(self._last))
        except OSError:
            pass

    def _check_robots(self, url, params):
        if self._robots is None:
            self._wait()
            r = self.session.get(self.base_url + "/robots.txt", timeout=30)
            self._mark()
            kind = classify_response(r.status_code, r.text)
            if kind != "ok":  # blocked before we even asked for a listing
                save_raw(self.data_dir, self.site, f"robots_{kind}", r.text)
                raise Blocked(f"robots.txt: HTTP {r.status_code} / {kind}")
            if r.status_code >= 500:  # RFC 9309: unreachable robots.txt means disallow everything
                self._robots = RobotsRules.parse("User-agent: *\nDisallow: /\n")
            else:
                self._robots = RobotsRules.parse(r.text if r.status_code == 200 else "")
        parts = urlsplit(url)
        query = "&".join(x for x in (parts.query, urlencode(params or {})) if x)
        path = parts.path + ("?" + query if query else "")
        if not self._robots.allowed(path):
            raise RobotsDisallowed(f"robots: {path}")

    def get(self, url, *, params=None, headers=None):
        return self._request("get", url, params=params, headers=headers)

    def post(self, url, *, json=None, data=None, headers=None):
        """For pages that load listings with a robots-allowed POST (JSON or form); same pacing and block rules as get()."""
        return self._request("post", url, json=json, data=data, headers=headers)

    def _request(self, method, url, *, params=None, headers=None, json=None, data=None):
        with self._lock:
            self._check_robots(url, params)
            backoff = 1
            for attempt in range(3):
                self._wait()
                try:
                    if method == "post":
                        extra = {k: v for k, v in (("json", json), ("data", data), ("headers", headers)) if v is not None}
                        resp = self.session.post(url, timeout=45, **extra)
                    else:
                        resp = self.session.get(url, params=params, headers=headers, timeout=45)
                except Exception as e:  # network error
                    self._mark()
                    if attempt == 2:
                        raise RuntimeError(f"{self.site}: network error {e}") from e
                    self.sleep(self.delay[1] * backoff); backoff *= 2
                    continue
                self._mark()
                kind = classify_response(resp.status_code, resp.text)
                if kind != "ok":
                    save_raw(self.data_dir, self.site, kind, resp.text)
                    # shortcut: no stealth-browser fallback yet (spec §6); add it with the first site that needs it
                    raise Blocked("challenge" if kind == "challenge" else f"HTTP {resp.status_code} / captcha")
                if resp.status_code >= 500:
                    if attempt == 2:
                        raise RuntimeError(f"{self.site}: HTTP {resp.status_code}")
                    self.sleep(self.delay[1] * backoff); backoff *= 2
                    continue
                return resp
