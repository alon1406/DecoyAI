> **ARCHIVED on 2026-12-23. Historical only, not an instruction.** Replaced by [docs/filter/instructions.md](../../filter/instructions.md).

# Filter Component — Implementation Plan

Final project: multi-agent phishing detection (Afeka). Component owner: Alon.
Status legend: `[ ]` not started · `[x]` done. Work one stage at a time; a stage is done only when its tests pass.

## 1. Goal

A fast, local pre-check that runs **after the Parser and before the Round 1 agents**.
It looks up **only the domain the email was sent from** (`sender_domain`) in a list of known-phishing domains. It does not check links or attachments.

The Filter has exactly **two outcomes**:

- `phishing`     -> classify as Phishing immediately (template explanation, no LLM, no agents)
- `not_detected` -> continue to the agents, pass on "checked, nothing found"

A weak match (the listed domain is only a sub-part of the sender, shared hosting, free-mail domain) does **not** stop an email. It counts as `not_detected`, so the agents decide.

Rules that never change:
- [x] Only two outcomes: `phishing` or `not_detected`. There is no "soft" result. (09.12: `Decision` type in `schemas.py`; `check()` sets only these two)
- [x] The Filter only shortcuts toward "Phishing". `not_detected` is never "Legitimate". (09.12: the template refuses anything but a phishing result, `test_template.py`)
- [x] No allowlist ever shortcuts toward "Legitimate". (09.12: `SHARED_HOSTING` / `FREE_MAIL` give `not_detected`, the email still goes to the agents)
- [x] The Filter never reads the email body, links or attachments. Its only input is `sender_domain` (immune to prompt injection). (09.12: `ParsedEmail` has only this field; injection text is refused, Stage 6)
- [x] No data from the email is sent to any external service (NFR 4.4.1). (09.12: code-reading test, only `offline/update.py` may use the network)

## 2. Decisions already made

