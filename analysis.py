"""Deal score and duplicate grouping over listing rows (dicts from db.query_listings). Pure functions, no writes."""
import math
import re
import statistics
from collections import defaultdict

MIN_COMPARABLES = 5
OUTLIER_LOW, OUTLIER_HIGH = 0.25, 4.0  # a value this far from the median is probably junk, not a deal
FLATLIKE = {"flat", "builder_floor", "house_villa"}


def locality_key(row, city_localities) -> str:
    """Map messy site locality text onto the city's fixed list where possible."""
    texts = [str(row.get(k) or "") for k in ("locality", "sub_locality")]
    squashed = [re.sub(r"[^a-z]", "", t.lower()) for t in texts]
    for name in city_localities:
        n = re.sub(r"[^a-z]", "", name.lower())
        if n and any(n in s for s in squashed):
            return name.lower()
    return " ".join(texts[0].lower().split())


def deal_value(row, city_localities):
    """(group key, value compared) or None when the listing can't be compared."""
    loc, t, mode = locality_key(row, city_localities), row["property_type"], row["mode"]
    if t == "pg_room":
        v = row.get("rent_per_bed")
        return ((mode, t, loc, row.get("sharing")), v) if v and row.get("sharing") else None
    v = row.get("price_per_sqft")
    if not v or not row.get("area_basis"):
        return None
    if t == "plot":
        return (mode, t, loc, row["area_basis"]), v
    if t in FLATLIKE and row.get("bhk"):
        return (mode, t, loc, row["bhk"], row["area_basis"]), v
    if t == "commercial":
        return (mode, t, loc, row.get("commercial_subtype"), row["area_basis"]), v
    return None


def add_deal_scores(rows, population, city_localities) -> None:
    groups = defaultdict(list)
    for r in population:
        kv = deal_value(r, city_localities)
        if kv:
            groups[kv[0]].append(kv[1])
    for r in rows:
        r.update(deal_pct=None, deal_median=None, deal_n=None, deal_flag=None)
        kv = deal_value(r, city_localities)
        if not kv or len(groups[kv[0]]) < MIN_COMPARABLES:
            continue
        median = statistics.median(groups[kv[0]])
        r["deal_median"], r["deal_n"] = round(median, 1), len(groups[kv[0]])
        if not OUTLIER_LOW * median <= kv[1] <= OUTLIER_HIGH * median:
            r["deal_flag"] = "check_price"
            continue
        r["deal_pct"] = round((median - kv[1]) / median * 100)


# ---- duplicate grouping (spec §8.8): when in doubt, don't merge ------------------------------
AREA_TOL, PRICE_TOL, NEAR_M, CENTRE_POINT_MIN = 0.03, 0.05, 100, 3
GENERIC_PROJECTS = {"standalonebuilding", "independenthouse", "na", "none", "individual", "notapplicable"}
PROJECT_NOISE = {"apartment", "apartments", "residency", "residences", "residence", "enclave", "towers", "tower",
                 "homes", "the", "flats", "society"}


def norm_project(name):
    words = re.sub(r"[^a-z0-9]+", " ", str(name or "").lower().replace("&", " and ")).split()
    key = "".join(w for w in words if w not in PROJECT_NOISE)
    return None if not key or key in GENERIC_PROJECTS or "".join(words) in GENERIC_PROJECTS else key


def _key(r) -> str:
    return f"{r['portal']}/{r['listing_id']}"


def _area(r):
    basis = r.get("area_basis")
    return {"super": r.get("super_area_sqft"), "carpet": r.get("carpet_area_sqft"),
            "plot": r.get("plot_area_sqft")}.get(basis) if basis else None


def _price(r):
    return r.get("rent_per_bed") if r["property_type"] == "pg_room" else r.get("price_inr")


def _close(a, b, tol) -> bool:
    return bool(a) and bool(b) and abs(a - b) <= tol * max(a, b)


def _metres(a, b) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def _same_flat(a, b, shared_points) -> bool:
    if a.get("area_basis") != b.get("area_basis") or not _close(_area(a), _area(b), AREA_TOL):
        return False
    if not _close(_price(a), _price(b), PRICE_TOL):  # PGs have no area, so they never get this far
        return False
    pa, pb = norm_project(a.get("project_name")), norm_project(b.get("project_name"))
    if pa and pb:
        return pa == pb
    pts = [(r.get("lat"), r.get("lng")) for r in (a, b)]
    if any(None in p for p in pts) or any((round(p[0], 4), round(p[1], 4)) in shared_points for p in pts):
        return False  # no point, or a locality-centre point shared by many listings
    return _metres(*pts) <= NEAR_M


