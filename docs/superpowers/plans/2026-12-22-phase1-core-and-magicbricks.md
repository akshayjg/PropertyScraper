# Phase 1: Core Engine, Web App and MagicBricks. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a local web app to pick city, Buy or Rent, property type, BHK, localities, depth and sites. It scrapes MagicBricks politely into SQLite and shows the results in a table and a map.

**Architecture:** FastAPI serves a static HTML and JS page and a small JSON API. A scrape job runs in a separate process (`python -m scraper.runner`). Inside that process, each site runs in its own thread, strictly one request at a time, through a shared `Fetcher`. The `Fetcher` owns pacing, the session, robots rules, block detection and scrubbed raw dumps. Site adapters only build requests and map fields.

**Tech Stack:** Python 3.12 (`.venv`, already created), curl_cffi 0.17, FastAPI 0.168, uvicorn, selectolax (HTML parsing for PG), pytest, httpx (TestClient). Leaflet 1.9 and OpenStreetMap tiles via CDN. No frontend build.

**Spec:** `docs/superpowers/specs/2026-12-22-india-property-scraper-design.md`. This plan covers §9 step 1 only. Dedup, the deal score and the other sites get their own plans.

## Facts from inspecting MagicBricks (2026-12-22)

- **robots.txt** (`User-agent: *`) disallows `/*proptype=`, `/property/` and `/propertyDetails/viewProject`, among others. It allows `/mbsrp/…` and `/pg-in-…`. Never build a URL containing `proptype=`.
- **Results API.** `GET https://www.magicbricks.com/mbsrp/propertySearch.html?editSearch=Y&category={S|R}&propertyType={codes}&bedrooms={codes}&city=3327&localityName={Name}&page={n}&sortBy={premiumRecent|postRecency}&postedSince=-1&isNRI=N&multiLang=en`. For page 2 onward, also send `&groupstart=&offset=&maxOffset=`, copied from the previous response's `editAdditionalDataBean`. The response is JSON. Listings are in `resultList`, 30 per page. Paging is in `editAdditionalDataBean`: `resultCount`, `pageCount`, `groupstart`, `offset`, `maxOffset`. `pageCount` is capped at 50.
- **Codes.** Category `S` = sale, `R` = rent. BHK n → bedroom code `11699+n` (11700 = 1 BHK). Bengaluru city = `3327`. Property types:
  - flat: `10002,10021,10022,10020`
  - builder_floor: `10003`
  - house_villa: `10001,10017`
  - plot: `10000` (sale only)
- **Locality.** `localityName=Koramangala` matches all of Koramangala's blocks. For "1 BHK rent Koramangala" it returned `resultCount` 46 across 2 pages.
- **Listing JSON fields** (allow-list in Task 5): `id, seoURL, propertyTitle, prjname, devName, lmtDName, locSeoName, bedroomD, carpetArea, coveredArea, coverAreaUnitD, price, sqFtPrice (rupees per coveredArea), bookingAmtExact (rent deposit), maintenanceCharges, floorNo, floors, facingD, acD (age band text), possStatusD, furnishedD, psmAmenDesc, postDateT, userType, tenantsPreference, pmtLat, pmtLong, image, seoDesc, ty, transType`.
- **Personal fields in the same JSON** that must never be stored: `oname, contName, companyname, caCompNameD, crisilRv1CtBy, oid, actualOwner, ad_text, taImg, pEmailuuid, smouuid`.
- **PG.** `GET https://www.magicbricks.com/pg-in-bangalore-pppfr` returns server-rendered HTML cards (`.m-srp-card…`), with no embedded JSON.
- **Protection.** Plain curl_cffi with the Chrome profile got 200 on all requests. There was no challenge, so no stealth browser is needed for MagicBricks.

## Global Constraints

- At most one request every **3–8 s** (uniform random) per site, and never two requests to the same site at once. Different sites may run in parallel.
- Read robots.txt per site and refuse disallowed URLs. The robots matcher must support `*` and `$` wildcards. Python's stdlib `urllib.robotparser` doesn't, so write our own.
- Stop a site on HTTP **403** or **429**, a CAPTCHA, or an interactive challenge. Set its health to `blocked`, save the scrubbed raw response, and never retry around it.
- Do not store owner, agent or broker names, phone numbers, emails or profile links. Adapters copy fields by **allow-list** only. `description` and raw dumps pass through `scrub_text` or `scrub_json`. Raw dumps older than **14 days** are deleted at runner start.
- The server binds to **127.0.0.1** only.
- Depth: Quick look = **3** pages per site, Standard = **50**, Everything = no limit.
- Only one job may run at a time. The API returns 409 while a job is running.
- All files are written as UTF-8. Logs go to `data/logs/` in UTF-8, because the Windows console's default encoding chokes on `₹`.
- `data/`, `*.db`, `*.csv` and `.venv/` are git-ignored, because the repo is public.

## Review Focus

1. **A genuinely empty search** (for example 5 BHK for rent in a small locality) must show "0 results" without a layout-change warning. Warn only when `resultCount > 0` but zero listings parsed. Tested in Task 5.
2. **Listings with missing or odd fields** (no carpet area, "Price on Request", missing coordinates, non-numeric floor such as "Ground") must parse to `None` for that field, without crashing. Tested in Task 5.
3. **Interrupting and resuming a job** must continue from the saved cursor, without duplicate price-history rows or refetched pages. Tested in Task 7.
4. **The same listing on two pages** (promoted listings repeat) must not double counts or price-history rows. Tested in Tasks 2 and 7.
5. **Starting a second job while one runs** must get a 409 instead of a second process hitting the same site. Tested in Task 8.

---

## File structure

```
requirements.txt          pinned deps
.gitignore
pytest.ini
scraper/__init__.py
scraper/models.py         Listing, SearchQuery, Page, PROPERTY_TYPES, DEPTH_PAGES
scraper/scrub.py          scrub_text, scrub_json
scraper/robots.py         RobotsRules (wildcard-aware)
scraper/fetch.py          Fetcher, Blocked, classify_response, save_raw, purge_old_raw
scraper/cities.py         CITIES (Bengaluru + localities + per-site codes)
scraper/sites/__init__.py SITES registry {name: module}
scraper/sites/magicbricks.py
scraper/runner.py         run_job + CLI
db.py                     schema + helpers
app/main.py               FastAPI app
web/index.html, web/app.js, web/styles.css
tests/…                   one test file per module; fixtures in tests/fixtures/magicbricks/
docs/sites/magicbricks.md
README.md
```

