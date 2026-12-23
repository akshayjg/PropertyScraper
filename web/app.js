"use strict";

const TYPE_LABELS = {
  flat: "Flat / apartment", builder_floor: "Builder floor", house_villa: "House / villa",
  plot: "Plot / land", pg_room: "PG / room", commercial: "Commercial",
};
const NO_BHK_TYPES = new Set(["plot", "pg_room", "commercial"]);
const PHOTO_PAGES = " Square Yards and RealEstateIndia take longer the first time: they open each new listing for its photos.";
const DEPTH_HINTS = { quick: "About 15 seconds per site." + PHOTO_PAGES, standard: "About 5 minutes per site." + PHOTO_PAGES,
  everything: "No limit. Wide searches can take hours." };
const HEALTH_LABELS = { ok: "OK", zero_results: "Zero results", blocked: "Blocked", error: "Error",
  skipped_unsupported: "Not offered", running: "Running", queued: "Starting", done: "Done", failed: "Failed" };
const ICON_PREV = '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M9 2 4 7l5 5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
const ICON_CLOSE = '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2L2 12" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
const ICON_OUT = '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M8 2h4v4M12 2L6.5 7.5M10.5 8.5V12h-8.5V3.5H6" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => [...document.querySelectorAll(sel)];
const ICON_STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.3s-7.8-4.6-7.8-10.2A4.4 4.4 0 0 1 12 7.4a4.4 4.4 0 0 1 7.8 2.7c0 5.6-7.8 10.2-7.8 10.2z" stroke-linejoin="round"/></svg>';
const ICON_NOPHOTO = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10.5 12 4l8 6.5V20H4z M9.5 20v-5h5v5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>';
function shortPrice(n) {  // map pills: ₹13k, ₹48L, ₹1.2Cr
  if (n == null) return "—";
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(n >= 1e8 ? 0 : 1).replace(/\.0$/, "")}Cr`;
  if (n >= 1e5) return `₹${Math.round(n / 1e5)}L`;
  if (n >= 1e3) return `₹${(n / 1e3).toFixed(n >= 1e4 ? 0 : 1).replace(/\.0$/, "")}k`;
  return `₹${n}`;
}
const state = { fit: true, meta: null, listings: [], selected: null, jobId: null, timers: [], map: null, markers: null, byKey: {},
  settings: {}, commute: {}, finishedEmpty: false };

/* ---------- formatting ---------- */
function rupees(n) {
  if (n == null) return "Price on request";
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(n >= 1e8 ? 1 : 2).replace(/\.?0+$/, "")} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(1).replace(/\.0$/, "")} L`;
  return `₹${n.toLocaleString("en-IN")}`;
}
function budgetHint(v) {
  const n = Number(v);
  return v && n >= 1e5 ? rupees(n) : "";
}
function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function sqft(n) { return n ? `${Math.round(n).toLocaleString("en-IN")} sq ft` : null; }
function shortDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return isNaN(d) ? "" : d.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}
function key(l) { return `${l.portal}/${l.listing_id}`; }
function siteLabel(name) { return state.meta.sites.find((s) => s.name === name)?.label ?? name; }
const NOT_A_PHOTO = /\/static\/img\/|notxt|no[-_]?image|default[-_]?(img|image|photo)|apt_map_images/i;  // stand-ins, map tiles
function goodImage(u) { return u && /^(https?:\/\/|\/photos\/)/.test(u) && !NOT_A_PHOTO.test(u) ? u : null; }
// cards: the downloaded copy when there is one (sharp, and it stays after the listing goes), else the site's thumbnail
function cardImage(l) { return goodImage(l.photos?.[0]?.startsWith("/photos/") ? l.photos[0] : l.image_url); }
function safeUrl(u) { return /^https?:\/\//i.test(String(u || "")) ? u : "#"; }
function priceDropped(l) { return l.prev_price != null && l.price_inr != null && l.price_inr < l.prev_price; }
function minutes(k) { const m = state.commute[k]; return m == null ? null : m; }
function isNew(l) { return l.first_seen && Date.now() - new Date(l.first_seen) < 24 * 3600e3; }

function factsLine(l) {
  if (l.property_type === "pg_room") {
    return [l.sharing && `${l.sharing[0].toUpperCase()}${l.sharing.slice(1)} sharing`,
      l.food_included === true ? "Food included" : l.food_included === false ? "No food" : null,
      l.gender && { any: "Anyone", male: "Men", female: "Women" }[l.gender]].filter(Boolean).join(" · ");
  }
  const area = l.area_basis === "plot" ? sqft(l.plot_area_sqft) : sqft(l.super_area_sqft || l.carpet_area_sqft);
  const basis = l.area_basis === "carpet" ? " carpet" : "";
  return [l.bhk && `${l.bhk} BHK`, area && area + basis, l.furnishing].filter(Boolean).join(" · ");
}

/* ---------- form ---------- */
function form() {
  const mode = $("input[name=mode]:checked").value;
  const type = $("#type").value;
  return {
    city: $("#city").value, mode, property_type: type,
    bhk: NO_BHK_TYPES.has(type) ? [] : $$("input[name=bhk]:checked").map((i) => Number(i.value)),
    localities: $$("#loc-list input:checked").map((i) => i.value),
    depth: $("input[name=depth]:checked").value, refresh: "full",
    sites: $$("#sites input:checked:not(:disabled)").map((i) => i.value),
    budget_min: $("#budget-min").value ? Number($("#budget-min").value) : null,
    budget_max: $("#budget-max").value ? Number($("#budget-max").value) : null,
  };
}

function listingParams(f) {
  const p = new URLSearchParams({ city: f.city, mode: f.mode, property_type: f.property_type });
  f.bhk.forEach((b) => p.append("bhk", b));
  f.localities.forEach((l) => p.append("localities", l));
  f.sites.forEach((s) => p.append("sites", s));
  if (f.budget_min != null) p.set("budget_min", f.budget_min);
  if (f.budget_max != null) p.set("budget_max", f.budget_max);
  if ($("#starred-only")?.checked) p.set("starred_only", "true");
  return p;
}

function supports(site, mode, type) { return (site.supports[mode] || []).includes(type); }

function refreshAvailability() {
  const mode = $("input[name=mode]:checked").value;
  const typeSel = $("#type");
  const citySites = state.meta.cities[$("#city").value].sites;
  const inCity = state.meta.sites.filter((s) => citySites.includes(s.name));
  const checkedSites = inCity.filter((s) => $(`#site-${s.name}`).checked);
  const pool = checkedSites.length ? checkedSites : inCity;
  [...typeSel.options].forEach((o) => { o.disabled = !pool.some((s) => supports(s, mode, o.value)); });
  if (typeSel.selectedOptions[0]?.disabled) {
    const first = [...typeSel.options].find((o) => !o.disabled);
    if (first) typeSel.value = first.value;
  }
  state.meta.sites.forEach((s) => {
    const box = $(`#site-${s.name}`);
    const here = citySites.includes(s.name);
    const ok = here && supports(s, mode, typeSel.value);
    box.disabled = !ok;
    box.closest("label").title = !here ? `${s.label} isn't set up for ${state.meta.cities[$("#city").value].label} yet`
      : ok ? "" : `${s.label} doesn't list ${TYPE_LABELS[typeSel.value].toLowerCase()} for ${mode}`;
  });
  const noBhk = NO_BHK_TYPES.has(typeSel.value);
  $("#bhk-group").disabled = noBhk;
  $("#bhk-group").classList.toggle("is-off", noBhk);
  $("#depth-hint").textContent = DEPTH_HINTS[$("input[name=depth]:checked").value];
  $("#budget-min-hint").textContent = budgetHint($("#budget-min").value);
  $("#budget-max-hint").textContent = budgetHint($("#budget-max").value);
  // pill summaries: what each folded filter is set to
  const lo = $("#budget-min").value, hi = $("#budget-max").value;
  $("#budget-summary").textContent = lo && hi ? `${rupees(Number(lo))} – ${rupees(Number(hi))}` : hi ? `Up to ${rupees(Number(hi))}`
    : lo ? `From ${rupees(Number(lo))}` : "Any budget";
  $("#budget-picker").classList.toggle("is-set", Boolean(lo || hi));
  const usable = state.meta.sites.filter((s) => !$(`#site-${s.name}`).disabled);
  const ticked = usable.filter((s) => $(`#site-${s.name}`).checked);
  const depthName = { quick: "Quick", standard: "Standard", everything: "Everything" }[$("input[name=depth]:checked").value];
  $("#sites-summary").textContent = (!ticked.length ? "No sites" : ticked.length === usable.length ? `All sites (${usable.length})`
    : ticked.length === 1 ? ticked[0].label : `${ticked.length} sites`) + ` · ${depthName}`;
  $("#sites-picker").classList.toggle("is-set", ticked.length !== usable.length);
}

function renderLocalities() {
  const city = state.meta.cities[$("#city").value];
  $("#loc-list").innerHTML = city.localities.map((l) =>
    `<label><input type="checkbox" value="${esc(l)}"><span>${esc(l)}</span></label>`).join("");
  updateLocSummary();
}
function updateLocSummary() {
  const picked = $$("#loc-list input:checked").map((i) => i.value);
  $("#loc-summary").textContent = !picked.length ? "All areas"
    : picked.length <= 2 ? picked.join(", ") : `${picked.slice(0, 2).join(", ")} +${picked.length - 2}`;
}

/* ---------- listings ---------- */
let loadSeq = 0;
async function loadListings() {
  const f = form();
  const seq = ++loadSeq;
  $("#csv").href = `/api/listings.csv?${listingParams(f)}`;
  try {
    const res = await fetch(`/api/listings?${listingParams(f)}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const rows = await res.json();
    if (seq !== loadSeq) return; // a newer request superseded this one
    state.listings = rows;
    renderListings();
    loadCommute(rows);
  } catch (e) {
    $("#count").textContent = "Couldn't load listings. Is the app still running?";
  }
}

function sorted(rows) {
  const by = $("#sort").value;
  const val = (x) => (x == null ? Infinity : x);
  const copy = [...rows];
  if (by === "price-asc") copy.sort((a, b) => val(a.price_inr) - val(b.price_inr));
  if (by === "price-desc") copy.sort((a, b) => (b.price_inr ?? -1) - (a.price_inr ?? -1));
  if (by === "psf-asc") copy.sort((a, b) => val(a.price_per_sqft) - val(b.price_per_sqft));
  if (by === "drop") copy.sort((a, b) => Number(priceDropped(b)) - Number(priceDropped(a)));
  if (by === "deal") copy.sort((a, b) => (b.deal_pct ?? -Infinity) - (a.deal_pct ?? -Infinity));
  if (by === "yield") copy.sort((a, b) => (b.gross_yield ?? -Infinity) - (a.gross_yield ?? -Infinity));
  if (by === "commute") copy.sort((a, b) => (minutes(key(a)) ?? Infinity) - (minutes(key(b)) ?? Infinity));
  if (by === "stale") copy.sort((a, b) => (b.days_listed ?? -1) - (a.days_listed ?? -1));
  return copy;
}

function collapse(rows) {
  // one card per duplicate group: the group's cheapest listing if it's in view, else the first in view
  if (!$("#hide-dupes").checked) return rows;
  const seen = new Map();
  rows.forEach((r) => {
    const g = r.group_id || key(r);
    const cur = seen.get(g);
    if (!cur || key(r) === g) seen.set(g, r);
  });
  const keep = new Set(seen.values());
  return rows.filter((r) => keep.has(r));
}

const TYPE_NOUN = { flat: "flats", builder_floor: "builder floors", house_villa: "houses & villas", plot: "plots",
  pg_room: "PGs & rooms", commercial: "commercial spaces" };
function searchTitle(f) {  // "1 BHK flats for rent in Koramangala"
  const bhk = f.bhk.length && !NO_BHK_TYPES.has(f.property_type) ? `${f.bhk.map((b) => (b >= 5 ? "5+" : b)).join(", ")} BHK ` : "";
  const where = f.localities.length === 1 ? f.localities[0] : f.localities.length ? `${f.localities.length} areas`
    : state.meta.cities[f.city].label;
  const what = f.property_type === "plot" && f.mode === "buy" ? "plots for sale" : `${TYPE_NOUN[f.property_type]} ${f.mode === "rent" ? "for rent" : "for sale"}`;
  return `${bhk}${what} in ${where}`.replace(/^./, (c) => c.toUpperCase());
}

function renderListings() {
  const all = sorted(state.listings);
  const rows = collapse(all);
  const f = form();
  const dupes = all.length - rows.length;
  $("#count").innerHTML = `${esc(searchTitle(f))} <span class="count-sub">${all.length
    ? `${rows.length.toLocaleString("en-IN")} ${rows.length === 1 ? "listing" : "listings"}${dupes ? ` · ${dupes} duplicate${dupes === 1 ? "" : "s"} hidden` : ""}${all.length >= 2000 ? " · first 2,000 shown" : ""}`
    : "No listings yet"}</span>`;
  if (!rows.length) {
    $("#cards").innerHTML = state.finishedEmpty
      ? `<div class="empty"><h2>0 results for this search</h2>
      <p>The sites had nothing matching right now. Try more areas, another BHK, or a wider budget.</p></div>`
      : `<div class="empty"><h2>Nothing stored for this search yet</h2>
      <p>Pick the sites and press Scrape. Results appear here as each page arrives, and stay saved for next time.</p></div>`;
  } else {
    const per = f.mode === "rent" ? "<small>/mo</small>" : "";
    const showNew = rows.filter(isNew).length < rows.length / 2;  // a badge on every card carries no information
    $("#cards").innerHTML = rows.map((l) => {
      const img = cardImage(l);
      const badges = [l.deal_pct >= 10 && `<span class="badge deal">${l.deal_pct}% below area</span>`,
        l.deal_flag === "check_price" && '<span class="badge check">Check price</span>',
        priceDropped(l) && '<span class="badge drop">Price dropped</span>',
        showNew && isNew(l) && '<span class="badge new">New</span>',
        l.stale && `<span class="badge stale">${l.days_listed}d on market</span>`].filter(Boolean).join("");
      const mins = minutes(key(l));
      const extras = [l.gross_yield != null && `Rent ~${rupees(l.est_rent)}/mo · ${l.gross_yield}% yield`,
        mins != null && `${mins} min drive`,
        l.metro_km != null && l.metro_km <= 3 && `${l.metro_km < 1 ? Math.round(l.metro_km * 1000) + " m" : l.metro_km.toFixed(1) + " km"} to ${esc(l.metro_name)} metro`]
        .filter(Boolean).map((x) => `<span>${x}</span>`).join("");
      const more = $("#hide-dupes").checked && l.group_size > 1 ? ` · on ${l.group_size} listings` : "";
      const psf = l.price_per_sqft && l.property_type !== "pg_room"
        ? `<span class="psf">₹${Math.round(l.price_per_sqft).toLocaleString("en-IN")}/sq ft</span>` : "";
      return `<div class="card${state.selected === key(l) ? " is-active" : ""}" data-key="${esc(key(l))}" tabindex="0" aria-label="${esc(factsLine(l) || "Listing")}, ${esc(rupees(l.price_inr))}">
        <div class="card-media">${img ? `<img src="${esc(img)}" alt="" loading="lazy" referrerpolicy="no-referrer">`
          : `<span class="noimg">${ICON_NOPHOTO}<span>No photo</span></span>`}
          ${badges ? `<span class="badges">${badges}</span>` : ""}
          <button type="button" class="star" data-star="${esc(key(l))}" aria-pressed="${l.starred ? "true" : "false"}" aria-label="${l.starred ? "Remove from saved" : "Save listing"}">${ICON_STAR}</button></div>
        <div class="card-body">
          <div class="price-row"><div class="price">${rupees(l.price_inr)}${l.price_inr != null ? per : ""}</div>${psf}</div>
          <div class="facts">${esc(factsLine(l)) || "&nbsp;"}</div>
          <div class="where">${esc([l.project_name, l.locality].filter(Boolean).join(", "))}</div>
          ${extras ? `<div class="extras">${extras}</div>` : ""}
          <div class="meta"><span>${esc(siteLabel(l.portal))}${more}</span><span>${l.posted_date ? `Posted ${shortDate(l.posted_date)}` : `Seen ${shortDate(l.first_seen)}`}</span></div>
        </div></div>`;
    }).join("");
    $$("#cards img").forEach((img) => img.addEventListener("error", () => {
      const ph = Object.assign(document.createElement("span"), { className: "noimg" });
      ph.innerHTML = `${ICON_NOPHOTO}<span>No photo</span>`;
      img.replaceWith(ph);
    }, { once: true }));
  }
  renderMarkers(rows);
}

/* ---------- map ---------- */
function initMap() {
  const c = state.meta.cities[$("#city").value].center;
  state.map = L.map("map", { scrollWheelZoom: true }).setView(c, 12);
  // OpenStreetMap labels Indian cities in the local script plus English; tiles are muted in CSS so the price pins
  // carry the map. (Esri's light grey basemap shows Hindi labels over every city; CARTO's light tiles now need a key.)
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(state.map);
  // overlapping pins are grouped into a count bubble (plugin optional: plain layer if it didn't load)
  state.markers = (L.markerClusterGroup ? L.markerClusterGroup({
    maxClusterRadius: 44, showCoverageOnHover: false,
    iconCreateFunction: (c) => L.divIcon({ className: "cluster-pin", html: `<span>${c.getChildCount()}</span>`, iconSize: [0, 0] }),
  }) : L.layerGroup()).addTo(state.map);
}

function renderMarkers(rows) {
  state.markers.clearLayers();
  state.byKey = {};
  const pts = [];
  rows.forEach((l) => {
    if (l.lat == null || l.lng == null) return;
    const cls = ["price-pin", (l.deal_pct ?? 0) >= 10 && "deal", l.deal_flag === "check_price" && "check", l.geo_approx && "approx",
      state.selected === key(l) && "is-active"].filter(Boolean).join(" ");
    // price-tag pins, as on the portals; hovering a pin rings its card and vice versa
    const m = L.marker([l.lat, l.lng], { icon: L.divIcon({ className: cls, html: `<span>${esc(shortPrice(l.price_inr))}</span>`, iconSize: [0, 0] }),
      keyboard: false, riseOnHover: true }
    ).bindPopup(`<b>${esc(rupees(l.price_inr))}</b><br>${esc(factsLine(l))}<br>${esc(l.locality || "")}${l.geo_approx ? "<br><i>Approximate location (area centre)</i>" : ""}<br>
      <a href="#" data-open="${esc(key(l))}">Details</a>`);
    m.on("click", () => select(key(l), { scroll: true }));
    m.on("mouseover", () => document.querySelector(`.card[data-key="${CSS.escape(key(l))}"]`)?.classList.add("is-hover"));
    m.on("mouseout", () => document.querySelector(`.card[data-key="${CSS.escape(key(l))}"]`)?.classList.remove("is-hover"));
    m.addTo(state.markers);
    state.byKey[key(l)] = m;
    pts.push([l.lat, l.lng]);
  });
  state.lastPts = pts;
  if (pts.length && state.fit && state.map.getContainer().offsetWidth) {
    state.map.fitBounds(pts, { padding: [40, 40], maxZoom: 15 });
    state.fit = false;
  }
}

// the pin for a listing, or the count bubble it is grouped into, lights up while its card is hovered
function pinHover(k, on) {
  const m = state.byKey[k];
  if (!m) return;
  const shown = state.markers.getVisibleParent ? state.markers.getVisibleParent(m) : m;
  shown?.getElement?.()?.classList.toggle("is-hover", on);
  if (shown === m) m.setZIndexOffset(on ? 1000 : 0);
}

/* ---------- detail ---------- */
async function select(k, { scroll = false, open = true } = {}) {
  state.selected = k;
  $$(".card.is-active").forEach((c) => c.classList.remove("is-active"));
  const card = document.querySelector(`.card[data-key="${CSS.escape(k)}"]`);
  if (card) { card.classList.add("is-active"); if (scroll) card.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
  $$(".price-pin.is-active").forEach((el) => el.classList.remove("is-active"));
  state.byKey[k]?.getElement?.()?.classList.add("is-active");
  if (open) await openDetail(k);
}

/* ---------- detail photo gallery: a scroll-snap strip, so swipe, trackpad and arrow keys all work ---------- */
function galleryHtml(pics) {
  if (!pics.length) return "";
  const many = pics.length > 1;
  return `<div class="gallery" role="group" aria-label="Photos">
    <div class="gallery-track"${many ? ' tabindex="0" aria-label="Photos: use the arrow keys to move"' : ""}>${pics.map((u, i) =>
      `<img src="${esc(u)}" alt="Photo ${i + 1} of ${pics.length}" ${i ? 'loading="lazy" ' : ""}referrerpolicy="no-referrer">`).join("")}</div>
    ${many ? `<button type="button" class="gallery-nav prev" aria-label="Previous photo">${ICON_PREV}</button>
    <button type="button" class="gallery-nav next" aria-label="Next photo">${ICON_PREV}</button>
    <span class="gallery-count" aria-live="polite">1 / ${pics.length}</span>` : ""}</div>`;
}

function wireGallery(root) {
  const track = root.querySelector(".gallery-track");
  if (!track) return;
  const count = root.querySelector(".gallery-count");
  const at = () => Math.round(track.scrollLeft / track.clientWidth);
  const total = () => track.querySelectorAll("img").length;
  const prev = root.querySelector(".gallery-nav.prev"), next = root.querySelector(".gallery-nav.next");
  const show = () => {
    if (count) count.textContent = `${at() + 1} / ${total()}`;
    if (prev) { prev.hidden = at() === 0; next.hidden = at() >= total() - 1; }
  };
  const go = (step) => track.scrollTo({ left: (at() + step) * track.clientWidth,
    behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  prev?.addEventListener("click", () => go(-1));
  next?.addEventListener("click", () => go(1));
  track.addEventListener("scroll", show, { passive: true });
  show();
  track.querySelectorAll("img").forEach((img) => img.addEventListener("error", () => {
    if (total() > 1) { img.remove(); show(); } else root.querySelector(".gallery")?.remove();
  }));
}

async function openDetail(k) {
  const [portal, id] = k.split(/\/(.*)/s);
  const panel = $("#detail");
  let d;
  try {
    const res = await fetch(`/api/listings/${encodeURIComponent(portal)}/${encodeURIComponent(id)}`);
    if (!res.ok) throw new Error();
    d = await res.json();
  } catch {
    panel.innerHTML = `<p>Couldn't load this listing.</p>`;
    panel.hidden = false;
    return;
  }
  const per = d.mode === "rent" ? "<small>/mo</small>" : "";
  const rows = [
    ["Type", TYPE_LABELS[d.property_type]], ["Area", [d.locality, d.sub_locality].filter(Boolean).join(", ")],
    ["Project", d.project_name], ["Builder", d.builder], ["BHK", d.bhk],
    ["Super area", sqft(d.super_area_sqft)], ["Carpet area", sqft(d.carpet_area_sqft)], ["Plot area", sqft(d.plot_area_sqft)],
    ["₹ per sq ft", d.price_per_sqft && d.property_type !== "pg_room" ? `₹${Math.round(d.price_per_sqft).toLocaleString("en-IN")} (${d.area_basis})` : null],
    ["Deposit", d.deposit_inr && rupees(d.deposit_inr)], ["Maintenance", d.maintenance_inr && `${rupees(d.maintenance_inr)}/mo`],
    ["Sharing", d.sharing], ["For", d.gender && { any: "Anyone", male: "Men", female: "Women" }[d.gender]],
    ["Food", d.food_included == null ? null : d.food_included ? "Included" : "Not included"],
    ["Tenants", d.tenant_preference], ["Floor", d.floor && d.total_floors ? `${d.floor} of ${d.total_floors}` : d.floor],
    ["Facing", d.facing], ["Furnishing", d.furnishing], ["Age", d.age], ["Possession", d.possession_status],
    ["Listed by", d.listed_by_type && d.listed_by_type[0].toUpperCase() + d.listed_by_type.slice(1)],
    ["Posted", shortDate(d.posted_date)], ["First seen", shortDate(d.first_seen)], ["Last seen", shortDate(d.last_seen)],
    ["On market", d.days_listed != null ? `${d.days_listed} days${d.stale ? " (likely negotiable)" : ""}` : null],
    ["Est. rent", d.est_rent ? `${rupees(d.est_rent)}/mo, ${d.gross_yield}% gross yield (from ${d.yield_n} rentals nearby)` : null],
    ["Drive to office", minutes(k) != null ? `${minutes(k)} min (no traffic)` : null],
    ["Nearest metro", d.metro_name ? `${d.metro_name}, ${d.metro_km} km` : null],
    ["Location", d.geo_approx ? "Approximate (area centre)" : null],
  ].filter(([, v]) => v != null && v !== "");
  const STATUSES = ["", "to visit", "visited", "contacted", "rejected"];
  const pics = [...new Set((d.photos?.length ? d.photos : [d.image_url]).map(goodImage).filter(Boolean))];
  panel.innerHTML = `
    <div class="detail-head"><h2 id="detail-title">${esc(d.title || factsLine(d) || "Listing")}</h2>
      <button type="button" class="close" id="detail-close" aria-label="Close details">${ICON_CLOSE}</button></div>
    <div class="price">${rupees(d.price_inr)}${d.price_inr != null ? per : ""}</div>
    ${galleryHtml(pics)}
    ${d.paperwork?.length ? `<div class="chips-row">${d.paperwork.map((f) => `<span class="tag ${/^(A khata|E-khata|OC|Cauvery water)$/.test(f) ? "good" : "warn"}">${esc(f)}</span>`).join("")}</div>` : ""}
    <dl>${rows.map(([k2, v]) => `<dt>${esc(k2)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
    <h3>Shortlist</h3>
    <div class="note-row"><button type="button" class="secondary" id="detail-star" aria-pressed="${d.starred ? "true" : "false"}">${d.starred ? "Starred" : "Add to shortlist"}</button>
      <label class="sr-only" for="detail-status">Status</label>
      <select id="detail-status">${STATUSES.map((s) => `<option value="${s}"${(d.status || "") === s ? " selected" : ""}>${s ? s[0].toUpperCase() + s.slice(1) : "No status"}</option>`).join("")}</select></div>
    <label class="sr-only" for="detail-note">Your notes</label>
    <textarea id="detail-note" class="note-box" placeholder="Your notes: visit time, questions for the owner…">${esc(d.note || "")}</textarea>
    <div class="note-row"><button type="button" class="secondary" id="detail-save-note">Save notes</button><span id="note-msg" class="muted" role="status"></span></div>
    ${d.project_name && d.mode === "buy" && d.property_type !== "pg_room" ? `<h3>RERA (Karnataka)</h3>
      <div class="rera" id="rera-box"><button type="button" class="secondary" id="rera-btn">Check "${esc(d.project_name)}" on RERA</button>
      <p class="muted small">Downloads a few MB from the RERA site, so it's only done when you ask. Results are saved.</p></div>` : ""}
    ${d.deal_median ? `<h3>Compared with the area</h3><p class="desc">${d.deal_flag === "check_price"
      ? "This price is far from similar listings nearby. It may be a typo or a bait listing, so check it on the site."
      : `${d.deal_pct >= 0 ? `${d.deal_pct}% below` : `${-d.deal_pct}% above`} the median of ${d.deal_n} similar listings in this area (₹${Math.round(d.deal_median).toLocaleString("en-IN")} ${d.property_type === "pg_room" ? "per bed" : "per sq ft"}).`}</p>` : ""}
    ${d.duplicates?.length ? `<h3>Same flat elsewhere</h3><ul class="history">${d.duplicates.map((m) =>
      `<li><a href="${esc(safeUrl(m.url))}" target="_blank" rel="noopener noreferrer">${esc(siteLabel(m.portal))}</a><span>${rupees(m.price_inr)}</span></li>`).join("")}</ul>` : ""}
    ${d.amenities?.length ? `<h3>Amenities</h3><p class="desc">${esc(d.amenities.join(", "))}</p>` : ""}
    ${d.description ? `<h3>Description</h3><p class="desc">${esc(d.description)}</p>` : ""}
    <h3>Price history</h3>
    <ul class="history">${d.price_history.map((h) => `<li><span>${shortDate(h.seen_at) || esc(h.seen_at)}</span><span>${rupees(h.price_inr)}</span></li>`).join("")}</ul>
    <a class="open-link" href="${esc(safeUrl(d.url))}" target="_blank" rel="noopener noreferrer">Open on ${esc(siteLabel(d.portal))} ${ICON_OUT}</a>`;
  panel.hidden = false;
  panel.focus();
  $("#detail-close").addEventListener("click", closeDetail);
  wireGallery(panel);
  $("#detail-star").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const on = btn.getAttribute("aria-pressed") !== "true";
    if (!(await setShortlist(k, { starred: on }))) return;
    btn.setAttribute("aria-pressed", String(on));
    btn.textContent = on ? "Starred" : "Add to shortlist";
  });
  $("#detail-save-note").addEventListener("click", async () => {
    const saved = await setShortlist(k, { note: $("#detail-note").value, status: $("#detail-status").value });
    $("#note-msg").textContent = saved ? "Saved." : "Not saved.";
  });
  $("#rera-btn")?.addEventListener("click", () => checkRera(d.project_name));
}

// metro stations: fetched once per city from OpenStreetMap, then cached on disk by the app
const metroAsked = new Set();
function loadMetro(city) {
  if (metroAsked.has(city)) return;
  metroAsked.add(city);
  fetch("/api/metro", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ city }) })
    .then((r) => { if (r.ok) loadListings(); else metroAsked.delete(city); })
    .catch(() => metroAsked.delete(city));
}

async function setShortlist(k, body) {
  const [portal, id] = k.split(/\/(.*)/s);
  let ok = false;
  try {
    const res = await fetch(`/api/shortlist/${encodeURIComponent(portal)}/${encodeURIComponent(id)}`,
      { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    ok = res.ok;
  } catch { /* app not reachable */ }
  if (!ok) { window.alert("Couldn't save that. Is the app still running? Your change was not stored."); return false; }
  const row = state.listings.find((l) => key(l) === k);
  if (row) Object.assign(row, body.starred != null ? { starred: body.starred ? 1 : 0 } : {}, body.note != null ? { note: body.note } : {},
    body.status != null ? { status: body.status } : {});
  renderListings();
  return true;
}

async function checkRera(name) {
  const box = $("#rera-box");
  box.innerHTML = `<p class="muted">Checking RERA… this can take up to a minute.</p>`;
  try {
    const res = await fetch("/api/rera", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ project: name }) });
    if (!res.ok) throw new Error();
    const rows = await res.json();
    box.innerHTML = rows.length ? `<ul class="history">${rows.map((r) => `<li><span>${esc(r.project_name)}<br><small class="muted">${esc(r.registration_no)} · ${esc(r.promoter || "")}</small></span>
      <span>${esc(r.status || "")}${r.proposed_completion ? `<br><small class="muted">due ${esc(r.proposed_completion)}</small>` : ""}</span></li>`).join("")}</ul>`
      : `<p>No RERA registration found under this name. Ask the builder for the registration number and check it on rera.karnataka.gov.in.</p>`;
  } catch {
    box.innerHTML = `<p>Couldn't reach the RERA site right now. Try again later.</p>`;
  }
}

let commuteBusy = false;
async function loadCommute(rows) {
  // one request at a time (the free routing server asks for that); failures are remembered as "no time"
  if (!state.settings.office_lat || commuteBusy) return;
  const keys = rows.map(key).filter((k) => !(k in state.commute)).slice(0, 300);
  if (!keys.length) return;
  commuteBusy = true;
  try {
    const res = await fetch("/api/commute", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ keys }) });
    if (res.ok) Object.assign(state.commute, await res.json());
  } catch { /* routing service unavailable: cards just show no drive time */ }
  keys.forEach((k) => { if (!(k in state.commute)) state.commute[k] = null; });
  commuteBusy = false;
  renderListings();
}

