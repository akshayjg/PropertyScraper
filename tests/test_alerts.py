import alerts, db
from scraper.models import Listing

NOW = "2026-12-22T09:00:00+00:00"

def S(**kw):
    base = dict(id=1, name="1BHK Kora", schedule="daily", last_run=None, last_job_id=None, notified_job_id=None,
                filters={"city": "bengaluru", "mode": "rent", "property_type": "flat", "bhk": [1], "localities": ["Koramangala"],
                         "depth": "quick", "refresh": "quick", "budget_max": 40000}, sites=["magicbricks"])
    base.update(kw); return base

def test_due_searches():
    assert alerts.is_due(S(), NOW)
    assert not alerts.is_due(S(last_run="2026-12-21T12:00:00+00:00"), NOW)
    assert alerts.is_due(S(last_run="2026-12-21T08:00:00+00:00"), NOW)
    assert not alerts.is_due(S(schedule="weekly", last_run="2026-12-18T09:00:00+00:00"), NOW)
    assert not alerts.is_due(S(schedule="off"), NOW)

def row(i, **kw):
    r = dict(portal="magicbricks", listing_id=str(i), url=f"https://x/{i}", mode="rent", city="bengaluru", property_type="flat",
             bhk=1, locality="Koramangala", price_inr=30000, prev_price=None, first_seen="2026-12-01T00:00:00+00:00",
             last_seen="2026-12-22T08:30:00+00:00", deal_pct=None, title=f"Flat {i}", group_id=f"magicbricks/{i}")
    r.update(kw); return r

def test_build_alert_new_drops_deals_within_filters():
    rows = [row(1, first_seen="2026-12-22T08:10:00+00:00"),                    # new
            row(2, prev_price=35000, price_inr=31000),                         # price drop
            row(3, deal_pct=22),                                               # good deal
            row(4, first_seen="2026-12-22T08:10:00+00:00", price_inr=90000),   # over budget -> ignored
            row(5, first_seen="2026-12-22T08:10:00+00:00", locality="Whitefield")]  # other area -> ignored
    text = alerts.build_alert(S(), "2026-12-22T08:00:00+00:00", rows)
    assert "1BHK Kora" in text and "Flat 1" in text and "Flat 2" in text and "Flat 3" in text
    assert "Flat 4" not in text and "Flat 5" not in text and "https://x/1" in text

def test_build_alert_nothing_new_is_none():
    assert alerts.build_alert(S(), "2026-12-22T08:00:00+00:00", [row(9)]) is None

def test_send_uses_configured_channels():
    sent = []
    alerts.send({"telegram_token": "T", "telegram_chat_id": "C"}, "hi", post=lambda url, data: sent.append((url, data)))
    assert sent[0][0] == "https://api.telegram.org/botT/sendMessage" and sent[0][1]["chat_id"] == "C"
    assert alerts.send({}, "hi", post=lambda *a: sent.append(a)) == [] and len(sent) == 1

def test_tick_starts_due_search_when_idle_and_notifies_once(tmp_path):
    p = str(tmp_path / "t.db"); c = db.connect(p)
    sid = db.save_search(c, "1BHK Kora", S()["filters"], ["magicbricks"], "daily")
    spawned, sent = [], []
    tick = lambda: alerts.tick(c, spawn=lambda j: spawned.append(j), now=NOW, analyse=lambda city, mode: [
        row(1, first_seen="2026-12-22T09:30:00+00:00", last_seen="2026-12-22T09:30:00+00:00")], notify=sent.append,
        alive=lambda pid: False)
    tick()
    assert len(spawned) == 1
    job = spawned[0]
    tick()                                   # job still queued (no pid yet) -> nothing new
    assert len(spawned) == 1 and sent == []
    db.set_job_status(c, job, "done")
    tick(); tick()
    assert len(sent) == 1 and "Flat 1" in sent[0]

def test_tick_does_not_start_while_another_job_runs(tmp_path):
    import os
    p = str(tmp_path / "t.db"); c = db.connect(p)
    db.save_search(c, "x", S()["filters"], ["magicbricks"], "daily")
    from scraper.models import SearchQuery
    j = db.create_job(c, SearchQuery("bengaluru", "rent", "flat"), ["magicbricks"])
    db.set_job_status(c, j, "running", pid=os.getpid())
    spawned = []
    alerts.tick(c, spawn=spawned.append, now=NOW, analyse=lambda *a: [], notify=lambda t: None, alive=lambda pid: True)
    assert spawned == []
