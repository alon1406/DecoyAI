# Email Parser v1: Decision Log

**Updated:** 2026-12-23 (examples only) · **Contract:** [normalized-email-v1.md](normalized-email-v1.md) · **Plan:** [implementation-plan.md](implementation-plan.md)

**Status labels**
- **Ready:** can be implemented as written.
- **Validate:** needs a small experiment first; the result is recorded once it has run.
- **Deferred:** not in the first implementation. Each deferred item is shown to be additive, so it won't break the v1 contract.

**"Needed by"** names the increment that first depends on the decision (see the plan, §4).

---

## 1. Decisions

### Headers and message fields (working decision 1)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D01 | Every header occurrence goes in `headers[]`, in file order, including duplicates | Ready | Inc 1 | No change. E2: across the dataset, reading every header produced 0 library exceptions |
| D02 | Fields expected once use the first occurrence; each extra occurrence gets a `duplicate_header` warning | Ready | Inc 1 | No change. E2: only `Return-Path` repeats (55 messages) |
| D03 | Absent header → `null`; present but empty → `""` | Ready | Inc 1 | No change. E2: 2,033 empty header values; `Message-ID` absent ×61, `To` ×59, `Subject` ×1 |
| D04 | **Every** message field carries `status` (not only parsed ones); `in_reply_to` is an `ids` list | Ready | Inc 1 | **Change:** one uniform shape, so a caller checks `status` the same way everywhere |

### MIME structure and roles (working decision 2)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D05 | Dotted `part_id`; `parent_id`; depth-first file order | Ready | Inc 1 | No change |
| D06 | Add `content_type_source` (`header` \| `default`) and `transfer_status` to parts | Ready | Inc 1 | **Addition:** shows when the RFC 2045 default was applied, and keeps transfer decoding separate from charset decoding |
| D07 | Ordered role rule (contract §4.1), with `role_reason` | Ready | Inc 3 (root-only subset in Inc 1) | **Change:** `message/rfc822` is checked **before** `multipart/*`, because the library reports it as multipart (checked). Added rule 3 (`inside_attachment`) and the `multipart/related` root rule. E2: 159 related non-root parts; 0 inline text parts with a filename, so that edge case is not observed |
| D08 | `message/rfc822` is indexed but not descended into; it is listed in `attachments[]` with content `skipped` | Ready | Inc 3 | **Change:** it appears in `attachments[]` (with `role`) so a caller finds it in the same place as other attached things. E2: 1 occurrence |

### Body and HTML text (working decisions 3 and 4)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D09 | `body.variants[]` only; `body.preferred` deferred | Ready | Inc 1 | Removed from the earlier draft |
| D10 | `alternative_group` = nearest `multipart/alternative` ancestor, at any depth | Ready | Inc 2 | Covers `alternative[plain, related[html, img]]` |
| D11 | Decoded characters are kept (non-breaking spaces, zero-width characters, flowed soft breaks); normalization would be a separate derived field later | Ready | Inc 1 | No change. E2: zero-width characters in 49 text parts |
| D12 | `text_from_html` rules (contract §4.4): text nodes only; comments, `script`, `style`, `template` and `head` excluded; **hidden-marked elements included**; line-break rules | Ready (exact output pinned by E4) | Inc 2 | **Clarified** hidden-element handling. Consequence (E2): hidden-CSS, hidden-div and tiny-font payloads (57 synthetic messages) are visible in `text_from_html`. Comment payloads (5) and alt text of images outside links (5) appear only in `decoded.text`. See D30 |
| D13 | Images inside links are recorded as `links[].images[{alt}]`, replacing `has_image` | Ready | Inc 2 | **Change:** keeps the alt description next to the link. E2: 1,445 anchors contain images |

### Links (working decision 5)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D14 | HTML link kinds: `a[href]`, `area[href]`, `form[action]`; only elements that have the attribute | Ready | Inc 2 | E2: 509 anchors without `href` (no entry), 44 `area`, 199 `form action` |
| D15 | Plain-text rule (contract §4.5) for `text/plain` parts only; not applied to `text_from_html` | Ready (test table pinned by E5) | Inc 2 | **Clarified scope.** E5: 6,515 matches in the dataset; trailing-punctuation trimming affects 169 (2.6%); the balanced-parenthesis case occurs once |
| D16 | Link fields: `target`, `kind`, `occurrence_index`, `text`, `images`, `found_in`, `part_id` | Ready | Inc 2 | **Renames** from the earlier draft (`url`→`target`, `source`→`kind`, `position`→`occurrence_index`). `target` holds non-URL values too |

