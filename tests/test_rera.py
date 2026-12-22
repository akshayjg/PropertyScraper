import pytest

from scraper import rera
from scraper.fetch import Blocked, Fetcher


def html(n): return open(f"tests/fixtures/rera/{n}.html", encoding="utf-8").read()


class FakeSession:
    def __init__(self, *bodies, status=200): self.bodies, self.status, self.posts = list(bodies), status, []
    def post(self, url, data=None, timeout=None):
        self.posts.append((url, data))
        body, status = self.bodies.pop(0), self.status
        class R: text = body; status_code = status
        return R()


def fetcher(session, tmp_path, sleeps=None):
    return Fetcher("rera", rera.BASE_URL, data_dir=str(tmp_path), session=session, robots_text="",
                   sleep=(sleeps.append if sleeps is not None else lambda s: None))


def test_parse_results_real_row():
    rows = rera.parse_results(html("search_result"))
    assert len(rows) == 3
    assert rows[0] == {"registration_no": "PRM/KA/RERA/1250/303/PR/181226/009192", "project_name": "Embassy Glade",
                       "promoter": "ATHENA INFRASTRUCTURE LIMITED", "district": "Bengaluru Rural",
                       "status": "APPROVED", "proposed_completion": "2029-12-31"}


def test_individual_promoter_is_never_kept():
    assert rera.parse_results(html("search_result"))[1]["promoter"] is None


def test_unregistered_row_has_no_number_or_date():
    r = rera.parse_results(html("search_result"))[2]
    assert r["registration_no"] is None and r["proposed_completion"] is None and r["status"] == "UNDER PROCESS"


def test_no_table_means_no_rows():
    assert rera.parse_results(html("no_result")) == []


def test_project_names_unescapes():
    assert "D'Souza Court (synthetic)" in rera.project_names(html("no_result"))


def test_lookup_exact_hit_is_one_request(tmp_path):
    s = FakeSession(html("search_result"))
    rows = rera.lookup_project("  Embassy   Glade ", fetcher(s, tmp_path))
    assert len(rows) == 3 and len(s.posts) == 1
    assert s.posts[0] == (rera.SEARCH_URL, dict(rera.FORM, project="Embassy Glade"))


def test_lookup_falls_back_to_listed_names(tmp_path):
    s = FakeSession(html("no_result"), html("search_result"), html("search_result"))
    rows = rera.lookup_project("prestige lake", fetcher(s, tmp_path))
    assert [d["project"] for _, d in s.posts] == ["prestige lake", "Prestige Lakeside Habitat", "PRESTIGE LAKE RIDGE PHASE 1"]
    assert len(rows) == 6


def test_lookup_caps_follow_up_searches(tmp_path, monkeypatch):
    monkeypatch.setattr(rera, "MAX_NAMES", 1)
    s = FakeSession(html("no_result"), html("search_result"))
    rera.lookup_project("e", fetcher(s, tmp_path))
    assert len(s.posts) == 2


def test_lookup_empty_name_makes_no_request(tmp_path):
    s = FakeSession()
    assert rera.lookup_project("  ", fetcher(s, tmp_path)) == [] and s.posts == []


def test_posts_are_paced(tmp_path):
    sleeps = []
    s = FakeSession(html("no_result"), html("no_result"))
    f = fetcher(s, tmp_path, sleeps)
    rera._search(f, "a"); rera._search(f, "b")
    assert sleeps and 0 < sleeps[-1] <= 8


def test_captcha_stops(tmp_path):
    with pytest.raises(Blocked):
        rera._search(fetcher(FakeSession('<div class="g-recaptcha"></div>'), tmp_path), "x")


def test_server_error_follows_the_fetcher_retry_policy(tmp_path):
    s = FakeSession("oops", "oops", "oops", status=500)
    with pytest.raises(RuntimeError):
        rera._search(fetcher(s, tmp_path), "x")
    assert len(s.posts) == 3      # same as every site: two retries on a 5xx, then give up
