# Phase 3: Duplicate Matching and Deal Score. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** collapse the same flat listed several times (by several brokers, or on several sites) into one result, and rank results by how far below the local median they are priced.

**Architecture:** `analysis.py` holds pure functions over listing dicts, with no database writes. `app/main.py` calls them on every `/api/listings` response, so results are always computed from current data. The web page shows a deal badge, a "best deal" sort, a "hide duplicates" toggle, and the duplicate links in the detail panel.

**Spec:** `docs/superpowers/specs/2026-12-22-india-property-scraper-design.md` §8.7 (deal score) and §8.8 (dedup), plus the anti-goal "a wrong merge is worse than a missed duplicate".

## Rulings made up front
- **Groups are computed when results are requested, not stored** in `canonical_flat` tables. The listings table already keeps every portal's link; computing on the fly avoids keeping two copies in sync. The cost is a little CPU per request, which is fine for a local tool with thousands of rows.
- **Locality grouping uses the city's fixed locality list.** A listing belongs to the first fixed locality whose name appears in its `locality` or `sub_locality` (case- and space-insensitive). Otherwise it belongs to its own lower-cased locality. This makes "Block 3rd Koramangala", "Kormangala"-style variants and "Koramangala" one group where possible.
- **Outlier guard.** A value below 0.25× or above 4× its group median gets no score and is flagged `check_price`. Junk listings such as "₹1,000/mo" must not top the deal list.

## Global Constraints
- Deal score: compare like with like (spec §8.7).
  - Flats, builder floors and houses: price (or rent) per sq ft, same `area_basis`, grouped by BHK.
  - Plots: price per sq ft of plot area.
  - PG: `rent_per_bed`, grouped by `sharing`.
- The deal score needs **at least 5 comparables**, the listing itself included.
- `deal_pct = round((median − value) / median × 100)`. Positive means cheaper than the median.
- Dedup merges only when all of these hold:
  - same mode, property type and BHK; for PG, the same sharing type;
  - area within **±3%** on the same basis;
  - price within **±5%**;
  - **and either** the same normalised project name and the same grouped locality, **or**, when either listing has no project name, coordinates within **100 m** and that point is not shared by 3 or more listings (a point shared by many is a locality centre, not a building).
- **When in doubt, don't merge.**

## Review Focus
1. Junk prices (₹1,000/mo rent, ₹5 L/mo for 1 BHK) must not top the "best deal" sort.
2. MagicBricks listings placed at a locality centre (the 0,0 fallback) must not merge with each other on coordinates.
3. Two different flats in one society with the same BHK and similar price but different areas (beyond 3%) must stay separate.
4. Fewer than 5 comparables: no score and no crash. Missing price or area: no score.
5. A group whose members span sites: the representative is the cheapest, and every member's link is reachable.

---

### Task 1: Deal score (`analysis.py`)
**Produces:**
- `locality_key(row, city_localities) -> str`
- `deal_value(row) -> tuple[group_key, value] | None`
- `add_deal_scores(rows, population) -> None`: sets `deal_pct`, `deal_median`, `deal_n` and `deal_flag` on each row. `population` is all stored rows of the same city and mode.

- [ ] Tests (`tests/test_analysis.py`):
  - `test_locality_key_maps_variants_to_fixed_list`
  - `test_score_below_median_positive`
  - `test_fewer_than_5_comparables_no_score`
  - `test_groups_split_by_bhk_and_basis`
  - `test_pg_compares_rent_per_bed_within_sharing`
  - `test_outlier_flagged_not_scored`
  - `test_missing_price_or_area_no_score`
- [ ] Red, then implement, then green. Commit.

### Task 2: Duplicate groups (`analysis.py`)
**Produces:**
- `norm_project(name) -> str|None`
- `add_groups(rows) -> None`: sets `group_id` (the representative's key `portal/listing_id`), `group_size`, and on the representative `group_members` (a list of `{portal, listing_id, url, price_inr}`). The representative is the cheapest member, with ties broken by key.

- [ ] Tests:
  - `test_same_project_area_price_merge_across_sites`
  - `test_area_outside_3pct_not_merged`
  - `test_price_outside_5pct_not_merged`
  - `test_different_bhk_not_merged`
  - `test_no_project_close_coords_merge`
  - `test_shared_locality_centre_point_not_merged`
  - `test_representative_is_cheapest_and_lists_all_members`
  - `test_singletons_have_group_size_1`
- [ ] Red, then implement with union-find over blocks keyed by (mode, type, bhk/sharing, locality key), then green. Commit.

### Task 3: API and page
- `GET /api/listings` and `.csv`: rows gain the deal and group fields. The population is loaded with `db.query_listings(conn, city=…, mode=…, limit=100000)`.
- `GET /api/listings/{portal}/{id}` gains a `duplicates` list (the other members of its group).
- Page:
  - a deal badge on cards ("18% below area median", or "Check price" for outliers);
  - a "Best deal first" sort;
  - a "Hide duplicates" checkbox (on by default) that shows one card per group with a "+N more" note;
  - the detail panel lists "Same flat elsewhere" with links, plus the median it was compared against.
- [ ] Tests (`tests/test_app.py`):
  - `test_listings_include_deal_and_group_fields`
  - `test_detail_lists_duplicates`
- [ ] Red, then implement, then green. Check with a headless screenshot. Commit.
- [ ] Update the README ("Deal score" and "Duplicates" sections). Commit.