function closeDetail() {
  const k = state.selected;
  $("#detail").hidden = true;
  if (k) document.querySelector(`.card[data-key="${CSS.escape(k)}"]`)?.focus();
}

/* ---------- scraping ---------- */
function stopPolling() { state.timers.forEach(clearInterval); state.timers = []; }

async function scrape(ev) {
  ev.preventDefault();
  const f = form();
  const msg = $("#form-msg");
  msg.classList.remove("is-error");
  if (!f.sites.length) { msg.textContent = "Tick at least one site that lists this type."; msg.classList.add("is-error"); return; }
  $("#scrape-btn").disabled = true;
  loadListings(); // show what's already stored straight away
  try {
    const res = await fetch("/api/jobs", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ city: f.city, mode: f.mode, property_type: f.property_type, bhk: f.bhk,
        localities: f.localities, depth: f.depth, refresh: f.refresh, sites: f.sites }) });
    const body = await res.json().catch(() => ({}));
    if (res.status === 409) throw new Error("A scrape is already running. Wait for it to finish, then try again.");
    if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "The search wasn't accepted. Check the filters.");
    state.jobId = body.job_id;
    msg.textContent = body.resumed ? "Continuing the interrupted scrape from where it stopped."
      : "Scraping. Results appear below as pages arrive.";
    stopPolling();
    state.timers.push(setInterval(pollJob, 2000), setInterval(loadListings, 5000));
    pollJob();
  } catch (e) {
    msg.textContent = e.message;
    msg.classList.add("is-error");
    $("#scrape-btn").disabled = false;
  }
}