def add_groups(rows, city_localities) -> None:
    parent = {_key(r): _key(r) for r in rows}

    def find(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    points = defaultdict(int)
    for r in rows:
        if r.get("lat") is not None and r.get("lng") is not None:
            points[(round(r["lat"], 4), round(r["lng"], 4))] += 1
    shared = {p for p, n in points.items() if n >= CENTRE_POINT_MIN}
    blocks = defaultdict(list)
    for r in rows:
        sub = r.get("sharing") if r["property_type"] == "pg_room" else r.get("bhk")
        blocks[(r["mode"], r["property_type"], sub, locality_key(r, city_localities))].append(r)
    for members in blocks.values():
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if find(_key(a)) != find(_key(b)) and _same_flat(a, b, shared):
                    parent[find(_key(a))] = find(_key(b))
    groups = defaultdict(list)
    for r in rows:
        groups[find(_key(r))].append(r)
    for members in groups.values():
        rep = min(members, key=lambda r: (_price(r) if _price(r) is not None else math.inf, _key(r)))
        for r in members:
            r["group_id"], r["group_size"], r["group_members"] = _key(rep), len(members), None
        rep["group_members"] = [{"portal": r["portal"], "listing_id": r["listing_id"], "url": r["url"],
                                 "price_inr": r.get("price_inr")} for r in members]


# ---- listing age, rental yield, paperwork flags -------------------------------------------------
STALE_DAYS, MIN_RENT_COMPARABLES = 60, 3


def _day(iso):
    from datetime import date
    try:
        return date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return None


def add_listing_age(rows, today=None) -> None:
    """days_listed from the site's posted date (else when we first saw it); stale after 60 days = room to negotiate."""
    from datetime import date
    now = _day(today) if today else date.today()
    for r in rows:
        start = _day(r.get("posted_date")) or _day(r.get("first_seen"))
        r["days_listed"] = (now - start).days if start else None
        r["stale"] = r["days_listed"] is not None and r["days_listed"] >= STALE_DAYS


def add_rental_yield(sale_rows, rent_population, city_localities) -> None:
    """Estimate monthly rent for flats/houses for sale from rentals of the same type, BHK and area basis nearby."""
    rents = defaultdict(list)
    for r in rent_population:
        if r["property_type"] in FLATLIKE and r.get("bhk") and r.get("price_per_sqft") and r.get("area_basis"):
            rents[(locality_key(r, city_localities), r["property_type"], r["bhk"], r["area_basis"])].append(r["price_per_sqft"])
    for r in sale_rows:
        r.update(est_rent=None, gross_yield=None, yield_n=None)
        area, price = _area(r), r.get("price_inr")
        if r["property_type"] not in FLATLIKE or not r.get("bhk") or not area or not price:
            continue
        comps = rents.get((locality_key(r, city_localities), r["property_type"], r["bhk"], r.get("area_basis")), [])
        if len(comps) < MIN_RENT_COMPARABLES:
            continue
        r["est_rent"] = int(round(statistics.median(comps) * area, -2))
        r["gross_yield"] = round(r["est_rent"] * 12 / price * 100, 1)
        r["yield_n"] = len(comps)


PAPERWORK = (  # (flag, pattern) — first match per group wins; groups: khata, OC, water
    (("A khata", r"\ba[\s-]?khata\b"), ("B khata", r"\bb[\s-]?khata\b"), ("E-khata", r"\be[\s-]?khata\b")),
    (("No OC", r"\bno oc\b|\boc (?:not|pending|awaited|yet to)"), ("OC", r"\boc\b|occupancy certificate")),
    (("Cauvery water", r"cauvery|kaveri water|bwssb"), ("Borewell", r"bore ?well")),
)


def paperwork_flags(row) -> list[str]:
    """Bengaluru resale paperwork hints found in the listing's own text (khata type, OC, water source)."""
    text = " ".join(str(row.get(k) or "") for k in ("title", "description")).lower()
    flags = []
    for group in PAPERWORK:
        for flag, pattern in group:
            if re.search(pattern, text):
                flags.append(flag)
                break
    return flags
