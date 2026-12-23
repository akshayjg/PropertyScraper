"""Full-size photos: what each site gives, the one extra listing-page request, downloads, and what the page gets."""
import json
import threading
import types

from fastapi.testclient import TestClient

import db
from app.main import create_app
from scraper import photos, runner
from scraper.fetch import Blocked, RobotsDisallowed
from scraper.models import Listing, Page, SearchQuery
from scraper.sites import colive, commonfloor, magicbricks, nobroker, realestateindia, squareyards

SY = "https://img.squareyards.com/secondaryPortal/optImages/"


def page(path):
    text = open(path, encoding="utf-8").read()
    return types.SimpleNamespace(get=lambda url, **kw: types.SimpleNamespace(text=text))


# ---------- what each site gives ----------

def test_magicbricks_takes_every_photo_from_allimgpath():
    rec = json.load(open("tests/fixtures/magicbricks/rent_koramangala_p1.json", encoding="utf-8"))["resultList"][0]
    rec["allImgPath"] = ["https://img.staticmb.com/a_470_1080.jpg", "[removed]", "https://img.staticmb.com/b_470_1080.jpg"]
    l = magicbricks.parse(rec, SearchQuery("bengaluru", "rent", "flat"))
    assert l.image_urls == ["https://img.staticmb.com/a_470_1080.jpg", "https://img.staticmb.com/b_470_1080.jpg"]


def test_nobroker_builds_original_photo_links():
    rec = {"photos": [{"imagesMap": {"thumbnail": "8aa9_1_2_thumbnail.jpg", "original": "8aa9_1_3_original.jpg"}},
                      {"imagesMap": {"large": "8aa9_4_5_large.jpg"}},
                      {"imagesMap": {"original": "../../evil.jpg?x"}}, {}]}
    assert nobroker._photos(rec) == ["https://assets.nobroker.in/images/8aa9/8aa9_1_3_original.jpg",
                                     "https://assets.nobroker.in/images/8aa9/8aa9_4_5_large.jpg"]


def test_nobroker_fixture_photos_are_read():
    t = open("tests/fixtures/nobroker/sale_appstate.html", encoding="utf-8").read()
    i = t.index('"photos": [{')
    urls = nobroker._photos({"photos": json.loads(t[i + 10: t.index("]", i) + 1])})
    assert urls and all(u.startswith("https://assets.nobroker.in/images/") and u.endswith("_original.jpg") for u in urls)


def test_colive_takes_images_in_sort_order():
    rec = json.load(open("tests/fixtures/colive/search_koramangala.json", encoding="utf-8"))["Data"]["Property"][0]
    rec["Images"] = [{"SortOrder": 2, "Image": "https://www.colive.com/b.png"}, {"SortOrder": 1, "Image": "https://www.colive.com/a.png"},
                     {"SortOrder": 3, "Image": None}]
    l = colive.parse(rec, SearchQuery("bengaluru", "rent", "pg_room", localities=("Koramangala",)))
    assert l.image_urls == ["https://www.colive.com/a.png", "https://www.colive.com/b.png"]


def test_commonfloor_asks_its_resizer_for_the_listing_page_size():
    card = commonfloor.extract(open("tests/fixtures/commonfloor/sale_p1.html", encoding="utf-8").read())[0][0]
    assert 'src="[removed]"' in card
    for src, want in (("https://teja12.kuikr.com/is/p/c/200x200/public/x/a.jpg", ["https://teja12.kuikr.com/is/p/c/655x525/public/x/a.jpg"]),
                      ("https://teja12.kuikr.com/is/a/c/200x200/public/apt_map_images/B/m.jpg", [])):  # map tile, not a photo
        l = commonfloor.parse(card.replace('src="[removed]"', f'src="{src}"', 1), SearchQuery("bengaluru", "buy", "flat"))
        assert l.image_urls == want


def test_search_cards_leave_listing_page_sites_unlooked():
    sy = squareyards.parse(squareyards.extract(open("tests/fixtures/squareyards/sale_p1.html", encoding="utf-8").read())[0][0],
                           SearchQuery("bengaluru", "buy", "flat"))
    assert sy.image_urls is None