async function pollJob() {
  if (!state.jobId) return;
  let s;
  try { s = await (await fetch(`/api/jobs/${state.jobId}`)).json(); } catch { return; }
  const box = $("#progress");
  box.hidden = false;
  box.innerHTML = `<strong>Job ${state.jobId}</strong> <span class="chip ${esc(s.status)}">${esc(HEALTH_LABELS[s.status] || s.status)}</span>` +
    Object.entries(s.sites).map(([name, x]) => {
      const health = s.status === "running" || s.status === "queued" ? (x.pages_done ? "running" : "queued") : x.health;
      return `<span>${esc(siteLabel(name))}: ${x.pages_done} ${x.pages_done === 1 ? "page" : "pages"}${x.listings != null && !["running", "queued"].includes(s.status) ? `, ${x.listings} listings` : ""}
        <span class="chip ${esc(health || "")}">${esc(HEALTH_LABELS[health] || health || "")}</span></span>`;
    }).join("");
  if (s.status === "done" || s.status === "failed") {
    state.finishedEmpty = Object.values(s.sites).every((x) => !x.listings);
    stopPolling();
    $("#scrape-btn").disabled = false;
    const bad = Object.entries(s.sites).filter(([, x]) => ["blocked", "error", "zero_results"].includes(x.health));
    $("#form-msg").textContent = bad.length
      ? `Finished, with problems on ${bad.map(([n]) => siteLabel(n)).join(", ")}. See Site health.`
      : "Finished.";
    loadListings();
  }
}

