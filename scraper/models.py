"""Shared data shapes: one Listing per property, one SearchQuery per scrape, one Page per results page."""
import json
from dataclasses import dataclass, field

PROPERTY_TYPES = ("flat", "builder_floor", "house_villa", "plot", "pg_room", "commercial")
DEPTH_PAGES = {"quick": 3, "standard": 50, "everything": None}


@dataclass
class Listing:
    portal: str
    listing_id: str
    url: str
    mode: str  # 'buy' | 'rent'
    city: str
    property_type: str
    title: str | None = None
    project_name: str | None = None
    builder: str | None = None
    locality: str | None = None
    sub_locality: str | None = None
    bhk: int | None = None
    carpet_area_sqft: float | None = None
    super_area_sqft: float | None = None
    plot_area_sqft: float | None = None
    area_basis: str | None = None  # 'carpet' | 'super' | 'plot'
    price_inr: int | None = None
    price_per_sqft: float | None = None
    deposit_inr: int | None = None
    maintenance_inr: int | None = None
    rent_per_bed: int | None = None
    sharing: str | None = None
    gender: str | None = None
    food_included: bool | None = None
    tenant_preference: str | None = None
    pets_allowed: bool | None = None
    brokerage_free: bool | None = None
    floor: str | None = None
    total_floors: int | None = None
    facing: str | None = None
    age: str | None = None
    possession_status: str | None = None
    furnishing: str | None = None
    amenities: list[str] = field(default_factory=list)
    posted_date: str | None = None
    listed_by_type: str | None = None  # 'owner' | 'agent' | 'builder'
    lat: float | None = None
    lng: float | None = None
    geo_approx: bool | None = None  # True when the point is the locality's centre, not the building
    image_url: str | None = None  # the card's small photo
    # full-size photos in the site's order; None = not looked up yet (sites that need the listing's own page)
    image_urls: list[str] | None = field(default_factory=list)
    description: str | None = None
    commercial_subtype: str | None = None
    scraped_at: str | None = None


@dataclass(frozen=True)
class SearchQuery:
    city: str
    mode: str
    property_type: str
    bhk: tuple[int, ...] = ()
    localities: tuple[str, ...] = ()
    depth: str = "standard"
    refresh: str = "full"  # 'quick' = newest first, stop at an all-seen page

    def key(self) -> str:
        return json.dumps({"city": self.city, "mode": self.mode, "property_type": self.property_type,
                           "bhk": sorted(self.bhk), "localities": sorted(self.localities),
                           "depth": self.depth, "refresh": self.refresh}, sort_keys=True)


@dataclass
class Page:
    records: list
    total: int | None  # site's reported result count; None = unknown
    cursor: dict | None  # what's needed to fetch the next page; None = last page
    raw: str
