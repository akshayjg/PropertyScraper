"""Registry of site adapters. Each module: NAME, LABEL, BASE_URL, SUPPORTS, search_key, iter_pages, parse.

A site covers a city when scraper/cities.py has an entry for it under that city, or (for sites that keep their own
area codes) when its module-level CITY table has the city.
"""
from scraper.cities import CITIES
from scraper.sites import colive, commonfloor, magicbricks, nobroker, realestateindia, squareyards

SITES = {m.NAME: m for m in (magicbricks, nobroker, squareyards, commonfloor, realestateindia, colive)}

for _m in SITES.values():
    if not hasattr(_m, "supports_city"):
        _m.supports_city = (lambda city, m=_m: m.NAME in CITIES.get(city, {}) or city in getattr(m, "CITY", {}))
