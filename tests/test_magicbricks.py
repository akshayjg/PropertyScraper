import json
from scraper.sites import magicbricks as mb
from scraper.models import SearchQuery

def load(n): return json.load(open(f"tests/fixtures/magicbricks/{n}", encoding="utf-8"))
Q = SearchQuery("bengaluru", "rent", "flat", bhk=(1,), localities=("Koramangala",))

class FakeFetcher:
    def __init__(self, body): self.body, self.calls = body, []
    def get(self, url, params=None, headers=None):
        self.calls.append(params)
        body = self.body
        class R: text = json.dumps(body); status_code = 200
        return R()

def test_parse_rent_listing():
    l = mb.parse(load("rent_koramangala_p1.json")["resultList"][0], Q)
    assert l.portal == "magicbricks" and l.mode == "rent" and l.property_type == "flat"
    assert l.bhk == 1 and l.price_inr > 0 and l.deposit_inr and l.area_basis == "super"
    assert "koramangala" in l.locality.lower() and l.url.startswith("https://www.magicbricks.com/propertyDetails")
    assert l.lat and l.lng and l.scraped_at

def test_parse_sale_listing_has_no_deposit():
    q = SearchQuery("bengaluru", "buy", "flat", bhk=(2,))
    l = mb.parse(load("sale_p1.json")["resultList"][0], q)
    assert l.mode == "buy" and l.bhk == 2 and l.price_inr > 100000 and l.deposit_inr is None
    assert l.price_per_sqft and l.super_area_sqft

def test_parse_never_copies_personal_fields():
    rec = dict(load("rent_koramangala_p1.json")["resultList"][0], oname="Santosh", contName="S",
               companyname="X Links", seoDesc="Call 9845012345 now")
    l = mb.parse(rec, Q)
    blob = json.dumps(l.__dict__, ensure_ascii=False)
    assert "Santosh" not in blob and "X Links" not in blob and "9845012345" not in blob

def test_parse_tolerates_missing_and_odd_fields():
    rec = dict(load("rent_koramangala_p1.json")["resultList"][0])
    for k in ("carpetArea", "pmtLat", "pmtLong", "ltcoordGeo", "price"): rec.pop(k, None)
    rec["floors"] = "Ground"
    l = mb.parse(rec, Q)
    assert l.carpet_area_sqft is None and l.lat is None and l.price_inr is None and l.total_floors is None

def test_parse_plot_sets_plot_area():
    rec = dict(load("sale_p1.json")["resultList"][0], ty="10000", coveredArea="1200")
    l = mb.parse(rec, SearchQuery("bengaluru", "buy", "plot"))
    assert l.property_type == "plot" and l.area_basis == "plot" and l.plot_area_sqft == 1200 and l.bhk is None

def test_request_params_page1_and_robots_safe():
    p = mb.build_params(Q, "Koramangala", 1, None)
    assert p["category"] == "R" and p["bedrooms"] == "11700" and p["city"] == "3327"
    assert p["localityName"] == "Koramangala" and p["sortBy"] == "premiumRecent"
    assert "proptype" not in json.dumps(p).lower().replace("propertytype", "")

def test_request_params_later_page_carry_cursor_and_quick_sort():
    q = SearchQuery("bengaluru", "rent", "flat", refresh="quick")
    p = mb.build_params(q, None, 2, {"page": 1, "groupstart": "30", "offset": "0", "maxOffset": "23"})
    assert p["page"] == 2 and p["groupstart"] == "30" and p["maxOffset"] == "23" and p["sortBy"] == "postRecency"
    assert "localityName" not in p and "bedrooms" not in p

def test_plot_has_no_bedrooms_and_buy_category():
    p = mb.build_params(SearchQuery("bengaluru", "buy", "plot", bhk=(2,)), None, 1, None)
    assert p["category"] == "S" and p["propertyType"] == "10000" and "bedrooms" not in p

def test_iter_pages_follows_cursor_and_depth():
    body = load("rent_koramangala_p1.json"); body["editAdditionalDataBean"]["pageCount"] = "5"
    f = FakeFetcher(body)
    pages = list(mb.iter_pages(SearchQuery("bengaluru", "rent", "flat", depth="quick"), f, None))
    assert [n for n, _ in pages] == [1, 2, 3]
    assert "groupstart" in f.calls[1] and pages[0][1].total > 0 and len(pages[0][1].records) == 3

