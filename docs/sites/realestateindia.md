# RealEstateIndia

| | |
|---|---|
| Listings source | **Public HTML pages**: about 20 listing cards per page. `/search.php` is forbidden by robots.txt and never used. |
| Bot protection seen | None (2026-12-22). `curl_cffi` with Chrome impersonation got HTTP 200 on every page. An unknown area returns HTTP 404. |
| Covers | Rent: flats, houses/villas, PG. Buy: flats, houses/villas. Builder floors and plots have city pages, but their per-area URLs weren't checked, so they aren't supported yet. |
| Cap | **About 20 listings per page, one page per (area × property kind).** "View More Results" loads more through a POST to `/Functions/property_fetch_results.php`. `Fetcher` only does GET, so those results aren't fetched. |
| Advertisers | Owners, agents and builders. Only the advertiser *type* is stored (`listed_by_type`). |

## robots.txt (`User-agent: *`)
Disallowed: `/myaccount/`, `/misc/`, `/search.php`, `/Functions/fetch_service_classified_results.php`, `/logout.php` and a few others. Listing pages are allowed. Anthropic isn't named.

## URLs (Bengaluru; city slug `bangalore`)
| Search | Path |
|---|---|
| Rent / buy flats | `/bangalore-property/flats-apartments-for-{rent,sale}-in-<area>.htm` |
| Rent / buy houses | `/bangalore-property/individual-house-for-{rent,sale}-in-<area>.htm` and `/bangalore-property/villa-for-…-in-<area>.htm` (two pages per area) |
| PG | `/pg-for-rent-in-<area>-bangalore.htm` |

- Area slug: lower-case, with spaces turned into `-`. Some areas carry the city (`hebbal-bangalore`, `kalyan-nagar-bangalore`) and some names differ (`indira-nagar`, `j-p-nagar`, `kanakpura-road`, `bannerghatta`). The ones seen on the site are in `CITY` in the adapter. Any other area is tried plain, then with `-bangalore` if the plain URL returns 404. If both return 404, the result is "0 results here", not a warning.
- **No city-wide paging.** City pages such as `/bangalore-property/flats-apartments-for-rent.htm` show only 20 cards. When no area is chosen, the scraper walks the city's fixed area list. The depth caps the total pages (Quick look = 3 pages).
- BHK isn't in the URL. Cards are filtered by the BHK in their title, and the page total becomes the number kept.

## Page format
- Cards are `div.prop-clasified.ps-list`. Each one has `data-url` (the detail URL, ending in the listing id) and a facts list (`.area-top` label, `.area-btm` value): Price, Built Up/Super/Carpet Area, Bedrooms, Furnishing, Facing, Age of Property, Room Type, Food / Meals.
- The total is in `div.total-property` ("Showing 58 Results"). PG pages pad the list with PGs from other areas (for example "Showing 5" with 20 cards). Each of those is stored under its own area.
- **Price:** most cards say "Call for Price", but the detail URL ends in the advertiser's price (`…-28-000-<id>.htm`, `…-2-34-cr-<id>.htm`). The URL price is used when the card has none.
- Built-up area is stored as super area, the same as NoBroker. Area units are converted to sq ft.
- PG: `rent_per_bed` is the "₹ X /month onwards" price. `sharing` is set only when one room type is listed, because with several types the site doesn't say which one is cheapest. `gender` comes from words in the title or URL ("Working Women", "girls", "boys"). `food_included` comes from "With Meals" or "Without Meals".
- A PG card that turns up in a flat search is stored as `pg_room`. The kind is read from the title.
- **Never read:** everything in `.prop-agent-details` except the type label (that block holds the advertiser's name, logo and profile link), the `.releted-prop-btm` "similar listings by <advertiser>" block, `onclick` handlers (advertiser ids) and "View Phone No.". Descriptions go through `scrub_text`.

## Smoke run (2026-12-22, Quick look)
| Search | Listings |
|---|---|
| Rent · flat · Koramangala | 20 (17 flats and 3 PGs on the page; the site reports 58) |
| Rent · house/villa · Whitefield | 40 (20 houses of 82, and 20 villas of 41) |
| Rent · PG · HSR Layout | 20 (the site reports 5, and pads the page with nearby areas) |

There were no parse failures. The live run happened before the URL-price fallback was added. On the saved pages, the fallback gives prices for 8 of 20 Koramangala rent cards, 15 of 20 sale cards and 20 of 20 city rent cards. Gaps between requests were 3–8 s, and there were no blocks.

## What broke
- 2026-12-22: nothing yet.

## Photos
The search card has one small photo (`prop_images/wh2/...`). The listing page's gallery is `a[data-fancybox="PropertyModalGallery"]`, whose `href` is the full-size file (`prop_images/<id>/<listing>_<n>.jpg`, no `whN` size folder). One listing-page request per new listing.
