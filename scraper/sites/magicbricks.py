"""MagicBricks adapter. Flats, builder floors, houses and plots come from the site's JSON search API; PG from HTML.

Everything that breaks when MagicBricks changes is in the mapping block below. See docs/sites/magicbricks.md.
"""
import json
import re
from datetime import datetime, timezone

from selectolax.lexbor import LexborHTMLParser

from scraper.cities import CITIES
from scraper.models import DEPTH_PAGES, Listing, Page, SearchQuery
from scraper.scrub import scrub_text

NAME = "magicbricks"
LABEL = "MagicBricks"
BASE_URL = "https://www.magicbricks.com"
SUPPORTS = {"buy": ("flat", "builder_floor", "house_villa", "plot"),
            "rent": ("flat", "builder_floor", "house_villa", "pg_room")}

# ---- mapping block: request codes and field names -------------------------------------------
SEARCH_URL = BASE_URL + "/mbsrp/propertySearch.html"  # robots.txt forbids URLs with `proptype=`; this one is allowed
CATEGORY = {"buy": "S", "rent": "R"}
TYPE_CODES = {"flat": "10002,10021,10022,10020", "builder_floor": "10003",
              "house_villa": "10001,10017", "plot": "10000"}
CODE_TO_TYPE = {"10002": "flat", "10021": "flat", "10022": "flat", "10020": "flat",
                "10003": "builder_floor", "10001": "house_villa", "10017": "house_villa", "10000": "plot"}
SORT = {"full": "premiumRecent", "quick": "postRecency"}
NEWEST_FIRST = True  # quick refresh sorts newest first, so an all-known page means the rest is known too
CURSOR_KEYS = ("groupstart", "offset", "maxOffset")
PAGE_SIZE = 30


def BHK_CODE(n: int) -> str:
    return str(11699 + n)


FIELDS = {  # Listing field <- MagicBricks key (allow-list; nothing else is read)
    "title": "propertyTitle", "project_name": "prjname", "builder": "devName",
    "locality": "lmtDName", "floor": "floorNo", "facing": "facingD", "age": "acD",
    "possession_status": "possStatusD", "furnishing": "furnishedD", "posted_date": "postDateT",
    "tenant_preference": "tenantsPreference",
}
IMAGE_KEYS = ("image", "propertyImageNew", "wapImgUrl1", "allImgPath")  # first photo found wins
GALLERY_KEY = "allImgPath"  # every photo, 1080x470
INT_FIELDS = {"bhk": "bedroomD", "price_inr": "price", "total_floors": "floors", "maintenance_inr": "maintenanceCharges"}
FLOAT_FIELDS = {"lat": "pmtLat", "lng": "pmtLong"}
LOCALITY_POINT = "ltcoordGeo"  # "lat,lng" of the locality, used when the listing has no point
RENT_FIELDS = {"deposit_inr": "bookingAmtExact"}
AREA = {"carpet": ("carpetArea", "carpAreaUnit"), "super": ("coveredArea", "coverAreaUnitD"),
        "land": ("la", "landAreaUnitD")}  # plots carry their size in `la`
UNIT_TO_SQFT = {"sq-ft": 1, "sqft": 1, "sq-yrd": 9, "sq-yard": 9, "sqyrd": 9, "sq-m": 10.7639, "sqm": 10.7639,
                "acre": 43560, "cent": 435.6, "gunta": 1089, "ground": 2400, "hectare": 107639, "bigha": 27000}
LISTED_BY = {"agent": "agent", "owner": "owner", "individual": "owner", "builder": "builder"}

# PG pages are HTML. Each card has a hidden facts tag; read only these attributes from it
# (the same tag also holds the advertiser's name and owner id, which are never read).
PG_URL = BASE_URL + "/pg-in-{loc}{city}-pppfr"
PG_SELECTORS = {"card": "div.m-srp-card", "facts": "span[id^=domcache_pgid_]",
                "features": ".m-srp-card__key-f-item", "image": "img.m-photo__img",
                "page_links": ".pagination .pageNos a"}
PG_ATTRS = {"id": "data-pgid", "title": "data-pgname", "gender": "data-pgfor", "options": "data-avail",
            "locality": "data-pglocality", "min_price": "data-minprice", "url": "data-pgurl",
            "listed_by": "data-usertype"}
PG_GENDER = (("girls & boys", "any"), ("boys & girls", "any"), ("unisex", "any"), ("coed", "any"),
             ("girls", "female"), ("ladies", "female"), ("women", "female"),
             ("boys", "male"), ("gents", "male"), ("men", "male"))
