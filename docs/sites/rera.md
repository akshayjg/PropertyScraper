# Karnataka RERA (lookup, not listings)

| | |
|---|---|
| Source | **Public "Search Project Details" form** at `/viewAllProjects`, which posts to `/projectViewDetails`. |
| Bot protection seen | None (2026-12-22). There is no CAPTCHA, no login and no CSRF token: it is a plain HTML form POST. `curl_cffi` got HTTP 200 every time. |
| What it gives | `scraper.rera.lookup_project(name, fetcher) -> list[dict]`, one dict per registered project: `registration_no, project_name, promoter, district, status, proposed_completion` (ISO date). |
| Cost | Each response is about **6.5 MB**, because every page carries the site's full autocomplete lists. A lookup makes 1 request, or up to 1 + 5 when the name isn't exact. |

## robots.txt
404, so nothing is disallowed. The module still checks robots.txt through the fetcher before its first POST.

## How the search behaves
- The project name has to match exactly. `EMBASSY` or `prestige lake` return no rows.
- Every response, whether or not it found anything, embeds `applicationNameList3.push('<project name>')` for all ~10,200 projects. When the exact search finds nothing, the module matches the name against that list (case ignored, substring) and searches up to `MAX_NAMES = 5` of the matches.
- No results means the `#approvedTable` table is missing. This is not an error.

## POST helper
`Fetcher` only does GET, so `rera._post` sends the POST through `fetcher.session`, inside `with fetcher._lock:`. It calls `fetcher._check_robots`, then `fetcher._wait()` before the request and `fetcher._mark()` after it. Pacing is the same as for GETs (3–8 s). A block, CAPTCHA or challenge raises `Blocked`. Any other non-200 response raises `RuntimeError`, with no retry.

## Fields
- The mapping is in `scraper/rera.py` (`COLUMNS`), keyed by table header text, so column reordering doesn't break it.
- **Promoter is company-only.** Some promoters are individuals. The promoter is kept only when it contains a firm marker (Ltd, Pvt, LLP, Developers, Builders, Estates, Infra…), and is `None` otherwise. Of 7,519 distinct promoters, about a third have no marker and are dropped.
- **Never read:** the promoter list (`applicationNameList4`), acknowledgement numbers, the project-detail popup, complaints, certificates.

## Smoke run (2026-12-22)
| Lookup | Requests | Result |
|---|---|---|
| `Embassy Glade` | 1 | 1 project: Athena Infrastructure Limited, Bengaluru Rural, approved, due 2029-12-31 |
| `prestige lake ridge` | 1 + 2 | Phases 1 and 2: Prestige Estates Projects Limited, Bengaluru Urban, due 2022-01-30 and 2022-12-30 |

The feasibility probes and the smoke run made 11 requests in total, 5–8 s apart. There were no blocks.

## Integration
There is no adapter registration, because this is not a listings site. Call it with its own fetcher:
`from scraper.fetch import Fetcher; from scraper import rera; rera.lookup_project(name, Fetcher(rera.NAME, rera.BASE_URL, data_dir="data"))`
