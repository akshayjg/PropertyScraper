"""RealEstateIndia adapter. Reads the public HTML listing pages (robots.txt forbids /search.php).

Each page shows ~20 listing cards; more load only through a POST, so we fetch one page per
(area x property kind). See docs/sites/realestateindia.md.
"""
import re
from datetime import datetime, timezone

from selectolax.lexbor import LexborHTMLParser

from scraper.cities import CITIES
from scraper.models import DEPTH_PAGES, Listing, Page, SearchQuery
from scraper.scrub import scrub_text

NAME = "realestateindia"
PERSON_SELECTORS = (".prop-agent-details",)  # page parts with agent/owner names: dropped from saved debug pages
LABEL = "RealEstateIndia"
BASE_URL = "https://www.realestateindia.com"
SUPPORTS = {"rent": ("flat", "house_villa", "pg_room"), "buy": ("flat", "house_villa")}

# ---- mapping block ----------------------------------------------------------------------------
# Area slug: lower-case, spaces to "-". Some areas carry the city ("hebbal-bangalore"); the ones seen
# on the site are listed here, any other area is tried plain and then with "-<city>" on a 404.
CITY = {"bengaluru": {"city_slug": "bangalore", "slugs": {
    "Indiranagar": "indira-nagar", "JP Nagar": "j-p-nagar", "Hebbal": "hebbal-bangalore",
    "Kalyan Nagar": "kalyan-nagar-bangalore", "Kanakapura Road": "kanakpura-road", "Bannerghatta Road": "bannerghatta"}}}
URLS = {  # {city} "bangalore", {slug} area slug, {pg} area slug without the city
    ("rent", "flat"): ("/{city}-property/flats-apartments-for-rent-in-{slug}.htm",),
    ("buy", "flat"): ("/{city}-property/flats-apartments-for-sale-in-{slug}.htm",),
    ("rent", "house_villa"): ("/{city}-property/individual-house-for-rent-in-{slug}.htm",
                              "/{city}-property/villa-for-rent-in-{slug}.htm"),
    ("buy", "house_villa"): ("/{city}-property/individual-house-for-sale-in-{slug}.htm",
                             "/{city}-property/villa-for-sale-in-{slug}.htm"),
    ("rent", "pg_room"): ("/pg-for-rent-in-{pg}-{city}.htm",),
}
SEARCHED = "_searched_locality"  # set by iter_pages on each record
SEL = {"card": "div.prop-clasified.ps-list", "title": ".head-title-left h2 a",
       "project": ".head-title-left p a[href*='/projects/']", "facts": "div.clasified-text-left li",
       "key": ".area-top", "value": ".area-btm", "desc": "span._data_show", "chips": "ul.chip-list li",
       "image": ".prop-class-img img", "posted": ".post-date", "listed_by": ".cal_user_info_name > span",
       "gallery": 'a[data-fancybox="PropertyModalGallery"]'}  # listing page: full-size photo links
# Never read: the rest of .prop-agent-details (advertiser name, logo, profile link), .releted-prop-btm,
# onclick handlers (advertiser ids), "View Phone No." links.
TOTAL = re.compile(r"Showing\s+([\d,]+)\s+Results")
PRICE = re.compile(r"₹\s*([\d,.]+)\s*(cr|lac|lakh)?", re.I)
MULT = {"cr": 10_000_000, "lac": 100_000, "lakh": 100_000}
# Most cards say "Call for Price", but the detail URL ends with the price: "-28-000-1247056.htm", "-2-34-cr-1466620.htm".
# shortcut: a slug ending in a number group (e.g. "sector-2-500-<id>") would read as a price; rare, check if prices look odd
URL_PRICE = re.compile(r"-(\d{1,3}(?:-\d{3})+|\d{1,3}(?:-\d{1,2})?-(?:lac|cr))-\d+\.htm$")
# shortcut: only units seen or common on Indian portals; add one when a card shows an unknown unit
UNIT_TO_SQFT = {"sqft": 1, "sqyards": 9, "sqyard": 9, "sqmeter": 10.7639, "sqm": 10.7639, "acre": 43560,
                "acres": 43560, "cent": 435.6, "ground": 2400, "guntha": 1089, "hectare": 107639}
AREA = {"super": ("Super Area", "Built Up Area"), "carpet": ("Carpet Area",), "plot": ("Plot Area",)}
KIND = (("pg_room", r"^pg\b"), ("builder_floor", r"builder floor"), ("house_villa", r"house|villa"),
        ("plot", r"\bplot|\bland\b"), ("flat", r"flat|apartment|studio|penthouse"))