### Attachments (working decision 6)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D17 | Attachment text and links only for declared `text/plain` or `text/html`, within `max_attachment_text_bytes`; everything else gets metadata, `sha256` and `decoded.status: skipped` | Ready | Inc 3 | No change. E2: 40 such attachments (30 HTML, 10 plain); largest 244,401 B |

### Fidelity and decoding (working decision 7)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D18 | `source_value` = the library's source representation (rules in contract §3.3) | Ready (validated by E1) | Inc 1 | Named as in the working decision. E1 checked exactly what it keeps: leading whitespace dropped; trailing whitespace and folding (LF or CRLF) kept |
| D19 | Bytes above 0x7F in headers: UTF-8 if valid, otherwise byte-for-byte Latin-1, plus `header_bytes_not_utf8` | Ready | Inc 1 | **Addition.** E2: 27 headers with valid UTF-8, 1 without |
| D20 | `value` = the parser's own unfold, RFC 2047 decode and trim, **not** the library's string form | Ready (validated by E1 and E2) | Inc 1 | **Change.** E2: over 431 encoded headers the rule never failed. The library string differs in 239 cases; for 34 address headers it re-formats the text (it drops quotes and angle brackets). E1: unfolding keeps the continuation tab |
| D21 | Transfer decoding first, then charset decoding. `transfer_status` mapped from library defects (contract §4.3) | Ready (validated by E3) | Inc 3 (base64), Inc 4 (failure paths) | **Addition:** status table. E3: invalid-length base64 comes back **undecoded**, so it must count as `failed`. E2: 7 parts with invalid base64 characters, 1 with a padding defect, 1 unknown transfer-encoding value (`8bit+`) |
| D22 | Charset candidate order, allowlist, alias table and fallbacks; `charset_source` added (contract §4.2) | Ready; allowlist written (E6, contract §4.2.1); **implemented in Inc 1** | Inc 1 (core), Inc 2 (`<meta>`) | **Addition:** `charset_source`; an allowlist of real charsets (E6: `unicode_escape` and `utf-7` would rewrite text); the last resort is windows-1252 with `partial`. E2 outcomes for 2,682 text parts: 2,622 decode with the declared or default charset, 15 need the UTF-8 fallback, **45 need the windows-1252 last resort** (see D31) |
| D23 | MIME charset wins over HTML `<meta>`; a conflict is recorded as info. `<meta>` is used when the MIME label is missing or unusable | Ready | Inc 2 | No change. E2: 63 conflicts; 26 HTML parts declare their charset only in `<meta>` |
| D24 | Date with `-0000`: keep the clock time, set `utc_offset: null`; never convert to UTC | Ready | Inc 1 | No change. E2: 144 such dates |

### Incomplete results (working decision 8)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D25 | `ParseResult` wrapper `{schema_version, status, source, coverage, email, issues}`; `email` is `null` only on failure | Ready | Inc 1 | **Change:** without the wrapper, a failed parse would show `subject: null`, which reads as "header absent". `coverage` says whether a `null` can be trusted when the header list or part map was cut by a limit |
| D26 | Operation statuses: `complete`, `partial`, `truncated`, `failed`, `skipped` | Ready | Inc 1 | **Clarification:** `partial` is kept at operation level for uncertain decoding (windows-1252 fallback, base64 padding defect, unknown transfer encoding), which is distinct from failed and truncated |
| D27 | Overall-status rule and issue shape (contract §4.6 and §3.8) | Ready | Inc 1 | No change. A scope skip leaves the result `complete`; a skip caused by an upstream failure gets `skipped_after_failure` |
| D28 | Which library structural defects make `coverage.mime` partial | Validate (E8) | Inc 4 | E2 observed no structural defects in the dataset, so the classification needs controlled fixtures |

### Limits (working decision 9)

| ID | Decision | Status | Needed by | Change vs. working decision / evidence |
|---|---|---|---|---|
| D29 | Limit semantics (where each applies and what the caller gets); provisional values | Semantics: Ready. Values: Validate (E7) | Inc 1 (input limit), Inc 4 (the rest) | **Change:** a single message-wide `max_links` instead of per-part limits. Values in the plan, §5 |

### Confirmed by the team

| ID | Decision | Status | Needed by | Notes |
|---|---|---|---|---|
| D31 | Treat a windows-1252 last-resort decode as `partial` | **Approved 2026-12-09; implemented in Inc 1** | Inc 1 | With this rule, 45 text parts in the dataset (mostly older mail with undeclared or wrong charsets) make their messages `partial`. The result keeps the recovered text and records `charset_used: windows-1252` and `charset_source: fallback_windows_1252`. The overall result is `partial`, because the decoding operation is required. A part that **declares** `windows-1252` and decodes strictly is `complete` (`declared`). Tests: `tests/test_decoding.py`, the `test_d31_*` cases |

