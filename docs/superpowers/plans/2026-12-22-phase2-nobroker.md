# Phase 2: NoBroker Adapter. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** add NoBroker (Bengaluru) as the second site. It covers Rent (flat, builder floor, house/villa, PG) and Buy (flat, house/villa), reading only robots-allowed public listing pages.

**Architecture:** one adapter, `scraper/sites/nobroker.py`, plugged into the existing `SITES` registry. The runner, fetcher, database and web page are unchanged. They are site-agnostic.

**Spec:** `docs/superpowers/specs/2026-12-22-india-property-scraper-design.md` (§9 step 2. The owner approved the order MagicBricks → NoBroker → 99acres, because Housing.com blocked us; see `docs/sites/housing.md`).

## Facts from inspection (2026-12-22)
- **robots.txt** disallows `/api/v1`–`v5`, `/property/listing/`, `/search-hs` and `/static/`. Public listing pages are allowed. Anthropic isn't named.
- **URL shapes.** Locality slug = locality lower-case, with spaces turned into `_`, plus `_bangalore`.
  - Rent flats: `/flats-for-rent-in-<slug>`; one BHK: `/<n>bhk-flats-for-rent-in-<slug>`.
  - Rent houses: `/<n>-bhk-house-for-rent-in-<locality-with-hyphens>-bangalore`. The all-BHK form wasn't checked, so houses need a BHK; use 1–4 when none is chosen.
  - Sale flats: `/flats-for-sale-in-<slug>`; one BHK: `/<n>bhk-flats-for-sale-in-<slug>`.
  - PG: `/pg-in-<slug>`.
  - Plots: HTTP 410, so not supported.
  - City-wide `/flats-for-rent-in-bangalore` redirects to an unrelated project page, so a **locality is required**. With no localities, walk the city's fixed locality list.
- **Pagination.** `?page=2` returns the same listings. Each public page shows only its first ~25–26 listings; the rest load via the robots-disallowed API. So **one page per (locality × BHK)**.
- **Two page formats:**
  - Rent flats and houses use the Next.js flight data. Join every `self.__next_f.push([1,"…"])` string (JSON-decode each). The listings are in `"initialProperties":[…]` and the total in `"initialTotalCount":N`.
  - Sale and PG use `nb.appState = {…};` (a JSON literal), with listings in `listPage.listPageProperties`. There is no total.
- **Fields** (allow-list): `id, detailUrl, title|propertyTitle, type (BHK1…BHK4PLUS, RK1), rent | price | minRent, deposit | minDeposit, propertySize, maintenanceAmount|maintenanceCost, furnishing, facingDesc, floor, totalFloor, propertyAge, latitude, longitude, locality, nbLocality, society, buildingType|propType (AP=flat, IH=house, IF=builder floor), leaseType, thumbnailImage, gender, foodIncluded, roomTypes[].occupancy/rent, amenitiesMap, activationDate`.
- **Never read:** `ownerName, ownerId, contactedStatusDetails, shortlistedByLoggedInUser, street, completeStreetName, address, secondaryTitle, shortUrl` (addresses can hold names and phone numbers).

## Global Constraints
The Phase 1 constraints all apply (pacing, robots, blocks, no personal data, UTF-8). The scraper never requests `?page=N`, because it's useless here and wastes requests.

## Review Focus
1. A locality name NoBroker doesn't know (a redirect to some other page, or no listings): record 0 listings with a warning, without crashing.
2. A page that switches between the flight format and the appState format: the parser handles both. A page with neither is a layout warning (`total=None`).
3. Personal fields present in every record: none reach the database.
4. The same listing on two locality pages: one row, one price-history entry (already handled by the upsert).
5. Long walks with no locality chosen: the depth limit caps the total pages per site (Quick = 3).

---

