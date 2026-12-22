---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: []
---

# Surface: results app (web/index.html)

Scope: the single-page local app, covering the Results, Saved & alerts and Site health tabs. Mode: Operate. Build path: code-led.
Audience and job: the owner, or someone who cloned the repo, on a laptop in long sessions. They compare many listings across sites, judge price against the area, look at photos and the map, then shortlist.
Constraints: keep every working behaviour (filters, scrape, progress, cards, map, detail drawer, shortlist, saved searches, settings, health, CSV, URL presets). Vanilla HTML, CSS and JS. Leaflet map.

## Direction contract
THESIS: the property-portal standard at Airbnb, Zillow and Housing.com craft. The list and the map are one instrument. It refuses busy portal clutter: no banners, no ad tiles, no badge confetti.
OWN-WORLD:
- **Colour and ground:** white ground, cool grey hairlines, near-black slate text. One coral-red brand accent goes on primary actions and selection only. Green is used only for "below area", amber only for "check price".
- **Type and shape:** Inter for UI, with tabular figures. Rounded 12px cards with photos at 3:2, and soft shadows on hover.
STORY: you see at once what's cheap for the area, where it is, and what it looks like. Then you shortlist with a heart and step through details.
FIRST VIEWPORT:
- **Top:** a sticky white header (logo, tabs, Save search, Scrape), then a filter bar of pill controls.
- **Left 58%:** a two-column photo-card grid under a results header with count, sort and toggles.
- **Right 42%:** a sticky map with price-pill markers.
- **Signature interaction:** hovering a card lifts its map pill and hovering a pill rings its card. The selected listing's pill turns dark.
FORM: canon (standing exit, chosen by the user); seed:1c5c55e6cbdcf34e
FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
