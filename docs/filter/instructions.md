# Filter node — instructions and decisions (nodes/filterNode)

Moved here from the root `CLAUDE.md` on 12.12.2026 so the root file can focus on the pipeline work.
Nothing was removed: the text below is the original, unchanged.
The Filter's own stage plan stays in `docs/filter/plan.md`.

Read this file when a task touches `nodes/filterNode/` or the Filter's behaviour.
The root `CLAUDE.md` working agreement still applies.

## Filter node

- Input: only `sender_domain` (the domain the email was sent from, lowercase), given by the Parser. It never reads the subject, body, links or attachments.
- Looks the domain up in a local SQLite blacklist of known phishing domains (only source: the Phishing.Database domain list (MIT); no URL feeds, no analyst path). Loaded into memory at startup; a lookup takes milliseconds.
- The lists are refreshed at system startup, at most once every 12 hours (download, insert/refresh, delete expired, then load into memory). No background scheduler. A failed download never blocks startup: the old data is used and the last update date is reported as a limitation.
- **Exactly two outcomes:** `phishing` (stop, fixed Hebrew explanation, no LLM) or `not_detected` (continue to the agents, passing "checked, nothing found" and the limitations).
- A match is `phishing` only if the sender domain is in the list exactly, or is a sub-domain of a listed domain. Weak matches (only a longer sub-domain is listed, shared hosting such as `github.io`, free mail such as `gmail.com`) count as `not_detected`.
- The Filter only shortcuts toward Phishing. `not_detected` never means "Legitimate". No allowlist ever shortcuts to Legitimate.
- Feed data is untrusted: download over HTTPS with certificate verification, size and time limits, validate every line, parameterized SQL, never visit a listed URL.
- Full plan, stages and checkboxes: `docs/filter/plan.md`. Work one stage at a time; a stage is done only when its tests pass.

## Decisions log (Filter, until 09.12)

| Date | Decision |
|---|---|
| 20.11 | The Parser gives the Filter only `sender_domain` (the domain the email was sent from). It does not send links or attachments to the Filter. Links go from the Parser straight to the agents. |
| 20.11 | The Filter has exactly two outcomes: `phishing` (stop, template explanation, no LLM) or `not_detected` (continue to the agents). It never returns "legitimate". |
| 20.11 | The Filter checks only the sender domain. Weak matches (shared hosting, free mail, only a longer sub-domain listed) are `not_detected`. |
| 20.11 | `normalize_domain` (`phishfilter/domains.py`) is applied to both the Parser's `sender_domain` and every feed domain. |
| 20.11 | Only source of known-phishing domains: the Phishing.Database domain list (`phishing-domains-ACTIVE.txt`). OpenPhish, URLhaus and PhishTank are not used. (26.11: analyst-confirmed domains removed, see below.) |
| 20.11 | The list is downloaded from the project's official GitHub repo (`raw.githubusercontent.com/Phishing-Database/Phishing.Database/.../phishing-domains-ACTIVE.txt`), not from `phish.co.za`, which returned 503 (unavailable) on the first real run. Same project, same file, plain text. Known limitation for the report: the list and its sha256 checksum now both come from GitHub, so the checksum protects against truncated or corrupted files but not against a compromise of the project's GitHub account. |
| 20.11 | Work is done inside the git repo `DecoyAI` (folder `nodes/filterNode`), on branch `feature/filter-node`. PR to `main` only after Stage 4. |
| 20.11 | The update job runs at system startup, not on a background schedule. If the last successful update is older than 12 hours: download, insert/refresh, delete expired. Otherwise skip the download. If the download fails, continue with the old data (never block startup) and report the last update date as a limitation. Then the Filter loads the active domains into memory. |
| 26.11 | No analyst path in the Filter. The only source of the blacklist is the Phishing.Database domain list. Stage 6 (analyst path) is removed from the plan. Analyst feedback, if any, goes only to the Vector DB. |
| 09.12 | New Stage 6 (in place of the removed analyst path): test the Filter with sample sender-domain lists, as if the Parser had returned them. Part A is an automatic test with a small fake blacklist (`tests/test_sample_senders.py`, data in `tests/data/`). Part B is a manual run against the real list (`python -m offline.try_filter`) that prints domains defanged (`evil[.]com`). No change to the Filter code. Explained in `docs/stage6-domain-lists-explained-he.pdf`. |
| 09.12 | Stage 7 (measurement on real emails, with and without the Filter) is removed. The Stage 6 sample-list test is enough for the Filter part of the report. The Filter's hit rate on real phishing emails is stated as not measured. |

**Open decisions (do not assume):**
- Whether to delete `phishfilter/urls.py` and `tests/test_urls.py`. They are not used by the Filter any more (no URL feeds) and are kept until Alon decides.
- Which Parser header `sender_domain` comes from (`From` or the real sending server). To agree with Daniel.
- If the system runs continuously for more than 12 hours, whether to check for a list update again while running. To decide in Stage 5.
- Whether to add free hosting services seen in the real list (`pages.dev`, `web.app`, `appspot.com`, `duckdns.org`) to `SHARED_HOSTING`.
- Whether the final output keeps a numeric confidence score (the approved architecture uses verbal summaries only). To confirm with the supervisor.

## How to run the Filter's tests (moved from the root file)

- `nodes/filterNode/` — the Filter node (`phishfilter/` code, `tests/`, `offline/` update job, `data/` local DB). Its plan and PDFs are in `docs/filter/`.
- Run tests: `cd nodes/filterNode`, activate `.venv`, `pip install -r requirements.txt`, `python -m pytest`.
- Update `docs/filter/plan.md` checkboxes when a Filter stage is finished.
- Filter tech stack: Python 3.10+ (project-wide now 3.12+), SQLite, `tldextract`, `requests`, `pytest` (all free / open source).
- Filter git style (original): one branch per feature (e.g. `feature/filter-node`), small commits in Conventional Commits style (`feat(filter): ...`, `docs(filter): ...`, `test(filter): ...`), PR to `main` when a unit is complete. Never commit `.venv`, `data/*.db` or `.env`.
