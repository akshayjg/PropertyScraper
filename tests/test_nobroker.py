import json
from scraper.sites import nobroker as nb
from scraper.models import SearchQuery

def html(n): return open(f"tests/fixtures/nobroker/{n}.html", encoding="utf-8").read()
RENT = SearchQuery("bengaluru", "rent", "flat", bhk=(3,), localities=("Koramangala",))
BUY = SearchQuery("bengaluru", "buy", "flat", bhk=(2,), localities=("Koramangala",))
PG = SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",))

def test_extract_flight():
    recs, total = nb.extract(html("rent_flight"))
    assert len(recs) == 3 and total == 285

def test_extract_appstate_sale():
    recs, total = nb.extract(html("sale_appstate"))
    assert len(recs) == 3 and total is None

def test_extract_neither():
    assert nb.extract("<html><body>changed</body></html>") == ([], None)

def test_parse_rent_flat():
    l = nb.parse(nb.extract(html("rent_flight"))[0][0], RENT)
    assert (l.portal, l.mode, l.property_type, l.bhk) == ("nobroker", "rent", "flat", 3)
    assert l.price_inr == 63000 and l.deposit_inr == 200000 and l.super_area_sqft == 2000 and l.area_basis == "super"
    assert l.lat and l.lng and l.url.startswith("https://www.nobroker.in/property/")
    assert l.locality == "Koramangala" and l.listed_by_type == "owner"

def test_parse_sale():
    l = nb.parse(nb.extract(html("sale_appstate"))[0][0], BUY)
    assert l.mode == "buy" and l.price_inr == 13500000 and l.deposit_inr is None and l.bhk == 2
    assert l.price_per_sqft == round(13500000 / 827, 1) and l.facing == "East"

def test_parse_pg():
    l = nb.parse(nb.extract(html("pg_appstate"))[0][0], PG)
    assert l.property_type == "pg_room" and l.bhk is None
    assert l.rent_per_bed == 10000 and l.price_inr == 10000 and l.sharing == "triple"
    assert l.gender == "female" and l.food_included is True

def test_parse_drops_personal_fields():
    rec = dict(nb.extract(html("rent_flight"))[0][0], ownerName="Vijayakumar", ownerId="abc123",
               street="12 MG Road call 9845012345", address="flat 4, Ravi's house")
    blob = json.dumps(nb.parse(rec, RENT).__dict__, ensure_ascii=False)
    assert "Vijayakumar" not in blob and "abc123" not in blob and "9845012345" not in blob and "Ravi" not in blob

def test_house_type_from_building_code():
    rec = dict(nb.extract(html("rent_flight"))[0][0], buildingType="IH")
    assert nb.parse(rec, RENT).property_type == "house_villa"
    rec["buildingType"] = "IF"
    assert nb.parse(rec, RENT).property_type == "builder_floor"

def test_rk1_has_no_bhk():
    rec = dict(nb.extract(html("rent_flight"))[0][0], type="RK1")
    assert nb.parse(rec, RENT).bhk is None

def test_locality_outside_search_keeps_own_name():
    rec = dict(nb.extract(html("rent_flight"))[0][0], locality="Ejipura", nbLocality="Ejipura")
    assert nb.parse(rec, RENT).locality == "Ejipura"

class FakeFetcher:
    def __init__(self, page, redirect_to=None): self.page, self.urls, self.redirect_to = page, [], redirect_to
    def get(self, url, params=None, headers=None):
        self.urls.append(url)
        body, final = self.page, self.redirect_to or url
        class R: text = body; status_code = 200
        R.url = final
        return R()

def test_urls_rent_flat_bhk():
    assert nb.page_urls(SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2)), "HSR Layout") == [
        "/1bhk-flats-for-rent-in-hsr_layout_bangalore", "/2bhk-flats-for-rent-in-hsr_layout_bangalore"]
    assert nb.page_urls(SearchQuery("bengaluru", "rent", "flat"), "Koramangala") == ["/flats-for-rent-in-koramangala_bangalore"]

def test_urls_house_requires_bhk_defaults_1_to_4():
    assert nb.page_urls(SearchQuery("bengaluru", "rent", "house_villa"), "HSR Layout") == [
        f"/{n}-bhk-house-for-rent-in-hsr-layout-bangalore" for n in (1, 2, 3, 4)]

def test_urls_sale_and_pg():
    assert nb.page_urls(SearchQuery("bengaluru", "buy", "flat", bhk=(2,)), "Koramangala") == ["/2bhk-flats-for-sale-in-koramangala_bangalore"]
    assert nb.page_urls(SearchQuery("bengaluru", "rent", "pg_room", bhk=(2,)), "Koramangala") == ["/pg-in-koramangala_bangalore"]

