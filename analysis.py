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
