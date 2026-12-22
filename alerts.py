"""Saved searches that run on a schedule and send an alert (Telegram and/or email) with what's new.

The web app calls tick() once a minute. Only one scrape runs at a time, so a due search waits for a free slot.
"""
import json
import logging
import smtplib
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage

import db
from scraper.models import SearchQuery

log = logging.getLogger("alerts")
EVERY = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}
GOOD_DEAL_PCT, MAX_LINES = 15, 8


def _t(iso):
    return datetime.fromisoformat(str(iso))


def is_due(saved, now) -> bool:
    every = EVERY.get(saved.get("schedule"))
    return bool(every) and (not saved.get("last_run") or _t(now) - _t(saved["last_run"]) >= every)


def _money(n):
    if n is None:
        return "price on request"
    if n >= 1e7:
        return f"₹{n / 1e7:.2f} Cr"
    if n >= 1e5:
        return f"₹{n / 1e5:.1f} L"
    return f"₹{n:,}"


def _matches(r, f, sites) -> bool:
    if sites and r["portal"] not in sites:
        return False
    if f.get("property_type") and r["property_type"] != f["property_type"]:
        return False
    if f.get("bhk") and r.get("bhk") not in f["bhk"]:
        return False
    locs = [x.lower() for x in f.get("localities") or []]
    if locs and not any(x in str(r.get("locality") or "").lower() for x in locs):
        return False
    price = r.get("price_inr")
    if f.get("budget_max") is not None and (price is None or price > f["budget_max"]):
        return False
    if f.get("budget_min") is not None and (price is None or price < f["budget_min"]):
        return False
    return r.get("group_id") in (None, f"{r['portal']}/{r['listing_id']}")  # one line per duplicate group


def build_alert(saved, since, rows):
    """Text for new listings, price drops and good deals seen since `since`; None when there's nothing to say."""
    f, mine = saved["filters"], [r for r in rows if _matches(r, saved["filters"], saved.get("sites"))]
    fresh = [r for r in mine if str(r.get("last_seen") or "") >= since]
    new = [r for r in fresh if str(r.get("first_seen") or "") >= since]
    drops = [r for r in fresh if r.get("prev_price") and r.get("price_inr") and r["price_inr"] < r["prev_price"]]
    deals = sorted((r for r in fresh if (r.get("deal_pct") or 0) >= GOOD_DEAL_PCT and r not in new),
                   key=lambda r: -r["deal_pct"])
    if not (new or drops or deals):
        return None
    per = "/mo" if f.get("mode") == "rent" else ""
    line = lambda r, extra="": f"• {_money(r.get('price_inr'))}{per}{extra} · {r.get('title') or ''} · {r.get('locality') or ''}\n  {r['url']}"
    parts = [f"🏠 {saved['name']}"]
    if new:
        parts += [f"\nNew ({len(new)}):"] + [line(r) for r in new[:MAX_LINES]]
    if drops:
        parts += [f"\nPrice dropped ({len(drops)}):"] + [line(r, f" (was {_money(r['prev_price'])})") for r in drops[:MAX_LINES]]
    if deals:
        parts += [f"\nGood deals ({len(deals)}):"] + [line(r, f" · {r['deal_pct']}% below area") for r in deals[:MAX_LINES]]
    return "\n".join(parts)


def _post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def send(settings, text, post=None, smtp=None) -> list[str]:
    """Send to every configured channel; returns the channels used."""
    used = []
    if settings.get("telegram_token") and settings.get("telegram_chat_id"):
        try:
            (post or _post)(f"https://api.telegram.org/bot{settings['telegram_token']}/sendMessage",
                            {"chat_id": settings["telegram_chat_id"], "text": text, "disable_web_page_preview": "true"})
            used.append("telegram")
        except Exception as e:  # one broken channel must not stop the other
            log.warning("telegram alert failed: %s", e)
    if settings.get("smtp_host") and settings.get("email_to"):
        try:
            _send_email(settings, text, smtp)
            used.append("email")
        except Exception as e:
            log.warning("email alert failed: %s", e)
    return used


def _send_email(settings, text, smtp=None):
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "Property alert", settings.get("smtp_user") or settings["email_to"], settings["email_to"]
    msg.set_content(text)
    server = (smtp or smtplib.SMTP_SSL)(settings["smtp_host"], int(settings.get("smtp_port") or 465), timeout=30)
    try:
        if settings.get("smtp_user"):
            server.login(settings["smtp_user"], settings.get("smtp_password") or "")
        server.send_message(msg)
    finally:
        server.quit()


def tick(conn, *, spawn, now, analyse, notify, alive, dead=None) -> None:
    """One scheduler step: send alerts for finished runs, then start at most one due search if nothing is running."""
    dead = dead or (lambda row: row["pid"] is not None and not alive(row["pid"]))
    running = db.running_job(conn)
    if running is not None and dead(running):  # crashed or never started: close it so it can be alerted on
        db.set_job_status(conn, running["id"], "failed")
        running = None
    for s in db.saved_searches(conn):
        if s["last_job_id"] and s["notified_job_id"] != s["last_job_id"]:
            job = conn.execute("SELECT status FROM jobs WHERE id=?", (s["last_job_id"],)).fetchone()
            if job and job["status"] in ("done", "failed"):
                # marked first: a failing channel must never make the same alert repeat every minute
                db.update_saved_search(conn, s["id"], notified_job_id=s["last_job_id"])
                try:
                    text = build_alert(s, s["last_run"], analyse(s["filters"]["city"], s["filters"]["mode"]))
                    if text:
                        notify(text)
                except Exception as e:
                    log.warning("alert for %r failed: %s", s["name"], e)
    if running is not None:
        return
    for s in db.saved_searches(conn):
        if is_due(s, now):
            f = s["filters"]
            q = SearchQuery(f["city"], f["mode"], f["property_type"], tuple(f.get("bhk") or ()),
                            tuple(f.get("localities") or ()), f.get("depth", "standard"), f.get("refresh", "quick"))
            job_id = db.create_job(conn, q, s["sites"])
            db.update_saved_search(conn, s["id"], last_run=now, last_job_id=job_id)
            spawn(job_id)
            return
