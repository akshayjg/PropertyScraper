# Makaan

| | |
|---|---|
| Status | **Blocked / gone** (2026-12-22). Not scraped, no adapter. |
| What happens | Every makaan.com URL, `robots.txt` included, redirects to the **housing.com home page**. Makaan no longer serves its own listing pages. |
| Bot protection | The 2nd redirected request got an **Akamai interactive challenge** page (HTTP 200) from housing.com. Housing.com already blocks us (see `docs/sites/housing.md`). |

## What we sent (4 requests through `Fetcher`)
1. `https://www.makaan.com/robots.txt` (twice: robots check, then the read). Both ended at `https://housing.com/` with the home page HTML, so Makaan has no robots.txt of its own.
2. `https://www.makaan.com/bangalore-residential-property/buy-property-in-bangalore-city` ended at `https://housing.com/` with HTTP 200 and a 2.7 KB Akamai "behavioral" challenge: `<div id="sec-if-cpt-container" …>`, "Powered and protected by Akamai", a tile/button puzzle and a `/akam/13/pixel_…` beacon.

## Decision
Per the project rules (spec §6), a challenge page is a block. We stopped at once: no retries, no browser, no header tricks. Makaan stays out. Its listings are Housing.com's, which is blocked too.

## What broke
- 2026-12-22: the Akamai challenge (`sec-if-cpt-container`) came back as **HTTP 200** and isn't one of the fetcher's block markers, so `Fetcher.get` returned it as a normal page. Adding `sec-if-cpt-container` to `CAPTCHA_MARKERS` in `scraper/fetch.py` would make it raise `Blocked`. Not changed here: `fetch.py` is a shared file.
