# India Property Scraper — Design

Status: draft for approval · 2026-12-22 · Repo: github.com/akshayjg/PropertyScraper (public, MIT). `data/`, `*.db`, `*.csv` and raw dumps are git-ignored, so scraped data is never published.

## 1. Intent

A personal tool for finding good property deals in India, both to buy and to rent. It starts with Bengaluru and adds other cities later. It collects listings from every major Indian property website into one local database. A local web page lets you pick the city, Buy or Rent, filters and which websites to scrape. It then shows the merged results ranked by how good a deal each one is.

The data is for personal research and is not republished.

**Assumption (not confirmed by the owner):** the owner is hunting for a home to buy or rent themselves. A "deal" means a listing priced well below comparable flats nearby. That puts the deal score, duplicate collapse and price-drop alerts ahead of investor features such as rental yield and auctions.

## 2. Goals

1. Scrape listings from the chosen sites for a chosen city, in Buy or Rent mode, with filters for property type, BHK, budget and localities.
2. Cover every property type, picked from a selector (owner's decision): flat/apartment, builder floor, independent house/villa, plot/land, PG/co-living/room (Rent only), and commercial (office, shop, warehouse), which comes last in the order of work.
3. Narrow searches are fast (owner's decision). For example, "1 BHK flat for rent in Koramangala" should show results within a minute or two, not hours.
4. A local web app to choose sites, mode and filters, start a scrape, watch progress, and browse results as a table and a map.
5. Merge results into one SQLite database. Keep price history and first-seen and last-seen dates, and collapse duplicates both within a site and across sites.
6. Rank results by a deal score.
7. Be easy to fix when a site changes. Each site's field mappings and selectors live in one place, raw pages are saved whenever parsing fails, and a warning fires when a page returns zero listings.
8. Resume an interrupted scrape where it stopped.

## 3. Non-goals

- A general "describe any website" scraper. This idea was dropped by the owner.
- Hosting for other users, user accounts, or deployment. It runs locally only.
- Scraping all of India in one run. Scrapes are per city and per filter, and later runs are incremental.
- Mobile app.

## 4. Anti-goals: a failure even if it "works"

- It stores personal data: owner, agent or broker names, phone numbers, emails or profile links.
- It gets the owner's home IP banned by hammering a site.
- It escalates past a site's explicit refusal (see §6).
- Dedup merges two different flats into one. A missed duplicate is better than a wrong merge.

## 5. Constraints

- Windows 11, Python 3.14.8 installed. Some scraping libraries may not ship wheels for 3.14 yet. If install fails, use a 3.12 virtual environment.
- No API keys are needed. The owner's global Vault and ERP-gateway rules cover work projects, not this local personal tool. The app binds to `127.0.0.1` only.
- At most one request every 3–8 seconds per site, with random gaps, and never parallel requests to the same site. Different sites may run at the same time.

## 6. Bot-protection rules (agreed with the owner)

The line: looking like an ordinary visitor is fine. Getting past a site's explicit "no" is not.

**Do:**
- Use `curl_cffi` with `impersonate="chrome"` so the connection looks like Chrome's.
- Use stealth browsers (Scrapling `StealthyFetcher`, then Patchright, then Camoufox) only for pages that need JavaScript to show listings.
- Keep one consistent browser profile per site, with Indian locale and timezone and matching headers.
- Reuse sessions and cookies within a run.
- Prefer the site's own JSON data feed, the same one the search page calls without login. Use sitemaps where they help.
- Pace requests randomly at 3–8 seconds, back off on errors, and allow scheduling at quiet hours.
- Read robots.txt and skip disallowed paths. If search pages are disallowed entirely, mark the site as skipped and tell the owner.
- Use the owner's own Indian connection.

**Don't:**
- Solve CAPTCHAs in any way: paid services, AI solvers or human farms.
- Rotate proxy pools to get around bans or rate limits.
- Use paid "unblocker" APIs.
- Fake anti-bot sensor data (Akamai, PerimeterX, DataDome).
- Reverse-engineer mobile apps to forge request signatures.
- Log in or create accounts.
- Unlock contact details.
- Make parallel requests to one site.
- Scrape Facebook, Telegram or WhatsApp groups.

**Silent JavaScript checks are not a block** (designer's call). Some pages show a "checking your browser" step that a real browser passes on its own, with nothing to click or solve. When `curl_cffi` gets one, the fetch layer moves that site to a stealth browser. That's acting like an ordinary visitor. A challenge that asks the user to do something (checkbox, puzzle, image grid), or a silent check the stealth browser still fails, is a block.

**On a block** (HTTP 403 or 429, a CAPTCHA or interactive challenge, or a silent check the stealth browser fails), stop that site at once. Save the raw response, log it, and mark the site `blocked` on the health page. Other sites carry on. Never retry automatically around a block.

## 7. Approaches considered

| | Approach | Trade-off | Decision |
|---|---|---|---|
| A | Streamlit app (pure Python UI) | Fastest to build, but plain-looking and single-user | Not chosen |
| B | FastAPI backend with a hand-built web page | Full control of the UI and could grow into something shareable, but 2–3× the UI work | **Chosen by owner** |
| C | Command line plus CSV only | Cheapest, but no clicking | Ruled out: the owner wants a clickable UI |

## 8. Design

### 8.1 Layout

```
app/            FastAPI app: API routes + serves the static page
web/            index.html, app.js, styles.css   (no build step)
scraper/
  core.py       Listing model, fetch layer, rate limiter, block detection, raw dumps
  runner.py     runs one job: for each chosen site, page through results, upsert, record progress
  sites/<site>.py   one adapter per site
  cities.py     per-site city IDs/slugs; Bengaluru first
db.py           SQLite schema + upsert helpers
analysis.py     deal score, dedup grouping
data/           listings.db, raw/<site>/<timestamp>.(html|json), logs
docs/sites/<site>.md   per-site notes
```

### 8.2 Site adapter contract

Each `scraper/sites/<site>.py` declares the following:
- `NAME`, the supported `MODES` (`buy`, `rent`), and the supported cities.
- A single `FIELDS` / `SELECTORS` block at the top of the file. This is the only place to edit when the site changes.
- `search_pages(query) -> iterator of pages`, where each page yields raw records plus a "should have results" flag.
- `parse(record) -> Listing`. On failure it raises, and the runner saves the raw record.

The adapter never deals with pacing, sessions or block detection. `core.fetch` owns all of that.

### 8.3 Listing model

These fields come from the owner's original spec: `portal, listing_id, url, title, project_name, builder, locality, sub_locality, bhk, carpet_area_sqft, super_area_sqft, price_inr, price_per_sqft, floor, total_floors, facing, age_years, possession_status, furnishing, amenities[], posted_date, scraped_at`.

These are added for this design:
- `mode`: buy or rent.
- `property_type`: flat, builder_floor, house_villa, plot, pg_room or commercial. `bhk` is empty for plots, PG and commercial.
- `plot_area_sqft`, for plots and houses.
- PG/room-only fields: `rent_per_bed, sharing (single|double|triple|…), gender (male|female|any), food_included`.
- `commercial_subtype`: office, shop or warehouse.
- `city`, `lat`, `lng`.
- `area_basis`: which area the site's price per sq ft uses.
- Rent-only fields: `monthly_rent, deposit_inr, maintenance_inr, tenant_preference, pets_allowed, brokerage_free`.
- `image_url` (first image only).
- `description`, kept for later text flags such as khata, OC and water.
- `listed_by_type`: owner, agent or builder, as a category only, never a name.

No contact or personal fields exist in the model. Adapters must not populate them even if the site's JSON includes them.

**Personal data on disk** (designer's call):
- `description` has phone numbers, emails and URLs replaced with `[removed]` when it is parsed.
- Raw dumps go through the same scrubber before they are written. Known contact keys in JSON (name, phone, mobile, email, profile and similar, per site) are dropped. Phone and email patterns are blanked in HTML.
- Dumps are deleted automatically after 14 days.
- Test fixtures are built from scrubbed dumps and checked by hand before they are kept.

### 8.4 Storage (SQLite)

- `listings`: upsert on `(portal, listing_id)`, with `first_seen` and `last_seen`.
- `price_history`: `(portal, listing_id, price, seen_at)`. A row is written only when the price changes.
- `jobs`: `id, city, mode, filters, sites, status, started, finished`.
- `job_progress`: `(job_id, site, page, done)`, which is what resume uses.
- `site_health`: `site, last_run, last_count, status (ok|zero_results|blocked|skipped_robots|error), last_error`.
- `canonical_flat` and `canonical_member`: dedup groups that keep every portal's link.

### 8.5 Jobs and progress

`POST /api/jobs` creates a job and starts `runner.py` in a separate process, so the API stays responsive and a crash doesn't kill the server. Sites in a job run concurrently, while each site runs strictly one request at a time. The runner logs a count per page and writes progress to SQLite. The page polls `GET /api/jobs/{id}`. Restarting an unfinished job skips pages already marked done.

**What a job collects** (designer's call): property type, mode, BHK and locality go into each site's own search request, so a narrow search only pages through a narrow result set. The budget filter is applied on screen, not in the request, so the deal-score medians aren't skewed by a budget cut-off. Localities come from a fixed list per city in `cities.py`, mapped to each site's own locality IDs or slugs, and the page shows them as a multi-select.

**Speed and depth** (owner's decision: let the user choose, and keep narrow searches fast). The page offers three depths:

| Depth | Pages per site | Rough time per site |
|---|---|---|
| Quick look | 3 | ~15 s |
| Standard (default) | 50 | ~5 min |
| Everything | no limit | can take hours on wide searches |

Sites run side by side, so the total time is roughly that of the slowest site, not the sum. Results stream into the table as each page arrives. If the same search ran recently (default within 6 hours), stored results show instantly and the scrape tops them up in the background. The 3–8 s pacing per site is never shortened to go faster.

Example: 1 BHK flats for rent in Koramangala is probably a few hundred listings per site, so about 10–20 pages and 1–2 minutes even at Standard. The first results appear within seconds.

**Refresh modes** (designer's call): *Quick refresh* sorts by newest and stops at the first page that is all already-seen listings. *Full refresh* walks every page, so it updates `last_seen`, catches price changes on older listings and lets listings that disappeared age out. Price-drop alerts and the stale flag need a full refresh at least weekly. Scheduling (backlog item 3) runs quick daily and full weekly.

### 8.6 Web page

```
┌ City [Bengaluru ▾]  ( Buy | Rent )  Type [Flat ▾]  BHK [2][3]  Budget [≤1.5 Cr]  Localities [..] ┐
│ Depth ( Quick look | Standard | Everything )                                      │
│ Sites: ☑ MagicBricks ☑ 99acres ☑ Housing ☑ NoBroker ☐ SquareYards …            │
│ [Scrape]   per-site progress bars · status chips (ok / zero results / blocked)    │
├──────────────────────────────────────────────────────────────────────────────────┤
│ Results table: sortable, filterable, deal score, "on N sites"  │ Map (Leaflet)  │
│ Row click → detail: all fields, price history, links to every portal            │
└──────────────────────────────────────────────────────────────────────────────────┘
Tabs: Results · Site health · Shortlist (later)
```

The page is plain HTML and JavaScript with Leaflet and OpenStreetMap tiles. There is no frontend framework and no build step. CSV export comes from a button.

### 8.7 Deal score (v1)

For each listing, compare it against the median of everything stored for the same city, locality, mode and property type, not just the current job. A small search still gets a fair median when earlier scrapes covered the area. The comparison needs at least 5 comparable listings. What is compared depends on the type:

| Type | Compared on | Grouped by |
|---|---|---|
| Flats, builder floors, houses | price (or rent) per sq ft on the same area basis | BHK |
| Plots | price per sq ft of plot area | none |
| PG/rooms | rent per bed | sharing type |
| Commercial | price (or rent) per sq ft | subtype | The score is the percentage below the median. Listings without enough comparables show "not enough data" instead of a score.

### 8.8 Dedup (v1)

- **Within a site:** the same project and locality, the same BHK, area within ±3% on the same basis, and price within ±5%. This collapses one flat posted by several brokers.
- **Across sites:** the same rule, but only when both listings report the same area basis, or when a basis conversion is known. Without a project name, match only if the coordinates are within about 100 m.
- Listings only merge when mode and property type match. For PG, the sharing type must match too. Plots match on plot area. Flats, builder floors and houses also need the same BHK.
- When in doubt, don't merge (see the anti-goals).

## 9. Order of work

1. Core engine, database, the web page and **MagicBricks** in Buy and Rent, end to end, for all residential types: flats, builder floors, houses/villas, plots and PG. Tested on 2–3 result pages per type and mode, with a sample CSV. Every later site covers the residential types it offers. Commercial is added to every site in step 5.
2. 99acres, then Housing.com, then NoBroker, one at a time. Each must be reliable before the next starts.
3. Dedup and the deal score.
4. Second tier: Square Yards, Makaan, PropTiger, Sulekha, OLX and Quikr (strict filtering of personal data), CommonFloor and IndiaProperty (check they're alive first), and co-living sites (Zolo, Stanza, Colive, Settl) for Rent.
5. Commercial property types across the sites that offer them.
6. Bank auctions (IBAPI, eAuctionsIndia, bank auction pages), Karnataka RERA lookup and Kaveri guidance value.
7. More cities, by adding entries to `cities.py` for each site.

**Before each site's adapter:** load one search page once in a browser, log its network requests and decide between the JSON feed and HTML. Record the result in `docs/sites/<site>.md`: API or HTML, how strong the protection is, and what broke. If a headless browser gets blocked at this step, ask the owner for a HAR recording.

## 10. Ideas backlog (after the order above, highest first)

These follow the deal-hunting assumption in §1:
1. Price-drop alerts.
2. Stale-listing flag (60+ days).
3. Saved searches with scheduled runs and alerts (Telegram or email).
4. Area trends: median ₹/sqft over time.
5. Rent heatmap.
6. Deposit-months filter.
7. Tenant-rule parsing: bachelors or families, pets, veg only.
8. Brokerage-free flag.
9. Bait-listing flag (far below the median, or the same image reused).
10. Offer-phrase detection.
11. Bengaluru paperwork flags from description text: khata A or B, OC, Cauvery water or borewell.
12. RERA match.
13. Asking price against guidance value.
14. Auction compared with market.
15. Rental-yield estimate.
16. New against resale gap.
17. Commute time (OSRM).
18. Metro distance.
19. Flood-prone areas.
20. Shortlist and visit tracker.
21. EMI calculator.
22. Plain-English search over the collected data.

## 11. Testing

- Adapter parsing is tested against saved raw pages (fixtures), so tests don't touch the network.
- Block detection is tested with saved 403, 429 and CAPTCHA responses.
- Dedup and the deal score are tested with small handmade datasets. The tests must include a "different flats that look similar" case that must not merge.
- One live smoke run of 2–3 pages per site per mode.

## 12. Deliverables per phase

- Working code.
- README: setup (`pip install`, browser install), how to run the app, and how to add a site.
- `docs/sites/<site>.md`.
- A sample CSV.

## 13. Left to the builder

- Exact library versions, and whether a 3.12 virtual environment is needed.
- Process management details for the job runner.
- API route shapes beyond those named here.
- Visual styling of the page.
- Table pagination.
- Log format.
- Exact challenge markers per site, discovered during inspection.
- Which stealth browser to fall back to for a given site.
