---
name: Property Scraper
description: A local, calm property-portal workspace where the list and the map are one instrument.
colors:
  bg: "#ffffff"
  subtle: "#f6f7f9"
  line: "#e6e8ec"
  line-strong: "#d4d7de"
  ink: "#1d2230"
  muted: "#5d6473"
  brand: "#e0384b"
  brand-hover: "#c92c3f"
  brand-soft: "#fdecee"
  good: "#0b7a4b"
  good-soft: "#e6f4ec"
  warn: "#8a5300"
  warn-soft: "#fdf1da"
  bad: "#b42318"
  bad-soft: "#fdecea"
typography:
  headline:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    letterSpacing: "-0.01em"
  price:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "18px"
    fontWeight: 700
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  price-detail:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "26px"
    fontWeight: 700
    letterSpacing: "-0.01em"
    fontFeature: "tnum"
  body:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  body-dense:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "14.5px"
    fontWeight: 400
    lineHeight: 1.5
  meta:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  label:
    fontFamily: "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "12px"
    fontWeight: 600
rounded:
  pill: "999px"
  md: "12px"
  sm: "8px"
spacing:
  control-gap: "8px"
  gutter-compact: "14px"
  gutter: "24px"
  card-col-gap: "22px"
  card-row-gap: "28px"
components:
  button-primary:
    backgroundColor: "{colors.brand}"
    textColor: "{colors.bg}"
    rounded: "{rounded.sm}"
    height: "40px"
    padding: "0 16px"
  button-primary-hover:
    backgroundColor: "{colors.brand-hover}"
  button-ghost:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "40px"
    padding: "0 16px"
  filter-pill:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    height: "38px"
    padding: "0 34px 0 16px"
  filter-pill-set:
    backgroundColor: "{colors.subtle}"
  chip-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.bg}"
    rounded: "{rounded.pill}"
    height: "38px"
    padding: "0 14px"
  listing-card-media:
    backgroundColor: "{colors.subtle}"
    rounded: "{rounded.md}"
  card-badge:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "3px 9px"
  price-pin:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "4px 9px"
  price-pin-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.bg}"
  text-input:
    backgroundColor: "{colors.bg}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "40px"
    padding: "0 12px"
  map-toggle:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.bg}"
    rounded: "{rounded.pill}"
    height: "46px"
    padding: "0 20px"
---

# Design System: Property Scraper

## Overview

**Creative North Star: "The Calm Portal"**

The property-portal standard, built at Airbnb, Zillow and Housing.com craft, on purpose and without irony. It's a white workspace with cool grey hairlines and near-black slate text. Listing photos carry the colour, and everything else stays quiet so the photos and prices can be read. The list and the map work as one instrument: a photo-card grid on the left, a sticky muted map of price pills on the right, and hover state that passes between them.

Density is medium. Cards breathe (28px between rows), but the filter bar, price rows and detail drawer are compact and exact. Figures use tabular numerals everywhere, so prices and ₹/sq ft line up. The single coral accent marks what you act on or keep: Scrape, Save, Open listing and the saved heart. Selection itself is shown in ink, not coral. Green and amber are signal colours for good news and caution, never decoration. The build has no banners, no ad tiles and no badge confetti.

**Key Characteristics:**
- White ground, hairline borders (1px `line` / `line-strong`), slate ink text.
- Photo-first listing cards at 3:2 with 12px corners; shadows appear only on hover or selection.
- Fully rounded pill controls in the filter bar; a selected state is a solid ink fill.
- Price-pill map markers on grayscale OpenStreetMap tiles, linked to cards by hover.
- Inter throughout, weights 400 to 700, tabular figures.
- One easing curve (`cubic-bezier(.16, 1, .3, 1)`) with short, quiet motion, all of it turned off under reduced motion.

## Colors

A cool neutral ground with one warm coral accent and two muted signal pairs. Each signal is a deep text colour on a pale tint.