### Task 1: Parse both page formats into Listings
**Files:** create `scraper/sites/nobroker.py`, `tests/fixtures/nobroker/{rent_flight.html,sale_appstate.html,pg_appstate.html}`, `tests/test_nobroker.py`.
**Produces:**
- `extract(html) -> tuple[list[dict], int|None]` returns the listings and the total (None when unknown).
- `parse(rec, query) -> Listing`.

**Fixtures:** a trimmed page (the original data structure, but with 3 listings, each run through `scrub_json`) plus a minimal HTML wrapper.

- [ ] Write the tests:
  - `test_extract_flight` gives 3 listings and total 285.
  - `test_extract_appstate_sale` gives 3 listings and None.
  - `test_extract_neither` gives `([], None)`.
  - `test_parse_rent_flat`: bhk 3, rent 63000, deposit 200000, super 2000, lat and lng set, url starting `https://www.nobroker.in/property/`, `property_type` flat.
  - `test_parse_sale`: price, mode buy, no deposit.
  - `test_parse_pg`: `property_type` pg_room, `rent_per_bed` = the cheapest active room rent, sharing mapped (SINGLE→single, DOUBLE→double, THREE→triple, FOUR→four), gender mapped (MALE→male, FEMALE→female, BOTH→any), food from `foodIncluded`.
  - `test_parse_drops_personal_fields`: ownerName, street and address injected into the record don't appear anywhere in the Listing.
  - `test_house_type_from_building_code`: IH maps to house_villa.
  - `test_rk1_is_bhk_none_title_kept`.
- [ ] Run them and watch them fail. Implement. Run them and watch them pass. Commit.

### Task 2: URLs and paging
**Produces:** `NAME="nobroker"`, `LABEL="NoBroker"`, `BASE_URL="https://www.nobroker.in"`, `SUPPORTS={"rent": ("flat","builder_floor","house_villa","pg_room"), "buy": ("flat","house_villa")}`, `page_urls(query, locality) -> list[str]`, `search_key`, `iter_pages(query, fetcher, start, locality=None)`.
- `page_urls` returns one URL per BHK (or one URL with no BHK filter, except houses, which use 1–4). For buy house_villa, use `/<n>-bhk-house-for-sale-in-…`, which is unverified; the live smoke run confirms it or the type is removed.
- `iter_pages` yields `(n, Page)` for each URL, from `start[0]` onward. The cursor is `{"page": n}`, or None on the last URL. It stops at the depth limit.
- The runner already loops localities. When `query.localities` is empty, the runner passes `None`. Here, `None` means walk `CITIES[city]["localities"]`, still yielding one page per URL under the same depth limit.
- [ ] Write the tests:
  - `test_urls_rent_flat_bhk`
  - `test_urls_house_requires_bhk_defaults_1_to_4`
  - `test_urls_sale_and_pg`
  - `test_iter_pages_one_page_per_url_and_depth`
  - `test_no_locality_walks_city_list_capped_by_depth` (quick gives 3 pages)
  - `test_resume_skips_done_urls`
  - `test_neither_format_page_total_none`
- [ ] Run them and watch them fail. Implement. Run them and watch them pass. Commit.

### Task 3: Register, smoke-test live, document
- [ ] Add `nobroker` to `SITES`. Add `"nobroker": {"city_slug": "bangalore"}` to `CITIES["bengaluru"]`. Extend `test_sites_registry` for nobroker's SUPPORTS. Run the full suite.
- [ ] Live smoke at Quick depth, NoBroker only:
  - rent flat 1 BHK Koramangala
  - rent house_villa 2 BHK HSR Layout
  - buy flat 2 BHK Whitefield
  - rent pg_room Koramangala
  - buy house_villa 3 BHK Whitefield (confirms the URL guess)

  Check the per-page counts, that health is ok, no personal data in the DB, and pacing of 3–8 s.
- [ ] Write `docs/sites/nobroker.md` (formats, cap per page, robots, what broke). Add NoBroker to the README. Commit.
