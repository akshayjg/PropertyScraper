import json
from scraper.sites import colive as cl
from scraper.models import SearchQuery

RECS = json.load(open("tests/fixtures/colive/search_koramangala.json", encoding="utf-8"))
CITY_HTML = open("tests/fixtures/colive/city_links.html", encoding="utf-8").read()
Q = SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",), depth="quick")

class FakeFetcher:
    def __init__(self, post_body=RECS): self.gets, self.posts, self.post_body = [], [], post_body
    def get(self, url, params=None, headers=None):
        self.gets.append(url)
        class R: text = CITY_HTML; status_code = 200
        return R()
    def post(self, url, json=None, headers=None):
        self.posts.append(json)
        body = self.post_body
        class R: status_code = 200
        R.text = body if isinstance(body, str) else __import__("json").dumps(body)
        return R()

def test_parse_pg_property():
    l = cl.parse(RECS["Data"]["Property"][0], Q)
    assert (l.portal, l.mode, l.property_type) == ("colive", "rent", "pg_room")
    assert l.rent_per_bed == 6000 and l.price_inr == 6000 and l.deposit_inr == 12000 and l.sharing == "triple"
    assert l.title == "Colive 579 Springfield" and l.locality == "Koramangala" and l.furnishing == "Furnished"
    assert l.url == "https://www.colive.com/bangalore/pg-in-koramangala-/colive-579-springfield/colive_ppm_31009"
    assert l.lat and l.lng and l.listed_by_type == "builder"

def test_sharing_mapping_and_discount():
    rec = dict(RECS["Data"]["Property"][1], DiscountedPrice=13000.0)
    l = cl.parse(rec, Q)
    assert l.sharing == "double" and l.rent_per_bed == 13000
    assert cl.parse(dict(rec, RoomType="Solo"), Q).sharing == "single"

def test_contact_fields_never_stored():
    rec = dict(RECS["Data"]["Property"][0], EmailId="someone@x.com", ContactNumber="9845012345")
    blob = json.dumps(cl.parse(rec, Q).__dict__)
    assert "someone@x.com" not in blob and "9845012345" not in blob

def test_iter_pages_finds_area_path_and_posts_once():
    f = FakeFetcher()
    pages = list(cl.iter_pages(Q, f, None, "Koramangala"))
    assert len(pages) == 1 and len(pages[0][1].records) == 3 and pages[0][1].total == 3 and pages[0][1].cursor is None
    assert f.posts[0]["LocationName"] == "bangalore/central/pg-in-koramangala"
    assert f.gets == ["https://www.colive.com/pg-in-bangalore/"]

def test_city_page_fetched_once_per_run():
    f = FakeFetcher()
    list(cl.iter_pages(Q, f, None, "Koramangala")); list(cl.iter_pages(Q, f, None, "HSR Layout"))
    assert len(f.gets) == 1 and len(f.posts) == 2

def test_unknown_area_is_zero_without_post():
    f = FakeFetcher()
    pages = list(cl.iter_pages(SearchQuery("bengaluru", "rent", "pg_room", localities=("Atlantis",)), f, None, "Atlantis"))
    assert pages[0][1].total == 0 and f.posts == []

def test_city_wide_when_no_area():
    f = FakeFetcher()
    list(cl.iter_pages(SearchQuery("bengaluru", "rent", "pg_room"), f, None, None))
    assert f.posts[0]["LocationName"] == "pg-in-bangalore"

def test_unrecognisable_response_total_none():
    pages = list(cl.iter_pages(Q, FakeFetcher(post_body="<html>oops</html>"), None, "Koramangala"))
    assert pages[0][1].records == [] and pages[0][1].total is None

def test_supports():
    assert cl.SUPPORTS == {"rent": ("pg_room",), "buy": ()} and cl.supports_city("bengaluru") and not cl.supports_city("pune")