/* ---------- health ---------- */
async function loadHealth() {
  const rows = await (await fetch("/api/health")).json();
  $("#health-rows").innerHTML = rows.length ? rows.map((r) => `<tr><td>${esc(siteLabel(r.site))}</td>
    <td><span class="chip ${esc(r.status)}">${esc(HEALTH_LABELS[r.status] || r.status)}</span></td>
    <td>${r.last_count ?? "—"}</td><td>${esc(r.last_run ? new Date(r.last_run).toLocaleString("en-IN") : "—")}</td>
    <td>${r.last_error ? esc(r.last_error) : '<span class="muted">—</span>'}</td></tr>`).join("")
    : `<tr><td colspan="5" class="muted">No site has run yet.</td></tr>`;
}

function showTab(which) {
  ["results", "saved", "health"].forEach((t) => {
    $(`#tab-${t}`).setAttribute("aria-selected", String(t === which));
    $(`#view-${t}`).hidden = t !== which;
  });
  $("#search").hidden = which !== "results";  // filters only scope the results
  $("#save-search-btn").hidden = which !== "results";
  $("#scrape-btn").hidden = which !== "results";
  if (which === "health") loadHealth();
  else if (which === "saved") { loadSaved(); loadSettings(); }
  else state.map?.invalidateSize();
}