SHARING = {"private": "single", "single": "single", "twin sharing": "double", "double sharing": "double",
           "triple sharing": "triple", "quad sharing": "four", "four sharing": "four"}
GENDER = (("boys & girls", "any"), ("girls & boys", "any"), ("co-living", "any"), ("unisex", "any"),
          ("women", "female"), ("girls", "female"), ("ladies", "female"),
          ("boys", "male"), ("gents", "male"), ("men", "male"))
FOOD = {"With Meals": True, "Without Meals": False}
LISTED_BY = {"owner": "owner", "agent": "agent", "builder": "builder"}
# -----------------------------------------------------------------------------------------------


def _str(x):
    s = " ".join(str(x).split()).strip(" ,") if x not in (None, "") else ""
    return s or None


def _text(node, sel):
    n = node.css_first(sel)
    return _str(n.text()) if n else None


def _price(s):
    m = PRICE.search(s or "")
    if not m:
        return None  # "Call for Price"
    try:
        return int(float(m.group(1).replace(",", "")) * MULT.get((m.group(2) or "").lower(), 1))
    except ValueError:
        return None


def _url_price(url):
    m = URL_PRICE.search(url)
    if not m:
        return None
    *num, unit = m.group(1).split("-")
    return int(float(".".join(num)) * MULT[unit]) if unit in MULT else int("".join(num) + unit)


def _sqft(s):
    m = re.match(r"([\d,.]+)\s*(.*)", s or "")
    factor = UNIT_TO_SQFT.get(re.sub(r"[\s.]", "", m.group(2)).lower()) if m else None
    try:
        return round(float(m.group(1).replace(",", "")) * factor, 1) if factor else None
    except ValueError:
        return None


def _slug(query, locality):
    city = CITY[query.city]
    return city["slugs"].get(locality) or "-".join(locality.lower().split())


def page_urls(query: SearchQuery, locality: str) -> list[str]:
    city, slug = CITY[query.city]["city_slug"], _slug(query, locality)
    pg = slug.removesuffix("-" + city)
    return [t.format(city=city, slug=slug, pg=pg) for t in URLS[(query.mode, query.property_type)]]


def _bhk(text):
    m = re.search(r"(\d+)(?:\.5)?\s*BHK", text or "")
    return int(m.group(1)) if m else None


def extract(html: str):
    """Return (card html list, total). total None when the page has neither cards nor a result count."""
    tree = LexborHTMLParser(html)
    cards = [c.html for c in tree.css(SEL["card"])]
    m = TOTAL.search(html)
    total = int(m.group(1).replace(",", "")) if m else (len(cards) if cards else None)
    return cards, total


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    # no city-wide paging (more results load by POST), so "all areas" walks the city's fixed area list
    localities = [locality] if locality else CITIES[query.city]["localities"]
    city = CITY[query.city]["city_slug"]
    urls = [(loc, path) for loc in localities for path in page_urls(query, loc)]
    limit = DEPTH_PAGES[query.depth]
    first = start[0] if start else 1
    for n, (loc, path) in enumerate(urls, 1):
        if n < first:
            continue
        resp = fetcher.get(BASE_URL + path)
        slug = _slug(query, loc)
        if resp.status_code == 404 and not slug.endswith("-" + city) and f"-in-{slug}.htm" in path:
            resp = fetcher.get(BASE_URL + path.replace(f"-in-{slug}.htm", f"-in-{slug}-{city}.htm"))
        last = n == len(urls) or (limit is not None and n >= limit)
        if resp.status_code == 404:  # the site doesn't know this area
            cards, total = [], 0
        else:
            cards, total = extract(resp.text)
        if query.bhk and query.property_type != "pg_room":
            want = {min(b, 5) for b in query.bhk}
            cards = [c for c in cards if (b := _bhk(_text(LexborHTMLParser(c), SEL["title"]))) and min(b, 5) in want]
            total = len(cards) if total is not None else None  # the site's count covers every BHK
        records = [{"html": c, SEARCHED: loc} for c in cards]
        yield n, Page(records=records, total=total, cursor=None if last else {"page": n}, raw=resp.text)
        if last:
            return


