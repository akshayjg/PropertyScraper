from scraper.models import SearchQuery, Listing, DEPTH_PAGES

def test_query_key_is_stable_and_order_insensitive():
    a = SearchQuery("bengaluru", "rent", "flat", bhk=(2, 1), localities=("HSR Layout", "Koramangala"))
    b = SearchQuery("bengaluru", "rent", "flat", bhk=(1, 2), localities=("Koramangala", "HSR Layout"))
    assert a.key() == b.key()

def test_depth_pages():
    assert DEPTH_PAGES == {"quick": 3, "standard": 50, "everything": None}

def test_listing_defaults():
    l = Listing(portal="magicbricks", listing_id="1", url="u", mode="buy", city="bengaluru", property_type="flat")
    assert l.amenities == [] and l.price_inr is None