---

### Task 1: Project setup, models and scrubbing

**Files:**
- Create: `requirements.txt`, `.gitignore`, `pytest.ini`, `scraper/__init__.py`, `scraper/models.py`, `scraper/scrub.py`
- Test: `tests/test_scrub.py`, `tests/test_models.py`

**Interfaces:**
- Produces:
  - `Listing`, a dataclass. All fields default to `None` except `portal, listing_id, url, mode, city, property_type`, and `amenities: list[str] = []`. The fields are: `portal, listing_id, url, mode ('buy'|'rent'), city, property_type, title, project_name, builder, locality, sub_locality, bhk:int, carpet_area_sqft:float, super_area_sqft:float, plot_area_sqft:float, area_basis ('carpet'|'super'|'plot'), price_inr:int, price_per_sqft:float, deposit_inr:int, maintenance_inr:int, rent_per_bed:int, sharing, gender, food_included:bool, tenant_preference, pets_allowed:bool, brokerage_free:bool, floor, total_floors:int, facing, age (text band, e.g. '5 to 10 years'), possession_status, furnishing, amenities, posted_date (ISO str), listed_by_type ('owner'|'agent'|'builder'), lat, lng, image_url, description, commercial_subtype, scraped_at (ISO str)`.
  - `PROPERTY_TYPES = ('flat','builder_floor','house_villa','plot','pg_room','commercial')`.
  - `DEPTH_PAGES = {'quick': 3, 'standard': 50, 'everything': None}`.
  - `SearchQuery`, a frozen dataclass: `city:str, mode:str, property_type:str, bhk:tuple[int,...]=(), localities:tuple[str,...]=(), depth:str='standard', refresh:str='full'` (`'quick'` = newest-first, stop at an all-seen page). It has `key() -> str`, a stable string used for resume rows.
  - `Page`, a dataclass: `records:list[dict|str], total:int|None, cursor:dict|None, raw:str`. Here `total` is the site's reported result count, `cursor` is the state needed to fetch the next page (`None` = last page), and `raw` is the response body for dumps.
  - `scrub_text(s:str|None) -> str|None` replaces phone numbers (Indian 10-digit with optional +91/0 and separators), emails and http(s) URLs with `[removed]`.
  - `scrub_json(o) -> o` recursively drops keys whose lowercase name contains any of `('name','phone','mobile','email','contact','profile','oid','owner','agent','company','crisil','ad_text','uuid','taimg')`, **except** an allow-set `KEEP_KEYS = {'prjname','propertytitle','devname','psmname','locseoname','lmtdname','ctname','projectsocietylink','userType'.lower()}`. It also runs `scrub_text` on every remaining string.

- [ ] **Step 1: Write `requirements.txt`, `.gitignore`, `pytest.ini`**

Pin these: `curl_cffi==0.17.1`, `fastapi==0.168.4`, `uvicorn[standard]`, `selectolax`, `pytest`, `httpx`. `.gitignore`: `.venv/`, `data/`, `*.db`, `*.csv`, `__pycache__/`, `.pytest_cache/`. `pytest.ini`: `testpaths = tests`.

- [ ] **Step 2: Write failing tests**

```python
# tests/test_scrub.py
from scraper.scrub import scrub_text, scrub_json

def test_scrub_text_removes_contacts():
    s = "Call +91 98450-12345 or 080 2345 6789, mail a.b@x.in, see https://wa.me/123"
    out = scrub_text(s)
    assert "98450" not in out and "a.b@x.in" not in out and "wa.me" not in out
    assert out.count("[removed]") >= 3

def test_scrub_text_keeps_prices_and_areas():
    assert scrub_text("Rent 45000, 1200 sqft, 3 BHK") == "Rent 45000, 1200 sqft, 3 BHK"

def test_scrub_json_drops_personal_keys_keeps_listing_keys():
    o = {"oname": "Santosh", "contName": "S", "companyname": "X Links", "prjname": "L&T Raintree",
         "lmtDName": "Hebbal", "price": 50000, "nested": [{"pEmailuuid": "u", "seoDesc": "call 9845012345"}]}
    out = scrub_json(o)
    assert set(out) == {"prjname", "lmtDName", "price", "nested"}
    assert out["nested"] == [{"seoDesc": "call [removed]"}]
```

```python
# tests/test_models.py
from scraper.models import SearchQuery, Listing, DEPTH_PAGES

def test_query_key_is_stable_and_order_insensitive():
    a = SearchQuery("bengaluru", "rent", "flat", bhk=(2, 1), localities=("HSR Layout", "Koramangala"))
    b = SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2), localities=("Koramangala", "HSR Layout"))
    assert a.key() == b.key()

def test_depth_pages():
    assert DEPTH_PAGES == {"quick": 3, "standard": 50, "everything": None}

def test_listing_defaults():
    l = Listing(portal="magicbricks", listing_id="1", url="u", mode="buy", city="bengaluru", property_type="flat")
    assert l.amenities == [] and l.price_inr is None
```

- [ ] **Step 3: Run the tests to make sure they fail**

Run: `.venv/Scripts/python -m pytest tests/test_scrub.py tests/test_models.py -v`. Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 4: Implement `scraper/models.py` and `scraper/scrub.py`**

`key()` returns `json.dumps` of the fields, with `bhk` and `localities` sorted and `sort_keys=True`.

- [ ] **Step 5: Run the tests**

Run: `.venv/Scripts/python -m pip install -r requirements.txt && .venv/Scripts/python -m pytest -v`. Expected: all PASS.

- [ ] **Step 6: Commit**

`git add -A && git commit -m "feat: project setup, Listing model, scrubbing"`

---

### Task 2: SQLite storage

**Files:**
- Create: `db.py`
- Test: `tests/test_db.py`