def parse(rec, query: SearchQuery) -> Listing:
    card = LexborHTMLParser(rec["html"]).css_first(SEL["card"])
    url = (card.attributes.get("data-url") if card else "") or ""
    m = re.search(r"-(\d+)\.htm$", url)
    if not url.startswith(BASE_URL + "/") or not m:
        raise ValueError("card without its detail link")
    facts = {}
    for li in card.css(SEL["facts"]):
        k, v = li.css_first(SEL["key"]), li.css_first(SEL["value"])
        if k and v:
            facts[_str(k.text())] = _str(v.text())
    title = _text(card, SEL["title"]) or ""
    low = title.lower()
    ptype = next((t for t, rx in KIND if re.search(rx, low)), query.property_type)

    # "2 BHK Flat for Rent in 4th Block, Koramangala, Bangalore | 1300 Sq.ft." -> ["4th Block", "Koramangala"]
    place = title.split(" | ")[0].rpartition(" in ")[2]
    parts = [p.strip() for p in place.split(",") if p.strip()][:-1]  # last part is the city
    locality, sub = (parts[-1] if parts else None), (", ".join(parts[:-1]) or None)
    searched = rec.get(SEARCHED) or (query.localities[0] if len(query.localities) == 1 else None)
    if searched and (locality or "").lower() != searched.lower() and \
            f"-{_slug(query, searched).removesuffix('-' + CITY[query.city]['city_slug'])}-" in url:
        locality, sub = searched, ", ".join(parts) or None

    posted = re.search(r"(\d{1,2} \w{3}, \d{4})", _text(card, SEL["posted"]) or "")
    img = card.css_first(SEL["image"])
    img = img.attributes.get("src") if img is not None and "no-img" not in (img.attributes.get("class") or "") else None
    desc = card.css_first(SEL["desc"])
    project = _text(card, SEL["project"]) or facts.get("Project & Society")
    l = Listing(portal=NAME, listing_id=m.group(1), url=url, mode=query.mode, city=query.city, property_type=ptype,
                title=_str(title), project_name=project, locality=locality, sub_locality=sub,
                furnishing=facts.get("Furnishing"), age=facts.get("Age of Property"),
                facing=re.sub(r"\s*Face$", "", facts["Facing"]) if facts.get("Facing") else None,
                listed_by_type=LISTED_BY.get((_text(card, SEL["listed_by"]) or "").lower()),
                posted_date=datetime.strptime(posted.group(1), "%d %b, %Y").date().isoformat() if posted else None,
                amenities=[t for t in (_str(n.text()) for n in card.css(SEL["chips"])) if t],
                image_url=img if img and img.startswith("http") else None, image_urls=None,
                description=scrub_text(_str(desc.text().replace("View all details", ""))) if desc else None,
                scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    price = _price(facts.get("Price")) or _url_price(url)
    if ptype == "pg_room":
        rooms = [r.strip().lower() for r in (facts.get("Room Type") or "").split(",") if r.strip()]
        l.rent_per_bed = l.price_inr = price  # "₹ 3,000 /month onwards": the cheapest bed
        l.sharing = SHARING.get(rooms[0]) if len(rooms) == 1 else None  # several types: which is cheapest is unknown
        hay = f"{low} {url.rsplit('/', 1)[-1].replace('-', ' ')}"
        l.gender = next((g for k, g in GENDER if re.search(rf"\b{re.escape(k)}\b", hay)), None)
        l.food_included = FOOD.get(facts.get("Food / Meals"))
        return l
    l.price_inr = price
    l.bhk = _bhk(facts.get("Bedrooms")) or _bhk(title)
    for basis, keys in AREA.items():
        v = next((_sqft(facts[k]) for k in keys if facts.get(k)), None)
        setattr(l, f"{basis}_area_sqft", v)
    l.area_basis = "plot" if ptype == "plot" and l.plot_area_sqft else (
        "super" if l.super_area_sqft else ("carpet" if l.carpet_area_sqft else None))
    area = l.plot_area_sqft if l.area_basis == "plot" else (l.super_area_sqft or l.carpet_area_sqft)
    l.price_per_sqft = round(price / area, 1) if price and area else None
    return l


def detail_photos(listing: Listing, fetcher) -> list[str]:
    """The full-size links of the listing page's photo gallery."""
    tree = LexborHTMLParser(fetcher.get(listing.url).text)
    urls = [n.attributes.get("href") or "" for n in tree.css(SEL["gallery"])]
    return list(dict.fromkeys(u for u in urls if u.startswith("https://")))
