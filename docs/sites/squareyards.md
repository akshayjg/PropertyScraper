# Square Yards

| | |
|---|---|
| Listings source | **Public HTML listing pages** (server-rendered cards). No API is used; robots.txt forbids the search app (`/sysearch-app*`, `/search?*`, `/resale/search*`, `/rental/search*`). |
| Bot protection seen | None (2026-12-22). `curl_cffi` with Chrome impersonation got HTTP 200 on every real page and plain 404s for unknown paths. About 19 requests in total, 4–8 s apart. |
| Covers | Buy: flats, builder floors, houses/villas, plots. Rent: flats, builder floors, houses/villas, PG. Commercial was not tried. |
| Paging | `?page=N`, 25 cards per page. `<link rel="next">` is missing on the last page. "Showing N Listings" gives the total. |
| City-wide | Yes (`…-in-bangalore`). With no area chosen, the scraper pages the city-wide list; it does not walk the locality list. |

## robots.txt (`User-agent: *`)
`Allow: /`, with many disallows. The ones that matter here are `/resale/search*`, `/rental/search*`, `/search?*`, `/sysearch-app*`, `/filters*`, `/search-filters*`, `/*sort=`, `/*?view=`, `/*cityid=`, `/*?buildingType=`, `/p/*` and `/user/*`. The SEO pages `/sale/…` and `/rent/…`, and `?page=N` on them, are allowed. Anthropic isn't named (only YandexBot is fully disallowed).

## URLs (Bengaluru; city slug `bangalore`)
| Search | Path |
|---|---|
| Flat, one or more BHK | `/sale/<n>-bhk-for-sale-in-<area>-bangalore` and `/rent/<n>-bhk-for-rent-in-…`, one URL per BHK, each paged in turn |
| Flat, any BHK | `/sale/apartments-for-sale-in-<area>-bangalore`, `/rent/apartments-for-rent-in-…` |
| Builder floor | `/sale/builder-floors-for-sale-in-…`, `/rent/builder-floors-for-rent-in-…` |
| House / villa | `/sale/independent-houses-for-sale-in-…`, `/rent/independent-houses-for-rent-in-…` |
| Plot | `/sale/plots-for-sale-in-…` |
| PG | `/rent/pg-for-rent-in-…` |

- Area slug: lower-case, with spaces turned into `-` (`hsr-layout`). Drop `<area>-` for the whole city.
- **BHK pages mix flats, floors and houses**, and `2-bhk-apartments-for-sale-…` returns 404. So only flat searches use BHK pages. Each card keeps its real type (a builder floor on a 1 BHK page is stored as `builder_floor`). Floor, house and plot searches use the type page, and BHK isn't filtered there.
- **Unknown area or type slug:** plain HTTP 404. The scraper treats that as "0 results here", not a warning. Areas whose Square Yards name differs from ours (maybe `RR Nagar`) will come back empty.
- **No results:** the page shows `.search-no-result` ("No results matching your search") and then a **"Similar Properties near X"** block (`.match-listing`) of other areas' listings. Short pages show that block too, below the real results. Only direct children of `.list-view-box` are read, so the nearby block is never stored.
- Cursor = where the next fetch starts: `{"url": <index into the BHK URLs>, "page": <n>}`. The depth caps the total pages across all of a search's URLs.

## Fields (allow-list; mapping block in `scraper/sites/squareyards.py`)
- Card `article.listing-card[propertyid]`. The facts tag `div.favorite-btn` gives `data-url`, `data-price` (INR, monthly for rent), `data-propertytype` (Apartment, Builder Floor, Independent House, Plot, Pg), `data-unittype`, `data-user-type` (`CP` = channel partner → agent, `Owner`, `EMPLOYEE` → agent), `data-image` and `data-locality` ("Area, Bangalore").
- `small.map-cta` `data-lat`/`data-long` → lat/lng. `h2.heading` → title. `span.project-name` → project (shown only on project-linked cards).
- `.avail-area[data-area]` + `.unit-label[data-unit]` → area. The `dt small` label decides the basis: "Built-up"/"Saleable" → super, "Plot Area" → plot, "Carpet" → carpet. Units: Sq.Ft., Sq.Yd., Acre and others are converted to sq ft.
- `dl.listing-attributes` rows read by label: Config (BHK), Possession Status, Furnishing Status, Facing (" Facing" dropped), Floor ("2nd of 5 Floors" → floor `2nd`, total 5), Security Deposit, Room Type.
- PG: price is "per month onwards" → `rent_per_bed`. Gender comes from the title ("PG for Boys"). Food is True when `.food-available` is shown, otherwise unknown. Room types like "Private + 1" mean several options, so sharing is left unknown.
- Not available on cards: posted date, age, maintenance, tenant preference, amenities.
- **Never read:** `.listing-footer` (agent name, agent profile link, "View Number" lead form), `data-user`, `data-urlslug`, `data-username`, `data-mobileNumber` (masked), `data-broker*`, `data-agent*`, and `createdBy`/`userName` on the lead buttons. Records are built by allow-list inside `extract()`, so these never leave the page.

## Smoke run (2026-12-22, Quick look, `iter_pages` + `parse` directly)
| Search | Pages → listings |
|---|---|
| Rent · flat · 1 BHK · Koramangala | p1 25, p2 17 = 42 (site total 42; last page ends the search). Types: builder floor, flat, house. |
| Buy · flat · 2 BHK · Whitefield | p1 25, p2 25, p3 25 (site total 207; depth cap). Types: flat, house. |
| Rent · house · Koramangala (page 1 only) | 22 (site total 22). The live run first gave 47, which included 25 "similar nearby" cards. That was fixed, and the page was re-checked offline. |
| Rent · PG · Koramangala (inspection page) | 0. A genuine "no results" page, padded with 13 nearby PGs, which are ignored. |

All parsed listings had a price and a locality. No phone numbers or names were stored; the only 10-digit runs were in image file names. There were no blocks or challenges.

## What broke
- 2026-12-22: first version counted the "Similar Properties near X" cards as results. Fixed by reading only `.list-view-box > article.listing-card`.

## Photos
The search card has one photo (`data-image`). The listing page has the gallery: `img.load-gallery`, where `maintab="Listing"` is the listing's own photos and `maintab="Project"` the project's (exteriors, amenities, floor plans). Other `maintab` values are locality and user-review photos and are skipped. `src` ends in `?aio=w-760;h-438;crop;`; without it the original comes back. One listing-page request per new listing. Image server `img.squareyards.com` (robots.txt allows).
