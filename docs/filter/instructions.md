# Filter: Rules and Decisions

The only authority for the Filter's behavior and decisions. Code layout and commands are in [src/decoyai/filter/README.md](../../src/decoyai/filter/README.md). How the pipeline uses the Filter is in [architecture.md](../pipeline/architecture.md).

**Status:** done. Its original stage plan is archived. "Stage" numbers in the Filter's code comments refer to that plan, not to the pipeline plan.

## What the Filter does

- Input: only `sender_domain`, the domain the email was sent from, given by the Parser. It never reads the subject, body, links or attachments, so text in an email cannot influence it.
- It looks the domain up in a local list of known phishing domains, loaded into memory once at startup. A lookup takes milliseconds and uses no network.
- **Exactly two outcomes:** `phishing` (stop, with a fixed English explanation and no agents) or `not_detected` (continue to the agents).
- A match is `phishing` only if the sender domain is in the list exactly, or is a subdomain of a listed domain. The search stops at the registered domain, so a listed public suffix such as `co.il` never matches the domains under it.
- Weak matches count as `not_detected`: only a longer subdomain is listed, shared hosting such as `github.io`, or free mail such as `gmail.com`.
- `not_detected` never means "legitimate". No allowlist ever leads to "legitimate".
- If no active domain is loaded, the Filter is **unavailable** (`Filter.available` is false). Callers must check this first, because `not_detected` would then only mean "could not check". The pipeline records `FilterUnavailable` and continues.
- **Explanation:** the user may see one domain, `matched_domain`. It is always the entry stored in the list, after validation by `normalize_domain`. It is never the sender's text from the email.

## List source and updates

The only source is the Phishing.Database domain list (MIT license), from the project's official GitHub repository. Upstream publishes it in the folder `phishing-domains-ACTIVE/`: numbered parts of about 10 MB (`phishing-domains-ACTIVE1.txt`, `...2.txt`) and a manifest that names them. The number of parts changes over time. A separate repository publishes one sha256 checksum for the whole list.

The update runs at startup, at most once every 12 hours. There is no background scheduler. One update (`filter/update.py`):

1. Download the manifest and check it strictly. Only exact part names are accepted, repeated names count once (upstream currently names part 1 twice), and the numbers must be 1, 2, 3... with no gap, at most 10.
2. Download the checksum and check its format. No part is requested before both small files are valid.
3. Download the parts in numerical order and join their exact bytes. The 50 MB limit covers all parts together and is enforced during the download.
4. Compare the sha256 of the joined parts with the published one. This proves that nothing is missing, damaged, out of order or from another version.
5. Parse, check that the list is not empty and not under half of the previous one, and store everything in one transaction. A domain that is not seen again for 30 days expires.

Any failure leaves the database exactly as it was, including the time of the last successful update, so the next start tries again.

