from pathlib import Path
from scraper.robots import RobotsRules
R = RobotsRules.parse(Path("tests/fixtures/robots_magicbricks.txt").read_text())

def test_magicbricks_rules():
    assert R.allowed("/mbsrp/propertySearch.html?editSearch=Y&category=R&propertyType=10002")
    assert R.allowed("/pg-in-bangalore-pppfr")
    assert not R.allowed("/property-for-rent/residential-real-estate?bedroom=1&proptype=Multistorey-Apartment")
    assert not R.allowed("/propertyDetails/viewProject-x")
    assert not R.allowed("/property-for-rent/Hostel-in-x")

def test_named_bot_groups_do_not_apply_to_star():
    r = RobotsRules.parse("User-agent: BadBot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin/\n")
    assert r.allowed("/x") and not r.allowed("/admin/x")

def test_dollar_anchor_and_allow_wins_tie():
    r = RobotsRules.parse("User-agent: *\nDisallow: /*.pdf$\nAllow: /a\nDisallow: /a\n")
    assert not r.allowed("/x/file.pdf") and r.allowed("/x/file.pdf?v=1") and r.allowed("/a")

def test_empty_rules_allow_everything():
    assert RobotsRules.parse("").allowed("/anything")
