"""Square Yards adapter. Reads the public listing pages (server-rendered HTML cards, `?page=N` paging).

robots.txt forbids the search app and APIs (/resale/search*, /rental/search*, /search?*, /sysearch-app*), so only
the SEO listing pages are used. Everything that breaks when the site changes is in the mapping block.
See docs/sites/squareyards.md.
"""
import re
from datetime import datetime, timezone
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser

from scraper.cities import CITIES
from scraper.models import DEPTH_PAGES, Listing, Page, SearchQuery

NAME = "squareyards"
PERSON_SELECTORS = (".listing-footer",)  # page parts with agent/owner names: dropped from saved debug pages
LABEL = "Square Yards"
BASE_URL = "https://www.squareyards.com"
SUPPORTS = {"buy": ("flat", "builder_floor", "house_villa", "plot"),
            "rent": ("flat", "builder_floor", "house_villa", "pg_room")}

# ---- mapping block ----------------------------------------------------------------------------
MODE_WORD = {"buy": "sale", "rent": "rent"}
TYPE_PAGES = {  # path is /<mode word>/<page>-in-<area>-bangalore, or -in-bangalore city-wide
    ("buy", "flat"): "apartments-for-sale", ("buy", "builder_floor"): "builder-floors-for-sale",
    ("buy", "house_villa"): "independent-houses-for-sale", ("buy", "plot"): "plots-for-sale",
    ("rent", "flat"): "apartments-for-rent", ("rent", "builder_floor"): "builder-floors-for-rent",
    ("rent", "house_villa"): "independent-houses-for-rent", ("rent", "pg_room"): "pg-for-rent",
}
BHK_PAGE = "{n}-bhk-for-{word}"  # mixes flats, floors and houses, so used only for flat searches
EMPTY_STATUSES = (404, 410)  # unknown area slug or type: "nothing here", not a layout change
# Only direct children of the list are results; short pages add "Similar Properties near X" cards (.match-listing)
SEL = {"card": "div.list-view-box > article.listing-card", "no_results": ".search-no-result",
       "facts": "div.favorite-btn", "title": "h2.heading", "project": "span.project-name", "map": "small.map-cta",
       "area": ".avail-area", "area_unit": ".unit-label", "area_kind": "dt small", "food": ".food-available",
       "attr": "dl.listing-attributes div.attribute-item", "count": ".total-property", "next": 'link[rel="next"]',
       # listing page: the listing's own photos, then its project's (exteriors, amenities, plans); not reviews
       "gallery": 'img.load-gallery[maintab="Listing"], img.load-gallery[maintab="Project"]'}
FACT_ATTRS = {"url": "data-url", "price": "data-price", "ptype": "data-propertytype", "unittype": "data-unittype",
              "user_type": "data-user-type", "image": "data-image",
              "locality": "data-locality"}  # allow-list on the card's facts tag; nothing else on it is read
FACT_LABELS = ("Config", "Possession Status", "Furnishing Status", "Facing", "Floor", "Security Deposit", "Room Type")
TYPES = {"apartment": "flat", "studio apartment": "flat", "penthouse": "flat", "builder floor": "builder_floor",
         "independent house": "house_villa", "villa": "house_villa", "plot": "plot", "pg": "pg_room"}
LISTED_BY = {"cp": "agent", "employee": "agent", "agent": "agent", "owner": "owner", "builder": "builder"}
UNIT_TO_SQFT = {"sq.ft.": 1, "sqft": 1, "sq.yd.": 9, "sq.yrd.": 9, "sq.m.": 10.7639, "acre": 43560,
                "cent": 435.6, "gunta": 1089, "ground": 2400, "hectare": 107639}
PG_GENDER = (("boys & girls", "any"), ("girls & boys", "any"), ("unisex", "any"), ("co-living", "any"),
             ("girls", "female"), ("ladies", "female"), ("women", "female"), ("boys", "male"), ("gents", "male"))
PG_SHARING = (("private room", "single"), ("single", "single"), ("twin", "double"), ("double", "double"),
              ("triple", "triple"))  # "Private + 1" means several room options: left unknown
# Never read: .listing-footer (agent name, agent profile link, "View Number" lead form), data-user, data-urlslug,
# data-username, data-mobileNumber, data-broker*, data-agent*, createdBy/userName on lead buttons.
# -----------------------------------------------------------------------------------------------


def _int(x):
    try:
        return int(float(str(x).replace(",", "")))
    except (TypeError, ValueError):
        return None