def test_iter_pages_one_page_per_url_tags_locality_and_depth():
    f = FakeFetcher(html("rent_flight"))
    q = SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2, 3, 4), depth="quick")
    pages = list(nb.iter_pages(q, f, None, "Koramangala"))
    assert [n for n, _ in pages] == [1, 2, 3] and len(f.urls) == 3
    assert pages[0][1].records[0]["_searched_locality"] == "Koramangala" and pages[0][1].total == 285
    assert pages[-1][1].cursor is None and pages[0][1].cursor == {"page": 1, "extra": []}

def test_no_locality_walks_city_list_capped_by_depth():
    f = FakeFetcher(html("rent_flight"))
    pages = list(nb.iter_pages(SearchQuery("bengaluru", "rent", "flat", depth="quick"), f, None, None))
    assert len(pages) == 3 and f.urls == ["https://www.nobroker.in/flats-for-rent-in-koramangala_bangalore",
        "https://www.nobroker.in/flats-for-rent-in-hsr_layout_bangalore", "https://www.nobroker.in/flats-for-rent-in-indiranagar_bangalore"]

def test_resume_skips_done_urls():
    f = FakeFetcher(html("rent_flight"))
    q = SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2, 3))
    pages = list(nb.iter_pages(q, f, (3, {"page": 2}), "Koramangala"))
    assert [n for n, _ in pages] == [3] and f.urls == ["https://www.nobroker.in/3bhk-flats-for-rent-in-koramangala_bangalore"]

def test_neither_format_page_total_none():
    pages = list(nb.iter_pages(RENT, FakeFetcher("<html>changed</html>"), None, "Koramangala"))
    assert pages[0][1].records == [] and pages[0][1].total is None

def test_unknown_locality_redirect_is_empty_not_a_warning():
    f = FakeFetcher(html("rent_flight"), redirect_to="https://www.nobroker.in/flats-for-rent-in-some-project-prjtl")
    pages = list(nb.iter_pages(RENT, f, None, "Atlantis"))
    assert pages[0][1].records == [] and pages[0][1].total == 0

def test_generic_society_name_is_not_a_project():
    rec = dict(nb.extract(html("rent_flight"))[0][0], society="standalone building")
    assert nb.parse(rec, RENT).project_name is None

def test_inaccurate_location_marked_approximate():
    rec = dict(nb.extract(html("rent_flight"))[0][0], accurateLocation=False)
    assert nb.parse(rec, RENT).geo_approx is True
    assert nb.parse(dict(rec, accurateLocation=True), RENT).geo_approx is False

SUBS = ('<a href="/flats-for-rent-in-block_5_koramangala_bangalore">B5</a>'
        '<a href="/flats-for-rent-in-jakkasandra_extension_koramangala_bangalore">J</a>'
        '<a href="/flats-for-rent-in-koramangala_bangalore">self</a><a href="/flats-for-rent-in-hsr_layout_bangalore">other</a>'
        '<a href="/flats-for-rent-in-adithi-adithya-koramangala-bangalore-prjtl">project</a>')

def test_everything_adds_sub_area_pages_found_on_the_area_page():
    f = FakeFetcher(html("rent_flight").replace("<body>", "<body>" + SUBS))
    q = SearchQuery("bengaluru", "rent", "flat", bhk=(2,), depth="everything")
    pages = list(nb.iter_pages(q, f, None, "Koramangala"))
    assert f.urls == ["https://www.nobroker.in/2bhk-flats-for-rent-in-koramangala_bangalore",
                      "https://www.nobroker.in/2bhk-flats-for-rent-in-block_5_koramangala_bangalore",
                      "https://www.nobroker.in/2bhk-flats-for-rent-in-jakkasandra_extension_koramangala_bangalore"]
    assert pages[-1][1].cursor is None and len(pages) == 3

def test_sub_areas_survive_resume():
    f = FakeFetcher(html("rent_flight").replace("<body>", "<body>" + SUBS))
    q = SearchQuery("bengaluru", "rent", "flat", depth="everything")
    first = next(nb.iter_pages(q, f, None, "Koramangala"))
    f2 = FakeFetcher(html("rent_flight"))
    rest = list(nb.iter_pages(q, f2, (2, first[1].cursor), "Koramangala"))
    assert [n for n, _ in rest] == [2, 3] and f2.urls[0].endswith("/flats-for-rent-in-block_5_koramangala_bangalore")

def test_standard_depth_does_not_add_sub_areas():
    f = FakeFetcher(html("rent_flight").replace("<body>", "<body>" + SUBS))
    list(nb.iter_pages(SearchQuery("bengaluru", "rent", "flat"), f, None, "Koramangala"))
    assert len(f.urls) == 1
