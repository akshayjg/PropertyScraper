"""Remove personal data (names, phones, emails, links) before anything touches disk."""
import re

_URL = re.compile(r"""https?://[^\s"'<>]+""", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# Indian mobiles (+91 / 0 prefix, optional separators) and landlines like 080 2345 6789
# (?<![\d.]) keeps decimals such as coordinates (12.9381768059) and parts of longer ids intact
_PHONE = re.compile(r"(?<![\d.])(?:\+?91[\s-]?|\b0)?(?:[6-9]\d{4}[\s-]?\d{5}\b|\d{2,4}[\s-]\d{3,4}[\s-]\d{4}\b)(?!\.\d)")

# HTML attributes that carry people (advertiser name, owner id, masked numbers); data-pgname is the property
_ATTR = re.compile(r"""(\s([\w-]*(?:name|owner|adv|mobile|phone|email|contact|masked|claim|uuid)[\w-]*)=)(["'])(.*?)\3""", re.I)
_ATTR_KEEP = {"data-pgname", "itemprop", "data-pglocality"}

_DROP = ("name", "phone", "mobile", "email", "contact", "profile", "oid", "owner", "agent",
         "company", "crisil", "ad_text", "uuid", "taimg")
KEEP_KEYS = {"prjname", "propertytitle", "devname", "psmname", "locseoname", "lmtdname", "ctname",
             "projectsocietylink", "usertype"}


def scrub_text(s):
    if s is None:
        return None
    s = _ATTR.sub(lambda m: m.group(0) if m.group(2).lower() in _ATTR_KEEP else f"{m.group(1)}{m.group(3)}{m.group(3)}", s)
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


def scrub_html(html, person_selectors=()):
    """Remove page parts that hold people (agent name blocks), then scrub_text. For saved debug pages."""
    if person_selectors:
        from selectolax.lexbor import LexborHTMLParser
        tree = LexborHTMLParser(html)
        for sel in person_selectors:
            for node in tree.css(sel):
                node.decompose()
        html = tree.html or ""
    return scrub_text(html)