PG_SHARING = (("single", "single"), ("twin", "double"), ("double", "double"), ("triple", "triple"),
              ("three", "triple"), ("four", "four"), ("quad", "four"))
# shortcut: guessed "nothing found" wording, not yet seen on a real empty PG page; confirm when one turns up
PG_NO_RESULTS = re.compile(r"no (results|properties|pg|paying guest)s? (found|available)|couldn't find|0 results", re.I)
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
    return s or None


def _area_sqft(rec, which):
    value_key, unit_key = AREA[which]
    v = _float(rec.get(value_key))
    unit = (rec.get(unit_key) or "sq-ft").strip().lower()
    factor = UNIT_TO_SQFT.get(unit)
    return None if v is None or not v or factor is None else round(v * factor, 1)


def build_params(query: SearchQuery, locality, page_no: int, cursor) -> dict:
    p = {"editSearch": "Y", "category": CATEGORY[query.mode], "propertyType": TYPE_CODES[query.property_type]}
    if query.bhk and query.property_type != "plot":
        p["bedrooms"] = ",".join(BHK_CODE(n) for n in sorted(query.bhk))
    p["city"] = CITIES[query.city]["magicbricks"]["city"]
    if locality:
        p["localityName"] = locality
    p["page"] = page_no
    if cursor and page_no > 1:
        p.update({k: cursor[k] for k in CURSOR_KEYS if cursor.get(k) is not None})
    p.update({"sortBy": SORT[query.refresh], "postedSince": "-1", "isNRI": "N", "multiLang": "en"})
    return p


