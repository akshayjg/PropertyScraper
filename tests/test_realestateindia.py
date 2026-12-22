import json
from scraper.sites import realestateindia as rei
from scraper.models import SearchQuery

def html(n): return open(f"tests/fixtures/realestateindia/{n}.html", encoding="utf-8").read()
RENT = SearchQuery("bengaluru", "rent", "flat", localities=("Koramangala",))
BUY = SearchQuery("bengaluru", "buy", "flat", localities=("Koramangala",))
PG = SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",))

class FakeFetcher:
    def __init__(self, page, status=200, missing=()): self.page, self.status, self.missing, self.urls = page, status, missing, []
    def get(self, url, params=None, headers=None):
        self.urls.append(url)
        body, code = self.page, (404 if any(m in url for m in self.missing) else self.status)
        class R: text = body; status_code = code
        return R()

def recs(name, q=RENT, loc="Koramangala"):
    return list(rei.iter_pages(q, FakeFetcher(html(name)), None, loc))[0][1].records

def test_extract_cards_and_total():
    page = list(rei.iter_pages(RENT, FakeFetcher(html("rent_koramangala")), None, "Koramangala"))[0][1]
    assert len(page.records) == 3 and page.total == 58 and page.records[0]["_searched_locality"] == "Koramangala"

def test_parse_rent_flat():
    l = rei.parse(recs("rent_koramangala")[0], RENT)
    assert (l.portal, l.mode, l.property_type, l.bhk) == ("realestateindia", "rent", "flat", 2)
    assert l.listing_id == "1247056" and l.url.startswith("https://www.realestateindia.com/property-detail/")
    assert l.price_inr == 28000 and l.super_area_sqft == 1300 and l.area_basis == "super"
    assert l.locality == "Koramangala" and l.sub_locality == "4th Block" and l.listed_by_type == "agent"
    assert "Well ventilated" in l.amenities and l.image_url.startswith("https://dynamic.realestateindia.com/")
    assert l.project_name is None  # a plain heading, not a /projects/ link

def test_parse_missing_fields_are_none():
    l = rei.parse(recs("rent_koramangala")[1], RENT)
    assert l.posted_date is None and l.facing is None and l.furnishing is None
    assert l.price_inr == 25000  # "Call for Price" on the card, but the detail URL ends "-25-000-<id>.htm"
    assert l.project_name == "Embassy Meadows" and l.listed_by_type == "owner" and l.image_url is None

def test_pg_card_in_flat_search_is_pg():
    l = rei.parse(recs("rent_koramangala")[2], RENT)
    assert l.property_type == "pg_room" and l.bhk is None and l.gender == "female" and l.food_included is False
    assert l.locality == "Koramangala" and l.sub_locality == "Block 1"

def test_parse_sale_crore_carpet_project_and_date():
    a, b = recs("sale_koramangala", BUY)
    a, b = rei.parse(a, BUY), rei.parse(b, BUY)
    assert a.price_inr == 23400000 and a.price_per_sqft == round(23400000 / 1800, 1) and a.posted_date == "2026-12-05"
    assert b.price_inr is None and b.price_per_sqft is None and b.carpet_area_sqft == 1493 and b.project_name == "SOBHA Infinia" and b.bhk == 4

def test_parse_pg():
    a, b, c = (rei.parse(r, PG) for r in recs("pg_koramangala", PG))
    assert a.property_type == "pg_room" and a.rent_per_bed is None and a.sharing == "double" and a.gender == "female"
    assert b.rent_per_bed == 3000 and b.price_inr == 3000 and b.sharing is None  # several room types: cheapest unknown
    assert b.locality == "Uttarahalli" and b.food_included is False
    assert c.food_included is True and c.gender == "female" and c.locality == "Hulimavu"  # "girls" only in its URL

def test_parse_drops_personal_fields():
    card = recs("rent_koramangala")[0]
    card["html"] = card["html"].replace(
        '<div class="cal_user_info_name"><span> Agent</span>',
        '<div class="cal_user_info_name"><a href="https://www.realestateindia.com/profile/ravi-kumar-123/">Ravi Kumar</a>'
        '<span> Agent</span><div class="a-phone">9845012345 ravi@example.com</div>').replace(
        "Looking for a comfortable", "Call Ravi on 9845012345 or ravi@example.com. Looking for a comfortable")
    blob = json.dumps(rei.parse(card, RENT).__dict__, ensure_ascii=False)
    assert "9845012345" not in blob and "ravi@example.com" not in blob and "/profile/" not in blob and "Ravi Kumar" not in blob