def test_squareyards_listing_page_photos_skip_reviews_and_other_cards():
    urls = squareyards.detail_photos(types.SimpleNamespace(url="u"), page("tests/fixtures/squareyards/detail_photos.html"))
    assert urls[0] == SY + "IN_639313779908686833-271126120630868.jpg"  # the listing's own cover, once, without ?aio=
    assert len(urls) == len(set(urls)) == 11 and all("?" not in u for u in urls)
    assert all("reviewrating" not in u and "localityimage" not in u and "IN_639258451269659286" not in u for u in urls)
    assert any("floor-plans" in u for u in urls)


def test_realestateindia_listing_page_full_size_links():
    urls = realestateindia.detail_photos(types.SimpleNamespace(url="u"), page("tests/fixtures/realestateindia/detail_photos.html"))
    assert urls == ["https://dynamic.realestateindia.com/prop_images/1619894/1008896_1.jpg"]


# ---------- runner: one listing-page request per listing, ever ----------

def _site(detail):
    m = types.SimpleNamespace(NAME="fake", LABEL="fake", BASE_URL="https://f", SUPPORTS={"rent": ("flat",)}, calls=[])
    m.search_key = lambda q, loc: "k"
    m.iter_pages = lambda q, f, start, locality=None: iter([(1, Page(records=[1, 2], total=2, cursor=None, raw="{}"))])
    m.parse = lambda r, q: Listing(portal="fake", listing_id=str(r), url=f"https://f/{r}", mode="rent", city="bengaluru",
                                   property_type="flat", image_urls=None)

    def detail_photos(l, f):
        m.calls.append(l.listing_id)
        return detail(l)
    m.detail_photos = detail_photos
    return m


def _run(tmp_path, site):
    p = str(tmp_path / "t.db")
    c = db.connect(p)
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), [site.NAME])
    return runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={site.NAME: site}), c


def test_listing_page_read_once_then_reused(tmp_path):
    site = _site(lambda l: [f"https://img/{l.listing_id}.jpg"])
    _run(tmp_path, site)
    _, c = _run(tmp_path, site)  # a second scrape of the same listings asks for no listing pages
    assert site.calls == ["1", "2"]
    assert db.stored_image_urls(c, "fake", "1") == ["https://img/1.jpg"]


def test_listing_page_failure_is_retried_next_scrape(tmp_path):
    site = _site(lambda l: 1 / 0)
    _, c = _run(tmp_path, site)
    assert db.stored_image_urls(c, "fake", "1") is None and len(db.query_listings(c, city="bengaluru", mode="rent")) == 2
    _run(tmp_path, site)
    assert site.calls == ["1", "2", "1", "2"]


def test_robots_on_listing_pages_stops_asking_but_scrape_goes_on(tmp_path):
    site = _site(lambda l: (_ for _ in ()).throw(RobotsDisallowed("robots: /x")))
    res, c = _run(tmp_path, site)
    assert res == {"fake": "ok"} and site.calls == ["1"]


def test_robots_stop_keeps_photos_already_stored(tmp_path):
    _run(tmp_path, _site(lambda l: [f"https://img/{l.listing_id}.jpg"]))
    site = _site(lambda l: (_ for _ in ()).throw(RobotsDisallowed("robots: /x")))
    site.parse = (lambda parse: lambda r, q: parse(3 if r == 1 else r, q))(site.parse)  # a new listing first, then a known one
    _, c = _run(tmp_path, site)
    assert site.calls == ["3"] and db.stored_image_urls(c, "fake", "2") == ["https://img/2.jpg"]


def test_block_on_listing_page_stops_the_site(tmp_path):
    site = _site(lambda l: (_ for _ in ()).throw(Blocked("HTTP 403 / captcha")))
    assert _run(tmp_path, site)[0] == {"fake": "blocked"}


# ---------- downloads ----------

class FakeHosts(photos.Hosts):
    def __init__(self, data_dir, answers):
        super().__init__(data_dir, make=lambda host, base: None)
        self.answers, self.asked = answers, []

    def get(self, url):
        self.asked.append(url)
        a = self.answers[url]
        if isinstance(a, Exception):
            raise a
        status, ctype, body = a
        return types.SimpleNamespace(status_code=status, headers={"content-type": ctype}, content=body)


def test_folder_keeps_ids_inside_photos():
    assert photos.folder("d", "nobroker", "../../x/y") .as_posix() == "d/photos/nobroker/______x_y"


