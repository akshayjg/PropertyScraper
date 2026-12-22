from scraper.sites import commonfloor as cf
from scraper.models import SearchQuery

def html(n): return open(f"tests/fixtures/commonfloor/{n}.html", encoding="utf-8").read()
BUY = SearchQuery("bengaluru", "buy", "flat")
RENT = SearchQuery("bengaluru", "rent", "flat", bhk=(2,), localities=("Koramangala",))

def cards(n): return cf.extract(html(n))[0]

def test_extract_cards_total_and_next():
    recs, total, more = cf.extract(html("sale_p1"))
    assert len(recs) == 3 and total == 29412 and more is True
    recs, total, more = cf.extract(html("rent_p1"))
    assert len(recs) == 3 and total == 311

def test_extract_unrecognisable_and_empty():
    assert cf.extract("<html><title>changed</title><body>x</body></html>") == ([], None, False)
    assert cf.extract("<html><title>0+ Properties For Sale In Bangalore</title></html>") == ([], 0, False)

def test_parse_sale_new_booking_flat():
    l = cf.parse(cards("sale_p1")[0], BUY)
    assert (l.portal, l.listing_id, l.mode, l.property_type, l.bhk) == ("commonfloor", "2bkmn3mq7m9bgm3l", "buy", "flat", 2)
    assert l.url == "https://www.commonfloor.com/listing/2bhk-apartment-for-sale-in-devanahalli-bangalore-at-aarohana-adira/2bkmn3mq7m9bgm3l"
    assert l.price_inr == 13500000 and l.carpet_area_sqft == 1060 and l.area_basis == "carpet"
    assert l.price_per_sqft == 12736 and l.project_name == "Aarohana Adira" and l.locality == "Devanahalli"
    assert l.floor == "9" and l.possession_status == "Dec'29" and l.listed_by_type == "agent"
    assert l.amenities == ["Parking", "Power Backup", "Security"] and l.posted_date
    assert "Address" not in l.description

def test_parse_sale_plot():
    l = cf.parse(cards("sale_p1")[1], SearchQuery("bengaluru", "buy", "plot"))
    assert l.property_type == "plot" and l.bhk is None and l.plot_area_sqft == 6040 and l.area_basis == "plot"
    assert l.price_inr == 10300000 and l.facing is None and l.possession_status is None and l.project_name is None

def test_parse_sale_lakhs_and_furnishing():
    l = cf.parse(cards("sale_p1")[2], BUY)
    assert l.price_inr == 6000000 and l.furnishing == "Semi-Furnished" and l.locality == "Jigani"

def test_parse_rent():
    recs = cards("rent_p1")
    l = cf.parse(recs[0], RENT)
    assert l.mode == "rent" and l.price_inr == 68000 and l.bhk == 2 and l.deposit_inr is None
    assert l.furnishing == "Semi-Furnished" and l.price_per_sqft is None and l.carpet_area_sqft == 1320
    assert cf.parse(recs[1], RENT).listed_by_type == "builder"
    assert cf.parse(recs[1], RENT).possession_status == "Ready To Move"
    v = cf.parse(recs[2], RENT)
    assert v.property_type == "house_villa" and v.bhk == 4 and v.price_inr == 130000 and v.furnishing == "Unfurnished"

def test_missing_fields_are_none():
    rec = '<div class="snb-tile"><div class="st_title"><h2><a href="/listing/x/abc123">Studio for Rent</a></h2></div></div>'
    l = cf.parse(rec, RENT)
    assert l.listing_id == "abc123" and l.price_inr is None and l.bhk is None and l.locality is None
    assert l.carpet_area_sqft is None and l.posted_date is None and l.amenities == [] and l.description is None

def test_personal_fields_never_reach_listing():
    rec = cards("rent_p1")[0].replace("<small>[removed]</small>", "<small>Ravi Kumar 9845012345</small>")
    rec = rec.replace("available for Rent", "available for Rent. Call Suresh 9845012345, mail a@b.com. Address: 12 MG Road")
    blob = str(cf.parse(rec, RENT).__dict__)
    assert "Ravi" not in blob and "9845012345" not in blob and "a@b.com" not in blob and "MG Road" not in blob

