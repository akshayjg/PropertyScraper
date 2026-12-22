import os, time
import pytest
from scraper.fetch import Fetcher, Blocked, classify_response, purge_old_raw, save_raw

class FakeResp:
    def __init__(self, status, text): self.status_code, self.text = status, text
class FakeSession:
    def __init__(self, resps): self.resps, self.calls = list(resps), []
    def get(self, url, **kw): self.calls.append(url); return self.resps.pop(0)

def test_classify():
    assert classify_response(403, "") == "blocked"
    assert classify_response(429, "") == "blocked"
    assert classify_response(200, '<div class="g-recaptcha">') == "blocked"
    assert classify_response(503, "<title>Just a moment...</title>") == "challenge"
    assert classify_response(200, '{"resultList": []}') == "ok"

def test_delay_between_requests_and_robots(tmp_path):
    slept = []
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=slept.append,
                session=FakeSession([FakeResp(200, "{}"), FakeResp(200, "{}")]),
                robots_text="User-agent: *\nDisallow: /*proptype=\n")
    f.get("https://x.com/a"); f.get("https://x.com/b")
    assert len(slept) == 1 and 3.0 <= slept[0] <= 8.0
    with pytest.raises(Blocked):
        f.get("https://x.com/s?proptype=1")

def test_robots_checks_params_too(tmp_path):
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda s: None,
                session=FakeSession([]), robots_text="User-agent: *\nDisallow: /*proptype=\n")
    with pytest.raises(Blocked):
        f.get("https://x.com/s", params={"proptype": "1"})

def test_block_saves_scrubbed_raw_and_raises(tmp_path):
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda s: None,
                session=FakeSession([FakeResp(429, "slow down, call 9845012345")]), robots_text="")
    with pytest.raises(Blocked):
        f.get("https://x.com/a")
    files = list((tmp_path / "raw" / "mb").iterdir())
    assert len(files) == 1 and "9845012345" not in files[0].read_text(encoding="utf-8")

def test_server_error_retries_then_succeeds(tmp_path):
    s = FakeSession([FakeResp(502, ""), FakeResp(200, "{}")])
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda x: None, session=s, robots_text="")
    assert f.get("https://x.com/a").status_code == 200 and len(s.calls) == 2

def test_purge_old_raw(tmp_path):
    p = save_raw(str(tmp_path), "mb", "x", {"a": 1})
    keep = save_raw(str(tmp_path), "mb", "y", {"a": 2})
    old = time.time() - 15 * 86400
    os.utime(p, (old, old))
    assert purge_old_raw(str(tmp_path), days=14) == 1 and keep.exists()

def test_blocked_robots_fetch_stops_the_site(tmp_path):
    s = FakeSession([FakeResp(429, "too many")])
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda x: None, session=s)
    with pytest.raises(Blocked):
        f.get("https://x.com/a")
    assert s.calls == ["https://x.com/robots.txt"]

def test_robots_server_error_means_disallow_all(tmp_path):
    from scraper.fetch import RobotsDisallowed
    s = FakeSession([FakeResp(503, "down")])
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda x: None, session=s)
    with pytest.raises(RobotsDisallowed):
        f.get("https://x.com/a")
    assert s.calls == ["https://x.com/robots.txt"]

def test_robots_404_means_allow_all(tmp_path):
    s = FakeSession([FakeResp(404, "nope"), FakeResp(200, "{}")])
    f = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda x: None, session=s)
    assert f.get("https://x.com/a").status_code == 200

def test_block_pages_with_other_status_codes_are_blocked():
    assert classify_response(406, "<title>Security Alert</title> Request Blocked") == "blocked"
    assert classify_response(401, "") == "blocked"
    assert classify_response(451, "") == "blocked"
    assert classify_response(200, "<h1>Request Blocked</h1> Our security system detected suspicious activity") == "blocked"
    assert classify_response(404, "not found") == "ok"

def test_first_request_waits_for_previous_job_to_same_site(tmp_path):
    a = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=lambda s: None,
                session=FakeSession([FakeResp(200, "{}")]), robots_text="")
    a.get("https://x.com/a")
    slept = []
    b = Fetcher("mb", "https://x.com", data_dir=str(tmp_path), sleep=slept.append,
                session=FakeSession([FakeResp(200, "{}")]), robots_text="")
    b.get("https://x.com/b")                     # a new job right after: must still be paced
    assert len(slept) == 1 and slept[0] > 2.5
    other = Fetcher("nb", "https://y.com", data_dir=str(tmp_path), sleep=slept.append,
                    session=FakeSession([FakeResp(200, "{}")]), robots_text="")
    other.get("https://y.com/a")                 # a different site isn't delayed
    assert len(slept) == 1

def test_waf_rejection_page_with_404_is_blocked():
    body = "<html><head><title>Request Rejected</title></head><body>The requested URL was rejected. Please consult with your administrator.<br><br>Your support ID is: 123</body></html>"
    assert classify_response(404, body) == "blocked"

def test_akamai_interactive_challenge_is_blocked():
    body = '<html><body><div id="sec-if-cpt-container"></div>Powered and protected by Akamai<img src="/akam/13/pixel_1"></body></html>'
    assert classify_response(200, body) == "blocked"

class FakePostSession(FakeSession):
    def post(self, url, **kw): self.calls.append(("POST", url, kw.get("json"))); return self.resps.pop(0)

def test_post_is_paced_robots_checked_and_block_detected(tmp_path):
    slept = []
    s = FakePostSession([FakeResp(200, "{}"), FakeResp(200, '{"Data": {}}'), FakeResp(429, "slow")])
    f = Fetcher("cl", "https://x.com", data_dir=str(tmp_path), sleep=slept.append, session=s,
                robots_text="User-agent: *\nDisallow: /private\n")
    f.get("https://x.com/a")
    assert f.post("https://x.com/api/search", json={"LocationName": "/b"}).text == '{"Data": {}}'
    assert len(slept) == 1 and s.calls[-1] == ("POST", "https://x.com/api/search", {"LocationName": "/b"})
    with pytest.raises(Blocked):
        f.post("https://x.com/private/x", json={})
    with pytest.raises(Blocked):
        f.post("https://x.com/api/search", json={})

def test_post_with_form_data(tmp_path):
    class S(FakeSession):
        def post(self, url, data=None, timeout=None): self.calls.append(("POST", url, data)); return self.resps.pop(0)
    s = S([FakeResp(200, "ok")])
    f = Fetcher("r", "https://x.com", data_dir=str(tmp_path), sleep=lambda x: None, session=s, robots_text="")
    assert f.post("https://x.com/search", data={"q": "a"}).text == "ok" and s.calls[0] == ("POST", "https://x.com/search", {"q": "a"})
