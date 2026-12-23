"""NoBroker adapter. Reads only the public listing pages (robots.txt forbids NoBroker's /api/*).

Each public page shows its first ~25 listings, and `?page=N` is ignored, so we fetch one page per
(locality x BHK). Two page formats exist; see docs/sites/nobroker.md.
"""
import json
import re
from datetime import datetime, timezone

from scraper.cities import CITIES
from scraper.models import DEPTH_PAGES, Listing, Page, SearchQuery
from scraper.scrub import scrub_text

NAME = "nobroker"
LABEL = "NoBroker"
BASE_URL = "https://www.nobroker.in"
PHOTO_BASE = "https://assets.nobroker.in/images"
SUPPORTS = {"rent": ("flat", "builder_floor", "house_villa", "pg_room"), "buy": ("flat",)}  # house sale pages: HTTP 410

# ---- mapping block ----------------------------------------------------------------------------
URLS = {  # {bhk} is "<n>bhk-" or "" ; {slug} is "koramangala_bangalore" ; {hslug} is "koramangala-bangalore"
    ("rent", "flat"): "/{bhk}flats-for-rent-in-{slug}",
    ("rent", "builder_floor"): "/{bhk}flats-for-rent-in-{slug}",  # floors are listed among flats
    ("rent", "house_villa"): "/{n}-bhk-house-for-rent-in-{hslug}",
    ("rent", "pg_room"): "/pg-in-{slug}",
    ("buy", "flat"): "/{bhk}flats-for-sale-in-{slug}",
}
SEARCHED = "_searched_locality"  # set by iter_pages on each record
HOUSE_DEFAULT_BHK = (1, 2, 3, 4)
GENERIC_SOCIETY = {"standalone building", "independent house", "na", ""}  # house pages need a BHK in the URL
FLIGHT_PUSH = re.compile(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', re.S)
APPSTATE = "nb.appState ="
BUILDING_TYPE = {"AP": "flat", "IH": "house_villa", "IF": "builder_floor", "GC": "house_villa"}
FURNISHING = {"FULLY_FURNISHED": "Furnished", "SEMI_FURNISHED": "Semi-Furnished", "NOT_FURNISHED": "Unfurnished"}
SHARING = {"SINGLE": "single", "DOUBLE": "double", "THREE": "triple", "TRIPLE": "triple", "FOUR": "four"}
GENDER = {"MALE": "male", "FEMALE": "female", "BOTH": "any"}
TENANTS = {"ANYONE": "Anyone", "FAMILY": "Family", "BACHELOR": "Bachelors", "COMPANY": "Company"}
# Never read: ownerName, ownerId, contactedStatusDetails, street, completeStreetName, address, secondaryTitle, shortUrl
# -----------------------------------------------------------------------------------------------


def _int(x):
    try:
        return int(float(str(x).replace(",", "")))
    except (TypeError, ValueError):
        return None


def _float(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _str(x):
    s = " ".join(str(x).split()).strip(" ,") if x not in (None, "") else ""
    return s or None


def extract(html: str):
    """Return (listings, total) from either page format; ([], None) when neither is present."""
    if APPSTATE in html:
        try:
            state, _ = json.JSONDecoder().raw_decode(html, html.index("{", html.index(APPSTATE)))
            return (state.get("listPage") or {}).get("listPageProperties") or [], None
        except ValueError:
            return [], None
    flight = "".join(json.loads(m.group(1)) for m in FLIGHT_PUSH.finditer(html))
    k = flight.find('"initialProperties":')
    if k < 0:
        return [], None
    try:
        recs, _ = json.JSONDecoder().raw_decode(flight, flight.index("[", k))
    except ValueError:
        return [], None
    total = re.search(r'"initialTotalCount":(\d+)', flight)
    return recs, int(total.group(1)) if total else None


def _locality(rec, query: SearchQuery, searched):
    own = _str(rec.get("locality"))
    if own and "," in own:  # sometimes an address fragment
        own = _str(rec.get("nbLocality"))
    if searched:
        hay = " ".join(str(rec.get(k) or "") for k in ("locality", "nbLocality", "localityId", "society")).lower()
        if searched.lower() in hay or searched.lower().replace(" ", "_") in hay:
            return searched
    return own or _str(rec.get("nbLocality"))


def _photos(rec) -> list[str]:
    """photos[].imagesMap.original, e.g. "8a9f..._26390_585031_original.jpg" -> assets.nobroker.in/images/8a9f.../<file>."""
    out = []
    for p in rec.get("photos") or []:
        m = (p or {}).get("imagesMap") or {}
        f = m.get("original") or m.get("large")
        if isinstance(f, str) and re.fullmatch(r"[\w.-]+", f):
            out.append(f"{PHOTO_BASE}/{f.split('_')[0]}/{f}")
    return out


def parse(rec, query: SearchQuery) -> Listing:
    searched_locality = rec.get(SEARCHED) or (query.localities[0] if len(query.localities) == 1 else None)
    ptype = "pg_room" if query.property_type == "pg_room" else BUILDING_TYPE.get(
        rec.get("buildingType") or rec.get("propType"), query.property_type)
    btype = str(rec.get("type") or "")
    l = Listing(portal=NAME, listing_id=str(rec["id"]), url=BASE_URL + str(rec.get("detailUrl") or ""),
                mode=query.mode, city=query.city, property_type=ptype,
                title=_str(rec.get("propertyTitle") or rec.get("title")),
                project_name=None if str(rec.get("society", "")).strip().lower() in GENERIC_SOCIETY else _str(rec.get("society")),
                locality=_locality(rec, query, searched_locality),
                sub_locality=_str(rec.get("nbLocality")), lat=_float(rec.get("latitude")) or None,
                lng=_float(rec.get("longitude")) or None,
                geo_approx=(not rec["accurateLocation"]) if isinstance(rec.get("accurateLocation"), bool) else None,
                image_url=_str(rec.get("thumbnailImage")), image_urls=_photos(rec),
                floor=_str(rec.get("floor")), total_floors=_int(rec.get("totalFloor")),
                facing=_str(rec.get("facingDesc")), furnishing=FURNISHING.get(rec.get("furnishing")),
                age=f"{rec['propertyAge']} years" if rec.get("propertyAge") not in (None, "") else None,
                listed_by_type="owner", brokerage_free=True,
                posted_date=(datetime.fromtimestamp(rec["activationDate"] / 1000, timezone.utc).isoformat(timespec="seconds")
                             if isinstance(rec.get("activationDate"), (int, float)) else None),
                amenities=sorted(k.replace("_", " ").title() for k, v in (rec.get("amenitiesMap") or {}).items() if v),
                description=scrub_text(_str(rec.get("listingNudge"))),
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if ptype == "pg_room":
        rooms = sorted((r["rent"], r.get("occupancy")) for r in rec.get("roomTypes") or []
                       if r.get("active") is not False and _int(r.get("rent")))
        l.rent_per_bed = rooms[0][0] if rooms else _int(rec.get("minRent"))
        l.price_inr = l.rent_per_bed
        l.sharing = SHARING.get(rooms[0][1]) if rooms else None
        l.deposit_inr = _int(rec.get("minDeposit"))
        l.gender = GENDER.get(rec.get("gender"))
        l.food_included = rec.get("foodIncluded") if isinstance(rec.get("foodIncluded"), bool) else None
        return l
    m = re.fullmatch(r"BHK(\d+)(PLUS)?", btype)
    l.bhk = int(m.group(1)) if m else None
    l.super_area_sqft = _float(rec.get("propertySize")) or None
    l.area_basis = "super" if l.super_area_sqft else None
    if query.mode == "rent":
        l.price_inr = _int(rec.get("rent"))
        l.deposit_inr = _int(rec.get("deposit"))
        l.tenant_preference = TENANTS.get(rec.get("leaseType"))
    else:
        l.price_inr = _int(rec.get("price"))
    l.maintenance_inr = _int(rec.get("maintenanceAmount") or rec.get("maintenanceCost"))
    l.price_per_sqft = round(l.price_inr / l.super_area_sqft, 1) if l.price_inr and l.super_area_sqft else None
    return l


def _slugs(query: SearchQuery, locality: str):
    city = CITIES[query.city]["nobroker"]["city_slug"]
    words = locality.lower().split()
    return "_".join(words + [city]), "-".join(words + [city])


def page_urls(query: SearchQuery, locality: str) -> list[str]:
    slug, hslug = _slugs(query, locality)
    tpl = URLS[(query.mode, query.property_type)]
    if query.property_type == "pg_room":
        return [tpl.format(slug=slug)]
    if "{n}" in tpl:  # house pages need a BHK
        return [tpl.format(n=min(n, 4), hslug=hslug) for n in (sorted(query.bhk) or HOUSE_DEFAULT_BHK)]
    bhks = sorted(query.bhk) or [None]
    return [tpl.format(bhk="" if n is None else ("4+bhk-" if n >= 5 else f"{n}bhk-"), slug=slug) for n in bhks]


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


SUB_AREA_MAX = 20  # per area page, on "Everything" only


def _sub_area_paths(html, query: SearchQuery, loc, path):
    """Sub-area pages NoBroker links from an area page (e.g. Block 5 Koramangala): each shows its own ~25 listings."""
    if query.depth != "everything" or query.property_type not in ("flat", "builder_floor"):
        return []
    city = CITIES[query.city]["nobroker"]["city_slug"]
    area = _slugs(query, loc)[0][: -len("_" + city)]
    kind = "rent" if query.mode == "rent" else "sale"
    prefix = (re.match(r"/(\d\+?bhk-)", path) or [None, ""])[1]
    subs = []
    for s in re.findall(rf'href="/(?:\d\+?bhk-)?flats-for-{kind}-in-([a-z0-9_]+)_{city}"', html):
        if area in s and s != area and s not in subs:
            subs.append(s)
    return [f"/{prefix}flats-for-{kind}-in-{s}_{city}" for s in subs[:SUB_AREA_MAX]]


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    # NoBroker has no city-wide page, so "all areas" walks the city's fixed locality list
    localities = [locality] if locality else CITIES[query.city]["localities"]
    base = [(loc, path) for loc in localities for path in page_urls(query, loc)]
    base_paths = {p for _, p in base}
    # sub-area pages found so far travel in the cursor, so a resumed run knows them without refetching
    extra = [tuple(x) for x in ((start[1] or {}).get("extra", []) if start else [])]
    urls = base + [x for x in extra if x not in base]
    limit = DEPTH_PAGES[query.depth]
    first = start[0] if start else 1
    n = 0
    while n < len(urls):
        loc, path = urls[n]
        n += 1
        if n < first:
            continue
        resp = fetcher.get(BASE_URL + path)
        final = str(getattr(resp, "url", "") or "")
        if final and not final.rstrip("/").endswith(path.rstrip("/")):
            # NoBroker redirects areas it doesn't know to some other page: treat as "nothing here"
            recs, total = [], 0
        else:
            recs, total = extract(resp.text)
            if recs and total is None:
                total = len(recs)
            if path in base_paths:
                for sub in _sub_area_paths(resp.text, query, loc, path):
                    if (loc, sub) not in urls:
                        urls.append((loc, sub))
                        extra.append((loc, sub))
        last = n == len(urls) or (limit is not None and n >= limit)
        records = [dict(r, **{SEARCHED: loc}) for r in recs]
        cursor = None if last else {"page": n, "extra": [list(x) for x in extra]}
        yield n, Page(records=records, total=total, cursor=cursor, raw=resp.text)
        if last:
            return
