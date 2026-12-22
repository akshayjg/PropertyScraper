from scraper.scrub import scrub_text, scrub_json

def test_scrub_text_removes_contacts():
    s = "Call +91 98450-12345 or 080 2345 6789, mail a.b@x.in, see https://wa.me/123"
    out = scrub_text(s)
    assert "98450" not in out and "a.b@x.in" not in out and "wa.me" not in out
    assert out.count("[removed]") >= 3

def test_scrub_text_keeps_prices_and_areas():
    assert scrub_text("Rent 45000, 1200 sqft, 3 BHK") == "Rent 45000, 1200 sqft, 3 BHK"

def test_scrub_text_none():
    assert scrub_text(None) is None

def test_scrub_json_drops_personal_keys_keeps_listing_keys():
    o = {"oname": "Santosh", "contName": "S", "companyname": "X Links", "prjname": "L&T Raintree",
         "lmtDName": "Hebbal", "price": 50000, "nested": [{"pEmailuuid": "u", "seoDesc": "call 9845012345"}]}
    out = scrub_json(o)
    assert set(out) == {"prjname", "lmtDName", "price", "nested"}
    assert out["nested"] == [{"seoDesc": "call [removed]"}]

def test_scrub_text_blanks_personal_html_attributes_but_keeps_property_name():
    h = '<span data-advname="Ravi Kumar" data-ownerid="42657625" data-usertype="Owner" data-pgname="Zolo Fabro PG" data-maskednumber="98xxx">'
    out = scrub_text(h)
    assert "Ravi Kumar" not in out and "42657625" not in out and "98xxx" not in out
    assert 'data-pgname="Zolo Fabro PG"' in out and 'data-usertype="Owner"' in out

def test_scrub_text_keeps_html_attribute_quotes_intact():
    assert scrub_text('<img src="https://x.com/y.jpg" alt="a">') == '<img src="[removed]" alt="a">'
    assert scrub_text("<a onclick=\"go('https://x.com/p','')\">") == "<a onclick=\"go('[removed]','')\">"