| Situation | Result |
|---|---|
| Update succeeded | New list, Filter available |
| Update failed, active domains in the database | Last valid list, Filter available, with a limitation |
| Update failed, no database or every domain expired | Filter unavailable |
| Database file damaged, locked for over 5 seconds, or not possible to create | The Filter does not start: `start_filter()` raises an error. The file is never deleted automatically. What to do is in [limitations.md](../limitations.md#filter) |

A Filter that is **unavailable** has started and reports that it has no list, so the pipeline continues. A Filter that **did not start** does not exist, so the command stops with exit code 1.

### Safe download rules

The list is untrusted data. It is read as text, and no URL or domain in it is ever opened.

- HTTPS only, with certificate verification, and a limit of 10 seconds to connect and 60 seconds for each read. There is no limit for the whole download. No redirect to another host.
- URLs are built only from fixed text and a part number, never from text in a downloaded file.
- Files are downloaded to a temporary folder. The database is touched only after every check passed.
- Every line must be a valid host name of a sane length. Other lines are dropped.
- SQL is fixed text with `?` parameters only.
- Only `filter/update.py` may use the network. A test checks this.
- Output shows counts only. `try_filter` prints domains as `evil[.]com`, never as links.

### Live check

`python scripts/check_live_source.py` runs two real updates in a temporary database and prints counts only. It is not part of the automated tests. Result on 2026-12-23:

| Lines | All | Unique |
|---|---|---|
| Upstream total | 393,419 | 393,405 |
| Empty lines and comments | 0 | 0 |
| Over 300 characters | 2 | 2 |
| Invalid domains | 6,079 | 6,079 |
| Excluded domains (shared hosting) | 24,915 | 24,915 |
| Duplicates after normalization | 16 | 2 |
| **Accepted and stored** | **362,407** | **362,407** |
| Unexplained difference | 0 | 0 |

The excluded lines are under `vercel.app` (10,949), `github.io` (7,497), `netlify.app` (3,901), `blogspot.com` (1,857), `azurewebsites.net` (710) and `sites.google.com` (1).

Of the invalid lines, 5,466 are IPv4 addresses, 515 are host names with an underscore, 89 have other characters and 9 have a label over 63 characters.

## Limitations

The Filter's known limitations, such as the unknown age of the upstream list, are in [limitations.md](../limitations.md#filter).

## Decisions

| Date | Decision |
|---|---|
| 2026-11-20 | The Parser gives the Filter only `sender_domain`. Links and attachments go from the Parser straight to the agents |
| 2026-11-20 | Exactly two outcomes, `phishing` or `not_detected`. The Filter never returns "legitimate" |
| 2026-11-20 | Weak matches (shared hosting, free mail, only a longer subdomain listed) are `not_detected`, so a feed mistake cannot block a large service and the agents decide |
| 2026-11-20 | `normalize_domain` is applied to both the sender's domain and every domain in the list, so both are written the same way |
| 2026-11-20 | The only source is the Phishing.Database domain list. OpenPhish, URLhaus and PhishTank are not used |
| 2026-11-20 | The list comes from the project's official GitHub repository, not from `phish.co.za`, which returned 503 on the first real run |
| 2026-11-20 | The update runs at startup, not on a background schedule. A failed update never blocks startup; the old data is used and reported as a limitation |
| 2026-11-26 | No analyst path in the Filter. Analyst feedback, if any, goes only to the Vector DB |
| 2026-12-09 | Sample sender-domain lists test the Filter: automatically with a small made-up list (`tests/filter/test_sample_senders.py`), and by hand against the real list (`python scripts/try_filter.py`) |
| 2026-12-09 | No measurement on real emails. The hit rate on real phishing emails is stated as not measured |
| 2026-12-23 | Upstream removed the single list file on 2026-12-21 and publishes parts. The Filter downloads the manifest and the parts from the same repository and checks them against the published checksum of the whole list. `phish.co.za` stays unused: its file did not match the published checksum, and it limits requests. The list, detection rules, exclusions and database schema did not change |
| 2026-12-23 | `Filter.available` tells callers whether there is anything to compare with. It does not depend on the age of the list or on the last update |
| 2026-12-23 | The explanation is in English |
| 2026-12-25 | Only `filter/db.py` knows SQLite, so the matching rules do not depend on how the list is stored. The behavior does not change. The plan for a central database is in [decisions.md](../decisions.md#2026-12-25-direction-of-the-database-foundation-milestone) |
| 2026-12-23 | `matched_domain` may appear in the user's explanation, because it is limited to the validated entry of the list |

## Open decisions

Do not assume an answer to these. Project-wide ones, such as the header `sender_domain` comes from and listed shared-hosting subdomains, are in [decisions.md](../decisions.md#open-decisions).

- Whether to delete `filter/urls.py` and `tests/filter/test_urls.py`. The Filter has not used them since URL feeds were dropped. They are kept until Alon decides.
- Whether to check for a new list while the system runs for more than 12 hours without a restart.
- Whether to add free hosting services seen in the real list (`pages.dev`, `web.app`, `appspot.com`, `duckdns.org`) to `SHARED_HOSTING`.
- Optional: whether very popular domains, for example from the Tranco top list, should never count as a match, to protect against mistakes in the list. No such mistake was seen in the sample tests.

## For the final report

- Say that the list is an external source, and that our contribution is the pipeline around it: the match rules, the security of the download, and the tests.
- Say that only the sender domain is checked and that the hit rate is not measured.
- Document the short path (Filter match, no agents) for the supervisor, and add it to the change table of the initiation document.
