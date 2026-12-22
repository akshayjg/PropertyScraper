# Housing.com

| | |
|---|---|
| Status | **Blocked** (2026-12-22). Not scraped. |
| Listings source | Server-rendered pages with `window.__INITIAL_STATE__ = JSON.parse("…")` (an escaped JSON string). |
| Bot protection | **Strong.** The 2nd request, a results page, got HTTP 406 and a "Security Alert – Request Blocked… Use of bots or scrapers" page. |

## robots.txt (`User-agent: *`)
- Disallowed: search URLs (`/*/*/search*`, `/rent/search-*`), **all PG pages** (`/paying-guests/pgs-in-*`), **all plot pages** (`/in/buy/plots*`), recommendations and shortlists.
- Allowed: public listing pages such as `/rent/flats-for-rent-in-hsr-layout-bengaluru-P5kgp2umse63qjm62` and `/in/buy/bengaluru/2bhk-house-fid/`.
- Not named: Anthropic.

## URL scheme (for reference)
`/rent/<slug>-<filter codes>P<place id>`
- Filter codes: `C2` = 1 BHK, `C4` = 2 BHK, `C8` = 3 BHK, `Cg` = 4 BHK, `M2` = independent house, `M74` = villa, `G1` / `G2` / `G4` = furnished / semi / unfurnished, `D2` = from owners.
- Place ids: Bengaluru `38f9yfbk7p3m2h1f`, HSR Layout `5kgp2umse63qjm62`, Whitefield `4ie9y33s0tezykdb`, Indiranagar `u0r6m95i80gbhpp`.

## Decision
Per the project rules (spec §6), a site that blocks us is stopped and left alone. There are no browser tricks, no proxies and no retries. Housing.com stays out unless it stops blocking plain, slow requests.

## What broke
- 2026-12-22: the block came as **HTTP 406**, which the fetcher didn't recognise (it only knew 403 and 429). Fixed: 401, 403, 406, 429 and 451, plus "Request Blocked" block pages, now count as blocks.