def test_urls():
    assert rei.page_urls(RENT, "Koramangala") == ["/bangalore-property/flats-apartments-for-rent-in-koramangala.htm"]
    assert rei.page_urls(BUY, "JP Nagar") == ["/bangalore-property/flats-apartments-for-sale-in-j-p-nagar.htm"]
    assert rei.page_urls(PG, "Hebbal") == ["/pg-for-rent-in-hebbal-bangalore.htm"]
    assert rei.page_urls(SearchQuery("bengaluru", "rent", "house_villa"), "HSR Layout") == [
        "/bangalore-property/individual-house-for-rent-in-hsr-layout.htm", "/bangalore-property/villa-for-rent-in-hsr-layout.htm"]

def test_bhk_filter_keeps_matching_cards_only():
    q = SearchQuery("bengaluru", "rent", "flat", bhk=(3,), localities=("Koramangala",))
    page = list(rei.iter_pages(q, FakeFetcher(html("rent_koramangala")), None, "Koramangala"))[0][1]
    assert page.records == [] and page.total == 0  # nothing matched: not a layout warning

def test_no_locality_walks_city_list_capped_by_depth():
    f = FakeFetcher(html("rent_koramangala"))
    pages = list(rei.iter_pages(SearchQuery("bengaluru", "rent", "flat", depth="quick"), f, None, None))
    assert [n for n, _ in pages] == [1, 2, 3] and pages[-1][1].cursor is None and pages[0][1].cursor == {"page": 1}
    assert f.urls[1] == "https://www.realestateindia.com/bangalore-property/flats-apartments-for-rent-in-hsr-layout.htm"
    assert f.urls[2] == "https://www.realestateindia.com/bangalore-property/flats-apartments-for-rent-in-indira-nagar.htm"

def test_resume_skips_done_urls():
    f = FakeFetcher(html("rent_koramangala"))
    q = SearchQuery("bengaluru", "rent", "house_villa")
    pages = list(rei.iter_pages(q, f, (2, {"page": 1}), "Whitefield"))
    assert [n for n, _ in pages] == [2] and f.urls == ["https://www.realestateindia.com/bangalore-property/villa-for-rent-in-whitefield.htm"]

def test_unknown_slug_404_tries_city_suffix_then_is_empty():
    f = FakeFetcher(html("rent_koramangala"), missing=("-in-begur",))
    pages = list(rei.iter_pages(RENT, f, None, "Begur"))
    assert f.urls == ["https://www.realestateindia.com/bangalore-property/flats-apartments-for-rent-in-begur.htm",
                      "https://www.realestateindia.com/bangalore-property/flats-apartments-for-rent-in-begur-bangalore.htm"]
    assert pages[0][1].records == [] and pages[0][1].total == 0

def test_suffix_fallback_finds_listings():
    f = FakeFetcher(html("rent_koramangala"), missing=("-in-begur.htm",))
    pages = list(rei.iter_pages(RENT, f, None, "Begur"))
    assert len(f.urls) == 2 and len(pages[0][1].records) == 3

def test_unrecognisable_page_total_none():
    page = list(rei.iter_pages(RENT, FakeFetcher("<html><body>changed</body></html>"), None, "Koramangala"))[0][1]
    assert page.records == [] and page.total is None

def test_zero_results_page_is_empty():
    page = list(rei.iter_pages(RENT, FakeFetcher('<div class="total-property">Showing 0 Results</div>'), None, "Koramangala"))[0][1]
    assert page.records == [] and page.total == 0

def test_url_price_fallback():
    assert rei._url_price("https://x/a-2000-sq-ft-1-70-lac-1470282.htm") == 170000
    assert rei._url_price("https://x/a-1800-sq-ft-2-34-cr-1466620.htm") == 23400000
    assert rei._url_price("https://x/a-1300-sq-ft-28-000-1247056.htm") == 28000
    assert rei._url_price("https://x/pg-in-hsr-layout-sector-2-1422807.htm") is None
