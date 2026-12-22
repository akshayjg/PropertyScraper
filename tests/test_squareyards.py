import json
from selectolax.lexbor import LexborHTMLParser
from scraper.sites import squareyards as sy
from scraper.models import SearchQuery

def html(n): return open(f"tests/fixtures/squareyards/{n}.html", encoding="utf-8").read()
BUY = SearchQuery("bengaluru", "buy", "flat", localities=("Koramangala",))
RENT = SearchQuery("bengaluru", "rent", "flat", bhk=(1,), localities=("Koramangala",))
PG = SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",))
PLOT = SearchQuery("bengaluru", "buy", "plot", localities=("Koramangala",))
FOOTER = ('<div class="listing-footer"><div class="listing-agent" data-href="https://www.squareyards.com/agent/ravi/1">'
          '<strong class="agent-name">Ravi Kumar</strong></div><button userName="Ravi Kumar" '
          'data-mobileNumber="+919845012345">View Number</button></div></article>')

def pg_card_html():  # the PG fixture is a real "no results" page; its cards are the nearby-PG block
    return LexborHTMLParser(html("pg")).css_first("article").html

class FakeFetcher:
    def __init__(self, body, status=200): self.body, self.status, self.urls = body, status, []
    def get(self, url, params=None, headers=None):
        self.urls.append(url)
        body, status = self.body, self.status
        class R: text = body; status_code = status
        return R()

def test_extract_sale_page():
    recs, total, more = sy.extract(html("sale_p1"))
    assert len(recs) == 3 and total == 249 and more is True

def test_extract_last_page_has_no_next():
    recs, total, more = sy.extract(html("rent_last"))
    assert len(recs) == 3 and total == 42 and more is False

def test_extract_unrecognisable_and_empty():
    assert sy.extract("<html><body>changed</body></html>") == ([], None, False)
    assert sy.extract('<html><body><div class="total-property">Showing 0 Listings</div></body></html>') == ([], 0, False)

def test_parse_buy_flat():
    l = sy.parse(sy.extract(html("sale_p1"))[0][0], BUY)
    assert (l.portal, l.listing_id, l.mode, l.property_type, l.bhk) == ("squareyards", "10905127", "buy", "flat", 2)
    assert l.url == "https://www.squareyards.com/resale-2-bhk-1213-sq-ft-apartment-in-cv-raman-nagar/10905127"
    assert l.price_inr == 9985000 and l.super_area_sqft == 1213 and l.area_basis == "super"
    assert l.price_per_sqft == round(9985000 / 1213, 1)
    assert l.locality == "Cv Raman Nagar" and l.lat == 12.9855687 and l.lng == 77.6639087
    assert l.floor == "2nd" and l.total_floors == 5 and l.facing == "East" and l.possession_status == "Ready To Move"
    assert l.listed_by_type == "agent" and l.title == "2 BHK Flat for Sale in Cv Raman Nagar, Bangalore"

def test_parse_buy_type_and_project_from_card():
    recs = sy.extract(html("sale_p1"))[0]
    floor = sy.parse(recs[1], BUY)
    assert floor.property_type == "builder_floor" and floor.project_name == "Shree Lakshmi Grand"
    assert sy.parse(recs[2], BUY).floor == "8th" and sy.parse(recs[2], BUY).total_floors is None

def test_parse_rent():
    l = sy.parse(sy.extract(html("rent_last"))[0][0], RENT)
    assert l.mode == "rent" and l.price_inr == 32000 and l.bhk == 1 and l.furnishing == "Furnished"
    assert l.property_type == "builder_floor" and l.locality == "Koramangala" and l.deposit_inr is None

def test_no_result_page_ignores_nearby_cards():
    assert sy.extract(html("pg")) == ([], 0, False)

def test_parse_pg():
    l = sy.parse(sy.extract(f'<div class="list-view-box">{pg_card_html()}</div>')[0][0], PG)
    assert l.property_type == "pg_room" and l.bhk is None and l.super_area_sqft is None
    assert l.rent_per_bed == 7000 and l.price_inr == 7000 and l.deposit_inr == 3500
    assert l.gender == "male" and l.food_included is True and l.locality == "Hsr Layout"

def test_parse_plot_converts_units_and_owner():
    a, b = (sy.parse(r, PLOT) for r in sy.extract(html("plot_p1"))[0])
    assert a.property_type == "plot" and a.plot_area_sqft == 1200 and a.area_basis == "plot" and a.bhk is None
    assert a.listed_by_type == "owner" and b.plot_area_sqft == 40 * 43560

def test_missing_fields_are_none():
    l = sy.parse({"id": "1", "url": "/x/1"}, BUY)
    assert l.url == "https://www.squareyards.com/x/1" and l.property_type == "flat"
    assert all(getattr(l, f) is None for f in ("price_inr", "bhk", "lat", "locality", "floor", "super_area_sqft",
                                               "price_per_sqft", "listed_by_type", "project_name", "image_url"))

