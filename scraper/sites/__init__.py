"""Registry of site adapters. Each module: NAME, LABEL, BASE_URL, SUPPORTS, search_key, iter_pages, parse."""
from scraper.sites import commonfloor, magicbricks, nobroker, squareyards

SITES = {m.NAME: m for m in (magicbricks, nobroker, squareyards, commonfloor)}
