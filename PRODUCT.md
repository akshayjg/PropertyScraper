# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
- The owner: searching Indian property for a mix of jobs, renting now, watching the buy market, and spotting investment deals.
- Anyone who finds the public GitHub repo and runs it on their own machine for the same kind of search. They meet it first through the README and the local page, and get no help from the author.

## Product Purpose
A local tool that collects flat, house, plot and PG listings from several Indian property sites into one database, and helps decide what's worth a visit. It does this with a deal score against the local median, duplicates collapsed across sites, price history, rental yield, commute and metro distance, paperwork hints and RERA checks. Success means a shortlist you trust after one sit-down session, instead of five browser tabs and a spreadsheet.

## Positioning
It's on your side, not the listing sites'. It merges every site, ranks by how far below the area median a listing is, shows when the same flat is posted five times, and never stores the people behind listings. No portal can copy that, because every portal is one of the sources.

## Operating Context
- Mostly laptop, in longer evening or weekend sessions, comparing many listings side by side with the map.
- Scrapes run in the background while you browse. Saved searches run on a schedule and send alerts (Telegram or email) that open on a phone.
- Five cities so far: Bengaluru, Pune, Hyderabad, Chennai and Mumbai. Prices are in ₹, shown in lakh and crore.

## Capabilities and Constraints
- Runs only on 127.0.0.1. It's vanilla HTML, CSS and JS served by FastAPI, with no build step, a Leaflet and OpenStreetMap map, and SQLite.
- Sites today: MagicBricks, NoBroker, Square Yards, CommonFloor, RealEstateIndia and Colive.
- Scraping rules are non-negotiable: polite pacing, robots.txt, stop on any block, and no personal data.
- Data shapes the UI has to carry:
  - buy vs rent; property types (flat, builder floor, house/villa, plot, PG/room);
  - price, ₹/sq ft, deposit and maintenance;
  - deal %, a "check price" flag, duplicates;
  - days on market, yield, drive minutes, nearest metro;
  - paperwork flags (khata, OC, water), a shortlist with notes and status;
  - per-site scrape progress and health;
  - listing photos that may be missing.

## Brand Commitments
- **Look:** the familiar property-portal standard, chosen on 2026-12-22 over distinctive directions, built with no irony and no smuggled quirks. The craft bar is **Airbnb, Zillow and Housing.com**: photo-led listing cards, a map kept in sync with the list, calm white UI, and precise details.
- **Name:** "Property Scraper".

## Evidence on Hand
- Real scraped listings in the local `data/listings.db`, with photos linked from the sites. This data is git-ignored and must never ship in the repo.
- There are no testimonials, users or metrics, and none should be invented.

## Product Principles
1. **Decide, don't browse.** Every screen helps rank, compare and shortlist. It isn't a second portal.
2. **Honest numbers.** Show the basis behind a deal: the median, how many listings, approximate locations. Say "check price" rather than hype.
3. **Calm under load.** Scrapes, alerts and many listings shouldn't make the page noisy or slow.
4. **Respect the sources and the people.** Polite scraping, and no personal data anywhere in the UI or exports.
5. **Works for a stranger.** Someone cloning the repo understands the page without the author present.

## Accessibility & Inclusion
No specific requirement has been established yet. The current baseline is keyboard-reachable controls, visible focus and labelled inputs.