/* ---------- saved searches, alert settings, office ---------- */
const SCHEDULE_LABELS = { off: "Off", daily: "Every day", weekly: "Every week" };
async function loadSaved() {
  const list = await (await fetch("/api/saved-searches")).json();
  $("#saved-list").innerHTML = list.length ? list.map((s) => {
    const f = s.filters;
    const what = [f.mode === "rent" ? "Rent" : "Buy", TYPE_LABELS[f.property_type], f.bhk?.length ? `${f.bhk.join(", ")} BHK` : null,
      f.localities?.length ? f.localities.join(", ") : "all areas", f.budget_max ? `up to ${rupees(f.budget_max)}` : null,
      s.sites.map(siteLabel).join(" + ")].filter(Boolean).join(" · ");
    return `<div class="saved-item" data-id="${s.id}"><div><h3>${esc(s.name)}</h3><p>${esc(what)}</p>
        <p>${s.last_run ? `Last run ${esc(new Date(s.last_run).toLocaleString("en-IN"))}` : "Not run yet"}</p></div>
      <label class="sr-only" for="sched-${s.id}">Schedule</label>
      <select id="sched-${s.id}" data-sched="${s.id}">${Object.entries(SCHEDULE_LABELS).map(([v, l]) => `<option value="${v}"${s.schedule === v ? " selected" : ""}>${l}</option>`).join("")}</select>
      <button type="button" class="secondary" data-run="${s.id}">Run now</button>
      <button type="button" class="link" data-del="${s.id}">Delete</button></div>`;
  }).join("") : `<p class="muted">No saved searches yet. Set up a search on the Results tab and press Save search.</p>`;
}

