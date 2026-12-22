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
    assert "plot" not in nb.SUPPORTS["buy"] and CITIES["bengaluru"]["nobroker"]["city_slug"] == "bangalore"
