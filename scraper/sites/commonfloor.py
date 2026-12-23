"""CommonFloor adapter. Reads the public HTML results pages (30 cards each, `?page=N`). See docs/sites/commonfloor.md.

There is a city-wide page, so "all areas" is one paged search. An area needs CommonFloor's own code in the URL;
an unknown code makes the site redirect to the city-wide page, which we treat as "nothing here".
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from selectolax.lexbor import LexborHTMLParser

from scraper.models import DEPTH_PAGES, Listing, Page, SearchQuery
from scraper.scrub import scrub_text

log = logging.getLogger(__name__)

NAME = "commonfloor"
PERSON_SELECTORS = (".infownertext",)  # page parts with agent/owner names: dropped from saved debug pages
LABEL = "CommonFloor"
BASE_URL = "https://www.commonfloor.com"
PHOTO_SIZE = "655x525"  # the size its listing pages show
SUPPORTS = {"buy": ("flat", "builder_floor", "house_villa", "plot"), "rent": ("flat", "builder_floor", "house_villa")}

# Area slugs end in CommonFloor's region code (`-r<code>`), read from its zone pages on 2026-12-22.
# Hoodi, Kundalahalli, Uttarahalli and Devanahalli are only sub-areas there (no region code), so they're left out.
CITY = {
    "bengaluru": {
        "city_slug": "bangalore",
        "localities": {
            "Koramangala": "koramangala-r4e4cf2c2e13bc", "HSR Layout": "hsr-layout-r4e4cf1e688b63",
            "Indiranagar": "indira-nagar-r4e71a186a7594", "Whitefield": "whitefield-r4e71a1844749c",
            "Sarjapur Road": "sarjapur-road-r561b9bcea67b8", "Bellandur": "bellandur-r4e4cefb48576a",
            "Marathahalli": "marathahalli-r4f05abbdd2207", "Electronic City": "electronic-city-r4f755abaab10e",
            "BTM Layout": "btm-layout-r4e4cf00f38ace", "Jayanagar": "jayanagar-r4f069e8938be7",
            "JP Nagar": "jp-nagar-r4e4cf214baed0", "Banashankari": "banashankari-r4e4cef6c1225d",
            "Bannerghatta Road": "bannerghatta-road-r4e44af0002565", "Hebbal": "hebbal-r4f06fd77b7614",
            "Yelahanka": "yelahanka-r4f06fd7c57855", "Hennur": "hennur-r4f06fd77b91bb",
            "Thanisandra": "thanisandra-r5639fda76cfee", "Kalyan Nagar": "kalyan-nagar-r569cb52de7c77",
            "HBR Layout": "hbr-layout-r4f06fd77b533a", "Malleshwaram": "malleshwaram-r4f06fd7971d87",
            "Rajajinagar": "rajaji-nagar-r4f04455584b93", "Basavanagudi": "basavanagudi-r4fc4762eaea80",
            "Frazer Town": "frazer-town-r4e71a1833700c", "Ulsoor": "ulsoor-r4e4cf17e097f9",
            "Domlur": "domlur-r4e522e209ce6d", "CV Raman Nagar": "cv-raman-nagar-r4e44b634d5d4d",
            "KR Puram": "k-r-puram-r4fc348c9bba83", "Mahadevapura": "mahadevpura-r532d4b4ee31ca",
            "Brookefield": "brookefield-r4e71a186949f3", "Kadugodi": "kadugodi-r4e44bf747c5fd",
            "Varthur": "varthur-r4e44c243c0551", "Begur": "begur-r4e4cf939cb5ff",
            "Hosur Road": "hosur-road-r4e4cf1d438ca8", "Kanakapura Road": "kanakapura-road-r5631b9f942f52",
            "RR Nagar": "raja-rajeshwari-nagar-r4e4cf930788d0", "Vijayanagar": "vijaya-nagar-raEc0GL3v4HySpIdQ",
            "Yeshwanthpur": "yeshwanthpur-r4f06fd7c5979c", "RT Nagar": "rt-nagar-r4f06fd7b1612b",
            "Sahakar Nagar": "sahakara-nagar-r4f06fd7b1beed",
        },
    },
}

# ---- mapping block ----------------------------------------------------------------------------
MODE = {"buy": "sale", "rent": "rent"}
TYPE_PATHS = {  # independent-house-ht/rent redirects to villa-ht/rent, so rent houses use villa-ht only
    ("buy", "flat"): ("apartment-ht",), ("rent", "flat"): ("apartment-ht",),
    ("buy", "builder_floor"): ("builder-floor-ht",), ("rent", "builder_floor"): ("builder-floor-ht",),
    ("buy", "house_villa"): ("independent-house-ht", "villa-ht"), ("rent", "house_villa"): ("villa-ht",),
    ("buy", "plot"): ("plot-ht",),
}
PATH = "/{city}/property/{type}/{mode}{bhk}{loc}"  # bhk "/2-bhk" (5+ is "/4+-bhk"); loc "/in-<slug>"
SEL = {"card": "div.snb-tile", "link": ".st_title h2 a", "project": ".snbSubH a.gtpnd", "locality": ".snbSubH a.gtloc",
       "price": ".s_p", "psft": ".s_psft", "facts": ".infodata", "amenities": "ul.i_l li", "image": "img",
       "about": ".info_para", "read_more": ".rd_more", "listed_by": ".infownertext span", "posted": ".posteddate"}
# Never read: `.infownertext small` (the agent's/owner's name) and the contact button's onclick (advertiser ids).
NEXT_PAGE = re.compile(r'<link rel="next"')
TOTAL = re.compile(r"<title>[^<]*?(\d[\d,]*)\+")  # "29412+ Properties For Sale In Bangalore"
AREA_LABELS = {"carpet area": "carpet", "super built-up area": "super", "super area": "super",
               "built-up area": "super", "plot area": "plot"}
UNIT_TO_SQFT = {"sq.ft": 1, "sq.yards": 9, "sq.yard": 9, "sq.yd": 9, "sq.m": 10.7639, "acre": 43560}
PRICE_UNITS = {"cr": 10_000_000, "l": 100_000, "lac": 100_000, "lakh": 100_000, "k": 1000}
TYPE_WORDS = (("builder floor", "builder_floor"), ("villa", "house_villa"), ("house", "house_villa"),
              ("plot", "plot"), ("land", "plot"), ("apartment", "flat"), ("flat", "flat"), ("studio", "flat"))
FURNISHING = (("semi furnished", "Semi-Furnished"), ("fully furnished", "Furnished"),
              ("not furnished", "Unfurnished"), ("unfurnished", "Unfurnished"))
LISTED_BY = {"agent": "agent", "broker": "agent", "owner": "owner", "builder": "builder", "developer": "builder"}
EMPTY = {"", "-", "na", "n/a"}
ADDRESS_CUT = re.compile(r"\baddress\s*:", re.I)  # descriptions sometimes end with a street address
# -----------------------------------------------------------------------------------------------


def _txt(node):
    s = " ".join(node.text().split()) if node is not None else ""
    return None if s.lower() in EMPTY else s


def _price(s):
    m = re.search(r"([\d.,]+)\s*([A-Za-z]*)", s or "")
    if not m:
        return None
    try:
        return round(float(m.group(1).replace(",", "")) * PRICE_UNITS.get(m.group(2).lower(), 1))
    except ValueError:
        return None


def _area(s):
    m = re.match(r"([\d.,]+)\s*([a-z.]+)", (s or "").lower())
    factor = UNIT_TO_SQFT.get(m.group(2)) if m else None
    return round(float(m.group(1).replace(",", "")) * factor, 1) if factor else None


def _posted(s):
    s, now = (s or "").lower(), datetime.now(timezone.utc)
    m = re.search(r"(\d+)\s*days? ago", s)
    days = 0 if "today" in s else 1 if "yesterday" in s else int(m.group(1)) if m else None
    return None if days is None else (now - timedelta(days=days)).date().isoformat()


def extract(html: str):
    """(card HTML list, site's total or None, has a next page). A '0+' title is a genuine empty page."""
    tree = LexborHTMLParser(html)
    records = [c.html for c in tree.css(SEL["card"])]
    m = TOTAL.search(html)
    total = int(m.group(1).replace(",", "")) if m else (len(records) if records else None)
    # shortcut: CommonFloor's no-results page hasn't been seen yet; "0+" in the title is a guess, confirm when one turns up
    return records, total, bool(records) and bool(NEXT_PAGE.search(html))


def parse(rec: str, query: SearchQuery) -> Listing:
    tree = LexborHTMLParser(rec)
    link = tree.css_first(SEL["link"])
    href = link.attributes.get("href") or ""
    title = _txt(link)
    low = (title or "").lower().split(" for ")[0]  # "Semi Furnished 2BHK Apartment"
    facts = {(_txt(d.css_first("small")) or "").lower(): _txt(d.css_first("span"))
             for d in tree.css(SEL["facts"]) if d.css_first("small") and d.css_first("span")}
    l = Listing(portal=NAME, listing_id=href.rstrip("/").rsplit("/", 1)[-1], url=BASE_URL + href, mode=query.mode,
                city=query.city, property_type=next((t for w, t in TYPE_WORDS if w in low), query.property_type),
                title=title, project_name=_txt(tree.css_first(SEL["project"])),
                locality=_txt(tree.css_first(SEL["locality"])), price_inr=_price(_txt(tree.css_first(SEL["price"]))),
                floor=facts.get("floor"), facing=facts.get("direction facing"),
                possession_status=facts.get("possession on") or facts.get("available from"),
                furnishing=next((v for k, v in FURNISHING if k in low), None),
                posted_date=_posted(_txt(tree.css_first(SEL["posted"]))),
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    m = re.search(r"(\d+)\s*\+?\s*bhk", low)
    l.bhk = int(m.group(1)) if m and l.property_type != "plot" else None
    for label, value in facts.items():
        if label in AREA_LABELS:
            setattr(l, f"{AREA_LABELS[label]}_area_sqft", _area(value))
    l.area_basis = next((b for b in ("plot", "super", "carpet") if getattr(l, f"{b}_area_sqft")), None)
    l.price_per_sqft = _price(_txt(tree.css_first(SEL["psft"])))  # sale cards only
    l.amenities = [_txt(li) for li in tree.css(SEL["amenities"]) if "na" not in (li.attributes.get("class") or "").split()]
    who = (_txt(tree.css_first(SEL["listed_by"])) or "").rstrip(" :").lower()
    l.listed_by_type = LISTED_BY.get(who)
    img = tree.css_first(SEL["image"])
    src = (img.attributes.get("src") or "") if img else ""
    l.image_url = src if src.startswith("http") and "no-image" not in src else None
    if l.image_url and "apt_map_images" not in l.image_url:  # those are map tiles, not photos
        l.image_urls = [re.sub(r"/c/\d+x\d+/", f"/c/{PHOTO_SIZE}/", l.image_url)]
    about = tree.css_first(SEL["about"])
    if about is not None:
        for n in about.css(SEL["read_more"]):
            n.decompose()
        l.description = scrub_text(ADDRESS_CUT.split(_txt(about) or "")[0].strip(" .,")) or None
    return l


def page_paths(query: SearchQuery, locality):
    """URL paths to walk, one per (type x BHK); None when we have no CommonFloor code for the area."""
    city = CITY[query.city]
    loc = ""
    if locality:
        if locality not in city["localities"]:
            return None
        loc = "/in-" + city["localities"][locality]
    bhks = [None] if query.property_type == "plot" or not query.bhk else sorted({min(n, 5) for n in query.bhk})
    return [PATH.format(city=city["city_slug"], type=t, mode=MODE[query.mode], loc=loc,
                        bhk="" if n is None else ("/4+-bhk" if n >= 5 else f"/{n}-bhk"))
            for t in TYPE_PATHS[(query.mode, query.property_type)] for n in bhks]


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    paths = page_paths(query, locality)
    if paths is None:
        log.warning("commonfloor: no area code for %r, skipped", locality)
        yield 1, Page(records=[], total=0, cursor=None, raw="")
        return
    limit = DEPTH_PAGES[query.depth]
    n, (i, p) = (start[0], start[1]["next"]) if start else (1, (0, 1))
    while True:
        path = paths[i]
        resp = fetcher.get(BASE_URL + path + (f"?page={p}" if p > 1 else ""))
        final = urlsplit(str(getattr(resp, "url", "") or "")).path.rstrip("/")
        code = "-" + path.rsplit("-", 1)[-1] if locality else None  # the site may re-spell the slug but keeps the code
        if final and final != path.rstrip("/") and not (code and final.endswith(code)):
            records, total, more = [], 0, False  # unknown area or page: the site redirects elsewhere
        else:
            records, total, more = extract(resp.text)
        nxt = (i, p + 1) if more else ((i + 1, 1) if i + 1 < len(paths) else None)
        last = nxt is None or (limit is not None and n >= limit)
        yield n, Page(records=records, total=total, cursor=None if last else {"page": n, "next": list(nxt)},
                      raw=resp.text)
        if last:
            return
        n, (i, p) = n + 1, nxt