async function saveCurrentSearch() {
  const f = form();
  if (!f.sites.length) { $("#form-msg").textContent = "Tick at least one site first."; return; }
  const name = window.prompt("Name this search", [f.bhk.length ? `${f.bhk.join("/")} BHK` : "", TYPE_LABELS[f.property_type],
    f.mode === "rent" ? "for rent" : "to buy", f.localities.length ? `in ${f.localities.join(", ")}` : ""].filter(Boolean).join(" "));
  if (name == null) return;
  const res = await fetch("/api/saved-searches", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, schedule: "daily", sites: f.sites, filters: { city: f.city, mode: f.mode, property_type: f.property_type,
      bhk: f.bhk, localities: f.localities, depth: f.depth, refresh: "quick", budget_min: f.budget_min, budget_max: f.budget_max } }) });
  $("#form-msg").textContent = res.ok ? "Saved. It runs every day while the app is open; change that on the Saved & alerts tab."
    : "Couldn't save this search.";
}

const SETTING_FIELDS = ["telegram_token", "telegram_chat_id", "smtp_host", "smtp_port", "smtp_user", "smtp_password", "email_to"];
async function loadSettings() {
  state.settings = await (await fetch("/api/settings")).json();
  SETTING_FIELDS.forEach((k) => { const el = $(`#${k}`); if (el) el.value = state.settings[k] || ""; });
  $("#office-msg").textContent = state.settings.office_label ? `Office: ${state.settings.office_label}` : "No office set yet.";
}

