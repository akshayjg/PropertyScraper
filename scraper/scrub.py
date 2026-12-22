"""Remove personal data (names, phones, emails, links) before anything touches disk."""
import re

_URL = re.compile(r"https?://\S+", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Indian mobiles (+91 / 0 prefix, optional separators) and landlines like 080 2345 6789
_PHONE = re.compile(r"(?:\+?91[\s-]?|\b0)?(?:[6-9]\d{4}[\s-]?\d{5}\b|\d{2,4}[\s-]\d{3,4}[\s-]\d{4}\b)")

_DROP = ("name", "phone", "mobile", "email", "contact", "profile", "oid", "owner", "agent",
         "company", "crisil", "ad_text", "uuid", "taimg")
KEEP_KEYS = {"prjname", "propertytitle", "devname", "psmname", "locseoname", "lmtdname", "ctname",
             "projectsocietylink", "usertype"}


def scrub_text(s):
    if s is None:
        return None
    s = _URL.sub("[removed]", s)
    s = _EMAIL.sub("[removed]", s)
    return _PHONE.sub("[removed]", s)


def _drop(key: str) -> bool:
    k = key.lower()
    return k not in KEEP_KEYS and any(d in k for d in _DROP)


def scrub_json(o):
    if isinstance(o, dict):
        return {k: scrub_json(v) for k, v in o.items() if not _drop(str(k))}
    if isinstance(o, list):
        return [scrub_json(v) for v in o]
    if isinstance(o, str):
        return scrub_text(o)
    return o
