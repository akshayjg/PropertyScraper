from scraper.cities import CITIES
from scraper.sites import SITES

def test_every_city_has_localities_and_center():
    b = CITIES["bengaluru"]
    assert len(b["localities"]) >= 40 and len(set(b["localities"])) == len(b["localities"])
    assert b["label"] == "Bengaluru" and len(b["center"]) == 2

def test_sites_registry():
    mb = SITES["magicbricks"]
    assert "plot" in mb.SUPPORTS["buy"]
    assert "pg_room" in mb.SUPPORTS["rent"] and "plot" not in mb.SUPPORTS["rent"]
    assert mb.NAME == "magicbricks" and mb.BASE_URL.startswith("https://")

def test_nobroker_registered():
    nb = SITES["nobroker"]
    assert nb.SUPPORTS["rent"] == ("flat", "builder_floor", "house_villa", "pg_room")
    assert nb.SUPPORTS["buy"] == ("flat",) and CITIES["bengaluru"]["nobroker"]["city_slug"] == "bangalore"

def test_every_site_supports_bengaluru_and_reports_unknown_city():
    for name, mod in SITES.items():
        assert mod.supports_city("bengaluru"), name
        assert not mod.supports_city("atlantis"), name
    assert "realestateindia" in SITES and "squareyards" in SITES and "commonfloor" in SITES
