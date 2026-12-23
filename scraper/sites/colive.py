"""Colive adapter: managed co-living rooms (Rent, PG only).

Colive's public pages load rooms with a robots-allowed JSON POST (`/api/Colive/GetPropertySearchDetails`), the same
call its own search page makes. Each area's search path (zone included) is read from links on the city page.
See docs/sites/colive.md.
"""
import json
import re
from datetime import date, datetime, timezone

from scraper.models import Listing, Page, SearchQuery
from scraper.scrub import scrub_text

NAME = "colive"
LABEL = "Colive"
BASE_URL = "https://www.colive.com"
SUPPORTS = {"rent": ("pg_room",), "buy": ()}

# ---- mapping block ----------------------------------------------------------------------------
CITY = {"bengaluru": {"slug": "bangalore"}}
CITY_PAGE = BASE_URL + "/pg-in-{slug}/"
SEARCH_URL = BASE_URL + "/api/Colive/GetPropertySearchDetails"
AREA_LINK = r'href="https://www\.colive\.com/({slug}/(?:[a-z0-9-]+/)?pg-in-([a-z0-9-]+))/?"'
SHARING = {"single": "single", "solo": "single", "twin": "double", "couple": "double", "double": "double",
           "3s": "triple", "triple": "triple", "4s": "four"}
# Never read: EmailId, ContactNumber (and nothing else that isn't listed in parse()).
# -----------------------------------------------------------------------------------------------


def supports_city(city) -> bool:
    return city in CITY


def _int(x):
    try:
        v = int(float(x))
        return v or None
    except (TypeError, ValueError):
        return None


def _slug(text) -> str:
    return str(text or "").lower().replace(" ", "-")  # same rule Colive's own page uses (keeps a trailing "-")


def _body(location_path) -> dict:
    return {"Date": date.today().strftime("%d-%m-%Y"), "LocationName": location_path, "OfferId": 0, "RoomTypeIds": "",
            "PropertyVariantsIds": "", "PropertyModelTypes": "1", "RoomSubTypeIds": "", "RoomClassIds": "",
            "FurnishStatusIds": "", "Latitude": "", "Longitude": "", "Distance": "", "RoomShareCategory": "",
            "MinValue": "", "MaxValue": "", "CustomerID": ""}


def search_key(query: SearchQuery, locality) -> str:
    return query.key() + "|" + (locality or "")


def iter_pages(query: SearchQuery, fetcher, start, locality=None):
    """One POST per area (or for the whole city); Colive returns all of an area's rooms in one answer."""
    if start:  # the single page was already done
        return
    slug = CITY[query.city]["slug"]
    if locality:
        city_html = getattr(fetcher, "_colive_city_page", None)
        if city_html is None:  # fetched once per run, then reused for every area
            city_html = fetcher.get(CITY_PAGE.format(slug=slug)).text
            try:
                fetcher._colive_city_page = city_html
            except AttributeError:
                pass
        paths = {area: path for path, area in re.findall(AREA_LINK.format(slug=slug), city_html)}
        path = paths.get(_slug(locality))
        if path is None:  # Colive has no page for this area
            yield 1, Page(records=[], total=0, cursor=None, raw=city_html)
            return
    else:
        path = f"pg-in-{slug}"
    resp = fetcher.post(SEARCH_URL, json=_body(path),
                        headers={"Content-Type": "application/json", "Referer": f"{BASE_URL}/{path}/"})
    try:
        data = json.loads(resp.text)
        records = (data.get("Data") or {}).get("Property") if data.get("Status") == "success" else None
    except (ValueError, AttributeError):
        records = None
    if records is None:
        yield 1, Page(records=[], total=None, cursor=None, raw=resp.text)
        return
    yield 1, Page(records=records, total=len(records), cursor=None, raw=resp.text)


def parse(rec, query: SearchQuery) -> Listing:
    city = CITY[query.city]["slug"]
    rent = _int(rec.get("DiscountedPrice")) or _int(rec.get("Price"))
    name = " ".join(str(rec.get("PropertyName") or "").split()) or None
    area = " ".join(str(rec.get("LocationName") or "").split()) or None
    url = (f"{BASE_URL}/{city}/pg-in-{_slug(rec.get('LocationName'))}/{_slug(rec.get('PropertyName'))}/"
           f"{str(rec.get('Link') or '').lower()}")
    try:
        lat, lng = float(rec.get("Latitude")), float(rec.get("Longitude"))
    except (TypeError, ValueError):
        lat = lng = None
    room = " ".join(x for x in (rec.get("PropertyType"), rec.get("RoomSubType"), rec.get("RoomClass")) if x)
    return Listing(portal=NAME, listing_id=str(rec["PropertyID"]), url=url, mode="rent", city=query.city,
                   property_type="pg_room", title=name, project_name=name, locality=area,
                   rent_per_bed=rent, price_inr=rent, deposit_inr=_int(rec.get("SecurityDeposit")),
                   sharing=SHARING.get(str(rec.get("RoomType") or "").strip().lower()),
                   furnishing=" ".join(str(rec.get("FurnishStatus") or "").split()) or None,
                   lat=lat or None, lng=lng or None, geo_approx=False if lat else None,
                   image_url=rec.get("ImageName") if str(rec.get("ImageName") or "").startswith("http") else None,
                   image_urls=[i["Image"] for i in sorted(rec.get("Images") or [], key=lambda i: i.get("SortOrder") or 0)
                               if str(i.get("Image") or "").startswith("http")],  # 560x340, the largest Colive has
                   description=scrub_text(room) or None, listed_by_type="builder", brokerage_free=True,
                   scraped_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