**Interfaces:**
- Consumes: `Listing` (Task 1).
- Produces:
  - `connect(path:str) -> sqlite3.Connection`. It creates the schema if missing, sets `row_factory = sqlite3.Row`, turns on WAL mode, and allows the connection to be used across threads (the runner serialises writes with a lock).
  - The tables are as in spec §8.4:
    - `listings` is every `Listing` field, plus `first_seen` and `last_seen`, with PK `(portal, listing_id)`. `amenities` is stored as JSON text.
    - `price_history(portal, listing_id, price_inr, seen_at)`.
    - `jobs(id INTEGER PK, query_json, sites_json, status ('queued'|'running'|'done'|'failed'), pid, started, finished)`.
    - `job_progress(job_id, site, search_key, page, cursor_json, count, done, PK(job_id, site, search_key, page))`.
    - `site_health(site PK, last_run, last_count, status, last_error)`.
  - `upsert_listing(conn, l:Listing, now:str) -> bool` returns True if the listing is new. It inserts with `first_seen = last_seen = now`. Otherwise it updates every field and `last_seen`. It writes a `price_history` row only when the listing is new or `price_inr` differs from the stored value.
  - `create_job(conn, query:SearchQuery, sites:list[str]) -> int`, `set_job_status(conn, job_id, status, pid=None)`, `running_job(conn) -> sqlite3.Row|None`.
  - `save_progress(conn, job_id, site, search_key, page, cursor:dict|None, count:int)` marks the page done. `last_progress(conn, job_id, site, search_key) -> (page:int, cursor:dict|None) | None` returns the highest done page.
  - `set_health(conn, site, status, count=None, error=None, now=...)`.
  - `query_listings(conn, *, city, mode, property_type=None, bhk=(), localities=(), budget_max=None, budget_min=None, sites=(), limit=2000) -> list[dict]`. Locality matching is case-insensitive substring against `locality` (so "Koramangala" matches "Block 3rd Koramangala"). Results are sorted by `last_seen DESC`.
  - `price_history_for(conn, portal, listing_id) -> list[dict]`.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_db.py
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

def test_query_filters_budget_and_locality_substring(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    db.upsert_listing(c, L(listing_id="1", price_inr=40000), "t")
    db.upsert_listing(c, L(listing_id="2", price_inr=90000, locality="Whitefield"), "t")
    ids = [r["listing_id"] for r in db.query_listings(c, city="bengaluru", mode="rent",
           localities=("koramangala",), budget_max=50000)]
    assert ids == ["1"]

def test_progress_resume_returns_last_cursor(tmp_path):
    c = db.connect(str(tmp_path / "t.db"))
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), ["magicbricks"])
    db.save_progress(c, j, "magicbricks", "k", 1, {"groupstart": "30"}, 30)
    db.save_progress(c, j, "magicbricks", "k", 2, {"groupstart": "60"}, 30)
    assert db.last_progress(c, j, "magicbricks", "k") == (2, {"groupstart": "60"})
```

- [ ] **Step 2: Run the tests to make sure they fail.** Run: `.venv/Scripts/python -m pytest tests/test_db.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `db.py` with the interfaces above.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -am "feat: sqlite storage with price history and job progress"` (run `git add db.py tests/test_db.py` first).

---

### Task 3: Robots rules and the polite fetcher

**Files:**
- Create: `scraper/robots.py`, `scraper/fetch.py`
- Test: `tests/test_robots.py`, `tests/test_fetch.py`, plus fixtures `tests/fixtures/robots_magicbricks.txt` (copy the `User-agent: *` group shown in the facts above)

**Interfaces:**
- Consumes: `scrub_text` and `scrub_json` (Task 1).
- Produces:
  - `RobotsRules.parse(text:str, agent:str='*') -> RobotsRules` and `.allowed(path_and_query:str) -> bool`. These follow Google-style matching: `*` matches any run of characters, a trailing `$` anchors the end, the longest match wins, and Allow wins ties. Only the group for `*` is used.
  - `class Blocked(Exception)`, with `.reason:str`.
  - `classify_response(status:int, body:str) -> 'ok'|'blocked'|'challenge'`. 403 and 429 are `blocked`. A body containing any `CAPTCHA_MARKERS = ('g-recaptcha','h-captcha','cf-turnstile','captcha-delivery','px-captcha','/cdn-cgi/challenge-platform')` is `blocked`. A body containing `SILENT_CHALLENGE_MARKERS = ('Just a moment...','_abck','Checking your browser')` with a status in (200, 503) is `challenge`. Anything else is `ok`.
  - `Fetcher(site:str, base_url:str, *, data_dir='data', delay=(3.0, 8.0), sleep=time.sleep, session=None, robots_text:str|None=None)`.
    - `get(url, *, params=None, headers=None) -> curl_cffi Response`.
    - It enforces a random delay since the previous request and holds a per-instance lock, so two requests can never overlap.
    - It checks robots, loading `base_url + '/robots.txt'` on first use unless `robots_text` is given. A disallowed URL raises `Blocked('robots: <path>')`.
    - It uses a session of `curl_cffi.requests.Session(impersonate='chrome')` with `Accept-Language: en-IN,en;q=0.9`, one per Fetcher.
    - On `blocked` it saves raw and raises `Blocked`. On `challenge` it saves raw and raises `Blocked('challenge')`. The stealth-browser fallback (spec §6) is added with the first site that needs it; MagicBricks doesn't.
    - Network errors and 5xx get up to 2 retries with doubled delay, then `RuntimeError`.
  - `save_raw(data_dir, site, label, content:str|dict) -> Path`. It scrubs (`scrub_json` for dicts and JSON-parsable strings, `scrub_text` otherwise) and writes `data/raw/<site>/<UTC timestamp>_<label>.(json|html)`.
  - `purge_old_raw(data_dir, days=14) -> int` returns the number of files deleted.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_robots.py
from pathlib import Path
from scraper.robots import RobotsRules
R = RobotsRules.parse(Path("tests/fixtures/robots_magicbricks.txt").read_text())

def test_magicbricks_rules():
    assert R.allowed("/mbsrp/propertySearch.html?editSearch=Y&category=R&propertyType=10002")
    assert R.allowed("/pg-in-bangalore-pppfr")
    assert not R.allowed("/property-for-rent/residential-real-estate?bedroom=1&proptype=Multistorey-Apartment")
    assert not R.allowed("/propertyDetails/viewProject-x")
    assert not R.allowed("/property-for-rent/Hostel-in-x")

def test_dollar_anchor_and_allow_wins_tie():
    r = RobotsRules.parse("User-agent: *\nDisallow: /*.pdf$\nAllow: /a\nDisallow: /a\n")
    assert not r.allowed("/x/file.pdf") and r.allowed("/x/file.pdf?v=1") and r.allowed("/a")
```

