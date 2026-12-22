import re
from scraper.sites import magicbricks as mb
from scraper.models import SearchQuery

HTML = open("tests/fixtures/magicbricks/pg_p1.html", encoding="utf-8").read()
Q = SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",))

class FakeFetcher:
    def __init__(self, html): self.html, self.urls = html, []
    def get(self, url, params=None, headers=None):
        self.urls.append(url)
        h = self.html
        class R: text = h; status_code = 200
        return R()

def cards():
    return list(mb.iter_pages(Q, FakeFetcher(HTML), None, "Koramangala"))[0][1].records

def test_pg_iter_pages_parses_cards_and_url():
    f = FakeFetcher(HTML)
    pages = list(mb.iter_pages(SearchQuery("bengaluru", "rent", "pg_room", depth="quick"), f, None, "Koramangala"))
    assert [n for n, _ in pages] == [1, 2, 3] and len(pages[0][1].records) == 3
    assert f.urls[0] == "https://www.magicbricks.com/pg-in-koramangala-bangalore-pppfr"
    assert f.urls[1] == "https://www.magicbricks.com/pg-in-koramangala-bangalore-pppfr/page-2"

def test_pg_city_wide_url_and_last_page_from_pagination():
    f = FakeFetcher(HTML)
    pages = list(mb.iter_pages(SearchQuery("bengaluru", "rent", "pg_room", depth="everything"), f, None, None))
    assert f.urls[0] == "https://www.magicbricks.com/pg-in-bangalore-pppfr"
    assert len(pages) == 6 and pages[-1][1].cursor is None

def test_parse_pg_card():
    l = mb.parse(cards()[1], Q)
    assert l.property_type == "pg_room" and l.mode == "rent" and l.bhk is None
    assert l.rent_per_bed == 9648 and l.price_inr == 9648 and l.sharing == "triple"
    assert l.gender == "any" and l.food_included is True and l.locality == "Koramangala"
    assert l.listing_id == "pg-482519" and l.url.startswith("https://www.magicbricks.com/propertyDetail/")
    assert "Twin Sharing" in l.description and l.title.startswith("Zolo Raptor")

def test_pg_card_without_price_is_none():
    c = re.sub(r'data-(avail|minprice|pgrent)="[^"]*"', "", cards()[0])
    l = mb.parse(c, Q)
    assert l.rent_per_bed is None and l.price_inr is None

def test_pg_gender_mapping():
    c = cards()[0].replace('data-pgfor="Girls &amp; Boys"', 'data-pgfor="Girls"')
    assert mb.parse(c, Q).gender == "female"

def test_pg_page_without_cards_or_no_results_text_is_unknown_total():
    pages = list(mb.iter_pages(Q, FakeFetcher("<html><body>changed layout</body></html>"), None, "Koramangala"))
    assert len(pages) == 1 and pages[0][1].records == [] and pages[0][1].total is None

def test_pg_lazy_photo_uses_data_src():
    c = re.sub(r'<img class="m-photo__img[^>]*>', '<img class="m-photo__img swiper-lazy" data-src="https://img.staticmb.com/p.jpg">', cards()[0], count=1)
    c = re.sub(r'(<img class="m-photo__img swiper-lazy" data-src="https://img.staticmb.com/p.jpg">)', r'\1', c)
    assert mb.parse(c, Q).image_url == "https://img.staticmb.com/p.jpg"
