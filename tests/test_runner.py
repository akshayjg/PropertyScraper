import types
import db
from scraper import runner
from scraper.models import SearchQuery, Page, Listing
from scraper.fetch import Blocked

def fake_site(pages, name="fake", block_after=None, supports=("flat",)):
    m = types.SimpleNamespace(NAME=name, LABEL=name, BASE_URL="https://f", SUPPORTS={"rent": supports}, NEWEST_FIRST=True)
    m.calls = []
    def iter_pages(q, f, start, locality=None):
        m.calls.append((start, locality))
        first = start[0] if start else 1
        for n in range(first, len(pages) + 1):
            if block_after and n > block_after: raise Blocked("HTTP 429")
            last = n == len(pages)
            yield n, Page(records=pages[n-1], total=sum(map(len, pages)), cursor=None if last else {"p": n}, raw="{}")
    def parse(r, q):
        if r == "bad": raise ValueError("bad record")
        return Listing(portal=name, listing_id=str(r), url="u", mode="rent", city="bengaluru",
                       property_type="flat", price_inr=1000, locality="Koramangala")
    m.iter_pages, m.parse, m.search_key = iter_pages, parse, (lambda q, loc: q.key() + "|" + (loc or ""))
    return m

def setup(tmp_path, site, **qkw):
    p = str(tmp_path / "t.db"); c = db.connect(p)
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat", **qkw), [site.NAME])
    return p, c, j

def run(j, p, tmp_path, site):
    return runner.run_job(j, p, data_dir=str(tmp_path), fetcher_factory=lambda m: None, sites_registry={site.NAME: site})

def health(c, site="fake"):
    return c.execute("select * from site_health where site=?", (site,)).fetchone()

def test_runs_pages_upserts_and_dedups_repeats(tmp_path):
    site = fake_site([[1, 2, 3], [3, 4]])          # listing 3 repeats on page 2
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "ok"}
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 4
    assert len(db.price_history_for(c, "fake", "3")) == 1
    assert health(c)["last_count"] == 4
    assert c.execute("select status from jobs where id=?", (j,)).fetchone()[0] == "done"

def test_one_search_per_locality(tmp_path):
    site = fake_site([[1]])
    p, c, j = setup(tmp_path, site, localities=("Koramangala", "HSR Layout"))
    run(j, p, tmp_path, site)
    assert sorted(loc for _, loc in site.calls) == ["HSR Layout", "Koramangala"]

def test_parse_failure_is_saved_and_skipped(tmp_path):
    site = fake_site([[1, "bad", 2]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 2
    assert any("parse_fail" in f.name for f in (tmp_path / "raw" / "fake").iterdir())

def test_block_stops_site_and_resume_continues_from_cursor(tmp_path):
    site = fake_site([[1], [2], [3]], block_after=1)
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "blocked"}
    assert health(c)["status"] == "blocked" and "429" in health(c)["last_error"]
    assert c.execute("select status from jobs where id=?", (j,)).fetchone()[0] == "failed"
    site2 = fake_site([[1], [2], [3]])
    assert run(j, p, tmp_path, site2) == {"fake": "ok"}
    assert site2.calls[0][0] == (2, {"p": 1})
    assert len(db.price_history_for(c, "fake", "1")) == 1
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 3

def test_finished_search_is_not_refetched_on_resume(tmp_path):
    site = fake_site([[1], [2]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    site2 = fake_site([[1], [2]])
    run(j, p, tmp_path, site2)
    assert site2.calls == []

def test_zero_listings_with_positive_total_warns(tmp_path):
    site = fake_site([["bad"]])
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "zero_results"}
    assert health(c)["status"] == "zero_results"
    assert any("zero_results" in f.name for f in (tmp_path / "raw" / "fake").iterdir())

def test_genuinely_empty_search_is_ok(tmp_path):
    site = fake_site([[]])
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "ok"}

def test_quick_refresh_stops_at_all_seen_page(tmp_path):
    site = fake_site([[1, 2], [3], [4]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    site2 = fake_site([[5, 1], [2, 3], [4]])     # page 2 is all known -> stop there
    p2c = db.connect(p)
    j2 = db.create_job(p2c, SearchQuery("bengaluru", "rent", "flat", refresh="quick"), ["fake"])
    run(j2, p, tmp_path, site2)
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 5
    assert c.execute("select max(page) from job_progress where job_id=?", (j2,)).fetchone()[0] == 2

def test_unsupported_type_is_skipped(tmp_path):
    site = fake_site([[1]], supports=("house_villa",))
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "skipped_unsupported"}
    assert site.calls == []

def test_unexpected_error_is_recorded(tmp_path):
    site = fake_site([[1]])
    def boom(q, f, start, locality=None):
        raise RuntimeError("network down"); yield
    site.iter_pages = boom
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "error"}
    assert "network down" in health(c)["last_error"]

def test_robots_disallow_is_reported_as_skipped(tmp_path):
    from scraper.fetch import RobotsDisallowed
    site = fake_site([[1]])
    def disallowed(q, f, start, locality=None):
        raise RobotsDisallowed("robots: /search"); yield
    site.iter_pages = disallowed
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "skipped_robots"}
    assert health(c)["status"] == "skipped_robots"

