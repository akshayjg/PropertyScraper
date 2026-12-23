# CommonFloor

| | |
|---|---|
| Listings source | **Public HTML results pages** (server-rendered cards, 30 per page). No embedded JSON with listings. |
| Bot protection seen | None (2026-12-22). `curl_cffi` with Chrome impersonation got HTTP 200 on every listing page. The sitemap index returned HTTP 503 three times. |
| Covers | Buy: flats, builder floors, houses/villas, plots. Rent: flats, builder floors, villas. No PG or commercial (not checked). |
| Activity | **Alive.** Sale: about 29,400 Bengaluru listings, many posted "Today". Rent is thin: about 311 two-BHK flats city-wide, and some are months old. |
| Sellers | Mostly agents (`Agent :`), some `Builder :`. Stored as `listed_by_type`. |

## robots.txt (`User-agent: *`)
Disallowed: `/apartments-for-sale?search_intent*`, `/apartments-for-rent?search_intent*`, `/index/search*`, `/for_sale*`, `/for_rent*`, `/property-search*`, `/listing-search*`, `/project-search*`, `/search?*`, `/freetext-search?*`, `/location-listing/*`, `/property-listing-public/*`, `/_s/`, `/nm/` and others. The `/<city>/property/...` results pages are allowed. `Claude-User` is named with an empty `Disallow` (allowed).

## URLs (Bengaluru; city slug `bangalore`)
`/bangalore/property/<type>/<sale|rent>[/<n>-bhk][/in-<area-slug>-r<code>][?page=N]`

| Type | Path part |
|---|---|
| Flat | `apartment-ht` |
| Builder floor | `builder-floor-ht` |
| House / villa | Buy: `independent-house-ht` **and** `villa-ht` (both are walked). Rent: `villa-ht` only, because `independent-house-ht/rent` redirects to it. |
| Plot | `plot-ht` (buy only, no BHK) |

- BHK: `/1-bhk` … `/4-bhk`, and `/4+-bhk` for 5 or more. Several BHKs are walked one after another; the depth caps the total pages.
- **City-wide pages exist**, so "all areas" is a single paged search.
- **Areas need CommonFloor's region code**, like `in-koramangala-r4e4cf2c2e13bc`. The codes come from the five zone pages (`/east-bangalore/zvp-…` etc.) and are in `CITY` in the adapter. Hoodi, Kundalahalli, Uttarahalli and Devanahalli are only sub-areas on CommonFloor (they have `lvp-` codes, not region codes), so they're skipped with a log warning.
- **Unknown area code:** the site drops the area and redirects to the city-wide page. A redirect is treated as "0 results here". A redirect that only re-spells the slug but keeps the code (`vijayanagar` → `vijaya-nagar`) is accepted.
- Paging: `?page=N`. The last page has no `<link rel="next">`. The total is the `29412+` number in `<title>`.

## Fields (card selectors in the mapping block of `scraper/sites/commonfloor.py`)
- Title, BHK, type and furnishing come from the card heading, e.g. "Semi Furnished 2BHK Apartment for Sale in Jigani".
- Price: `1.35 Cr`, `60 L`, `68,000`. Price per sq ft is the site's own figure (sale cards only).
- Area: the `Carpet Area` / `Plot Area` fact. Possession: `Possession On` (sale) or `Available From` (rent).
- Posted: "Today", "Yesterday", "N days ago", turned into a date.
- **Never read:** the name under `Agent :` / `Builder :` (`.infownertext small`) and the contact button's `onclick` (advertiser ids). Descriptions are cut at "Address:" (some end with a street address) and then scrubbed.
- No coordinates and no deposit on the cards.

## Smoke run (2026-12-22, Quick look)
| Search | Listings |
|---|---|
| Rent · flat · 2 BHK · Koramangala | 1 (one page; the site has only one) |
| Buy · plot · all of Bengaluru | 30 + 30 + 30 over 3 pages (site total 2,877) |
| Buy · flat · 3 BHK · Vijayanagar | 0, because the slug was re-spelled. Fixed afterwards; the plain area page shows 9 flats. |

21 requests in all, including robots, zone pages and probes. Gaps were 3–8 s. No blocks, and no names or phone numbers were stored.

## What broke
- Nothing yet.

## Photos
The listing page has the same single photo as the card (no gallery in its HTML). The image server resizes on request: `/c/200x200/` in the card URL becomes `/c/655x525/`, the size the listing page uses. `apt_map_images` are map tiles, not photos, and are skipped. On 2026-12-23 `teja12.kuikr.com` reset every TLS connection from this machine (curl_cffi Chrome/Safari/Firefox, Python ssl), so photos aren't saved; the gallery shows the site's link instead.
