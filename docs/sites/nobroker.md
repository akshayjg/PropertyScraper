# NoBroker

| | |
|---|---|
| Listings source | **Public HTML pages** with embedded JSON. NoBroker's `/api/*` is forbidden by robots.txt and never used. |
| Bot protection seen | None (2026-12-22). `curl_cffi` with Chrome impersonation got HTTP 200 on every page. |
| Covers | Rent: flats, builder floors, houses/villas, PG. Buy: flats only (house-for-sale pages return HTTP 410; plots return 410). |
| Cap | **About 25 listings per page, one page per (area × BHK).** `?page=2` returns the same listings, and the rest load through the forbidden API. |
| Owners | NoBroker is owner-only, so every listing is stored as `listed_by_type = owner` and `brokerage_free = True`. |

## robots.txt (`User-agent: *`)
Disallowed: `/api/v1`–`/api/v5`, `/property/listing/`, `/search-hs`, `/static/`, `/profile/`, `/user/` and others. Public listing pages are allowed. Anthropic isn't named.

## URLs (Bengaluru; city slug `bangalore`)
| Search | Path |
|---|---|
| Rent flats | `/flats-for-rent-in-<area>_bangalore`, or with BHK `/<n>bhk-flats-for-rent-in-…` (`4+bhk-` for 5+) |
| Rent houses | `/<n>-bhk-house-for-rent-in-<area-with-hyphens>-bangalore`. A BHK is required, so 1–4 are used when none is chosen. |
| PG | `/pg-in-<area>_bangalore` |
| Buy flats | `/flats-for-sale-in-<area>_bangalore`, or with BHK `/<n>bhk-flats-for-sale-in-…` |

- Area slug: lower-case, with spaces turned into `_` (houses use `-`).
- **No city-wide page.** `/flats-for-rent-in-bangalore` redirects to an unrelated project. When no area is chosen, the scraper walks the city's fixed area list. The depth caps the total pages (Quick look = 3 pages).
- **Unknown areas:** NoBroker redirects them elsewhere. A redirect is treated as "0 results here", not as a layout warning.

## Two page formats
- **Rent flats and houses (Next.js):** join every `self.__next_f.push([1,"…"])` string, each JSON-decoded. The listings are in `"initialProperties":[…]` and the total in `"initialTotalCount"`.
- **Sale and PG (older app):** `nb.appState = {…};` holds the listings in `listPage.listPageProperties`. There is no total.

## Fields
- Mapping is in `scraper/sites/nobroker.py`.
- `type` holds the BHK (`BHK2`, `BHK4PLUS`, `RK1`). `buildingType` / `propType` holds the property kind: `AP` flat, `IH` house, `IF` builder floor.
- `propertySize` is built-up area, stored as super area.
- PG: `roomTypes[]` gives occupancy and rent per room. We store the cheapest *active* room's rent and sharing type. `gender` is `MALE`, `FEMALE` or `BOTH`.
- **Never read:** `ownerName`, `ownerId`, `contactedStatusDetails`, `street`, `completeStreetName`, `address`, `secondaryTitle`, `shortUrl`. Addresses can contain people's names.
- Areas: NoBroker's `locality` is sometimes an address fragment. A listing is labelled with the area you searched when its locality, sub-area or society mentions it. Otherwise it gets its own locality, or NoBroker's normalised `nbLocality`.

## Smoke run (2026-12-22, Quick look)
| Search | Listings |
|---|---|
| Rent · flat · 1 BHK · Koramangala | 26 (the total on the site is higher; the page cap applies) |
| Rent · house · 2 BHK · HSR Layout | 26 |
| Buy · flat · 2 BHK · Whitefield | 25 |
| Rent · PG · Koramangala | 25 |
| Buy · house · 3 BHK · Whitefield | 0, because the URL returns 410. House sale was removed from NoBroker. |

Gaps between requests were 5–8 s. There were no blocks, and no phone numbers were stored.

## What broke
- 2026-12-22: house-for-sale and plot URLs return HTTP 410, so neither is supported.

## Photos
Each record has `photos[].imagesMap` with `thumbnail`, `medium`, `large` and `original` file names. The file is at `https://assets.nobroker.in/images/<first part of the name, before _>/<name>`; `original` is taken (about 0.3–0.5 MB). `assets.nobroker.in` is a cloud storage bucket: its robots.txt answers 403 AccessDenied (the file doesn't exist), which RFC 9309 reads as no rules.