```python
# tests/test_fetch.py
import pytest, time
from scraper.fetch import Fetcher, Blocked, classify_response, purge_old_raw, save_raw

class FakeResp:
    def __init__(self, status, text): self.status_code, self.text = status, text
class FakeSession:
    def __init__(self, resps): self.resps, self.calls = list(resps), []
    def get(self, url, **kw): self.calls.append(url); return self.resps.pop(0)

def test_classify():
    assert classify_response(403, "") == "blocked"
    assert classify_response(429, "") == "blocked"
    assert classify_response(200, '<div class="g-recaptcha">') == "blocked"
    assert classify_response(503, "<title>Just a moment...</title>") == "challenge"
    assert classify_response(200, '{"resultList": []}') == "ok"

def test_delay_between_requests_and_robots(tmp_path):
    slept = []
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=slept.append,
                session=FakeSession([FakeResp(200, "{}"), FakeResp(200, "{}")]),
                robots_text="User-agent: *\nDisallow: /*proptype=\n")
    f.get("https://x.com/a"); f.get("https://x.com/b")
    assert len(slept) == 1 and 3.0 <= slept[0] <= 8.0
    with pytest.raises(Blocked):
        f.get("https://x.com/s?proptype=1")

def test_block_saves_scrubbed_raw_and_raises(tmp_path):
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda s: None,
                session=FakeSession([FakeResp(429, "slow down, call 9845012345")]), robots_text="")
    with pytest.raises(Blocked):
        f.get("https://x.com/a")
    files = list((tmp_path / "raw" / "mb").iterdir())
    assert len(files) == 1 and "9845012345" not in files[0].read_text(encoding="utf-8")

def test_purge_old_raw(tmp_path):
    p = save_raw(str(tmp_path), "mb", "x", {"a": 1})
    old = time.time() - 15 * 86400
    import os; os.utime(p, (old, old))
    assert purge_old_raw(str(tmp_path), days=14) == 1
```

- [ ] **Step 2: Run the tests to make sure they fail.** Run: `.venv/Scripts/python -m pytest tests/test_robots.py tests/test_fetch.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `scraper/robots.py`.** Convert each rule into a regex: escape it, replace `\*` with `.*`, and turn a trailing `\$` into `$`. Match against path plus query with `re.match`, and score each match by the rule's length.
- [ ] **Step 4: Implement `scraper/fetch.py`.** The first request doesn't sleep. Later requests sleep `random.uniform(*delay)` minus the time already elapsed, never less than 0. A delay of 0 or less is skipped, but the test above uses back-to-back calls, so it sleeps.
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit.** `git add scraper tests && git commit -m "feat: robots matcher and polite fetcher with block detection"`

---

### Task 4: Cities, localities and the site registry

**Files:**
- Create: `scraper/cities.py`, `scraper/sites/__init__.py`
- Test: `tests/test_cities.py`

**Interfaces:**
- Produces:
  - `CITIES = {'bengaluru': {'label': 'Bengaluru', 'center': (12.9716, 77.5946), 'localities': [...], 'magicbricks': {'city': '3327', 'pg_slug': 'bangalore'}}}`.
  - Localities are this fixed list: Koramangala, HSR Layout, Indiranagar, Whitefield, Sarjapur Road, Bellandur, Marathahalli, Electronic City, BTM Layout, Jayanagar, JP Nagar, Banashankari, Bannerghatta Road, Hebbal, Yelahanka, Hennur, Thanisandra, Kalyan Nagar, HBR Layout, Malleshwaram, Rajajinagar, Basavanagudi, Frazer Town, Ulsoor, Domlur, CV Raman Nagar, KR Puram, Mahadevapura, Brookefield, Kadugodi, Varthur, Hoodi, Kundalahalli, Begur, Hosur Road, Kanakapura Road, Uttarahalli, RR Nagar, Vijayanagar, Yeshwanthpur, RT Nagar, Sahakar Nagar, Devanahalli.
  - `SITES: dict[str, module]` (only `magicbricks` in phase 1). Each module exposes `NAME:str`, `LABEL:str`, `SUPPORTS: dict[mode, tuple[property_type,...]]`, `search_key(query, locality:str|None) -> str`, `iter_pages(query:SearchQuery, fetcher:Fetcher, start:tuple[int,dict|None]|None, locality:str|None=None) -> Iterator[tuple[int, Page]]` (one locality per call; the runner loops over `query.localities or (None,)`), `parse(record, query) -> Listing`, and `BASE_URL:str`.

- [ ] **Step 1: Write the failing test.** `test_every_city_has_localities_and_center()` asserts that `bengaluru` has at least 40 localities with no duplicates. `test_sites_registry()` asserts `"magicbricks" in SITES` and that `SITES["magicbricks"].SUPPORTS["buy"]` includes `"plot"` and `SUPPORTS["rent"]` includes `"pg_room"` but not `"plot"`.
- [ ] **Step 2: Run it to make sure it fails.**
- [ ] **Step 3: Implement both files.** The test also needs Task 5's module to exist, so add a stub `scraper/sites/magicbricks.py` that declares only `NAME`, `LABEL`, `BASE_URL` and `SUPPORTS = {'buy': ('flat','builder_floor','house_villa','plot'), 'rent': ('flat','builder_floor','house_villa','pg_room')}`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**

---

### Task 5: MagicBricks adapter for flats, builder floors, houses and plots (JSON API)

**Files:**
- Modify: `scraper/sites/magicbricks.py`
- Create: `tests/fixtures/magicbricks/rent_koramangala_p1.json`, `tests/fixtures/magicbricks/sale_p1.json`, `tests/fixtures/magicbricks/empty.json`
- Test: `tests/test_magicbricks.py`
- Create: `docs/sites/magicbricks.md`

**Interfaces:**
- Consumes: `Fetcher`, `Page`, `SearchQuery`, `Listing`, `scrub_text`, `scrub_json`, and `CITIES[city]['magicbricks']`.
- Produces: `iter_pages` and `parse`, as declared in Task 4. All mappings live in one block at the top of the file:

```python
CATEGORY = {"buy": "S", "rent": "R"}
TYPE_CODES = {"flat": "10002,10021,10022,10020", "builder_floor": "10003",
              "house_villa": "10001,10017", "plot": "10000"}
