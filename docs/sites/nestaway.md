# Nestaway

| | |
|---|---|
| Status | **Not feasible (2026-12-22).** No adapter was built. |
| Listings source | **Client-side JSON only.** The listing page is a Next.js app. Its results component is `ssr:false` and fetches `v1/seo/<slug>?page=N` through the site's API client after the page loads. The served HTML holds only the slug and a loading skeleton, with no listings, prices or counts. |
| Bot protection seen | None. Every GET returned HTTP 200 with `curl_cffi` (Chrome). |
| Would cover | Rent only: flats, houses, villas and PG beds. |

## robots.txt
- There is **no `User-agent: *` group**. Every named crawler group (Googlebot, Bingbot, DuckDuckBot, Applebot, Yandex and others) disallows `/api*`, `/users*`, `/profiles*`, `/payments*`, `/internal_houses/*` and `/*?auth_token=*`. A trailing block also disallows `/welcome`, `/chennai`, `/owner` and `/search_new*`.
- The site's intent is clear: no crawler may touch `/api*`. We follow it, even though the `Fetcher` robots check (the `*` group) would allow the call.

## What the public pages contain
- Sitemap: `/sitemaps` → `/sitemaps/rent/{apartment,house,villa,pg}/bangalore`. These list **92 Bengaluru area pages** in the form `/rent/{flat,house,villa,pg}-for-rent-in-<area>-bangalore`, plus a city page `/rent/flat-for-rent-in-bangalore`.
- Listing page `/rent/flat-for-rent-in-koramangala-bangalore`: the `self.__next_f` flight data has only `{"slug": "flat-for-rent-in-koramangala-bangalore"}`. There is no `__NEXT_DATA__` and no JSON-LD. The page chunk (`app/(tenantOnboarding)/(rentPages)/rent/[...seo_srp_slug]/page-*.js`) calls `fetchSEOProperties(slug, page)` → `uL("v1/seo/" + slug, {page})`, and reads `houses`, `total_entries` and `total_pages` from the result.
- **Not confirmed:** the API client's base URL, because the request budget ran out after 5 JS chunks. It is almost certainly Nestaway's `/api` backend, which every crawler group disallows. If it turned out to be another host with its own permissive robots.txt, this could be looked at again.

## Requests used
About 19 GETs (robots.txt, home, sitemaps, two listing pages and five JS chunks). There were no blocks.