- Built first on Alon's own computer, integrated into the main project later.
- The Parser does not exist yet. Daniel builds it in parallel.
- Stack: Python, SQLite, `tldextract`, `requests`, `pytest` (all free / open source).
- (20.11) Source: **only the Phishing.Database domain list** (MIT, file `phishing-domains-ACTIVE.txt`, downloaded from the project's official GitHub repo). OpenPhish, URLhaus and PhishTank are not used.
- (26.11) **No analyst path.** The Phishing.Database list is the only source of the blacklist. Stage 6 is removed.
- (09.12) **Stage 7 (measurement) removed.** Stage 6 is enough for the Filter part of the report.
- (09.12) **New Stage 6: sample domain lists.** The removed analyst stage is replaced by a test of the Filter with sample sender domains, as if the Parser had returned them (see Stage 6).
- (20.11) The Parser gives the Filter the **domain the email was sent from** (`sender_domain`), not the full sender address.
- (20.11) The Filter has only two outcomes: phishing detected, or not detected (then the agents run).
- (20.11) The Filter checks **only the sender domain**. Links and file hashes are not checked by the Filter (the agents still receive them from the Parser).
- (20.11) Phishing.Database lists domains of phishing *websites*. We compare the sender domain to that list. Expect a low hit rate (many phishing emails come from other domains), so the saving may be small. (09.12) Not measured: Stage 7 was removed; stated as a limitation in the report.
- (20.11) The update job runs **at system startup**, not on a background schedule. If the last successful update is older than 12 hours: download, insert/refresh, delete expired. Otherwise skip the download. If the download fails, continue with the old data (never block startup) and report the last update date as a limitation. Then the Filter loads the active domains into memory.
- Open (decide in Stage 5): if the system runs continuously for more than 12 hours, whether to check for an update again while running.

## 3. Interface agreed with Daniel (Parser output)

The Filter needs only one field from the Parser:

- [ ] `sender_domain: str` — the domain the email was sent from, lowercase (e.g. `evil.com`)
- [ ] Daniel confirmed he will return this field, and which header it comes from (`From`, or the real sending server)
- [ ] Adapter function written if his field name differs

## 4. Stages

### Stage 0 — Skeleton and contracts
- [x] Create project folder and structure (`phishfilter/`, `offline/`, `data/`, `tests/`)
- [x] (Alon, on Windows) create a virtual environment and run `pip install -r requirements.txt`
- [x] `schemas.py`: `ParsedEmail` (minimal) and `FilterResult` (decision, findings, sources, checked, limitations)
- [x] Test: a `ParsedEmail` and a `FilterResult` can be created by hand
- [x] (20.11 change) `ParsedEmail`: keep only `sender_domain: str` (remove `sender_address`, `urls`, `attachment_hashes`), update its test
- [x] (20.11 change) `FilterResult.decision` becomes `"phishing" | "not_detected"` (remove `hard_hit` / `soft_hit` / `no_hit`), update its test
- **Done when:** `pytest` runs and the schema tests pass

### Stage 1 — URL and domain normalization
- [x] `normalize_url(url) -> "host/path"`: lowercase, remove `www.`, remove fragment and query, strip trailing `/`
- [x] Unwrap redirect links (Outlook SafeLinks, `google.com/url?q=`)
- [x] `registered_domain(host)` using `tldextract` (works for `.co.il`, `.co.uk`)
- [x] (20.11 change) `normalize_domain(value) -> str` in `phishfilter/domains.py`: lowercase, strip spaces, trailing dot and leading `www.`, convert to punycode, return `""` for bad input (not a domain, IP address, too long). Used on the Parser's `sender_domain` and on feed domains
- [x] (20.11 change) Tests for `normalize_domain` (`tests/test_domains.py`)
- [x] Handle bad input without crashing (empty string, no scheme, weird characters)
- [x] Tests for every case above
- Note (20.11): `urls.py` (`normalize_url`) is not used by the Filter any more, since there are no URL feeds. Kept for now. Alon decides whether to delete it and `tests/test_urls.py`
- **Done when:** `https://WWW.Evil.com/Login/#x` and `http://evil.com/Login` return the same value

### Stage 2 — Database
- [x] `data/schema.sql`: table `indicators(domain, source, first_seen, expires_at)`, primary key `(domain, source)`. One kind of record only: a phishing domain
- [x] Functions: `insert`, `delete_expired`, `load_active` (`phishfilter/db.py`)
- [x] All SQL uses `?` parameters only (never string formatting). All SQL text is fixed `_SQL_` constants; `source` is validated (`[a-z0-9_]{1,40}`)
- [x] Tests: insert and fetch, expired entry is not loaded, duplicate insert does not duplicate
- [x] Security tests: injection text in `domain` or `source` is refused and the table is unharmed; a code-reading test fails if any query is built from strings
- **Done when:** DB tests pass

### Stage 3 — Update job (safe download)
- [x] Confirm the exact file URL on the project's official page before using it (checked on the Phishing.Database README, 20.11). Official download: `https://phish.co.za/latest/phishing-domains-ACTIVE.txt`. (20.11 change) That host returned 503 on the first real run, so the job downloads the same file from the project's official GitHub repo: `https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/refs/heads/master/phishing-domains-ACTIVE.txt` (served as `text/plain`, about 11 MB). Known limitation for the report: the list and its checksum both come from GitHub. Checksums (md5/sha1/sha256/sha512) are in the `Phishing-Database/checksums` repo on GitHub (`https://github.com/Phishing-Database/checksums`). The README does not state the line format; confirm it in the manual first run
- [x] The list of sources is one constant in the code (name, URL, checksum URL, TTL), so another source can be added later with one entry plus tests
- [x] Download function with the safety rules from section 5
- [x] Verify the downloaded file against the published sha256 checksum before touching the database; on mismatch keep the old data
- [x] Per-line validation and parsing (skip comments and bad lines)
- [x] Normalize each line of the domain list with `normalize_domain` and store it. Skip lines that become empty
- [x] Skip hosts that are in `SHARED_HOSTING` / `FREE_MAIL` (they would never count)
- [x] Insert with refresh of `expires_at` when a record appears again; TTL 30 days
- [x] Remove expired records at the end of each run
- [x] (20.11 change) One function runs a full update: download, insert/refresh, delete expired. It is called at system startup
- [x] (20.11 change) Store the time of the last successful update in a small extra table (`feed_state(source, last_count, updated_at)`, also used for the sanity check), with `?` parameters only
- [x] (20.11 change) Skip the download if the last successful update is less than 12 hours old
- [x] (20.11 change) A failed download (no network, site down, bad feed) keeps the old data and does not raise; the last update date is returned for `limitations`
- [x] Sample feed files for tests (no network needed)
- [x] Tests: good feed, empty feed, shrunk feed, corrupted lines, running twice
- [x] (20.11 change) Tests: update skipped when the last one is under 12 hours old; network failure keeps the old data without an error
- [x] (20.11) Security tests: only the two source URLs are ever requested (real `download()` with a fake `requests.get`); HTTPS only; certificate check on; no redirect to another host or to http; size limit; checksum mismatch touches nothing; a code-reading test allows network code only in `download()`
- [x] Manual first real run on the local machine (`python -m offline.update --force`): confirm the checksum URL, the line format, the file size and the download time
  - (20.11) First try: `phish.co.za` returned 503; the job reported the error, did not crash and left the DB untouched. Switched to the GitHub copy (see decisions).
  - (20.11) Run 1 (`--force`): checksum matched, 361,462 domains stored, 0 removed. Confirms the checksum URL, one domain per line, file about 11 MB (under the 50 MB limit).
  - (20.11) Run 2 (no `--force`, 1 minute later): skipped by the 12-hour rule, no download, same last-update time.
  - (20.11) Run 3 (`--force`): 361,462 stored, active total still 361,462, so no duplicates.
- **Done when:** a real run fills the DB with thousands of rows, and a second run adds no duplicates — **done 20.11**

### Stage 4 — Filter class
- [x] Load active rows into in-memory dicts at startup (`Filter.from_db` in `phishfilter/filter.py`; dict domain -> set of sources)
- [x] `check(email) -> FilterResult`: normalize `sender_domain`, then look it up
- [x] Rule: the result is `phishing` only if the sender domain is in the list exactly, or is a sub-domain of a listed domain (`mail.evil.com` when `evil.com` is listed). Anything else is `not_detected`
- [x] The reverse is weak and ignored: sender `evil.com` when only `login.evil.com` is listed (`not_detected`). This is a tuning point (not measured, Stage 7 removed 09.12)
- [x] (21.11) The parent-domain search stops at the registered domain (offline `tldextract`), so a public suffix such as `co.il` in the list never matches
- [x] `SHARED_HOSTING` list (`github.io`, `sites.google.com`, `blogspot.com`, `netlify.app`, `vercel.app`, `azurewebsites.net`)
- [x] `FREE_MAIL` list (`gmail.com`, `outlook.com`, `hotmail.com`, `yahoo.com`, `icloud.com`). A sender domain in `SHARED_HOSTING` / `FREE_MAIL` never counts as a hit
- [x] Fill `checked` and `limitations` (list update date) even when nothing is found. Result texts are in English (for the agents and the Supervisor); the Hebrew user explanation is built in Stage 5
- [x] Tests: phishing for an exact listed domain; phishing for a sub-domain of a listed domain
- [x] Tests: not_detected when nothing matches, when only a longer sub-domain is listed, when the sender is free mail, when the sender is shared hosting, when `sender_domain` is empty or invalid
- [x] (21.11) Extra tests: public suffix never matches, country suffix, normalization, two sources, limitations always filled, list never downloaded, build from DB, speed (`tests/test_filter.py`)
- **Done when:** all seven test cases pass and a lookup takes milliseconds — **done 21.11** (147 tests pass; under 1 ms per lookup with 361,000 domains)

### Stage 5 — Integration (after Daniel's Parser exists)
- [x] (20.11 change) At system startup: first run the update (if needed, see Stage 3), then create the Filter — **done 26.11**: `start_filter()` in `phishfilter/startup.py`; a failed update adds a limitation note
- [ ] `FILTER = Filter()` loaded once at system startup (the Orchestrator calls `start_filter()` once and keeps the Filter; waits for the Orchestrator)
- [ ] Orchestrator: Parser -> Filter; on `phishing` return the template decision (waits for Daniel's Parser)
- [x] `decision_from_template`: Hebrew explanation built from `matched_domain` and `sources` — **done 26.11** (`phishfilter/template.py`; new field `FilterResult.matched_domain`)
- [ ] On `not_detected`, pass `filter_result` (what was checked + limitations) to the Verification agent and the Supervisor (waits for the agents)
- [ ] End-to-end test: email from a listed sender domain is stopped; a normal email continues (waits for Daniel's Parser; a hand-made `ParsedEmail` version is in `tests/test_template.py`)
- (26.11) Prep part done without the Parser: 159 tests pass. Explained in `docs/filter/stage5-prep-explained-he.pdf`. Sample source name "analyst" in old tests replaced by "second_source".
- **Done when:** both end-to-end cases behave correctly

### Stage 6 — Sample domain lists (09.12, replaces the analyst path removed 26.11)
Goal: check what the Filter returns for lists of sender domains, some on the blacklist and some legitimate, as if the Parser had returned them. No change to the Filter code. Explained in `docs/stage6-domain-lists-explained-he.pdf`.
- [x] Part A data: `tests/data/sample_blacklist.txt` (4 made-up domains) and `tests/data/sample_senders.csv` (19 cases: 7 `phishing`, 12 `not_detected`; columns `sender_domain,expected,case`). A new case is one new row, no code change
- [x] Part A test: `tests/test_sample_senders.py` runs every row through the Filter, checks the decision and that a `phishing` row builds a template decision; checks the table has both outcomes
- [x] Part B: `offline/try_filter.py` (`python -m offline.try_filter [--count N] [--seed S]`) picks random domains from the real DB, adds 5 `mail.` sub-domains of them and the well-known domains in `tests/data/legit_domains.txt` (24), prints a table with time per lookup. Domains are printed defanged (`evil[.]com`), never as links. Reads the DB only, no network
- [x] (09.12) Results: 179 tests pass (20 new). Real run: 49 domains, 0 different from expected, no false positive on the well-known domains, about 0.01 ms per lookup (first lookup about 33 ms, while `tldextract` loads its suffix table)
- Observation: the real list contains exact sub-domains of free hosting services (`pages.dev`, `web.app`, `appspot.com`, `duckdns.org`). Only the exact listed sub-domain matches, not the whole service. Adding them to `SHARED_HOSTING` is an open decision for Alon
- **Done when:** Part A passes and Part B shows no unexpected result on the real list — **done 09.12**

### Stage 7 — Measurement (removed 09.12)
- Removed by Alon's decision: the Stage 6 sample-list test is enough for the Filter part of the report. No measurement on real emails with and without the Filter.
- Known limitation for the report: the hit rate of the Filter on real phishing emails is not measured (expected to be low, see section 2).

## 5. Safe download rules (apply in Stage 3)

(09.12) Checked against `offline/update.py` and `tests/test_update.py`: all rules below are done and tested, except the optional last one.

Principle: the feed is untrusted data. Read it as text; never open or visit any URL in it.

- [x] HTTPS only, certificate verification on (never disable it), request timeout set
- [x] Maximum download size enforced (50 MB)
- [x] Do not follow redirects to a different host
- [x] Download to a temporary file first; touch the database only after validation passes
- [x] Validate every line: it must be a valid host name (`normalize_domain` returns a value), sane length, no control characters; drop bad lines
- [x] Sanity check: if the feed is empty or much smaller than the previous run, ignore it and keep the old data
- [x] Verify checksums where the source provides them (Phishing.Database publishes them on GitHub)
- [x] Parameterized SQL only
- [x] Do not update more often than every 6-12 hours (be gentle with the free host) (12-hour rule; `--force` is for manual runs only)
- [x] Never log feed URLs as clickable links (the update job prints counts only; `try_filter` prints domains defanged)
- [ ] (09.12: not done, optional; no false positive seen in Stage 6) Optional later: very popular domains (e.g. from the Tranco top list) never count as a hit (the email goes to the agents), to protect against feed mistakes

## 6. Final checklist (project level)

- [ ] All stage tests pass (09.12: 179 pass; Stage 5 end-to-end test still waits for Daniel's Parser)
- [x] Filter never classifies anything as Legitimate
- [ ] Short path is documented for the supervisor and added to the change table in the initiation document
- [x] Stage 6 results are recorded (Stage 7 measurement removed 09.12)
- [ ] Report states clearly that the lists are an external source and what our contribution is (pipeline, hit rules, security, Stage 6 tests), and that the Filter checks the sender domain only