CODE_TO_TYPE = {"10002": "flat", "10021": "flat", "10022": "flat", "10020": "flat",
                "10003": "builder_floor", "10001": "house_villa", "10017": "house_villa", "10000": "plot"}
BHK_CODE = lambda n: str(11699 + n)
SORT = {"full": "premiumRecent", "quick": "postRecency"}
SEARCH_URL = BASE_URL + "/mbsrp/propertySearch.html"
FIELDS = {  # Listing field <- MagicBricks key (allow-list; nothing else is read)
    "title": "propertyTitle", "project_name": "prjname", "builder": "devName",
    "locality": "lmtDName", "bhk": "bedroomD", "carpet_area_sqft": "carpetArea",
    "super_area_sqft": "coveredArea", "price_inr": "price", "price_per_sqft": "sqFtPrice",
    "floor": "floorNo", "total_floors": "floors", "facing": "facingD", "age": "acD",
    "possession_status": "possStatusD", "furnishing": "furnishedD", "posted_date": "postDateT",
    "tenant_preference": "tenantsPreference", "lat": "pmtLat", "lng": "pmtLong",
    "image_url": "image", "description": "seoDesc", "maintenance_inr": "maintenanceCharges",
}
RENT_FIELDS = {"deposit_inr": "bookingAmtExact"}
```

- `iter_pages(query, fetcher, start, locality=None)` runs one locality (or none) and yields `(page_no, Page)`, starting at `start` if given. The runner loops over localities.
  - **Request params.** Page 1: `editSearch=Y, category, propertyType, bedrooms` (comma-joined codes, omitted when `bhk` is empty or for plots), `city, localityName` (when present), `page=1, sortBy=SORT[query.refresh], postedSince=-1, isNRI=N, multiLang=en`. Later pages add `groupstart, offset, maxOffset` from the previous `editAdditionalDataBean`.
  - It stops when the page number exceeds `DEPTH_PAGES[depth]`, the site's `pageCount`, or when `resultList` is empty.
  - `Page.total = int(editAdditionalDataBean.resultCount)`, `Page.cursor = {page, groupstart, offset, maxOffset, locality}`.
  - `query.key()` plus the locality forms the resume `search_key`. Expose `search_key(query, locality) -> str`.
- `parse(record, query) -> Listing`.
  - `listing_id = record['id']`, `url = 'https://www.magicbricks.com/' + seoURL`.
  - Numbers: use `int(float(x))`, and treat anything non-numeric (e.g. "Ground") as `None` for int fields. `floor` stays text.
  - `property_type = CODE_TO_TYPE.get(record['ty'], query.property_type)`.
  - `area_basis = 'plot' if plot else 'super'`. `price_per_sqft` is on coveredArea. For plots, `plot_area_sqft = coveredArea`.
  - `listed_by_type = userType.lower()` mapped from `{'agent','owner','builder'}`, otherwise `None`.
  - `amenities = [x.split('|')[1] for x in psmAmenDesc]`, keeping only entries that look like names.
  - `description = scrub_text(seoDesc)`.
  - `sub_locality` = None.
  - `scraped_at` is the UTC time now.

- [ ] **Step 1: Build the fixtures.**
  - Run a one-off script that loads the Koramangala page-1 and page-2 JSON saved during inspection.
  - Keep `editAdditionalDataBean` (`resultCount, pageCount, groupstart, offset, maxOffset` only) and the first 3 `resultList` items.
  - Pass the items through `scrub_json`, and write them as `rent_koramangala_p1.json`.
  - For `sale_p1.json`, make **one** live request (category S, flat, 2 BHK, Bengaluru) through `Fetcher`, and trim and scrub it the same way.
  - `empty.json` is `{"resultList": [], "editAdditionalDataBean": {"resultCount": 0, "pageCount": "0"}}`.
  - Check by hand: `grep -iE "oname|contName|companyname|crisil|[6-9][0-9]{9}" tests/fixtures/magicbricks/*` must print nothing.
- [ ] **Step 2: Write failing tests**

```python
# tests/test_magicbricks.py
import json
from scraper.sites import magicbricks as mb
from scraper.models import SearchQuery, Page

def load(n): return json.load(open(f"tests/fixtures/magicbricks/{n}", encoding="utf-8"))
Q = SearchQuery("bengaluru", "rent", "flat", bhk=(1,), localities=("Koramangala",))

def test_parse_rent_listing():
    l = mb.parse(load("rent_koramangala_p1.json")["resultList"][0], Q)
    assert l.portal == "magicbricks" and l.mode == "rent" and l.property_type == "flat"
    assert l.bhk == 1 and l.price_inr > 0 and l.deposit_inr and l.area_basis == "super"
    assert "koramangala" in l.locality.lower() and l.url.startswith("https://www.magicbricks.com/propertyDetails")
    assert not any(hasattr(l, k) for k in ("oname", "contName", "companyname"))

def test_parse_tolerates_missing_and_odd_fields():
    rec = dict(load("rent_koramangala_p1.json")["resultList"][0])
    for k in ("carpetArea", "pmtLat", "pmtLong", "price"): rec.pop(k, None)
    rec["floors"] = "Ground"
    l = mb.parse(rec, Q)
    assert l.carpet_area_sqft is None and l.lat is None and l.price_inr is None and l.total_floors is None

def test_request_params_page1_and_robots_safe():
    p = mb.build_params(Q, "Koramangala", 1, None)
    assert p["category"] == "R" and p["bedrooms"] == "11700" and p["city"] == "3327"
    assert p["localityName"] == "Koramangala" and "proptype" not in json.dumps(p).lower().replace("propertytype", "")

def test_plot_has_no_bedrooms_and_buy_category():
    p = mb.build_params(SearchQuery("bengaluru", "buy", "plot", bhk=(2,)), None, 1, None)
    assert p["category"] == "S" and p["propertyType"] == "10000" and "bedrooms" not in p

def test_iter_pages_follows_cursor_and_depth():
    class F:
        def __init__(self): self.calls = []
        def get(self, url, params=None, headers=None):
            self.calls.append(params)
            body = load("rent_koramangala_p1.json")
            body["editAdditionalDataBean"]["pageCount"] = "5"
            class R: text = json.dumps(body); status_code = 200
            return R()
    f = F()
    pages = list(mb.iter_pages(SearchQuery("bengaluru", "rent", "flat", depth="quick"), f, None))
    assert [n for n, _ in pages] == [1, 2, 3]
    assert "groupstart" in f.calls[1] and pages[0][1].total > 0

def test_empty_result_is_not_a_layout_warning():
    class F:
        def get(self, url, params=None, headers=None):
            class R: text = json.dumps(load("empty.json")); status_code = 200
            return R()
    pages = list(mb.iter_pages(Q, F(), None))
    assert len(pages) == 1 and pages[0][1].total == 0 and pages[0][1].records == []
```

- [ ] **Step 3: Run the tests to make sure they fail.** Run: `.venv/Scripts/python -m pytest tests/test_magicbricks.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement it.** Add `build_params(query, locality, page_no, cursor) -> dict`, `search_key(query, locality) -> str`, `iter_pages`, and `parse` as specified. Each page is decoded with `json.loads(resp.text)`. `Page.raw` is `resp.text`.
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Write `docs/sites/magicbricks.md`.** It covers: API (JSON) for listings and HTML for PG, the robots notes, protection (none seen on 2026-12-22 with curl_cffi Chrome), the 50-page cap per search (split by locality for "Everything"), the code tables, and "what broke" (the empty section, to be filled in as things break).
- [ ] **Step 7: Commit.**

---

### Task 6: MagicBricks PG listings (HTML)

**Files:**
- Modify: `scraper/sites/magicbricks.py`
- Create: `tests/fixtures/magicbricks/pg_p1.html` (3 cards, trimmed from the PG page saved during inspection, scrubbed with `scrub_text`, checked by hand with the Task 5 grep)
- Test: `tests/test_magicbricks_pg.py`

**Interfaces:**
- Produces: the `pg_room` branch inside `iter_pages` and `parse`. All PG selectors are in one `PG_SELECTORS` dict at the top. A PG record is the card's HTML string.
  - **URL:** `https://www.magicbricks.com/pg-in-{pg_slug}-pppfr`. With a locality, use `https://www.magicbricks.com/pg-in-{locality-slug}-{pg_slug}-pppfr` (slug = lowercase, spaces to `-`). Verify this form with one live request during this task. If it doesn't work, filter localities after parsing and record this in `docs/sites/magicbricks.md`.
  - **Pagination:** find the "next page" link selector during this task, from the fixture. If none exists, PG is limited to page 1, which is documented.
  - **Parse:** `title`; `locality`; `rent_per_bed` (lowest "Rs N" on the card), which also goes into `price_inr`; `sharing` (single, double, triple, as shown); `gender` (male, female or any); `food_included`; `url`; `listing_id` (from the URL's id parameter, or a stable hash of the URL); `property_type='pg_room'`; `mode='rent'`.
  - **Warning:** `Page.total` = the number of cards on the page. A page with 0 cards and no "no results" text is a layout warning (`total=None`).

- [ ] **Step 1: Build the fixture** (see Files).
- [ ] **Step 2: Write failing tests.**
  - `test_parse_pg_card()`: the first card gives `property_type == "pg_room"`, `rent_per_bed > 0`, `price_inr == rent_per_bed`, `gender in {"male","female","any"}`, and the URL starts with `https://www.magicbricks.com/`.
  - `test_pg_iter_pages_parses_cards()`: a fake fetcher returning the fixture gives one page with 3 records.
  - `test_pg_card_without_price_is_none()`: strip the "Rs" text from a card, and `rent_per_bed is None`.
- [ ] **Step 3: Run them to make sure they fail.**
- [ ] **Step 4: Implement with `selectolax.parser.HTMLParser`.**
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit.**

---

### Task 7: Job runner

**Files:**
- Create: `scraper/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Consumes: the `db` helpers (Task 2), `Fetcher` and `purge_old_raw` (Task 3), `SITES` (Task 4), and adapters (Tasks 5–6).
- Produces:
  - `run_job(job_id:int, db_path:str, *, data_dir='data', fetcher_factory=None, sites_registry=None) -> dict[site, status]`. The factory defaults to `lambda mod: Fetcher(mod.NAME, mod.BASE_URL, data_dir=data_dir)`.
  - The CLI is `python -m scraper.runner --job ID [--db data/listings.db]`.

Behaviour:
1. Purge old raw dumps, set the job to `running` with the pid, and load `query_json` into a `SearchQuery`.
2. Start one thread per site, skipping sites whose `SUPPORTS[mode]` lacks the property type, with health `skipped_unsupported`. Database writes go through one `threading.Lock`.
3. For each site and search key:
   - Loop over `query.localities or (None,)`. Search key = `mod.search_key(query, locality)`. Resume from `db.last_progress` (pass `start=(page+1, cursor)` and `locality`).
   - For each `(page_no, page)`:
     - Parse each record. A parse exception saves the scrubbed raw record with `save_raw(..., label=f'parse_fail_p{page_no}')` and continues.
     - Upsert each parsed listing.
     - `save_progress`.
     - Log `site page N: X listings (new Y)`.
   - If `page.total` is a positive number, or `None`, but the page parsed 0 listings, log a WARNING, save raw with `label='zero_results'`, and set health `zero_results`.
   - **Quick refresh:** if `query.refresh == 'quick'` and every listing on the page was already known, stop this search key.
4. `Blocked` stops that site only: health `blocked` with the reason. Another exception gives health `error`, `last_error=str(e)` and a saved traceback in the log. Otherwise health is `ok` with the total count.
5. The job's final status is `done` if any site finished `ok`, otherwise `failed`.
6. Logging goes to `data/logs/job_<id>.log` (UTF-8) and stderr.

- [ ] **Step 1: Write failing tests.** These use a fake site module and fake fetcher, so there is no network.

```python
# tests/test_runner.py
import types, db
from scraper import runner
from scraper.models import SearchQuery, Page, Listing
from scraper.fetch import Blocked

def fake_site(pages, name="fake", block_after=None):
    m = types.SimpleNamespace(NAME=name, LABEL=name, BASE_URL="https://f", SUPPORTS={"rent": ("flat",)})
    def iter_pages(q, f, start, locality=None):
        first = start[0] if start else 1
        for n in range(first, len(pages) + 1):
            if block_after and n > block_after: raise Blocked("429")
            yield n, Page(records=pages[n-1], total=sum(map(len, pages)), cursor={"p": n}, raw="{}")
    def parse(r, q):
        if r == "bad": raise ValueError("bad record")
        return Listing(portal=name, listing_id=str(r), url="u", mode="rent", city="bengaluru", property_type="flat", price_inr=1000)
    m.iter_pages, m.parse, m.search_key = iter_pages, parse, (lambda q, loc: q.key())
    return m

def setup(tmp_path, site):
    p = str(tmp_path / "t.db"); c = db.connect(p)
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), [site.NAME])
    return p, c, j

def test_runs_pages_upserts_and_dedups_repeats(tmp_path):
    site = fake_site([[1, 2, 3], [3, 4]])          # listing 3 repeats on page 2
    p, c, j = setup(tmp_path, site)
    res = runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={"fake": site})
    assert res == {"fake": "ok"}
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 4
    assert len(db.price_history_for(c, "fake", "3")) == 1

def test_parse_failure_is_saved_and_skipped(tmp_path):
    site = fake_site([[1, "bad", 2]])
    p, c, j = setup(tmp_path, site)
    runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={"fake": site})
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 2
    assert any("parse_fail" in f.name for f in (tmp_path / "raw" / "fake").iterdir())

def test_block_stops_site_and_resume_continues_from_cursor(tmp_path):
    site = fake_site([[1], [2], [3]], block_after=1)
    p, c, j = setup(tmp_path, site)
    assert runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={"fake": site}) == {"fake": "blocked"}
    seen = []
    site2 = fake_site([[1], [2], [3]])
    orig = site2.iter_pages
    site2.iter_pages = lambda q, f, start, locality=None: (seen.append(start), *orig(q, f, start))[1:]
    runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={"fake": site2})
    assert seen[0] == (2, {"p": 1})
    assert len(db.price_history_for(c, "fake", "1")) == 1

def test_zero_listings_with_positive_total_warns(tmp_path):
    site = fake_site([["bad"]])
    p, c, j = setup(tmp_path, site)
    runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={"fake": site})
    assert c.execute("select status from site_health where site='fake'").fetchone()[0] == "zero_results"
```

- [ ] **Step 2: Run them to make sure they fail.** Run: `.venv/Scripts/python -m pytest tests/test_runner.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `scraper/runner.py`.**
- [ ] **Step 4: Run the tests.** Expected: PASS. Then run the full suite: `.venv/Scripts/python -m pytest -v`, which must be all PASS.
- [ ] **Step 5: Commit.**

---

### Task 8: FastAPI app

**Files:**
- Create: `app/__init__.py`, `app/main.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: the `db` helpers, `CITIES`, `SITES`, `PROPERTY_TYPES` and `DEPTH_PAGES`.
- Produces: `create_app(db_path='data/listings.db', spawn=None) -> FastAPI`. `spawn(job_id, db_path)` defaults to `subprocess.Popen([sys.executable, '-m', 'scraper.runner', '--job', str(job_id), '--db', db_path])`. There is also a module-level `app = create_app()`.

Routes:
- `GET /` serves `web/index.html`, and `/static` serves `web/`.
- `GET /api/meta` returns `{cities: {key: {label, center, localities}}, sites: [{name, label, supports}], property_types, depths}`.
- `POST /api/jobs` takes `{city, mode, property_type, bhk:[int], localities:[str], depth, refresh, sites:[str]}`.
  - Validate each field against the meta, and reject bad input with 422.
  - Return 409 if `db.running_job` exists and its pid is alive (check with `os.kill(pid, 0)` in a try block). A stale `running` row with a dead pid is set to `failed` and doesn't block.
  - Otherwise create the job, spawn it, and return `{job_id}`.
- `GET /api/jobs/{id}` returns `{status, sites: {site: {pages_done, listings, health}}}` from `job_progress` and `site_health`.
- `GET /api/listings`, with query params mirroring `db.query_listings` (`bhk` and `localities` repeated, `budget_min`, `budget_max`, `sites`), returns a list. Each row has `"price_history_count"`.
- `GET /api/listings/{portal}/{listing_id}` returns the row plus `price_history`.
- `GET /api/listings.csv` returns the same filters as CSV via `csv.DictWriter` (`amenities` joined with `; `), with `Content-Disposition: attachment; filename=listings.csv`.
- `GET /api/health` returns all `site_health` rows.

The app starts with `uvicorn app.main:app --host 127.0.0.1 --port 8000`. The README documents this, and there is a `run.py` that does the same.

- [ ] **Step 1: Write failing tests**

```python
# tests/test_app.py
from fastapi.testclient import TestClient
import db
from app.main import create_app
from scraper.models import Listing

def client(tmp_path, spawned):
    p = str(tmp_path / "t.db"); db.connect(p)
    return TestClient(create_app(p, spawn=lambda j, d: spawned.append(j))), p

BODY = {"city": "bengaluru", "mode": "rent", "property_type": "flat", "bhk": [1],
        "localities": ["Koramangala"], "depth": "quick", "refresh": "full", "sites": ["magicbricks"]}

def test_meta(tmp_path):
    c, _ = client(tmp_path, [])
    m = c.get("/api/meta").json()
    assert "bengaluru" in m["cities"] and m["depths"]["quick"] == 3

def test_create_job_and_409_when_running(tmp_path, monkeypatch):
    spawned = []; c, p = client(tmp_path, spawned)
    r = c.post("/api/jobs", json=BODY); assert r.status_code == 200 and spawned == [r.json()["job_id"]]
    conn = db.connect(p); import os; db.set_job_status(conn, r.json()["job_id"], "running", pid=os.getpid())
    assert c.post("/api/jobs", json=BODY).status_code == 409

def test_rejects_unknown_site_and_unsupported_type(tmp_path):
    c, _ = client(tmp_path, [])
    assert c.post("/api/jobs", json={**BODY, "sites": ["nope"]}).status_code == 422
    assert c.post("/api/jobs", json={**BODY, "mode": "rent", "property_type": "plot"}).status_code == 422

def test_listings_budget_filter_and_csv(tmp_path):
    c, p = client(tmp_path, [])
    conn = db.connect(p)
    for i, price in ((1, 30000), (2, 90000)):
        db.upsert_listing(conn, Listing(portal="magicbricks", listing_id=str(i), url="u", mode="rent",
                          city="bengaluru", property_type="flat", locality="Koramangala", bhk=1, price_inr=price), "t")
    rows = c.get("/api/listings", params={"city": "bengaluru", "mode": "rent", "budget_max": 50000}).json()
    assert [r["listing_id"] for r in rows] == ["1"]
    csv = c.get("/api/listings.csv", params={"city": "bengaluru", "mode": "rent"})
    assert csv.headers["content-disposition"].startswith("attachment") and "listing_id" in csv.text
```

- [ ] **Step 2: Run them to make sure they fail.**
- [ ] **Step 3: Implement `app/main.py` and `run.py`.** Each request opens its own `db.connect`, because SQLite connections shouldn't be shared across FastAPI's threads.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.**

---

### Task 9: The web page

**Files:**
- Create: `web/index.html`, `web/app.js`, `web/styles.css`

**Interfaces:**
- Consumes: the Task 8 routes.

Behaviour (spec §8.6):
- **Search bar:**
  - City select, from `/api/meta`.
  - Buy | Rent toggle.
  - Type select. Only types that at least one checked site supports for the chosen mode are enabled.
  - BHK chips 1–5+, hidden for plot and PG.
  - Budget min and max in ₹, with lakh and crore shown under the field.
  - Localities multi-select with a search box.
  - Depth toggle (Quick look | Standard | Everything), with the time hints "≈15 s / ≈5 min / can take hours per site".
  - Site checkboxes (with the site label, disabled when the type is unsupported).
  - A **Scrape** button.
- **Instant results:**
  - On any filter change, and right after Scrape, call `/api/listings` immediately, so stored results show before the scrape finishes.
  - While a job runs, poll `/api/jobs/{id}` every 2 s and refresh listings every 5 s.
  - Show progress per site: pages, listings, and a health chip (ok, zero results, blocked, error).
  - A 409 from Scrape shows "a scrape is already running".
- **Results table:**
  - Columns: price (₹ formatted in lakh or crore, or "/mo" for rent), ₹/sqft, BHK or sharing, area with its basis, locality, project, type, furnishing, posted, portal link, first seen, and a "price dropped" badge when `price_history_count > 1` and the latest price is lower.
  - Click a header to sort, client-side.
  - Clicking a row opens a detail panel with every field, the price history list, and an "Open on MagicBricks" link.
  - Phase 1 has no deal-score column (that comes in Phase 3).
- **Map:**
  - Leaflet 1.9 from unpkg, with OpenStreetMap tiles, centred on the city's `center`.
  - One marker per listing with lat and lng. The popup shows price, BHK and the link.
  - Clicking a marker selects its table row.
- **Tabs:** Results | Site health (the `/api/health` table). There's also a CSV export button that opens `/api/listings.csv` with the current filters.
- **Look:** plain, readable and responsive. Keyboard-usable controls, labels on every input, and visible focus.

- [ ] **Step 1: Write the three files.**
- [ ] **Step 2: Manual check.**
  - Run `.venv/Scripts/python run.py` and open http://127.0.0.1:8000.
  - With seeded data from the Task 8 test pattern, check that the filters, the table, sorting, the detail panel, the map markers, CSV download and the health tab all work.
  - Check that the browser console shows no errors.
- [ ] **Step 3: Commit.**

---

### Task 10: Live smoke run, README and sample CSV

**Files:**
- Create: `README.md`
- Modify: `docs/sites/magicbricks.md`

- [ ] **Step 1: Run live smoke jobs.** These go through the API with depth **quick**, MagicBricks only, each job one after the other:
  1. rent, flat, 1 BHK, Koramangala
  2. buy, flat, 2–3 BHK, Whitefield
  3. buy, plot, Sarjapur Road
  4. rent, house_villa, any BHK, HSR Layout
  5. rent, pg_room, Koramangala

  Expected:
  - Each job ends `done`.
  - Health is `ok`, or `zero_results` only where the site truly has none.
  - Listings show in the UI.
  - `data/logs/job_*.log` shows per-page counts and gaps of 3–8 s between requests.
- [ ] **Step 2: Check that no personal data was stored.**
  - Run `.venv/Scripts/python -c "import sqlite3; c=sqlite3.connect('data/listings.db'); print(c.execute(\"select count(*) from listings where description like '%[6-9]%' and description glob '*[6-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*'\").fetchone())"`. Expected: `(0,)`.
  - Also run `grep -rliE "oname|contName|companyname" data/raw`. Expected: nothing.
- [ ] **Step 3: Export the sample CSV.** Click Export with rent and flat to get `data/sample_listings.csv`. It's git-ignored, because the repo is public, so mention its location in the README instead of committing it.
- [ ] **Step 4: Write `README.md`.** It covers:
  - What the tool is.
  - The behaviour rules (the do and don't list from spec §6, in short).
  - Setup: `py -3.12 -m venv .venv`, `pip install -r requirements.txt`, and a note that no browser install is needed in phase 1.
  - Running: `python run.py`, then open http://127.0.0.1:8000. Also the runner CLI for a job.
  - How to add a site: copy the module shape (`NAME`, `LABEL`, `BASE_URL`, `SUPPORTS`, mapping block, `iter_pages`, `parse`, `search_key`), add codes to `cities.py`, register it in `SITES`, add fixtures and tests, then write `docs/sites/<site>.md`.
  - Where the data and logs live.
- [ ] **Step 5: Update `docs/sites/magicbricks.md`** with what the smoke run showed: timings, any blocks, and PG locality URL behaviour.
- [ ] **Step 6: Run the full test suite and commit.** Run: `.venv/Scripts/python -m pytest -v` (all PASS), then `git add -A && git commit -m "docs: README, MagicBricks notes; phase 1 smoke-tested"`. Do **not** push; the owner decides when to push.