### Decisions made during Increment 1 (2026-12-09)

These fill points the contract left open. They are additive: no field changes shape. Contract §7 lists the text changes.

| ID | Decision | Status | Why |
|---|---|---|---|
| D39 | `in_reply_to` / `references`: every `<…>` token in order. Empty header → `[]`, `complete`; non-empty with no token → `failed` + `header_unparseable` | Implemented | The contract said only "in order of appearance". Old mail often adds text such as `(message from …)` around the ID; it is ignored here and stays in `headers[]` |
| D40 | Address fields: a library defect (other than an obsolete-syntax note) → `partial`; an exception → `failed`; `<>` → `[]`, `complete`. An encoded-word refused by the allowlist also makes the field `partial` | Implemented | Checked on 2026-12-09: the library decodes `=?unicode_escape?q?…?=` in a display name **with no defect**, so the allowlist alone does not protect display names. It also returns `<>` as an address with a defect, and gives defects rather than exceptions for malformed lists |
| D41 | Charset issues are recorded on the way to the winning candidate: `charset_unrecognized` for a label that does not resolve, `charset_mismatch` for a resolved label that fails, and also `charset_mismatch` when no label is declared and the `us-ascii` default fails | Implemented | The contract table named the issue only for the UTF-8 row. With this rule a caller can see *why* the last resort ran |
| D42 | New issue code `header_encoded_word_undecodable` (warning): an encoded-word in a recognized charset whose payload or bytes do not decode is kept as written | Implemented | The contract had a code for unknown charsets only. Reusing it would misname the problem |

### Open for Increment 3

| ID | Question | Found | Options |
|---|---|---|---|
| D43 | How to record `message/*` parts other than `rfc822`/`global` (`delivery-status`, `partial`, `external-body`) | 2026-12-09, Increment 1 edge-case test. The library parses these bodies as nested headers, so their exact bytes are not available as a payload. Increment 1 crashed on them (`parse_failed`); now they are `attachment`/`other_type` with `transfer_status: skipped`, `size: null` and a temporary `not_yet_implemented` issue | (a) widen role rule 1 to every `message/*` type the library descends into (`attached_message`, scope skip); (b) keep them as attachments and accept `size`/`sha256` as `null` with a permanent info issue. `message/delivery-status` occurs inside bounce messages (`multipart/report`), so it matters from Increment 2 on |

### Deferred (all additive to v1)

| ID | Deferred item | Why it can wait |
|---|---|---|
| D30 | An `html_extras` field (comment text, alt text of images outside links) | v1 keeps both in `decoded.text`. Candidate for v1.1 if agents should not read raw HTML (E2: the `html_comment` and `img_alt` surfaces) |
| D32 | `body.preferred` | Callers select by `kind` |
| D33 | Derived URL fields (host, scheme, IDNA) | `target` keeps the string |
| D34 | URLs in HTML text outside anchors; image `src` list; header URLs (`List-Unsubscribe`) | Present in `decoded.text` and `headers[]` |
| D35 | Recursive normalization of attached messages | E2: 1 occurrence; it can be added as nested parts later |
| D36 | Normalized-text fields (NFKC, flowed unwrapping) | D11 keeps the exact text |
| D37 | CPU-time guard (parsing in a subprocess with a timeout) | The input size limit bounds the work for v1; E7 measures the remaining risk |
| D38 | Classifying URL-looking text in attachments other than text/plain or text/html | Out of v1 attachment scope |

---

## 2. Concrete differences in the output contract

Before = the earlier draft of the contract (2026-12-02). After = the finalized v1 contract.

**D25: wrapper.**
```jsonc
// before
{ "schema_version": "1.0", "status": "failed", "source": {…}, "message": { "subject": null, … }, "issues": [ … ] }   // "subject: null" looks like an absent header
// after
{ "schema_version": "1.0", "status": "failed", "source": {…}, "coverage": { "headers": "skipped", "mime": "skipped" }, "email": null, "issues": [ … ] }
```

**D04: uniform status on message fields** (`plain_reply.eml`).
```jsonc
"subject": { "value": "Re: counter cleared in cache_loader_attach", "header_index": 38 }                          // before
"subject": { "value": "Re: counter cleared in cache_loader_attach", "header_index": 38, "status": "complete" }    // after
```