### Primary
- **Portal Coral** (`brand`): primary actions (Scrape, the Save buttons on settings forms, the drawer's full-width Open listing link), the filled saved heart, the pressed state of the drawer's shortlist button, the logo mark and the text caret. Its hover is **Deep Coral** (`brand-hover`). **Coral Blush** (`brand-soft`) is used only for text selection.

### Neutral
- **White Ground** (`bg`): the page, header, filter bar, cards, popovers, drawer and inputs.
- **Mist** (`subtle`): photo placeholders, table header rows, the progress strip, hover fills on list rows and tabs, and a filter pill that has a value set.
- **Hairline** (`line`): section dividers, the header and filter-bar bottom borders, card-container and table borders.
- **Firm Hairline** (`line-strong`): borders on controls (pills, inputs, chips, ghost buttons) and the dashed empty state.
- **Slate Ink** (`ink`): body text, the selected state (segmented control, BHK chips, active price pin, card ring), focus outlines, checkbox accents and the mobile Map button.
- **Slate Muted** (`muted`): secondary text such as locality, ₹/sq ft, meta rows, field labels and inactive tabs.

### Signal
- **Below-Area Green** (`good` on `good-soft`): "% below area" and "Price dropped" badge text, green-text price pins for deals, the OK status chip, and clean-paperwork tags.
- **Check Amber** (`warn` on `warn-soft`): "Check price" badge and pin text, running, queued and zero-result status chips, and paperwork tags that need checking.
- **Blocked Red** (`bad` on `bad-soft`): blocked, error and failed status chips, and form error messages.

### Named Rules
**The One Coral Rule.** Coral is for acting and keeping (primary buttons, Open listing, the saved heart). It never shows a selected filter or the selected listing; those use ink.

**The Signals Earn It Rule.** Green and amber appear only when the data says something: a deal, a price drop, a price to check, or a scrape state. On cards they colour text on a white badge, never the whole badge.

## Typography

**Body Font:** Inter (with system-ui, -apple-system, Segoe UI, Roboto, sans-serif)

**Character:** one neutral grotesque across the whole UI. Hierarchy comes from weight (400, 500, 600, 700) and small size steps, never from a second family. `font-variant-numeric: tabular-nums` is set on the body, so every price, count and date aligns.

### Hierarchy
- **Headline** (700, 22px, -0.01em): page headings on the Saved & alerts and Site health views.
- **Title** (700, 20px, -0.01em): the results count heading above the grid, with a 14px/500 muted sub-line.
- **Price** (700, 18px, -0.01em): the card price. The "/mo" suffix is 14px/500 muted. The detail drawer's price is the same style at 26px. The drawer title is 18px/700, and its section headings are 16px/700.
- **Body** (400, 15px, 1.5): default text. Dense detail rows (facts, drawer lists, tables) use 14.5px, and description text is capped at 65ch.
- **Meta** (400, 13px): ₹/sq ft, extras (yield, drive time, metro), site and posted date, all in muted.
- **Label** (600, 12px): card badges, field labels and status chips (12.5px). Table header cells are 12.5px/600 muted on Mist. The legends inside the Sites popover ("Sites", "How deep") are 12px/600 uppercase with 0.04em tracking.

### Named Rules
**The Tabular Rule.** Numbers are always tabular. Never switch to proportional figures for a price or a count.

**The Weight Ladder Rule.** Controls and labels use 600, headings and prices 700, supporting text 500 or 400. No light weights.

## Layout

The Results view is a two-column grid: the list takes `58fr` and the map `42fr` (at least 360px), split by a hairline. The header (64px) and the filter bar (about 60px) are both sticky. The map is sticky below them and fills the rest of the viewport height. The card grid is `repeat(auto-fill, minmax(260px, 1fr))`, which gives two columns at a typical laptop width, with gaps of 28px between rows and 22px between columns. The page gutter is 24px, and filter controls sit 8px apart.

The Saved & alerts and Site health views are a single centred column, at most 980px wide, with 32px top padding.

At 960px and below, the layout goes list-first. The header shrinks to 56px, the brand name and long tab labels collapse to short forms, and Save search becomes an icon-only button. The filter bar stops being sticky and scrolls sideways in one row, with a fade mask on the right edge. Popovers become bottom sheets, 12px from the screen edges. The map is hidden behind a floating, centred ink "Map" pill button that toggles between list and map. The gutter tightens to 14px.

## Elevation & Depth

Flat at rest, with depth used only for state and for floating layers. Surfaces are separated by hairlines, not shadows. Cards have no border and no shadow until you hover them. Popovers, the drawer, map popups and the mobile Map button float over the page with the pop shadow.

### Shadow Vocabulary
- **Rest** (`box-shadow: 0 1px 2px rgba(16,24,40,.06), 0 1px 3px rgba(16,24,40,.08)`): white badges on photos and the map zoom control.
- **Pop** (`box-shadow: 0 12px 32px -8px rgba(16,24,40,.22), 0 4px 10px -4px rgba(16,24,40,.1)`): card media on hover, popovers, map popups, hovered pins, the mobile Map button.
- **Drawer edge** (`box-shadow: -24px 0 48px -24px rgba(16,24,40,.35)`): the left edge of the detail drawer.
- **Selection ring** (`0 0 0 2px var(--ink)`, added to Pop): the active or hovered card's photo, and a hovered price or cluster pin.

### Named Rules
**The Lift On Intent Rule.** A shadow appears only in answer to hover, selection or a floating layer. Nothing is elevated at rest except small white objects sitting on photos or the map.

## Shapes

Two radii and the pill. Cards, popovers, containers, tables and fieldsets use 12px corners. Buttons, inputs and selects inside panels use 8px. Every filter control, badge, tag, status chip, price pin, tab hover and the mobile Map button is fully rounded (999px). Cluster markers, the heart button and the drawer's close button are circles. Photos are always 3:2 and clipped to the card's 12px corner. In the drawer, the photo runs full bleed with no corners.

## Components

### Buttons
Solid and quiet.
- **Shape:** gently curved (8px), 40px tall, 16px side padding, 600 weight, 18px icon with an 8px gap.
- **Primary:** Portal Coral fill with white text. Hover darkens to Deep Coral. While a scrape is running the button is disabled with a pale coral fill and a progress cursor.
- **Ghost:** white with a Firm Hairline border. Hover turns the border to ink. The drawer and saved-search rows use the same look, and the shortlist button's pressed state turns its border and text coral.
- **Open listing:** a full-width 48px coral link-button at the foot of the drawer.
- **Text link:** ink and underlined (3px offset), 14px/500, for Export CSV and Clear areas.

### Filter bar (pills, segmented, chips)
The search is one row of fully rounded 38px controls.
- **Select pill:** a native select styled as a pill, with a custom chevron. Hover turns the border to ink.
- **Popover pill** (areas, budget, sites and depth): a details/summary pill. When open it gets a 1px ink ring, and when it holds a value its fill turns Mist. The panel is a 300px white card (12px radius, Pop shadow) that fades in 4px over 180ms. Inside are a search field, a scrolling checklist (ink-accent checkboxes on Mist hover rows), budget fields with live hints, and the sites list with a segmented depth control.
- **Segmented control** (Buy/Rent, depth): a pill track with a 3px inset. The checked option is a solid ink pill with white text.
- **BHK chips:** separate pills. A checked chip fills with ink.

### Listing card (signature)
Photo first, text below, no container.
- **Media:** 3:2, 12px corners, Mist placeholder with a "No photo" glyph when the image is missing or fails to load. On hover the photo scales to 1.03 (500ms) and the frame takes the Pop shadow. The active or hovered card adds a 2px ink ring.
- **Badges:** white pills with the Rest shadow, top-left on the photo: "% below area" (green text), "Check price" (amber), "Price dropped" (green), "New" (ink, shown only when fewer than half the cards are new), and "Nd on market" (muted).
- **Heart:** top-right, a 26px outlined heart with a translucent dark fill and white stroke. When saved it fills with coral.
- **Body:** a price row (price on the left, muted ₹/sq ft on the right on the same baseline), then the facts line, the locality (truncated), optional extras (rent and yield, drive minutes, metro distance), and a meta row (site · posted or seen date).

### Map markers (signature)
- **Price pin:** a white pill with 12.5px/700 text and a light shadow. Text is green for deals and amber for check price. A pin with an approximate location is translucent with a hairline ring and 600 weight. A hovered pin scales to 1.14 and takes the Pop shadow and ink ring. The selected pin turns solid ink with white text.
- **Cluster:** a 40px white circle with a 13px/700 count, and the same hover ring.
- **Sync:** hovering a card lifts its pin, and hovering a pin rings its card. Selecting a listing marks both.
- **Tiles:** OpenStreetMap tiles under `grayscale(1) contrast(.78) brightness(1.12)`, so the pins stay the only colour on the map. OSM is used because it labels Indian cities correctly.

### Detail drawer
A 520px white sheet slides in from the right (32px over 320ms). It has a sticky header with the title and a round Mist close button, a 26px price, a full-bleed 3:2 photo gallery (a scroll-snap strip; round white previous and next buttons and a white "3 / 12" pill sit on the photo, with the Rest shadow, and the arrows hide at either end), a two-column definition list between hairlines, a price-history list, paperwork tags (green for clean, amber to check), a status select and a notes box, and the coral Open listing button.

### Inputs / Fields
- **Style:** 40px tall, 8px radius, Firm Hairline border, white fill, 12px side padding. Labels are 12px/600 muted and sit above the field. Hints are 12px muted.
- **Focus:** the global 2px ink outline with a 2px offset. The caret is coral.
- **Error:** form messages switch to Blocked Red.

### Navigation
A sticky white 64px header holds the coral house mark, the "Property Scraper" wordmark (18px/700), and three text tabs (600). Inactive tabs are muted, and hover gives a Mist pill fill. The selected tab turns ink, with a 2px ink underline on the header's bottom border. Save search (ghost) and Scrape (primary) sit on the right.

### Lists, settings and tables
- **Progress strip:** a Mist band under the filters with per-site status chips (pill, 12.5px/600, coloured by signal).
- **Saved-search row:** a 12px-radius hairline box in a grid (name and summary, then a frequency select and actions). It stacks on mobile.
- **Settings fieldset:** a 12px-radius hairline box with an auto-fill grid of fields at least 220px wide and a 700-weight legend.
- **Health table:** full width, hairline border with 12px corners, a Mist header row of 12.5px muted labels, 12px by 14px cells, and a right-aligned numeric column.
- **Empty state:** a dashed Firm Hairline box with an 18px heading and a muted line capped at 46ch.

## Do's and Don'ts

### Do:
- **Do** let photos carry the colour. Keep the UI on White Ground, Mist and hairlines.
- **Do** use coral only for primary actions and the saved heart. Show selection with an ink fill or a 2px ink ring.
- **Do** colour signals as text on white badges and pins (green for a deal or price drop, amber for check price), and use the tint pairs only for status chips and tags.
- **Do** keep every figure tabular and show ₹/sq ft next to the price.
- **Do** keep card and pin hover in sync whenever a list and a map are on screen together.
- **Do** use `cubic-bezier(.16, 1, .3, 1)` for motion, keep it under about 500ms, and turn it off under `prefers-reduced-motion`.

### Don't:
- **Don't** add banners, ad tiles or promotional strips. The direction refuses busy portal clutter.
- **Don't** stack badge confetti: show a badge only when the data says something, and hide "New" when most cards would carry it.
- **Don't** put shadows on resting cards or panels. Hairlines separate surfaces; shadows answer intent.
- **Don't** introduce a second typeface or light weights.
- **Don't** show full-colour map tiles. Keep OSM muted so the price pins are the only colour on the map.
