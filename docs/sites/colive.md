# Colive

| | |
|---|---|
| Status | **Working (2026-12-22)**, after `Fetcher.post()` was added: same lock, robots check, pacing and block detection as `get()`. |
| Listings source | The rooms come from a **JSON POST**, `POST /api/Colive/GetPropertySearchDetails`. robots.txt allows it, but `Fetcher` can only send GET requests. A GET to the same URL returns HTTP 405 ("does not support http method 'GET'"). |
| Bot protection seen | None. Every GET returned HTTP 200 with `curl_cffi` (Chrome). |
| Would cover | Rent only: PG and co-living beds (`pg_room`). |

## robots.txt
- `User-agent: *` disallows only `/forgotpassword`, `/wp/`, `/blog/wp-login*`, `/feed/`, `/tag/`, `/blog/tag/` and `/?*` (the homepage with tracking parameters). Listing pages and `/api/Colive/...` are allowed.
- `ClaudeBot` is disallowed `/`. `Claude-User` and `Claude-SearchBot` are allowed `/`. This inspection was asked for by the user. The scraper itself follows the `*` group.

## What the public pages contain
- City page: `/pg-in-bangalore/`. Zone pages look like `/bangalore/pg-in-central/`, and locality pages like `/bangalore/<zone>/pg-in-<area>/` (for example `/bangalore/central/pg-in-koramangala/`). The zone is part of the URL, so each area needs its zone looked up.
- The HTML has **no listing cards**. jQuery (`/assets/js/search/searchcolive.js`, `bindPropertyDetails`) calls `APICall(url, input)`, which defaults to `POST` with a JSON body: `{LocationName: "<path>", RoomTypeIds, MinValue, MaxValue, …}`. The answer is `Data.Property[]` with `PropertyName`, `Price`, `DiscountedPrice`, `LocationName`, `Latitude`, `Longitude`, `Amenities`, `Link`, `PropertyID`.
- JSON-LD on locality pages lists only about 10 property names, URLs and **street addresses**, with no prices. That isn't enough for a listing, and the addresses must not be stored.
- Property detail pages also get their prices by script. The static HTML shows placeholder plan prices only.

## What it would take
- A `Fetcher.post(url, json=...)` that uses the same lock, robots check, pacing and block detection as `get()`. That changes a shared file, so the owner has to decide.
- The adapter would then post `LocationName` = the locality path, one request per area, and map `Price`/`DiscountedPrice` to `rent_per_bed`. It must never read contact fields.

## Requests used
About 16 GETs (robots.txt, home, city page, Koramangala page, three JS files, one detail page and the 405 check). There were no blocks.

## Adapter (built 2026-12-22)
- `scraper/sites/colive.py`. Rent only: `pg_room`. Bengaluru only.
- Fetches the city page `/pg-in-bangalore/` once per run and reads each area's search path from its links (for example `bangalore/central/pg-in-koramangala`). Then one POST per area returns all of that area's rooms. With no area chosen, it posts `pg-in-bangalore` for the whole city.
- Sharing: Single and Solo → single, Twin and Couple → double, 3S → triple. `rent_per_bed` is `DiscountedPrice`, or `Price` when there's no discount. `deposit_inr` is `SecurityDeposit`.
- Page address: `/bangalore/pg-in-<location>/<property-name>/<link>`, using the site's own slug rule, which keeps a trailing `-` when the name ends in a space.
- **Never read:** `EmailId`, `ContactNumber`. `SimilarProperties` and `TrendingProperties` (other areas) are ignored.
- Smoke (live): Koramangala 29 rooms and HSR Layout 36 rooms, all with prices. The HSR results include nearby Madivala, as the site groups them. 4 requests, no blocks.

## Photos
Each search record has `Images[]` (`Image`, `TileImage`, `SmallImage`, sorted by `SortOrder`). `Image` is 560×340, the largest Colive serves.
