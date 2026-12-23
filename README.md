# Property Scraper

[![Tests](https://github.com/akshayjg/PropertyScraper/actions/workflows/tests.yml/badge.svg)](https://github.com/akshayjg/PropertyScraper/actions/workflows/tests.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A personal tool that collects flats, houses, plots and PG rooms for sale or rent from Indian property websites. It stores them in one local database and shows them on a local web page with photos and a map.

It ranks every listing against the median for its area, merges the same flat posted on several sites, keeps price history, and estimates rental yield, commute and nearest metro. It never stores the people behind a listing. Everything runs on your own machine: FastAPI, SQLite and a plain HTML/JS page with no build step.

![Flats for sale in Bengaluru: photo cards ranked by how far below the area median they are, with price pins on a map](docs/screenshots/results.png)

<sub>Screenshots use made-up sample listings and drawn photos, not scraped data.</sub>

**Cities:** Bengaluru, Pune, Hyderabad, Chennai, Mumbai. A site that doesn't cover the chosen city is greyed out.

| Site | Buy | Rent | Cities | Notes |
|---|---|---|---|---|
| **MagicBricks** | flats, builder floors, houses/villas, plots | flats, builder floors, houses/villas, PG | all 5 | JSON search, 1,500 per search. "Everything" splits by area. |
| **NoBroker** | flats | flats, builder floors, houses/villas, PG | all 5 | Owner listings. ~25 per page, one page per area × BHK. "Everything" adds sub-areas. |
| **Square Yards** | flats, builder floors, houses/villas, plots | flats, builder floors, houses/villas, PG | all 5 | HTML, 25 per page with paging |
| **CommonFloor** | flats, builder floors, houses/villas, plots | flats, builder floors, houses/villas | Bengaluru | Lots of sale listings, few rentals |
| **RealEstateIndia** | flats, houses/villas | flats, houses/villas, PG | Bengaluru | 20 per page. Many cards say "Call for price". |
| **Colive** | — | co-living rooms (PG) | Bengaluru | Managed rooms, all of an area in one go |

Not scraped, with the reason in `docs/sites/`:

| Site | Why not |
|---|---|
| Housing.com | Blocked us |
| Makaan | Now redirects to Housing.com, which challenges us |
| IBAPI bank auctions | Its firewall rejected the first request |
| Nestaway | Listings only through an API that robots.txt disallows |
| 99acres, Zolo, Settl, eAuctionsIndia | Their robots.txt blocks Anthropic's bots by name. They can be built from pages you save yourself. |
| IndiaProperty | robots.txt disallows everything |
| Sulekha, OLX, Quikr | Refused the connection |

The data is for personal research and isn't republished. Scraped data (`data/`) is git-ignored and never committed.

## How it behaves

- **Polite.** One request every 3–8 seconds per site, at random, and never two at once to the same site. Different sites run side by side.
- **Follows robots.txt.** Paths a site disallows are refused. MagicBricks disallows search URLs with `proptype=`, so the scraper uses the site's allowed JSON search instead.
- **Stops when told no.** On HTTP 403 or 429, a CAPTCHA or a bot challenge, that site stops at once. It's marked **Blocked** on the Site health tab. No CAPTCHA solving, no proxy rotation, no logging in.
- **No personal data.** Owner, agent or broker names, phone numbers, emails and profile links are never stored. Fields are copied from an approved list only, and descriptions and saved debug pages are scrubbed before they're written. Debug pages delete themselves after 14 days.
- **Resumable.** Progress is saved after every page. If a scrape is interrupted (the app closed, or the PC slept) or a site blocked it, press **Scrape** again with the same search and sites: it continues from the last saved page instead of starting over.

## Setup

Needs Python 3.12. No browser install is needed: every site works over plain HTTP (`curl_cffi` with a Chrome fingerprint).

```powershell
git clone https://github.com/akshayjg/PropertyScraper.git
cd PropertyScraper
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead of `.venv\Scripts\python`, here and below.

## Run

```powershell
.venv\Scripts\python run.py
```

Then open <http://127.0.0.1:8000>. The app only listens on your own machine.

1. In the filter bar, choose the city, **Buy** or **Rent**, the property type, BHK and areas. **Budget** only filters what's shown on screen, so the price comparisons stay fair.
2. Open **All sites** to untick sites and pick how deep to go:
   - **Quick:** 3 pages per site, about 15 seconds.
   - **Standard:** 50 pages per site, about 5 minutes.
   - **Everything:** no page limit. Wide searches can take hours.
3. Press **Scrape**. Results already saved show at once, and new ones stream in as each page arrives. The map beside the list shows a price pin for each listing (on a phone, tap **Show map**).
4. Click a card to see full details, the price history, and a link to the listing. **Export CSV** downloads what's on screen.

A narrow search is fast. "1 BHK flat for rent in Koramangala" is about 2 pages and takes about 10 seconds.

Searches can be bookmarked: `http://127.0.0.1:8000/?city=bengaluru&mode=rent&type=flat&bhk=1&loc=Koramangala&depth=quick`.

### Deal score
Each listing is compared with the **median of everything stored** for the same area, Buy or Rent, and property type:
- flats, builder floors and houses: ₹ per sq ft, same BHK, same area type (super or carpet);
- plots: ₹ per sq ft of plot;
- PG: rent per bed, same sharing type.

It needs at least 5 similar listings. The badge shows how far below the median a listing is ("18% below area"), and **Best deal first** sorts by it. A price under a quarter, or over four times, the median gets **Check price** instead. Those are usually typos or bait listings. The score gets better as you scrape more of an area.

### Duplicates
The same flat is often posted by several brokers, or on several sites. Listings count as one flat when the mode, type and BHK match, the area is within 3% and the price within 5%, **and** either the project name matches or (with no project name) they're within 100 m of each other. **Hide duplicates** (on by default) shows the cheapest one. The detail panel lists the others with links.

The rules lean towards **not** merging. One known limit: in a new project or a plot layout, two different units with the same size and price can't be told apart, so they're shown as one.

### Photos
Every listing's full-size photos are saved to your disk (up to 20 per listing), and the detail panel shows them as a gallery you can swipe, click or move through with the arrow keys.

![The detail panel: a photo gallery at 1 of 8, then the listing's facts](docs/screenshots/detail.png)

- **Where they come from:** MagicBricks, NoBroker and Colive list every photo in their search results. Square Yards and RealEstateIndia only show them on the listing's own page, so the scraper opens each *new* listing once (about 5 seconds each, at the polite pace). A first scrape of those two sites takes much longer; later scrapes only open listings they haven't seen. CommonFloor's listing pages have one photo, fetched at 655×525.
- **Downloading** happens in the background while the app is open, one photo at a time per image server, starred listings first, then the newest. Scrapes don't wait for it, and it carries on where it stopped the next time you start the app. Until a listing's photos are saved, the gallery shows them from the site.
- **Disk:** about 0.5–1 MB per listing, so a few thousand listings take a few GB in `data/photos/`. Downloading pauses when the disk has under 2 GB free.
- An image server that blocks us is left alone until the next start. Its listings keep showing photos from the site.

### Shortlist and notes
Click the star on a card to shortlist it, and tick **Saved only** to see just those. In the detail panel you can set a status (to visit, visited, contacted, rejected) and keep notes.

### Rental yield, days on market and paperwork
- **Flats and houses for sale** show an estimated rent and gross yield. These come from rentals of the same type and BHK in the same area, at least 3 of them. Scrape both Buy and Rent for an area to get them. **Highest rental yield** sorts by it.
- **Listings online 60+ days** get an "on market" badge. They're often negotiable, and **Longest on market** sorts by it.
- **The detail panel picks up hints from the listing text:** A, B or E-khata, OC or no OC, and Cauvery water or borewell.

### Commute and metro
- **Drive time:** set your office on the **Saved & alerts** tab, and each card shows the drive time to it (OpenStreetMap routing, no traffic). **Shortest commute** sorts by it.
- **Metro:** cards show the nearest metro station within 3 km. The station list comes from OpenStreetMap once per city and is kept in `data/metro_<city>.json`.
- **Approximate pins:** dashed, hollow map pins mean the site only gave the area's centre, not the building. Overlapping pins are grouped into a number.

### RERA (Karnataka)
For a project in Bengaluru you're buying into, the detail panel has a **Check "&lt;project&gt;" on RERA** button. It looks the project up on rera.karnataka.gov.in: registration number, promoter, status and promised completion. Each lookup downloads a few MB, so it only runs when you ask, and results are saved.

### Saved searches and alerts
1. Set up a search and press **Save search**.
2. On **Saved & alerts**, choose how often it runs: every day, every week, or off. Saved searches run on their own **while the app is open**, one at a time, using Quick refresh (newest listings first).
3. After each run you get a message with **new listings, price drops and good deals** (15%+ below the area), within your budget and areas.

To get messages, fill in one or both channels on the same tab and press **Send a test alert**:
- **Telegram:** message @BotFather on Telegram, send `/newbot`, and copy the token. Then send your new bot any message, open `https://api.telegram.org/bot<token>/getUpdates`, and copy `chat.id`.
- **Email:** your SMTP server, port, username and password. For Gmail that's `smtp.gmail.com`, port 465, and an *app password*.

Settings, including tokens and passwords, are stored only in your local `data/listings.db`.

### Outside services the app talks to
Apart from the property sites, the app contacts these free services, only when you use the matching feature:

| Service | Used for | What it sends |
|---|---|---|
| OpenStreetMap Nominatim | Finding your office | The address you type |
| OpenStreetMap Overpass | Metro station list | A box around the city |
| OSRM | Drive times | Your office point and listing points |
| Telegram / your SMTP server | Alerts | The alert text |
| The sites' image servers | Saving photos | Requests for the photos of listings you scraped |

### Without the web page

```powershell
# a job must exist in the database first (the web page creates them)
.venv\Scripts\python -m scraper.runner --job 12
```

## Where things live

| Path | What |
|---|---|
| `data/listings.db` | SQLite: listings, price history, jobs, per-page progress, site health |
| `data/logs/job_<id>.log` | Per-job log: listings per page, warnings, blocks |
| `data/photos/<site>/<listing>/` | Downloaded full-size photos, numbered in the site's order |
| `data/raw/<site>/` | Scrubbed pages saved when parsing fails, a page comes back empty, or a site blocks us. Auto-deleted after 14 days. |
| `data/sample_listings.csv` | Sample export (git-ignored) |
| `docs/sites/<site>.md` | Per-site notes: API or HTML, protection seen, codes, what broke |

## Add a new site

1. **Inspect it first.** Load one search page, check robots.txt, and look for the JSON the page loads. Write what you find in `docs/sites/<site>.md`.
2. **Create `scraper/sites/<site>.py`** with:
   - `NAME`, `LABEL`, `BASE_URL`, and `SUPPORTS = {"buy": (...types), "rent": (...types)}`.
   - One mapping block at the top with request codes and field names. This is the only place to edit when the site changes.
   - `search_key(query, locality)`, `iter_pages(query, fetcher, start, locality=None)` (yields `(page_no, Page)`), and `parse(record, query) -> Listing`.
   - Never touch the network directly. Use `fetcher.get(url, params=...)`, which handles pacing, robots and blocks.
   - Copy fields by allow-list only, and run free text through `scrub_text`.
   - Put the full-size photo links in `image_urls`. If they're only on the listing's own page, set `image_urls=None` in `parse` and add `detail_photos(listing, fetcher) -> list[str]`; the runner calls it once per new listing.
3. **Add the site's city codes** to `scraper/cities.py`.
4. **Register the module** in `scraper/sites/__init__.py`.
5. **Save 2–3 scrubbed pages** as fixtures in `tests/fixtures/<site>/`, and write parser tests like `tests/test_magicbricks.py`.
6. **Run the tests:** `.venv\Scripts\python -m pytest`.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

The tests use saved, scrubbed pages and never touch the network.