def test_paths():
    assert cf.page_paths(SearchQuery("bengaluru", "rent", "flat", bhk=(2, 5)), "Koramangala") == [
        "/bangalore/property/apartment-ht/rent/2-bhk/in-koramangala-r4e4cf2c2e13bc",
        "/bangalore/property/apartment-ht/rent/4+-bhk/in-koramangala-r4e4cf2c2e13bc"]
    assert cf.page_paths(SearchQuery("bengaluru", "buy", "house_villa"), None) == [
        "/bangalore/property/independent-house-ht/sale", "/bangalore/property/villa-ht/sale"]
    assert cf.page_paths(SearchQuery("bengaluru", "buy", "plot", bhk=(2,)), None) == ["/bangalore/property/plot-ht/sale"]
    assert cf.page_paths(RENT, "Atlantis") is None

class FakeFetcher:
    def __init__(self, page, redirect_to=None): self.page, self.urls, self.redirect_to = page, [], redirect_to
    def get(self, url, params=None, headers=None):
        self.urls.append(url)
        body, final = self.page, self.redirect_to or url
        class R: text = body; status_code = 200
        R.url = final
        return R()

def test_iter_pages_paginates_and_caps_at_depth():
    f = FakeFetcher(html("sale_p1"))
    pages = list(cf.iter_pages(SearchQuery("bengaluru", "buy", "flat", depth="quick"), f, None, None))
    assert [n for n, _ in pages] == [1, 2, 3] and f.urls == [
        "https://www.commonfloor.com/bangalore/property/apartment-ht/sale",
        "https://www.commonfloor.com/bangalore/property/apartment-ht/sale?page=2",
        "https://www.commonfloor.com/bangalore/property/apartment-ht/sale?page=3"]
    assert pages[0][1].total == 29412 and len(pages[0][1].records) == 3
    assert pages[0][1].cursor == {"page": 1, "next": [0, 2]} and pages[-1][1].cursor is None

def test_last_page_moves_to_next_url_then_stops():
    f = FakeFetcher(html("sale_p1").replace('<link rel="next"', '<link rel="x"'))
    pages = list(cf.iter_pages(SearchQuery("bengaluru", "buy", "house_villa"), f, None, None))
    assert len(pages) == 2 and f.urls[1] == "https://www.commonfloor.com/bangalore/property/villa-ht/sale"
    assert pages[0][1].cursor == {"page": 1, "next": [1, 1]} and pages[1][1].cursor is None

def test_resume_from_cursor():
    f = FakeFetcher(html("sale_p1"))
    pages = list(cf.iter_pages(SearchQuery("bengaluru", "buy", "flat", depth="quick"), f, (3, {"page": 2, "next": [0, 3]}), None))
    assert [n for n, _ in pages] == [3] and f.urls == ["https://www.commonfloor.com/bangalore/property/apartment-ht/sale?page=3"]

def test_redirect_away_is_empty_not_a_warning():
    f = FakeFetcher(html("rent_p1"), redirect_to="https://www.commonfloor.com/bangalore/property/apartment-ht/rent/2-bhk")
    pages = list(cf.iter_pages(RENT, f, None, "Koramangala"))
    assert len(pages) == 1 and pages[0][1].records == [] and pages[0][1].total == 0 and pages[0][1].cursor is None

def test_respelled_area_slug_with_same_code_is_kept():
    f = FakeFetcher(html("rent_p1"), redirect_to="https://www.commonfloor.com/bangalore/property/apartment-ht/rent/2-bhk/in-kora-mangala-r4e4cf2c2e13bc")
    pages = list(cf.iter_pages(RENT, f, None, "Koramangala"))
    assert len(pages[0][1].records) == 3

def test_unknown_locality_makes_no_request():
    f = FakeFetcher(html("rent_p1"))
    pages = list(cf.iter_pages(RENT, f, None, "Atlantis"))
    assert f.urls == [] and pages[0][1].records == [] and pages[0][1].total == 0

def test_unrecognisable_page_total_none():
    pages = list(cf.iter_pages(BUY, FakeFetcher("<html>changed</html>"), None, None))
    assert pages[0][1].records == [] and pages[0][1].total is None and pages[0][1].cursor is None

def test_search_key():
    assert cf.search_key(RENT, "Koramangala").endswith("|Koramangala") and cf.search_key(BUY, None).endswith("|")
