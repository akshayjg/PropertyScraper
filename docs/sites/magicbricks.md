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
- `coveredArea` is super built-up. `carpetArea` is carpet. Units are in `coverAreaUnitD` and `carpAreaUnit`, and plots are often in Sq-yrd.
- We compute `price_per_sqft` ourselves from price ÷ (super, carpet or plot) area. The site's `sqFtPrice` is used only as a fallback.
- `pmtLat` and `pmtLong` are often `0.0`. In that case we fall back to `ltcoordGeo`, the locality's point.
- **Personal fields in the same JSON that are never read:** `oname`, `contName`, `companyname`, `caCompNameD`, `crisil*`, `oid`, `actualOwner`, `ad_text`, `taImg`, `*uuid`.

## What broke
- (nothing yet)