def test_one_broken_locality_is_reported(tmp_path):
    site = fake_site([[1]])
    orig = site.iter_pages
    def iter_pages(q, f, start, locality=None):
        if locality == "HSR Layout":
            yield 1, Page(records=["bad"], total=5, cursor=None, raw="{}")
            return
        yield from orig(q, f, start, locality)
    site.iter_pages = iter_pages
    p, c, j = setup(tmp_path, site, localities=("Koramangala", "HSR Layout"))
    assert run(j, p, tmp_path, site) == {"fake": "zero_results"}

def test_quick_refresh_stop_is_final_on_resume(tmp_path):
    site = fake_site([[1, 2], [3], [4]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    j2 = db.create_job(c, SearchQuery("bengaluru", "rent", "flat", refresh="quick"), ["fake"])
    run(j2, p, tmp_path, fake_site([[1, 2], [3], [4]]))      # page 1 all known -> stops
    site3 = fake_site([[1, 2], [3], [4]])
    run(j2, p, tmp_path, site3)                               # resuming the same job fetches nothing more
    assert site3.calls == []

def test_resumed_job_counts_all_listings_of_the_job(tmp_path):
    site = fake_site([[1], [2], [3]], block_after=1)
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    run(j, p, tmp_path, fake_site([[1], [2], [3]]))
    assert health(c)["last_count"] == 3

def test_site_default_localities_used_when_none_chosen(tmp_path):
    site = fake_site([[1]])
    site.default_localities = lambda q: ("Koramangala", "HSR Layout") if q.depth == "everything" else ()
    p, c, j = setup(tmp_path, site, depth="everything")
    run(j, p, tmp_path, site)
    assert sorted(loc for _, loc in site.calls) == ["HSR Layout", "Koramangala"]
    site2 = fake_site([[1]]); site2.default_localities = site.default_localities
    p2, c2, j2 = setup(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, site2)
    run(j2, p2, tmp_path, site2)
    assert [loc for _, loc in site2.calls] == [None]

def test_site_not_configured_for_city_is_skipped(tmp_path):
    site = fake_site([[1]])
    site.supports_city = lambda city: False
    p, c, j = setup(tmp_path, site)
    assert run(j, p, tmp_path, site) == {"fake": "skipped_unsupported"} and site.calls == []


def test_quick_refresh_keeps_going_on_sites_not_sorted_newest_first(tmp_path):
    site = fake_site([[1, 2], [3], [4]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    site2 = fake_site([[1, 2], [3], [5]]); site2.NEWEST_FIRST = False
    j2 = db.create_job(c, SearchQuery("bengaluru", "rent", "flat", refresh="quick"), ["fake"])
    run(j2, p, tmp_path, site2)
    assert len(db.query_listings(c, city="bengaluru", mode="rent")) == 5

def test_one_empty_page_does_not_end_the_walk_but_three_do(tmp_path):
    site = fake_site([[1], ["bad"], [2], ["bad"], ["bad"], ["bad"], [3]])
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    ids = sorted(r["listing_id"] for r in db.query_listings(c, city="bengaluru", mode="rent"))
    assert ids == ["1", "2"]

def test_repeating_pages_stop_instead_of_looping(tmp_path):
    site = fake_site([[1, 2]] * 50)
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    assert c.execute("select max(page) from job_progress where job_id=?", (j,)).fetchone()[0] == 2

def test_debug_dumps_drop_person_blocks(tmp_path):
    site = fake_site([["bad"]])
    site.PERSON_SELECTORS = (".agent",)
    orig = site.iter_pages
    def iter_pages(q, f, start, locality=None):
        for n, page in orig(q, f, start, locality):
            page.raw = '<html><body><div class="agent">Ravi Kumar</div><p>listing</p></body></html>'
            yield n, page
    site.iter_pages = iter_pages
    p, c, j = setup(tmp_path, site)
    run(j, p, tmp_path, site)
    dumps = [f.read_text(encoding="utf-8") for f in (tmp_path / "raw" / "fake").iterdir() if "zero_results" in f.name]
    assert dumps and all("Ravi Kumar" not in d and "listing" in d for d in dumps)