def test_personal_fields_never_reach_record_or_listing():
    page = html("sale_p1").replace("</article>", FOOTER, 1)
    rec = sy.extract(page)[0][0]  # footer with agent name/phone is on the card: must not be copied
    injected = dict(rec, userName="Ravi Kumar", mobileNumber="9845012345", agentUrl="/agent/ravi/1")
    blob = json.dumps(rec, ensure_ascii=False) + json.dumps(sy.parse(injected, BUY).__dict__, ensure_ascii=False)
    assert "Ravi" not in blob and "9845012345" not in blob and "/agent/" not in blob

def test_page_paths():
    assert sy.page_paths(RENT, "HSR Layout") == ["/rent/1-bhk-for-rent-in-hsr-layout-bangalore"]
    assert sy.page_paths(SearchQuery("bengaluru", "buy", "flat", bhk=(3, 2)), None) == [
        "/sale/2-bhk-for-sale-in-bangalore", "/sale/3-bhk-for-sale-in-bangalore"]
    assert sy.page_paths(BUY, "Koramangala") == ["/sale/apartments-for-sale-in-koramangala-bangalore"]
    assert sy.page_paths(SearchQuery("bengaluru", "rent", "house_villa", bhk=(2,)), "JP Nagar") == [
        "/rent/independent-houses-for-rent-in-jp-nagar-bangalore"]  # BHK pages mix types, so only flats use them
    assert sy.page_paths(PG, "Koramangala") == ["/rent/pg-for-rent-in-koramangala-bangalore"]

def test_search_key_includes_locality():
    assert sy.search_key(BUY, "Koramangala") != sy.search_key(BUY, None)

def test_iter_pages_paging_and_depth():
    f = FakeFetcher(html("sale_p1"))
    pages = list(sy.iter_pages(SearchQuery("bengaluru", "buy", "flat", depth="quick"), f, None, "Koramangala"))
    assert [n for n, _ in pages] == [1, 2, 3] and pages[0][1].total == 249 and len(pages[0][1].records) == 3
    assert f.urls == ["https://www.squareyards.com/sale/apartments-for-sale-in-koramangala-bangalore",
                      "https://www.squareyards.com/sale/apartments-for-sale-in-koramangala-bangalore?page=2",
                      "https://www.squareyards.com/sale/apartments-for-sale-in-koramangala-bangalore?page=3"]
    assert pages[0][1].cursor == {"url": 0, "page": 2} and pages[-1][1].cursor is None

def test_last_page_ends_search_then_next_bhk_url():
    f = FakeFetcher(html("rent_last"))
    q = SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2))
    pages = list(sy.iter_pages(q, f, None, "Koramangala"))
    assert [n for n, _ in pages] == [1, 2] and pages[0][1].cursor == {"url": 1, "page": 1} and pages[1][1].cursor is None
    assert f.urls[1] == "https://www.squareyards.com/rent/2-bhk-for-rent-in-koramangala-bangalore"

def test_resume_from_cursor():
    f = FakeFetcher(html("sale_p1"))
    q = SearchQuery("bengaluru", "buy", "flat", bhk=(2, 3), depth="quick")
    pages = list(sy.iter_pages(q, f, (3, {"url": 1, "page": 4}), "Koramangala"))
    assert [n for n, _ in pages] == [3] and pages[0][1].cursor is None
    assert f.urls == ["https://www.squareyards.com/sale/3-bhk-for-sale-in-koramangala-bangalore?page=4"]

def test_unknown_locality_404_is_empty_not_a_warning():
    pages = list(sy.iter_pages(BUY, FakeFetcher("<html><title>404</title></html>", status=404), None, "Atlantis"))
    assert len(pages) == 1 and pages[0][1].records == [] and pages[0][1].total == 0 and pages[0][1].cursor is None

def test_unrecognisable_page_total_none():
    pages = list(sy.iter_pages(BUY, FakeFetcher("<html>changed</html>"), None, "Koramangala"))
    assert pages[0][1].records == [] and pages[0][1].total is None and pages[0][1].cursor is None

def test_page_without_count_uses_card_count():
    body = f'<html><body><div class="list-view-box">{pg_card_html()}{pg_card_html()}</div></body></html>'
    pages = list(sy.iter_pages(PG, FakeFetcher(body), None, "Koramangala"))
    assert len(pages) == 1 and pages[0][1].total == 2 and len(pages[0][1].records) == 2

def test_link_off_site_or_missing_id_is_rejected():
    import pytest
    rec = dict(sy.extract(html("sale_p1"))[0][0])
    with pytest.raises(ValueError):
        sy.parse(dict(rec, url="javascript:alert(1)"), BUY)
    with pytest.raises(ValueError):
        sy.parse(dict(rec, url="https://evil.example/x"), BUY)
    with pytest.raises(ValueError):
        sy.parse(dict(rec, id=None), BUY)