def test_iter_pages_stops_at_site_page_count():
    body = load("rent_koramangala_p1.json"); body["editAdditionalDataBean"]["pageCount"] = "2"
    pages = list(mb.iter_pages(Q, FakeFetcher(body), None, "Koramangala"))
    assert [n for n, _ in pages] == [1, 2] and pages[-1][1].cursor is None

def test_iter_pages_resumes_from_start():
    body = load("rent_koramangala_p1.json"); body["editAdditionalDataBean"]["pageCount"] = "5"
    f = FakeFetcher(body)
    pages = list(mb.iter_pages(Q, f, (3, {"page": 2, "groupstart": "60", "offset": "0", "maxOffset": "9"}), "Koramangala"))
    assert [n for n, _ in pages][0] == 3 and f.calls[0]["groupstart"] == "60"

def test_empty_result_is_not_a_layout_warning():
    pages = list(mb.iter_pages(Q, FakeFetcher(load("empty.json")), None, "Koramangala"))
    assert len(pages) == 1 and pages[0][1].total == 0 and pages[0][1].records == []

def test_search_key_differs_per_locality():
    assert mb.search_key(Q, "Koramangala") != mb.search_key(Q, "HSR Layout")

def test_zero_coordinates_fall_back_to_locality_point_or_none():
    rec = dict(load("rent_koramangala_p1.json")["resultList"][0], pmtLat=0.0, pmtLong=0.0, ltcoordGeo="12.92,77.63")
    l = mb.parse(rec, Q)
    assert (l.lat, l.lng) == (12.92, 77.63) and l.geo_approx is True
    assert mb.parse(dict(rec, pmtLat=12.93, pmtLong=77.62), Q).geo_approx is False
    rec.pop("ltcoordGeo")
    l = mb.parse(rec, Q)
    assert l.lat is None and l.lng is None

def test_area_units_converted_to_sqft_and_unknown_unit_is_none():
    rec = dict(load("sale_p1.json")["resultList"][0], ty="10000", coveredArea="200", coverAreaUnitD="Sq-yrd")
    assert mb.parse(rec, SearchQuery("bengaluru", "buy", "plot")).plot_area_sqft == 1800
    rec["coverAreaUnitD"] = "Marla"
    l = mb.parse(rec, SearchQuery("bengaluru", "buy", "plot"))
    assert l.plot_area_sqft is None

def test_image_falls_back_to_other_photo_fields():
    rec = dict(load("rent_koramangala_p1.json")["resultList"][0], image="", propertyImageNew="",
               wapImgUrl1="https://img.staticmb.com/x.jpg")
    assert mb.parse(rec, Q).image_url == "https://img.staticmb.com/x.jpg"
    rec["wapImgUrl1"] = None
    rec["allImgPath"] = ["https://img.staticmb.com/y.jpg"]
    assert mb.parse(rec, Q).image_url == "https://img.staticmb.com/y.jpg"

def test_plot_area_comes_from_land_area_fields():
    rec = dict(load("sale_p1.json")["resultList"][0], ty="10000", la="2800", landAreaUnitD="Sq-ft", price=50000000)
    rec.pop("coveredArea", None)
    l = mb.parse(rec, SearchQuery("bengaluru", "buy", "plot"))
    assert l.plot_area_sqft == 2800 and round(l.price_per_sqft) == 17857
    rec.update(la="300", landAreaUnitD="Sq-yrd")
    assert mb.parse(rec, SearchQuery("bengaluru", "buy", "plot")).plot_area_sqft == 2700

def test_missing_page_count_falls_back_to_result_count():
    body = load("rent_koramangala_p1.json")
    body["editAdditionalDataBean"].pop("pageCount", None)
    body["editAdditionalDataBean"]["resultCount"] = 75          # 75 / 30 per page -> 3 pages
    pages = list(mb.iter_pages(SearchQuery("bengaluru", "rent", "flat"), FakeFetcher(body), None))
    assert [n for n, _ in pages] == [1, 2, 3]

def test_everything_without_localities_splits_by_city_areas():
    assert mb.default_localities(SearchQuery("bengaluru", "rent", "flat", depth="everything"))[0] == "Koramangala"
    assert mb.default_localities(SearchQuery("bengaluru", "rent", "flat", depth="standard")) == ()