def test_download_keeps_images_only_and_numbers_them(tmp_path):
    hosts = FakeHosts(tmp_path, {"https://a/1": (200, "image/jpeg; q=1", b"j"), "https://a/2": (404, "text/html", b""),
                                 "https://a/3": (200, "text/html", b"<html>"), "https://a/4": (200, "image/avif", b"v"),
                                 "https://a/5": RuntimeError("network")})
    files = photos.download([f"https://a/{i}" for i in range(1, 6)] + ["javascript:x"], tmp_path / "p", hosts)
    assert files == ["01.jpg", "04.avif"] and (tmp_path / "p" / "01.jpg").read_bytes() == b"j"


def test_download_blocked_server_is_left_alone_and_retried_later(tmp_path):
    hosts = FakeHosts(tmp_path, {"https://a/1": Blocked("HTTP 403 / captcha"), "https://a/2": (200, "image/png", b"p")})
    assert photos.download(["https://a/1", "https://a/2"], tmp_path / "p", hosts) is None  # nothing saved: try again
    assert hosts.asked == ["https://a/1"] and hosts.blocked == {"a"}


def test_download_caps_photos_per_listing(tmp_path):
    urls = [f"https://a/{i}" for i in range(30)]
    hosts = FakeHosts(tmp_path, {u: (200, "image/webp", b"w") for u in urls})
    assert len(photos.download(urls, tmp_path / "p", hosts)) == photos.MAX_PHOTOS


def _listing(i, urls, last_seen):
    return Listing(portal="nobroker", listing_id=str(i), url="u", mode="rent", city="bengaluru", property_type="flat",
                   image_urls=urls), last_seen


def test_loop_downloads_starred_first_and_records_files(tmp_path):
    p = str(tmp_path / "t.db")
    c = db.connect(p)
    for l, seen in (_listing(1, ["https://a/1"], "2026-01-02"), _listing(2, ["https://a/2"], "2026-01-01"),
                    _listing(3, [], "2026-01-03"), _listing(4, None, "2026-01-03")):
        db.upsert_listing(c, l, seen)
    c.execute("INSERT INTO shortlist VALUES ('nobroker','2',1,NULL,NULL,'t')")
    c.commit()
    assert [i for i, _ in db.photos_pending(c, "nobroker")] == ["2", "1"]
    stop = threading.Event()
    hosts = FakeHosts(tmp_path, {"https://a/1": (200, "image/jpeg", b"1"), "https://a/2": (200, "image/jpeg", b"2")})
    orig = photos.disk_full
    photos.disk_full = lambda d: False
    try:
        t = threading.Thread(target=photos.download_loop, args=(p, str(tmp_path), "nobroker", stop, hosts, 0.05))
        t.start()
        for _ in range(100):
            if not db.photos_pending(c, "nobroker"):
                break
            stop.wait(0.05)
        stop.set()
        t.join(5)
    finally:
        photos.disk_full = orig
    assert hosts.asked == ["https://a/2", "https://a/1"]
    assert (tmp_path / "photos" / "nobroker" / "2" / "01.jpg").read_bytes() == b"2"


# ---------- what the page gets ----------

def test_page_gets_local_copies_else_site_links(tmp_path):
    p = str(tmp_path / "t.db")
    conn = db.connect(p)
    for i in (1, 2):
        db.upsert_listing(conn, Listing(portal="nobroker", listing_id=str(i), url="u", mode="rent", city="bengaluru",
                                        property_type="flat", image_urls=[f"https://a/{i}.jpg"]), "t")
    d = photos.folder(tmp_path, "nobroker", "1")
    d.mkdir(parents=True)
    (d / "01.jpg").write_bytes(b"jpg")
    db.save_photos(conn, "nobroker", "1", ["01.jpg"])
    c = TestClient(create_app(p, spawn=lambda j, d: None), base_url="http://127.0.0.1")
    rows = {r["listing_id"]: r for r in c.get("/api/listings", params={"city": "bengaluru", "mode": "rent"}).json()}
    assert rows["1"]["photos"] == ["/photos/nobroker/1/01.jpg"] and rows["2"]["photos"] == ["https://a/2.jpg"]
    assert c.get("/api/listings/nobroker/1").json()["photos"] == ["/photos/nobroker/1/01.jpg"]
    assert c.get("/photos/nobroker/1/01.jpg").content == b"jpg"
    assert c.get("/photos/../t.db").status_code == 404
    assert "https://a/2.jpg" in c.get("/api/listings.csv", params={"city": "bengaluru", "mode": "rent"}).text
