"""Karnataka RERA project lookup: is a project registered, by whom, and when is it due?

Not a listings source. The public "Search Project Details" form on /viewAllProjects is a plain POST
(no CAPTCHA, no login, no token), so this module adds one small paced POST helper. The search matches the
project name exactly, so a name with no rows is matched against the site's own list of project names
(shipped in every response for its autocomplete box) and each match is searched. See docs/sites/rera.md.
"""
import re
from datetime import datetime

from selectolax.lexbor import LexborHTMLParser

from scraper.fetch import Blocked, classify_response
from scraper.scrub import scrub_text

NAME = "rera"
BASE_URL = "https://rera.karnataka.gov.in"
SEARCH_URL = BASE_URL + "/projectViewDetails"
MAX_NAMES = 5  # each search is one ~6.5 MB response, so cap the follow-up searches per lookup

# ---- mapping block ----------------------------------------------------------------------------
FORM = {"project": "", "firm": "", "appNo": "", "regNo": "", "district": "0", "subdistrict": "0", "btn1": "Search"}
TABLE = "#approvedTable"
COLUMNS = {  # result key <- table header text (allow-list; no other column is read)
    "registration_no": "REGISTRATION NO", "project_name": "PROJECT NAME", "promoter": "PROMOTER NAME",
    "district": "DISTRICT", "status": "STATUS", "proposed_completion": "PROPOSED COMPLETION DATE",
}
NAME_LIST = re.compile(r"applicationNameList3\s*\.push\('((?:[^'\\]|\\.)*)'\)")  # project names only
# Promoters can be individuals; keep the promoter only when it reads as a firm. No marker -> None.
COMPANY = re.compile(r"\b(limited|ltd|pvt|private|llp|llc|inc|corporation|corp|company|developers?|builders?|"
                     r"constructions?|infra\w*|estates?|propert(y|ies)|realty|realtors|homes|housing|projects|"
                     r"ventures|enterprises|group|associates|promoters|shelters|authority|board|trust|society|"
                     r"developments?|spaces|structures|township|industries|holdings|investments?)\b", re.I)
# -----------------------------------------------------------------------------------------------


def _post(fetcher, url, data):
    """One POST through the fetcher's session, under its lock and pacing (Fetcher itself only does GET)."""
    with fetcher._lock:
        fetcher._check_robots(url, None)
        fetcher._wait()
        try:
            resp = fetcher.session.post(url, data=data, timeout=45)
        finally:
            fetcher._mark()
    kind = classify_response(resp.status_code, resp.text)
    if kind != "ok":
        raise Blocked("challenge" if kind == "challenge" else f"HTTP {resp.status_code} / captcha")
    if resp.status_code != 200:  # no retries: one failed lookup is cheap to repeat by hand
        raise RuntimeError(f"{NAME}: HTTP {resp.status_code}")
    return resp


def _search(fetcher, project: str) -> str:
    return _post(fetcher, SEARCH_URL, dict(FORM, project=project)).text


def _str(x):
    s = " ".join(str(x or "").split())
    return s or None


def _date(s):
    s = _str(s)
    for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s or "", fmt).date().isoformat()
        except ValueError:
            pass
    return s


def parse_results(html: str) -> list[dict]:
    i, j = html.find('id="approvedTable"'), html.find("</table>", html.find('id="approvedTable"'))
    if i < 0:
        return []
    table = LexborHTMLParser(html[html.rfind("<table", 0, i):j + 8])  # the page is ~6.5 MB; parse the table only
    heads = [_str(th.text()) for th in table.css(f"{TABLE} thead th")]
    idx = {k: heads.index(h) for k, h in COLUMNS.items() if h in heads}
    out = []
    for tr in table.css(f"{TABLE} tbody tr"):
        cells = [_str(td.text()) for td in tr.css("td")]
        get = lambda k: cells[idx[k]] if k in idx and idx[k] < len(cells) else None
        promoter = get("promoter")
        out.append({"registration_no": get("registration_no"), "project_name": scrub_text(get("project_name")),
                    "promoter": promoter if promoter and COMPANY.search(promoter) else None,
                    "district": get("district"), "status": get("status"),
                    "proposed_completion": _date(get("proposed_completion"))})
    return out


def project_names(html: str) -> list[str]:
    return list(dict.fromkeys(_str(m.group(1).replace("\\'", "'")) for m in NAME_LIST.finditer(html)))


def lookup_project(name: str, fetcher) -> list[dict]:
    """Registered projects whose name is `name` or contains it (case ignored). 1 to 1+MAX_NAMES requests."""
    name = _str(name)
    if not name:
        return []
    html = _search(fetcher, name)
    rows = parse_results(html)
    if rows:
        return rows
    wanted = name.lower()
    out = []
    for n in [n for n in project_names(html) if n and wanted in n.lower() and n != name][:MAX_NAMES]:
        out += parse_results(_search(fetcher, n))
    return out
