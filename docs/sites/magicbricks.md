# MagicBricks

| | |
|---|---|
| Listings source | **JSON API** for flats, builder floors, houses/villas and plots. **HTML** for PG. |
| Bot protection seen | None (2026-12-22). `curl_cffi` with Chrome impersonation got HTTP 200 on every request. No challenge, no browser needed. |
| Max results per search | 50 pages × 30 = 1,500. For "Everything" on a wide search, pick localities so each search stays under the cap. |

## robots.txt (`User-agent: *`)
- Disallowed URLs that matter here: `/*proptype=` (the public search-page URLs use this, so **never build URLs with `proptype=`**), `/property/`, `/propertyDetails/viewProject`, `/property-for-rent/Hostel-*`.
- Allowed: `/mbsrp/propertySearch.html` (the JSON API) and `/pg-in-…-pppfr` (PG pages).

## JSON API
`GET /mbsrp/propertySearch.html?editSearch=Y&category=S|R&propertyType=<codes>&bedrooms=<codes>&city=3327&localityName=<Name>&page=N&sortBy=premiumRecent|postRecency&postedSince=-1&isNRI=N&multiLang=en`

- Page 2 onward also need `groupstart`, `offset` and `maxOffset`, copied from the previous response's `editAdditionalDataBean`.
- Listings are in `resultList`, 30 per page. Totals are in `editAdditionalDataBean.resultCount` and `pageCount`.
- `localityName` matches by name and includes sub-blocks: "Koramangala" also returns "Block 3rd Koramangala".

### Codes
| What | Code |
|---|---|
| Sale / Rent | `S` / `R` |
| BHK n | `11699 + n` (1 BHK = 11700) |
| Bengaluru | `3327` |
| Flat | `10002, 10021, 10022, 10020` (apartment, penthouse, studio, service apt) |
| Builder floor | `10003` |
| House / villa | `10001, 10017` |
| Plot | `10000` |
| Commercial (later) | office `10007, 10018`; shop `10008, 10009`; land `10006, 10012`; co-working `10026`; warehouse `10011` |

### Field mapping
All mappings are in the block at the top of `scraper/sites/magicbricks.py`. Things to know:
- `price` is the monthly rent for rentals. `bookingAmtExact` is the rent deposit.
- `coveredArea` is super built-up. `carpetArea` is carpet. Units are in `coverAreaUnitD` and `carpAreaUnit`.
- **Plots** carry their size in `la` (land area), with its unit in `landAreaUnitD`.
- A **flat** search also returns builder floors (type `10003`). The parser labels each listing by its own `ty` code, so they show under "Builder floor".
- We compute `price_per_sqft` ourselves from price ÷ (super, carpet or plot) area. The site's `sqFtPrice` is used only as a fallback.
- `pmtLat` and `pmtLong` are often `0.0`. In that case we fall back to `ltcoordGeo`, the locality's point.
- **Personal fields in the same JSON that are never read:** `oname`, `contName`, `companyname`, `caCompNameD`, `crisil*`, `oid`, `actualOwner`, `ad_text`, `taImg`, `*uuid`.

## PG (HTML)
- City-wide: `/pg-in-bangalore-pppfr`. One area: `/pg-in-koramangala-bangalore-pppfr` (area name lower-cased, spaces become `-`). Page N: append `/page-N`.
- City-wide has about 60 cards per page across 180 pages. Koramangala had 32 per page across 6 pages (2026-12-22).
- The site mixes nearby areas into an area search (for example HSR Layout in Koramangala results). The results screen filters by area, so this is harmless.
- Each card (`div.m-srp-card`) has a hidden facts tag, `span[id^=domcache_pgid_]`. We read only `data-pgid`, `data-pgname`, `data-pgfor` (gender), `data-avail` (a JSON list of "Room type,price"), `data-pglocality`, `data-minprice`, `data-pgurl` and `data-usertype`.
- **The same tag has `data-advname`, `data-ownerid` and `data-maskednumber`, which are never read.** The scrubber also blanks them in saved pages.
- PG listings have no coordinates, so they don't appear on the map.
- "Food Available" or "Food Not Available" comes from `.m-srp-card__key-f-item`.
- The wording of an empty PG search page hasn't been seen yet. `PG_NO_RESULTS` is a guess, so a truly empty PG search may show a "zero results" warning until it's confirmed.

## Smoke run (2026-12-22, Quick look, 3 pages each)
| Search | Pages | Listings | Time |
|---|---|---|---|
| Rent · flat · 1 BHK · Koramangala | 2 (site total 46) | 47 (23 flats + 24 builder floors) | ~10 s |
| Buy · flat · 2–3 BHK · Whitefield | 3 | 90 | ~20 s |
| Buy · plot · Sarjapur Road | 3 | 90 | ~20 s |
| Rent · house/villa · HSR Layout | 3 | 90 | ~20 s |
| Rent · PG · Koramangala | 3 | 92 | ~20 s |

Gaps between requests were 4–8 s. There were no blocks, challenges or zero-result warnings, and no parse failures.

## What broke
- 2026-12-22: plot area was empty because plots use `la` and `landAreaUnitD`, not `coveredArea`. Fixed.
- 2026-12-22: 29 of 32 PG cards load their photo lazily (`data-src`). Fixed by reading `data-src` as a fallback.
- 2026-12-22: the scrubber's link pattern swallowed closing quotes in HTML attributes, which broke saved card HTML. Fixed by stopping the URL match at quotes and brackets.

## Photos
`allImgPath` lists every photo at 1080×470 (`Photo_h470_w1080`); the card's `image` is 462×310. They're often the project's photos rather than the flat's. `img.staticmb.com` sends AVIF to a Chrome client. Never read `imgUrl` or `taImg`: those are the advertiser's profile photo.