def _float(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _str(x):
    s = " ".join(str(x).split()) if x not in (None, "") else ""
    return None if s.upper() in ("", "N/A") else s


def _text(node, sel):
    n = node.css_first(sel)
    return _str(n.text()) if n else None


def _card(c) -> dict:
    """Copy only allow-listed values out of one listing card."""
    facts = c.css_first(SEL["facts"])
    a = facts.attributes if facts else {}
    rec = {k: a.get(attr) for k, attr in FACT_ATTRS.items()}
    m = c.css_first(SEL["map"])
    area, unit = c.css_first(SEL["area"]), c.css_first(SEL["area_unit"])
    rec.update(id=c.attributes.get("propertyid"), title=_text(c, SEL["title"]), project=_text(c, SEL["project"]),
               lat=m.attributes.get("data-lat") if m else None,
               lng=m.attributes.get("data-long") if m else None,
               area=area.attributes.get("data-area") if area else None,
               area_unit=unit.attributes.get("data-unit") if unit else None,
               area_kind=_text(c, SEL["area_kind"]), food=c.css_first(SEL["food"]) is not None, facts={})
    for item in c.css(SEL["attr"]):
        dt, dd = item.css_first("dt"), item.css_first("dd")
        label = _str(dt.text()) if dt else None
        if label in FACT_LABELS and dd:
            rec["facts"][label] = _str(dd.text())
    return rec


def extract(html: str):
    """Return (records, total, more_pages). total is None when the page has no cards, count or "no results" box."""
    tree = LexborHTMLParser(html)
    records = [_card(c) for c in tree.css(SEL["card"])]
    m = re.search(r"(\d[\d,]*)", _text(tree, SEL["count"]) or "")
    if m:
        total = _int(m.group(1))
    elif records:
        total = len(records)  # PG pages show no count
    else:
        total = 0 if tree.css_first(SEL["no_results"]) else None
    return records, total, bool(records) and tree.css_first(SEL["next"]) is not None


def _area_sqft(rec):
    v, factor = _float(rec.get("area")), UNIT_TO_SQFT.get(str(rec.get("area_unit") or "sq.ft.").strip().lower())
    return round(v * factor, 1) if v and factor else None


def parse(rec, query: SearchQuery) -> Listing:
    facts = rec.get("facts") or {}
    ptype = "pg_room" if query.property_type == "pg_room" else TYPES.get(
        str(rec.get("ptype") or "").strip().lower(), query.property_type)
    image = _str(rec.get("image"))
    url = urljoin(BASE_URL, rec.get("url") or "")
    if not rec.get("id") or not url.startswith(BASE_URL + "/"):  # no id, or a link off the site: skip the card
        raise ValueError(f"card without a usable id or link: {rec.get('id')!r} {url[:60]!r}")
    l = Listing(portal=NAME, listing_id=str(rec["id"]), url=url,
                mode=query.mode, city=query.city, property_type=ptype, title=_str(rec.get("title")),
                project_name=_str(rec.get("project")),
                locality=_str((rec.get("locality") or "").split(",")[0]),
                price_inr=_int(rec.get("price")), lat=_float(rec.get("lat")) or None, lng=_float(rec.get("lng")) or None,
                possession_status=facts.get("Possession Status"), furnishing=facts.get("Furnishing Status"),
                facing=_str(re.sub(r"\s*Facing$", "", facts.get("Facing") or "")),
                deposit_inr=_int(facts.get("Security Deposit")),
                listed_by_type=LISTED_BY.get(str(rec.get("user_type") or "").strip().lower()),
                image_url=image if image and image.startswith("http") else None, image_urls=None,
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    fl = re.match(r"(\S+)(?:\s+of\s+(\d+))?", facts.get("Floor") or "")
    if fl:
        l.floor, l.total_floors = fl.group(1), _int(fl.group(2))
    if ptype == "pg_room":
        hay = f"{l.title or ''} {l.project_name or ''}".lower()
        room = (facts.get("Room Type") or "").lower()
        l.rent_per_bed = l.price_inr
        l.gender = next((g for k, g in PG_GENDER if k in hay), None)
        l.sharing = next((s for k, s in PG_SHARING if k in room), None)
        l.food_included = True if rec.get("food") else None  # cards only flag food when it's available
        return l
    bhk = re.search(r"(\d+(?:\.\d+)?)\s*BHK", facts.get("Config") or rec.get("unittype") or "")
    l.bhk = _int(bhk.group(1)) if bhk and ptype != "plot" else None
    area, kind = _area_sqft(rec), str(rec.get("area_kind") or "").lower()
    if ptype == "plot" or "plot" in kind:
        l.plot_area_sqft, l.area_basis = area, "plot" if area else None
    elif "carpet" in kind:
        l.carpet_area_sqft, l.area_basis = area, "carpet" if area else None
    else:  # built-up / saleable / super
        l.super_area_sqft, l.area_basis = area, "super" if area else None
    l.price_per_sqft = round(l.price_inr / area, 1) if l.price_inr and area else None
    return l


def page_paths(query: SearchQuery, locality) -> list[str]:
    city = CITIES[query.city]["squareyards"]["city_slug"]
    where = "-".join(locality.lower().split() + [city]) if locality else city
    word = MODE_WORD[query.mode]
    if query.property_type == "flat" and query.bhk:
        pages = [BHK_PAGE.format(n=n, word=word) for n in sorted(query.bhk)]
    else:
        pages = [TYPE_PAGES[(query.mode, query.property_type)]]
    return [f"/{word}/{p}-in-{where}" for p in pages]


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    # Square Yards has city-wide pages, so "all areas" is one search, not a walk over localities.
    # cursor = where the next fetch starts: {"url": index into page_paths, "page": page number on that URL}
    paths = page_paths(query, locality)
    limit = DEPTH_PAGES[query.depth]
    n, pos = start if start else (1, None)
    i, p = (pos["url"], pos["page"]) if pos else (0, 1)
    while limit is None or n <= limit:
        resp = fetcher.get(BASE_URL + paths[i] + ("" if p == 1 else f"?page={p}"))
        if resp.status_code in EMPTY_STATUSES:
            records, total, more = [], 0, False
        else:
            records, total, more = extract(resp.text)
        nxt = {"url": i, "page": p + 1} if more else ({"url": i + 1, "page": 1} if i + 1 < len(paths) else None)
        if limit is not None and n >= limit:
            nxt = None
        yield n, Page(records=records, total=total, cursor=nxt, raw=resp.text)
        if nxt is None:
            return
        i, p, n = nxt["url"], nxt["page"], n + 1


def detail_photos(listing: Listing, fetcher) -> list[str]:
    """Every photo on the listing's own page, at full size (the ?aio=... suffix only crops)."""
    tree = LexborHTMLParser(fetcher.get(listing.url).text)
    urls = [(n.attributes.get("src") or n.attributes.get("data-src") or "").split("?")[0] for n in tree.css(SEL["gallery"])]
    return list(dict.fromkeys(u for u in urls if u.startswith("https://")))
