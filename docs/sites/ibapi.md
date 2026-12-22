# IBAPI (bank e-auctions): not feasible, blocked

| | |
|---|---|
| Status | **Blocked on the first request (2026-12-22). No adapter was built.** |
| Bot protection seen | A WAF security page. `GET https://ibapi.in/` (curl_cffi, Chrome impersonation) returned **HTTP 404** with the body `<title>Request Rejected</title> The requested URL was rejected. Please consult with your administrator. Your support ID is: …`. That is the F5 BIG-IP ASM rejection page. |
| Requests made | 1. Per spec §6, the source was stopped at once: no retry, no other paths, no header changes, no browser. |

## robots.txt
It was reported as 404. That 404 is probably this same WAF rejection page, not a real "no robots.txt".

## Note for the fetch layer
`classify_response` does not catch this page: the status is 404 and none of its markers match. A future attempt would see a 404 "page" instead of `Blocked`. If IBAPI is tried again, first add `"The requested URL was rejected"` to `BLOCK_PAGE_MARKERS` in `scraper/fetch.py`. That is a shared file, and was left unedited.

## If it is revisited
- Try it only from the owner's normal connection, by hand in a browser, to see whether the rejection is aimed at automated clients. If a real browser is also rejected, the site may be down or geo-restricted.
- Planned mapping, for reference: `mode="buy"`, `price_inr` = reserve price, `listed_by_type="bank"`. Description: `Bank auction on <date> · reserve ₹… · EMD ₹… · <Bank name>`. **Never store** borrower names, branch officers, contact persons or phone numbers. Auction notices name borrowers.

## What broke
- 2026-12-22: the WAF rejected the first request to the home page.