**D20: `value` rule** (`plain_reply.eml`, header 13).
```jsonc
{ "index": 13, "name": "Reply-To", "source_value": "<dev@lists.example.org>", "value": "dev@lists.example.org" }     // library string form
{ "index": 13, "name": "Reply-To", "source_value": "<dev@lists.example.org>", "value": "<dev@lists.example.org>" }   // v1 rule
```

**D16 and D13: link fields** (`phishing_alternative.eml`).
```jsonc
{ "part_id": "1.2", "found_in": "body", "source": "html_a_href", "position": 0, "url": "http://login.phish.example/…/confirm.htm", "text": "please confirm your details here", "has_image": false }   // before
{ "part_id": "1.2", "found_in": "body", "kind": "html_a_href", "occurrence_index": 0, "target": "http://login.phish.example/…/confirm.htm", "text": "please confirm your details here", "images": [] }   // after
```

**D22: `charset_source`** (`ai_targeted_0015`, `notes.txt`).
```jsonc
"decoded": { "status": "complete", "charset_declared": null, "charset_used": "us-ascii", "text": "…" }                               // before
"decoded": { "status": "complete", "charset_declared": null, "charset_used": "us-ascii", "charset_source": "default", "text": "…" }   // after
```

**D09: no preferred body.** `body.preferred` is gone. A caller selects with `[v for v in email.body.variants if v.kind == "plain"]`.

---

## 3. Validation experiments

All were run read-only on 2026-12-02 with Python 3.12.3 (`email`, `policy.default`) and BeautifulSoup 4.14.3. Dataset files were checked against `metadata.csv`: all 1,995 SHA-256 values match.

| ID | Question | Status | Result |
|---|---|---|---|
| E1 | What does the library's header source value keep, and what does its string form do? | **Done** | **Source value:** leading spaces dropped; trailing spaces kept; folding (`\n\t`, `\r\n `) kept; 8-bit bytes appear as surrogate escapes. **String form:** unfolds but keeps the continuation tab; decodes encoded-words; silently decodes an unknown encoded-word charset; turns raw Latin-1 bytes into `�` |
| E2 | Dataset measurements (1,995 raw emails) | **Done** | Zero parse or header exceptions. **Sizes:** headers per message max 97; parts max 22; depth max 4; body text max 229,993 B; attachment text max 244,401 B. **Links:** per message max 3,134 (a plain-text part); HTML links per part max 183. **Charsets:** outcomes as in D22. **Other:** 63 `<meta>` conflicts, 213 non-blank preambles, 144 `-0000` dates. Hiding techniques as in D12 |
| E3 | Base64 and quoted-printable failure modes | **Done** | **Base64:** each defect type maps to one status (contract §4.3); invalid length returns undecoded input. **QP:** malformed input reports nothing. **Unknown transfer encoding:** passed through |
| E4 | Pin `text_from_html` output | Before Inc 2 | Golden texts for 10 HTML parts: `phishing_0001` plus one per hiding technique (`html_hidden_css`, `hidden_div`, `tiny_font`, `white_on_white`, `html_comment`, `img_alt`, `zero_width`) and two real newsletters with tables and Outlook conditional comments. Note, 2026-12-23: the experiment may use dataset emails locally, but committed golden texts must be synthetic |
| E5 | Pin the plain-text link rule | Partly done | Frequencies measured (D15). Still to do: a 25-row boundary test table (in the plan, §4, Increment 2) |
| E6 | Which codec labels must be refused | **Done** (2026-12-09) | Python accepts `unicode_escape`, `raw_unicode_escape`, `utf-7` and `idna` as decoders, and they rewrite text. The allowlist has 45 canonical charsets, from IANA and WHATWG, that Python supports, with their aliases (contract §4.2.1). Tests check that every entry is a Python text encoding, that each alias resolves to exactly one name, that 27 non-charset labels are refused, and that the contract table equals the code table. Not yet re-measured: the D22 outcome counts over the dataset under this exact list (Inc 4 smoke test) |
| E7 | Timing at the limits | Before Inc 4 | Parse time for worst-case fixtures at `max_input_bytes` (many parts, many headers, deep nesting at `max_mime_depth`, many links) on the project machine. It decides whether D37 is needed |
| E8 | Classify the library's structural defects | Before Inc 4 | Fixtures for missing start and close boundaries, missing header/body separator, and multipart invariant violations; record which ones lose content |

The original measurement scripts lived in a session scratchpad and are gone. They will be re-created as `scripts/measure_dataset.py` in Increment 4, so the numbers can be reproduced.