/* ---------- bookmarkable searches: ?mode=rent&type=flat&bhk=1&loc=Koramangala&depth=quick ---------- */
function prefillFromUrl() {
  const q = new URLSearchParams(location.search);
  const check = (sel) => { const el = document.querySelector(sel); if (el) el.checked = true; };
  if (q.get("city") && state.meta.cities[q.get("city")]) { $("#city").value = q.get("city"); renderLocalities(); }
  if (q.get("mode")) check(`input[name=mode][value="${CSS.escape(q.get("mode"))}"]`);
  if (q.get("type") && TYPE_LABELS[q.get("type")]) $("#type").value = q.get("type");
  if (q.get("depth")) check(`input[name=depth][value="${CSS.escape(q.get("depth"))}"]`);
  q.getAll("bhk").forEach((b) => check(`input[name=bhk][value="${CSS.escape(b)}"]`));
  q.getAll("loc").forEach((l) => check(`#loc-list input[value="${CSS.escape(l)}"]`));
  updateLocSummary();
  if (["saved", "health"].includes(q.get("tab"))) setTimeout(() => showTab(q.get("tab")), 0);
}

/* ---------- boot ---------- */
async function boot() {
  state.meta = await (await fetch("/api/meta")).json();
  $("#city").innerHTML = Object.entries(state.meta.cities).map(([k, c]) => `<option value="${esc(k)}">${esc(c.label)}</option>`).join("");
  $("#type").innerHTML = state.meta.property_types.map((t) => `<option value="${t}">${esc(TYPE_LABELS[t] || t)}</option>`).join("");
  $("#sites").insertAdjacentHTML("beforeend", state.meta.sites.map((s) =>
    `<label><input type="checkbox" id="site-${esc(s.name)}" value="${esc(s.name)}" checked><span>${esc(s.label)}</span></label>`).join(""));
  renderLocalities();
  prefillFromUrl();
  refreshAvailability();
  initMap();
  loadSettings().catch(() => {});
  loadMetro($("#city").value);

  let debounce;
  const changed = () => { state.fit = true; refreshAvailability(); clearTimeout(debounce); debounce = setTimeout(loadListings, 250); };
  $("#search").addEventListener("change", (e) => {
    if (e.target.id === "city") { renderLocalities(); state.map.setView(state.meta.cities[e.target.value].center, 12); loadMetro(e.target.value); }
    if (e.target.closest("#loc-list")) updateLocSummary();
    changed();
  });
  $("#search").addEventListener("input", (e) => { if (e.target.type === "number") changed(); });
  $("#search").addEventListener("submit", scrape);
  $("#loc-filter").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    $$("#loc-list label").forEach((l) => { l.hidden = q && !l.textContent.toLowerCase().includes(q); });
  });
  $("#loc-clear").addEventListener("click", () => { $$("#loc-list input").forEach((i) => { i.checked = false; }); updateLocSummary(); changed(); });
  document.addEventListener("click", (e) => {
    const picker = $("#loc-picker");
    if (picker.open && !picker.contains(e.target)) picker.open = false;
    $$("details.pop[open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
    const star = e.target.closest("[data-star]");
    if (star) {
      e.stopPropagation();
      const on = star.getAttribute("aria-pressed") !== "true";
      setShortlist(star.dataset.star, { starred: on });
      return;
    }
    const card = e.target.closest(".card");
    if (card) select(card.dataset.key);
    const run = e.target.closest("[data-run]");
    if (run) {
      fetch(`/api/saved-searches/${run.dataset.run}/run`, { method: "POST" }).then(async (r) => {
        const b = await r.json().catch(() => ({}));
        run.textContent = r.ok ? "Started" : r.status === 409 ? "Busy, try later" : "Failed";
        if (r.ok) { state.jobId = b.job_id; stopPolling(); state.timers.push(setInterval(pollJob, 2000)); }
      });
    }
    const del = e.target.closest("[data-del]");
    if (del && window.confirm("Delete this saved search?")) {
      fetch(`/api/saved-searches/${del.dataset.del}`, { method: "DELETE" }).then(loadSaved);
    }
    const link = e.target.closest("[data-open]");
    if (link) { e.preventDefault(); select(link.dataset.open, { scroll: true }); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { if (!$("#detail").hidden) closeDetail(); else $("#loc-picker").open = false; }
  });
  $("#sort").addEventListener("change", renderListings);
  $("#hide-dupes").addEventListener("change", renderListings);
  $("#tab-results").addEventListener("click", () => showTab("results"));
  $("#tab-health").addEventListener("click", () => showTab("health"));
  $("#tab-saved").addEventListener("click", () => showTab("saved"));
  // small screens: list first, the map one tap away
  $("#map-toggle").addEventListener("click", (e) => {
    const on = $("#view-results").classList.toggle("show-map");
    e.currentTarget.setAttribute("aria-pressed", String(on));
    e.currentTarget.querySelector("span").textContent = on ? "Show list" : "Show map";
    if (on) setTimeout(() => {
      state.map.invalidateSize();
      if (state.fit && state.lastPts?.length) { state.map.fitBounds(state.lastPts, { padding: [40, 40], maxZoom: 15 }); state.fit = false; }
    }, 0);
  });
  $("#cards").addEventListener("mouseover", (e) => {
    const card = e.target.closest(".card");
    if (card) pinHover(card.dataset.key, true);
  });
  $("#cards").addEventListener("mouseout", (e) => {
    const card = e.target.closest(".card");
    if (card && !card.contains(e.relatedTarget)) pinHover(card.dataset.key, false);
  });
  $("#starred-only").addEventListener("change", loadListings);
  $("#save-search-btn").addEventListener("click", saveCurrentSearch);
  document.addEventListener("keydown", (e) => {
    const card = e.target.closest?.(".card");
    if (card && (e.key === "Enter" || e.key === " ") && !e.target.closest("[data-star]")) { e.preventDefault(); select(card.dataset.key); }
  });
  document.addEventListener("change", (e) => {
    const sel = e.target.closest("[data-sched]");
    if (sel) fetch(`/api/saved-searches/${sel.dataset.sched}`, { method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schedule: sel.value }) });
  });
  $("#alert-settings").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(SETTING_FIELDS.map((k) => [k, $(`#${k}`).value]));
    const res = await fetch("/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    $("#settings-msg").textContent = res.ok ? "Saved." : "Couldn't save.";
    loadSettings();
  });
  $("#test-alert").addEventListener("click", async () => {
    const res = await fetch("/api/settings/test-alert", { method: "POST" });
    const b = await res.json().catch(() => ({}));
    $("#settings-msg").textContent = res.ok ? `Test sent by ${b.sent.join(" and ")}.` : (b.detail || "Couldn't send. Check the settings.");
  });
  $("#office-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#office-msg").textContent = "Looking it up…";
    const res = await fetch("/api/settings/office", { method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: $("#office-query").value }) });
    const b = await res.json().catch(() => ({}));
    if (!res.ok) { $("#office-msg").textContent = b.detail || "Couldn't find that place."; return; }
    state.commute = {};
    await loadSettings();
    loadListings();
  });
  loadListings();
}

boot().catch(() => { $("#count").textContent = "Couldn't start. Is `python run.py` running?"; });
