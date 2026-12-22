import analysis as an

LOCS = ["Koramangala", "HSR Layout", "Whitefield"]

def row(i, **kw):
    r = dict(portal="magicbricks", listing_id=str(i), url=f"u{i}", mode="rent", city="bengaluru", property_type="flat",
             locality="Koramangala", sub_locality=None, bhk=2, area_basis="super", super_area_sqft=1000.0,
             carpet_area_sqft=None, plot_area_sqft=None, price_inr=40000, price_per_sqft=40.0, rent_per_bed=None,
             sharing=None, project_name=None, lat=None, lng=None)
    r.update(kw)
    return r

def scored(rows, population=None):
    an.add_deal_scores(rows, population if population is not None else rows, LOCS)
    return rows

# ---- deal score ----
def test_locality_key_maps_variants_to_fixed_list():
    assert an.locality_key(row(1, locality="Block 3rd Koramangala"), LOCS) == "koramangala"
    assert an.locality_key(row(1, locality="Hsr Layout"), LOCS) == "hsr layout"
    assert an.locality_key(row(1, locality="Agara", sub_locality="HSR Layout Sector 2"), LOCS) == "hsr layout"
    assert an.locality_key(row(1, locality="Ejipura"), LOCS) == "ejipura"

def test_score_below_median_positive():
    rows = scored([row(i, price_per_sqft=v) for i, v in enumerate([40, 40, 40, 40, 30])])
    assert rows[4]["deal_pct"] == 25 and rows[4]["deal_median"] == 40 and rows[4]["deal_n"] == 5
    assert rows[0]["deal_pct"] == 0

def test_fewer_than_5_comparables_no_score():
    rows = scored([row(i) for i in range(4)])
    assert all(r["deal_pct"] is None and r["deal_flag"] is None for r in rows)

def test_groups_split_by_bhk_and_basis():
    rows = [row(i) for i in range(5)] + [row(10, bhk=3, price_per_sqft=10)] + [row(11, area_basis="carpet", price_per_sqft=10)]
    scored(rows)
    assert rows[5]["deal_pct"] is None and rows[6]["deal_pct"] is None

def test_pg_compares_rent_per_bed_within_sharing():
    pgs = [row(i, property_type="pg_room", bhk=None, area_basis=None, price_per_sqft=None, rent_per_bed=10000,
               sharing="double", price_inr=10000) for i in range(5)]
    pgs.append(row(9, property_type="pg_room", bhk=None, area_basis=None, price_per_sqft=None, rent_per_bed=5000,
                   sharing="single", price_inr=5000))
    scored(pgs)
    assert pgs[0]["deal_pct"] == 0 and pgs[5]["deal_pct"] is None

def test_outlier_flagged_not_scored():
    rows = scored([row(i) for i in range(6)] + [row(9, price_per_sqft=2.0, price_inr=2000)])
    assert rows[-1]["deal_pct"] is None and rows[-1]["deal_flag"] == "check_price"

def test_missing_price_or_area_no_score():
    rows = scored([row(i) for i in range(5)] + [row(9, price_per_sqft=None)])
    assert rows[-1]["deal_pct"] is None and rows[-1]["deal_flag"] is None

def test_population_wider_than_rows():
    pop = [row(i) for i in range(6)]
    target = [row(99, price_per_sqft=36.0)]
    scored(target, pop + target)
    assert target[0]["deal_pct"] == 10

# ---- duplicates ----
def grouped(rows):
    an.add_groups(rows, LOCS)
    return {r["listing_id"]: r for r in rows}

def test_norm_project():
    assert an.norm_project(" L&T Raintree Boulevard Apartments ") == an.norm_project("l and t raintree boulevard")
    assert an.norm_project("Standalone Building") is None and an.norm_project("") is None

def test_same_project_area_price_merge_across_sites():
    g = grouped([row(1, project_name="Raintree Boulevard", super_area_sqft=1000, price_inr=40000),
                 row(2, portal="nobroker", project_name="Raintree Boulevard Apartments", super_area_sqft=1020, price_inr=41500)])
    assert g["1"]["group_id"] == g["2"]["group_id"] and g["1"]["group_size"] == 2