def default_localities(query: SearchQuery):
    """'Everything' with no areas would hit the 1,500-result cap city-wide, so search area by area instead."""
    return tuple(CITIES[query.city]["localities"]) if query.depth == "everything" else ()


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    if query.property_type == "pg_room":
        yield from _iter_pg_pages(query, fetcher, start, locality)
        return
    limit = DEPTH_PAGES[query.depth]
    page_no, cursor = start if start else (1, None)
    while limit is None or page_no <= limit:
        resp = fetcher.get(SEARCH_URL, params=build_params(query, locality, page_no, cursor))
        data = json.loads(resp.text)
        ad = data.get("editAdditionalDataBean") or {}
        records = data.get("resultList") or []
        page_count = _int(ad.get("pageCount")) or -(-(_int(ad.get("resultCount")) or 0) // PAGE_SIZE)
        last = not records or page_no >= page_count or (limit is not None and page_no >= limit)
        cursor = None if last else {"page": page_no, **{k: ad.get(k) for k in CURSOR_KEYS}}
        yield page_no, Page(records=records, total=_int(ad.get("resultCount")), cursor=cursor, raw=resp.text)
        if last:
            return
        page_no += 1


def parse(rec, query: SearchQuery) -> Listing:
    if isinstance(rec, str):
        return _parse_pg(rec, query)
    ptype = CODE_TO_TYPE.get(str(rec.get("ty")), query.property_type)
    seo = rec.get("seoURL")
    l = Listing(portal=NAME, listing_id=str(rec["id"]),
                url=f"{BASE_URL}/{seo}" if seo else f"{BASE_URL}/propertyDetails/{rec.get('url', '')}",
                mode=query.mode, city=query.city, property_type=ptype,
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    for f, k in FIELDS.items():
        setattr(l, f, _str(rec.get(k)))
    for f, k in INT_FIELDS.items():
        setattr(l, f, _int(rec.get(k)))
    for f, k in FLOAT_FIELDS.items():
        setattr(l, f, _float(rec.get(k)) or None)  # the site sends 0.0 for "unknown"
    l.geo_approx = False if l.lat is not None and l.lng is not None else None
    if l.lat is None or l.lng is None:  # fall back to the locality's point
        lat, _, lng = str(rec.get(LOCALITY_POINT) or "").partition(",")
        l.lat, l.lng = (_float(lat) or None), (_float(lng) or None)
        l.geo_approx = True if l.lat is not None and l.lng is not None else None
        if l.lat is None or l.lng is None:
            l.lat = l.lng = None
    if query.mode == "rent":
        for f, k in RENT_FIELDS.items():
            setattr(l, f, _int(rec.get(k)))
    if ptype == "plot":
        l.bhk, l.area_basis = None, "plot"
        l.plot_area_sqft = _area_sqft(rec, "land") or _area_sqft(rec, "super")
        basis_area = l.plot_area_sqft
    else:
        l.carpet_area_sqft, l.super_area_sqft = _area_sqft(rec, "carpet"), _area_sqft(rec, "super")
        l.area_basis = "super" if l.super_area_sqft else ("carpet" if l.carpet_area_sqft else None)
        basis_area = l.super_area_sqft or l.carpet_area_sqft
    l.price_per_sqft = round(l.price_inr / basis_area, 1) if l.price_inr and basis_area else _float(rec.get("sqFtPrice"))
    l.listed_by_type = LISTED_BY.get(str(rec.get("userType", "")).strip().lower())
    l.amenities = [p.split("|")[1] for p in rec.get("psmAmenDesc") or []
                   if p.count("|") >= 1 and p.split("|")[1] and "_" not in p.split("|")[1]]
    l.description = scrub_text(_str(rec.get("seoDesc")))
    for k in IMAGE_KEYS:
        v = rec.get(k)
        v = v[0] if isinstance(v, list) and v else v
        if isinstance(v, str) and v.startswith("http"):
            l.image_url = v
            break
    l.image_urls = [u for u in rec.get(GALLERY_KEY) or [] if isinstance(u, str) and u.startswith("http")]
    return l


def _pg_url(query, locality, page_no):
    city_slug = CITIES[query.city]["magicbricks"]["pg_slug"]
    loc = f"{'-'.join(locality.lower().split())}-" if locality else ""
    base = PG_URL.format(loc=loc, city=city_slug)
    return base if page_no == 1 else f"{base}/page-{page_no}"


def _iter_pg_pages(query, fetcher, start, locality):
    limit = DEPTH_PAGES[query.depth]
    page_no = start[0] if start else 1
    while limit is None or page_no <= limit:
        resp = fetcher.get(_pg_url(query, locality, page_no))
        tree = LexborHTMLParser(resp.text)
        records = [c.html for c in tree.css(PG_SELECTORS["card"])]
        nums = [_int(a.text()) for a in tree.css(PG_SELECTORS["page_links"])]
        last_page = max([n for n in nums if n] or [page_no])
        if records:
            total = len(records)
        else:  # 0 cards: a real "nothing found" page, or a layout change / soft block
            total = 0 if PG_NO_RESULTS.search(tree.body.text() if tree.body else "") else None
        last = not records or page_no >= last_page or (limit is not None and page_no >= limit)
        yield page_no, Page(records=records, total=total, cursor=None if last else {"page": page_no}, raw=resp.text)
        if last:
            return
        page_no += 1


def _parse_pg(html, query):
    node = LexborHTMLParser(html).css_first(PG_SELECTORS["facts"])
    if node is None:
        raise ValueError("PG card without its facts tag")
    a = node.attributes
    options = []  # (price, label) per room type, e.g. (9648, "Triple Sharing")
    try:
        for d in json.loads(a.get(PG_ATTRS["options"]) or "[]"):
            for v in d.values():
                label, _, price = str(v).rpartition(",")
                if _int(price):
                    options.append((_int(price), label.strip()))
    except ValueError:
        pass
    options.sort()
    tree = LexborHTMLParser(html)
    feature_text = " | ".join(n.text(strip=True) for n in tree.css(PG_SELECTORS["features"]))
    food = True if "Food Available" in feature_text else (False if "Food Not Available" in feature_text else None)
    img = tree.css_first(PG_SELECTORS["image"])
    rent = options[0][0] if options else _int(a.get(PG_ATTRS["min_price"]))
    l = Listing(portal=NAME, listing_id=f"pg-{a.get(PG_ATTRS['id'])}",
                url=f"{BASE_URL}/propertyDetail/{a.get(PG_ATTRS['url'])}", mode="rent", city=query.city,
                property_type="pg_room", title=_str(a.get(PG_ATTRS["title"])), locality=_str(a.get(PG_ATTRS["locality"])),
                rent_per_bed=rent, price_inr=rent, food_included=food,
                sharing=_sharing(options[0][1]) if options else None,
                gender=next((g for k, g in PG_GENDER if k in (a.get(PG_ATTRS["gender"]) or "").lower()), None),
                listed_by_type=LISTED_BY.get((a.get(PG_ATTRS["listed_by"]) or "").strip().lower()),
                image_url=(img.attributes.get("src") or img.attributes.get("data-src")) if img else None,
                description=" · ".join(f"{label} ₹{price:,}" for price, label in options) or None,
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    return l


def _sharing(label: str):
    low = label.lower()
    return next((v for k, v in PG_SHARING if k in low), low or None)