def test_area_outside_3pct_not_merged():
    g = grouped([row(1, project_name="Raintree", super_area_sqft=1000), row(2, project_name="Raintree", super_area_sqft=1050)])
    assert g["1"]["group_id"] != g["2"]["group_id"]

def test_price_outside_5pct_not_merged():
    g = grouped([row(1, project_name="Raintree", price_inr=40000), row(2, project_name="Raintree", price_inr=43000)])
    assert g["1"]["group_id"] != g["2"]["group_id"]

def test_different_bhk_not_merged():
    g = grouped([row(1, project_name="Raintree"), row(2, project_name="Raintree", bhk=3)])
    assert g["1"]["group_id"] != g["2"]["group_id"]

def test_no_project_close_coords_merge():
    g = grouped([row(1, lat=12.93500, lng=77.62400), row(2, portal="nobroker", lat=12.93560, lng=77.62440)])
    assert g["1"]["group_id"] == g["2"]["group_id"]

def test_no_project_far_coords_not_merged():
    g = grouped([row(1, lat=12.935, lng=77.624), row(2, lat=12.940, lng=77.624)])
    assert g["1"]["group_id"] != g["2"]["group_id"]

def test_shared_locality_centre_point_not_merged():
    g = grouped([row(i, lat=12.9229, lng=77.6361) for i in range(1, 4)])
    assert len({r["group_id"] for r in g.values()}) == 3

def test_representative_is_cheapest_and_lists_all_members():
    g = grouped([row(1, project_name="Raintree", price_inr=41000), row(2, portal="nobroker", project_name="Raintree", price_inr=40000)])
    rep = g["2"]
    assert g["1"]["group_id"] == rep["group_id"] == "nobroker/2"
    assert sorted((m["portal"], m["listing_id"]) for m in rep["group_members"]) == [("magicbricks", "1"), ("nobroker", "2")]
    assert "group_members" not in g["1"] or g["1"]["group_members"] is None

def test_singletons_have_group_size_1():
    g = grouped([row(1), row(2, bhk=3)])
    assert g["1"]["group_size"] == 1 and g["1"]["group_id"] == "magicbricks/1"

# ---- stale, yield, paperwork ----
def test_days_listed_and_stale_flag():
    rows = [row(1, posted_date="2026-10-01T00:00:00+00:00", first_seen="2026-12-20T00:00:00+00:00"),
            row(2, posted_date=None, first_seen="2026-12-20T00:00:00+00:00")]
    an.add_listing_age(rows, today="2026-12-22")
    assert rows[0]["days_listed"] == 82 and rows[0]["stale"] is True
    assert rows[1]["days_listed"] == 2 and rows[1]["stale"] is False

def test_rental_yield_from_nearby_rents():
    rents = [row(i, mode="rent", price_inr=30000, super_area_sqft=1000.0, price_per_sqft=30.0) for i in range(3)]
    sale = row(9, mode="buy", price_inr=9000000, super_area_sqft=1200.0, price_per_sqft=7500.0)
    an.add_rental_yield([sale], rents, LOCS)
    assert sale["est_rent"] == 36000 and sale["gross_yield"] == 4.8 and sale["yield_n"] == 3

def test_rental_yield_needs_3_rents_same_bhk():
    rents = [row(i, mode="rent", price_per_sqft=30.0) for i in range(2)] + [row(5, mode="rent", bhk=3, price_per_sqft=30.0)]
    sale = row(9, mode="buy", price_inr=9000000)
    an.add_rental_yield([sale], rents, LOCS)
    assert sale["est_rent"] is None and sale["gross_yield"] is None

def test_paperwork_flags_from_text():
    r = row(1, title="2 BHK with A Khata and OC received", description="Cauvery water connection, 24x7")
    assert an.paperwork_flags(r) == ["A khata", "OC", "Cauvery water"]
    assert an.paperwork_flags(row(2, description="B-khata property, borewell water")) == ["B khata", "Borewell"]
    assert an.paperwork_flags(row(3, description="E khata ready, no OC yet")) == ["E-khata", "No OC"]
    assert an.paperwork_flags(row(4, description="Close to the OCEAN mall")) == []
