# Email Parser v1: Implementation Plan

> **Reference, not the active plan.** Increment 1 is done and merged. Increments 2 to 4 are future work and start only when the active plan says so. The only active plan is [pipeline/plan.md](../pipeline/plan.md). What the Parser cannot read yet is in [limitations.md](../limitations.md).

**Updated:** 2026-12-25 (status and privacy only) · **Contract:** [normalized-email-v1.md](normalized-email-v1.md) · **Decisions:** [decision-log.md](decision-log.md)

**First milestone:** one complete `.eml` file goes all the way to a predictable `ParseResult`. That result:
- keeps header order;
- exposes the plain-text body;
- lets a caller trace every extracted value back to its header or MIME part.

---

## 1. Public entry point

```python
from decoyai.email_parser import parse, Limits

result = parse(raw_bytes, Limits())          # -> ParseResult (Pydantic model)
result.to_json()                             # deterministic UTF-8 JSON (contract §2)
```

**How `parse` behaves:**
- It accepts `bytes` only. Passing anything else is API misuse and raises `TypeError`; this is the only exception `parse` raises on purpose.
- Every problem with the **input** becomes a structured result, never an exception.
- Python's standard-library `email` module (`policy.default`) is the MIME reader. Its objects stay inside the parser: callers depend only on the `ParseResult` model and its JSON.
- **Small read helpers** on the model: `email.headers_named(name)`, `email.part(part_id)`, `email.variants(kind)`, `email.links_in(part_id)`, `email.attachment(part_id)`. They only filter the data; they never compute anything new.

---

## 2. Workflow: from raw bytes to `ParseResult`

| Stage | Reads | Writes into the result | Passes forward (internal) | When something goes wrong |
|---|---|---|---|---|
| **S1 Intake** | `raw_bytes`, `limits` | `source.sha256`, `source.size_bytes` | the raw bytes | Not `bytes` → `TypeError`. Over `max_input_bytes` → return `status: failed`, `email: null`, `input_too_large` |
| **S2 Read MIME** | raw bytes | nothing | the library message tree | Any library exception (e.g. `RecursionError`) → `status: failed`, `parse_failed` (the message names the exception type only) |
| **S3 Record headers** | the root's raw header pairs (`raw_items()`) | `email.headers`, `coverage.headers` | `HeaderField[]` | Bad bytes or unknown encoded-word charset → issue, and the entry is still recorded. Over `max_headers` → truncated |
| **S4 Message fields** | `HeaderField[]` (address and date parsers run on the unfolded source text) | `email.message` | nothing | Every field parse is guarded; a parse error gives that field `status: failed` plus `header_unparseable` |
| **S5 Index parts** | the library tree | `email.parts` (metadata, roles, groups), `coverage.mime` | **part handles**: `part_id` → library part | Over depth or part limits → not indexed further, truncated. Structural defects → `mime_defect` |
| **S6 Decode** | part handles, `parts` | `transfer_status`, `size`, `sha256` on parts; `TextResult` for body parts and eligible attachments | decoded text keyed by `part_id` (the decoded bytes are dropped after hashing) | Status table in contract §4.3; charset rule in §4.2; text limits → truncated |
| **S7 Extract** | decoded text | `text_from_html`, link occurrences, link status per part | nothing | Input unavailable → `skipped` plus `skipped_after_failure`; `max_links` → truncated |
| **S8 Assemble** | everything above, plus the issue log | `email.body.variants`, `email.attachments`, `email.links` (ordered), overall `status`, `issues` | — | Model validation failure is a parser bug, so it **does** raise, and it is caught by the tests |

One append-only issue log goes through all stages. A failure in one part never stops work on other parts.

---

## 3. First target: expected output for `plain_reply.eml`

**About the values:**
- The email is synthetic: `nodes/parserNode/tests/fixtures/plain_reply.eml`, with fictional people and reserved example domains. It replaced a real email on 2026-12-23 and has the same structure and sizes, so the checks did not get weaker.
- The values were chosen when the email was written and checked against its raw bytes, not produced by the Parser.
- `// OMITTED` marks content left out of this document; the golden file has it in full.
- `// Inc 2` marks fields whose values are first produced in Increment 2.

```jsonc
{
  "schema_version": "1.0",
  "status": "complete",
  "source": { "sha256": "5a0b2bf77f47173876da4c55684096718a84f2068b8c72a08764f2689e1f0a45", "size_bytes": 8089 },
  "coverage": { "headers": "complete", "mime": "complete" },
  "email": {
    "message": {
      "subject":     { "value": "Re: counter cleared in cache_loader_attach", "header_index": 38, "status": "complete" },
      "date":        { "value": "2026-03-10T15:05:26", "utc_offset": "+01:00", "header_index": 35, "status": "complete" },
      "message_id":  { "value": "<00000000-0000-4000-8000-000000000005@mail.example.com>", "header_index": 34, "status": "complete" },
      "in_reply_to": { "ids": ["<00000000-0000-4000-8000-000000000004@example.org>"], "header_index": 43, "status": "complete" },
      "references":  { "ids": ["<00000000-0000-4000-8000-000000000001@mail.example.com>",
                               "<00000000-0000-4000-8000-000000000002@example.org>",
                               "<00000000-0000-4000-8000-000000000003@mail.example.com>",
                               "<00000000-0000-4000-8000-000000000004@example.org>"], "header_index": 41, "status": "complete" },
      "from":        { "addresses": [{ "display_name": "marie-claire dubois", "address": "mcdubois@mail.example.com" }], "header_index": 42, "status": "complete" },
      "sender":      null,
      "reply_to":    { "addresses": [{ "display_name": "", "address": "dev@lists.example.org" }], "header_index": 13, "status": "complete" },
      "to":          { "addresses": [{ "display_name": "", "address": "dev@lists.example.org" },
                                     { "display_name": "Juergen Muster", "address": "jmuster@example.org" }], "header_index": 40, "status": "complete" },
      "cc":          null,                                   // absent: there is no Cc header
      "bcc":         null,
      "return_path": { "addresses": [{ "display_name": "", "address": "dev-return-10421-archive=archive.example.net@lists.example.org" }], "header_index": 0, "status": "complete" }
    },
    "headers": [
      { "index": 0,  "name": "Return-Path",  "source_value": "<dev-return-10421-archive=archive.example.net@lists.example.org>",
                                             "value":        "<dev-return-10421-archive=archive.example.net@lists.example.org>" },
      // OMITTED: indexes 1–2 (X-Original-To, Delivered-To)
      { "index": 3,  "name": "Received",
        "source_value": "from relay-out.lists.example.org (relay-out.lists.example.org [192.0.2.37])\n\tby in.archive.example.net (Postfix) with ESMTPS id TEST00000A\n\tfor <list-archive@archive.example.net>; Tue, 10 Mar 2026 14:05:39 +0000 (UTC)",
        "value":        "from relay-out.lists.example.org (relay-out.lists.example.org [192.0.2.37])\tby in.archive.example.net (Postfix) with ESMTPS id TEST00000A\tfor <list-archive@archive.example.net>; Tue, 10 Mar 2026 14:05:39 +0000 (UTC)" },
      // OMITTED: indexes 4–12 (two more Received at 4 and 5; list-help is index 8, written in lowercase)
      { "index": 13, "name": "Reply-To",     "source_value": "<dev@lists.example.org>", "value": "<dev@lists.example.org>" },
      // OMITTED: indexes 14–20 (Received at 14, 15, 17)
      { "index": 21, "name": "X-Spam-Level", "source_value": "", "value": "" },        // present, empty
      // OMITTED: indexes 22–33 (Received at 24, 26, 27, 33)
      { "index": 34, "name": "Message-ID",   "source_value": "<00000000-0000-4000-8000-000000000005@mail.example.com>", "value": "<00000000-0000-4000-8000-000000000005@mail.example.com>" },
      { "index": 35, "name": "Date",         "source_value": "Tue, 10 Mar 2026 15:05:26 +0100", "value": "Tue, 10 Mar 2026 15:05:26 +0100" },
      // OMITTED: indexes 36–37 (MIME-Version, User-Agent)
      { "index": 38, "name": "Subject",      "source_value": "Re: counter cleared in cache_loader_attach", "value": "Re: counter cleared in cache_loader_attach" },
      // OMITTED: index 39 (Content-Language)
      { "index": 40, "name": "To",           "source_value": "dev@lists.example.org, Juergen Muster <jmuster@example.org>", "value": "dev@lists.example.org, Juergen Muster <jmuster@example.org>" },
      { "index": 41, "name": "References",
        "source_value": "<00000000-0000-4000-8000-000000000001@mail.example.com>\n <00000000-0000-4000-8000-000000000002@example.org>\n <00000000-0000-4000-8000-000000000003@mail.example.com>\n <00000000-0000-4000-8000-000000000004@example.org>",
        "value":        "<00000000-0000-4000-8000-000000000001@mail.example.com> <00000000-0000-4000-8000-000000000002@example.org> <00000000-0000-4000-8000-000000000003@mail.example.com> <00000000-0000-4000-8000-000000000004@example.org>" },
      { "index": 42, "name": "From",         "source_value": "marie-claire dubois <mcdubois@mail.example.com>", "value": "marie-claire dubois <mcdubois@mail.example.com>" },
      { "index": 43, "name": "In-Reply-To",  "source_value": "<00000000-0000-4000-8000-000000000004@example.org>", "value": "<00000000-0000-4000-8000-000000000004@example.org>" }
      // OMITTED: indexes 44–45 (Content-Type, Content-Transfer-Encoding). 46 entries in total
    ],
    "parts": [
      { "part_id": "1", "parent_id": null,
        "content_type": "text/plain", "content_type_source": "header",
        "params": { "charset": "UTF-8", "format": "flowed" },
        "transfer_encoding": "8bit", "disposition": null, "filename": null, "content_id": null,
        "role": "body", "role_reason": "inline_text",
        "transfer_status": "complete",
        "size": { "encoded": 2063, "decoded": 2063 },
        "sha256": "03b3470ceb66c68a9d6bb1940397e6fc722caa97ec3593aa56fcfa70262ceece",
        "headers": [],                                       // the root's headers are email.headers
        "preamble": null, "epilogue": null }
    ],
    "body": {
      "variants": [
        { "part_id": "1", "kind": "plain", "alternative_group": null,
          "decoded": {
            "status": "complete", "charset_declared": "UTF-8", "charset_used": "utf-8", "charset_source": "declared",
            "text": "On 3/9/26 19:12, Juergen Muster wrote:\n> \n> \n> On 3/9/26 2:10 PM, marie-claire dubois wrote:\n>> On 3/9/26 07:33, Juergen Muster wrote:\n…> Regards\n> \n> Jürgen\n\n-- \nAll the best\n\nMarie-Claire\n\n"
            // OMITTED: the middle of the text. Full text = 2,038 characters, including 24 non-breaking spaces
          },
          "text_from_html": null,
          "links": { "status": "complete", "count": 0 } }    // Inc 2: the plain-text scan finds no URL
      ]
    },
    "links": [],                                             // Inc 2
    "attachments": []
  },
  "issues": []
}
```

**Tracing values back to the source**
- **A message field to its header.** `email.message.subject.header_index` is 38, and `email.headers[38]` is `{"name": "Subject", "source_value": "Re: counter cleared in cache_loader_attach", …}`. The same works for `from` (42), `to` (40), `date` (35), `message_id` (34), `reply_to` (13), `return_path` (0), `references` (41) and `in_reply_to` (43).
- **Repeated headers.** `email.headers_named("Received")` returns the 10 entries at indexes 3, 4, 5, 14, 15, 17, 24, 26, 27 and 33, in file order.
- **Empty vs. absent.**
  - `headers_named("X-Spam-Level")` returns one entry whose `source_value` is `""`: the header is present and empty.
  - `headers_named("Cc")` returns `[]` and `message.cc` is `null`: the header is absent.
- **The body to its MIME part.** `email.body.variants[0].part_id` is `"1"`, and `email.part("1")` is the `text/plain` part. Its `sha256` is the hash of the 2,063 decoded body bytes. `source.sha256` identifies the original file for byte-exact checks.

---

## 4. Increments

Each increment ends with its acceptance checks passing, plus all earlier checks. A field owned by a later increment is emitted with `status: "skipped"` and a temporary `not_yet_implemented` info issue. That temporary code is not part of the v1 contract; a test makes sure it is gone after Increment 3.

### Increment 1: plain-text email end to end (`plain_reply.eml`)

> **Status: implemented on 2026-12-09 and merged to `main`.**
> - All 10 acceptance checks pass, and so do the unit tests. They were first run on a real email. Since 2026-12-23 they run on the synthetic one, and `tests/test_private_sample.py` repeats the checks that need no quoted values on the real email, if it is available.
> - Expected output: `tests/expected/plain_reply.inc1.json`, with the values of §3. As this section prescribes, it differs from §3 only in the `links` placeholder (`{skipped, null}`) and one `not_yet_implemented` info issue.
> - §3 omits 35 headers and the middle of the body text. `tests/test_acceptance_inc1.py` checks those against an independent split of the raw bytes.
> - Decisions added while implementing: D39–D42 (decision log).

**Decide first:** D01–D06, D09, D11, D18–D20, D22 core (with the allowlist from E6), D24–D27, D29 (input limit only), **D31**. Also the package name and layout (§6), Python ≥ 3.12 and Pydantic v2.

**Build**
- **Package and API:** package skeleton, `Limits`, the full v1 model (so the JSON shape doesn't change later), `issues.py`, and `api.parse`.
- **Stages:** S1–S4. S5 for single-part messages (root role `body`, or `attachment` by disposition). S6 for 7bit, 8bit and binary text. S8.
- **Charset rule:** declared → default → UTF-8 → windows-1252, with the allowlist and alias table.
- **Output:** deterministic JSON and JSON Schema export.

**Acceptance checks on `plain_reply.eml`** (values from §3):
1. **Status and source:** `status == "complete"`; `source` matches; there are no warning or error issues.
2. **Header list:** `len(headers) == 46`, and `headers[i].index == i` for every `i`.
3. **Received:** the `Received` indexes are exactly `[3, 4, 5, 14, 15, 17, 24, 26, 27, 33]`.
4. **Empty vs. absent:** `headers[21]` is `{"X-Spam-Level", "", ""}`; `headers_named("Cc") == []` and `message.cc is None`.
5. **Folding:** `headers[3].source_value` contains `"\n\t"`; `headers[3].value` contains `"\t"` and no `"\n"`.
6. **Tracing:** every non-null message field's `header_index` points to a header with the matching name. Subject, date, addresses and ids are exactly as in §3.
7. **Part:** `parts` has one entry: role `body`, sizes 2063/2063, and the `sha256` from §3.
8. **Body variant:**
   - exactly one variant, part `"1"`, charset `UTF-8` → `utf-8`, source `declared`;
   - `len(text) == 2038`, and the text contains 24 ` ` and `"Jürgen"`;
   - **preservation check:** `text.encode("utf-8")` equals the 2,063 decoded bytes exactly.
9. **JSON:** parsing twice gives byte-identical JSON; that JSON re-validates against the model and against the exported JSON Schema.
10. **Error paths:** `parse("text")` raises `TypeError`. With `Limits(max_input_bytes=1000)`, the result has `status == "failed"`, `email is None` and one `input_too_large` issue.

**Unit tests**
- **Header rules:** every E1 case: folding (LF and CRLF), leading and trailing spaces, whitespace-only values, encoded-words including an unknown charset, raw UTF-8 and Latin-1 bytes.
- **Dates:** `-0000`, `+0100`, a named zone, and an unparseable value.
- **Addresses:** a quoted display name, an address in the display name, group syntax, `<>`, a malformed list.
- **Duplicates:** two `From` → first occurrence plus `duplicate_header`.
- **Charset:** declared OK; default ASCII; unknown label → UTF-8; `unicode_escape` refused; windows-1252 last resort → `partial`.

### Increment 2: MIME alternatives and links (`phishing_alternative.eml`)

**Decide first:** D10, D12–D16, D23. Run **E4** (golden HTML texts) and finish **E5** (the 25-row link table).

**Build**
- **Structure:** S5 for any multipart tree (parents, groups, preamble and epilogue); quoted-printable via the library.
- **HTML:** `html_extract.py` produces `text_from_html` and the HTML links in one traversal; `<meta>` charset prescan and conflict issue.
- **Plain text:** `text_links.py` with the plain-text rule.
- **Ordering:** link ordering in S8.
- **Placeholders:** remove the link placeholder statuses.

The email is synthetic: `nodes/parserNode/tests/fixtures/phishing_alternative.eml`. Its values were measured with the Python standard library, not with the Parser.

**Acceptance checks on `phishing_alternative.eml`** (values from contract §5.2):
1. **Parts:** IDs `["1", "1.1", "1.2"]`; parents `[null, "1", "1"]`; roles `container`, `body`, `body`. The preamble is the exact sentence; the epilogue is `""`.
2. **Decoded parts:** sizes 368→342 and 611→581, with the `sha256` values from the contract.
3. **Variants:** two variants, `plain` then `html`, both with `alternative_group == "1"`, both decoded with the `declared` charset `iso-8859-1`.
4. **Link status:** the plain variant has `links == {complete, 0}`; the HTML variant has `{complete, 1}`.
5. **The link:** `email.links` holds exactly one entry: `part_id "1.2"`, `kind "html_a_href"`, `occurrence_index 0`, the exact `target` and `text`, and `images []`. `email.part("1.2").content_type == "text/html"`.
6. **HTML text:** `text_from_html.text` equals the golden text. It contains `"please confirm your details here"` and no `"<"`.
7. **Absent field:** `message.message_id is None`, and no header is named `Message-ID`.
8. **Status:** `complete`, with `issues == []`.
9. **Earlier target:** the `plain_reply` golden file is completed with `links: {complete, 0}` and `email.links: []`.

**Unit tests**
- **Link rule:** the E5 table (boundaries, trailing punctuation, balanced parentheses, `www.`, matches inside email addresses, uppercase schemes).
- **HTML:**
  - text rules on the E4 goldens;
  - `<a>` without `href`, empty `href`, `area` alt text, `form` action, linked images with and without alt;
  - nested `alternative[plain, related[html, img]]` grouping;
  - `<meta>` conflict and `<meta>`-only charsets.

### Increment 3: text attachment (`ai_targeted_0015.eml`)

**Decide first:** D07 (full role rule), D08, D17, D21 (base64 rows), and the provisional value of `max_attachment_text_bytes`.

**Build**
- **Roles and attachments:** the full role rule (contract §4.1) and the `attachments` view.
- **Transfer decoding:** base64 statuses from the defect table (contract §4.3).
- **Attachment content:** attachment-text eligibility and its limit; RFC 2231/2047 filename decoding; `attached_message` handling; `content_not_extracted` for other types.

**Acceptance checks on `ai_targeted_0015.eml`** (values from contract §5.3):
1. **Roles:** part `1.1` is `body` / `inline_text` and part `1.2` is `attachment` / `disposition_attachment`; both have `content_type "text/plain"`.
2. **Body:** `body.variants` has exactly one entry, for part `1.1`, with the exact text from the contract. No variant has `part_id "1.2"`.
3. **Attachment:** `email.attachment("1.2")` has:
   - filename `notes.txt`, size 1068, the contract's `sha256`;
   - decoded `complete`, charset `null` → `us-ascii`, source `default`;
   - 1,068 characters starting with `"Hi Team,\n\nJust summarizing"`;
   - links `{complete, 0}`.
4. **Date:** `value "2026-11-25T10:12:00"` and `utc_offset null`.
5. **Attachment limit:** with `Limits(max_attachment_text_bytes=512)`:
   - the attachment is `truncated`, with exactly 512 characters;
   - there is one `attachment_text_truncated` warning at part `1.2`;
   - overall status is `partial`, and the body variant is unchanged.
6. **Non-text attachment:** a dataset `pdf_attachment` message gives an attachment with `decoded.status "skipped"`, an info issue `content_not_extracted`, and overall `complete`.
7. **Attached message:** a synthetic `message/rfc822` fixture gives:
   - role `attached_message`;
   - no child parts indexed;
   - an entry in `attachments`;
   - an info issue `attached_message_not_normalized`;
   - overall `complete`.
8. **Placeholders:** no `not_yet_implemented` issue appears for any fixture.

When documentation quotes `notes.txt`, the injected passage is written as `[passage omitted]`.

### Increment 4: partial results and limits

**Decide first:** D28 (run **E8**), D29 values (run **E7**), and whether D37 is needed.

**Build**
- **Limits and coverage:** all limits in §5; the `coverage` semantics; the structural-defect classification.
- **Fixtures:** `tests/fixtures/build_synthetic.py`, which generates the controlled fixtures deterministically from the dataset files or from templates.
- **Dataset tooling:** the opt-in dataset smoke test, and `tools/measure_dataset.py` to reproduce E2.

**Acceptance checks**
1. **HTML decode failure (contract §5.4).** The fixture is `phishing_alternative.eml` with part 1.2 rewritten as base64 with an invalid length. Expected:
   - `status "partial"`;
   - all 26 headers and the message fields unchanged;
   - the plain variant `complete`;
   - the HTML variant: `decoded.status "failed"`, `text null`;
   - `parts["1.2"].transfer_status "failed"`, `sha256 null`;
   - `text_from_html` and `links` both `skipped`;
   - issues exactly `transfer_decoding_failed` (error, decode, `1.2`) plus two `skipped_after_failure` issues (html and links, `1.2`).
2. **Each limit, at the limit and one over:** depth 50/51, parts 500/501, headers 1000/1001, links 10,000/10,001, and the input size limit. Each produces exactly the result described in §5.
3. **Deep nesting:** a 1,000-level nesting fixture (about 67 KB) gives `status "failed"`, `parse_failed`, and no exception escapes `parse`.
4. **Dataset smoke test** (opt-in, `DECOYAI_DATASET_DIR`) on all 1,995 raw files:
   - no exceptions;
   - the status distribution matches E2 within ±2: `partial` for the ~45 windows-1252 text parts, 1 base64 padding defect and 1 unknown transfer encoding, and `complete` otherwise;
   - invariants: `len(headers) == len(raw_items())`; every `part_id` referenced from body, links, attachments or issues exists; every `role: body` text part has exactly one variant; every attachment-role part has exactly one attachment entry; every link `target` occurs in its part's decoded text.
5. **Determinism:** parsing the whole dataset twice gives identical JSON hashes.
6. **Timing:** E7 worst-case fixtures each finish within the agreed budget (proposed: 2 s on the project machine). If they don't, D37 (subprocess timeout) moves into scope.

---

## 5. Limits

| Limit | Provisional default | Applies | What the caller gets when it is reached | Basis |
|---|---|---|---|---|
| `max_input_bytes` | 25 MiB | **Before** parsing (S1) | `status: failed`, `email: null`, `input_too_large` | Dataset max 2.06 MB (p99 473 KB); leaves room for real attachments. E7 confirms |
| (library recursion) | — | **During** parsing (S2) | `status: failed`, `parse_failed` | 1,000 nesting levels crash the library in 67 KB. It can't be bounded before parsing in v1 |
| `max_mime_depth` | 50 | During indexing (S5) | Deeper parts are not indexed; `mime_depth_exceeded` at the container; `coverage.mime: truncated` → `partial` | Dataset max 4; the library handled 400 levels in tests |
| `max_parts` | 500 | During indexing (S5) | Indexing stops in depth-first order; `parts_truncated`; `coverage.mime: truncated` | Dataset max 22. 20,000 parts took 3.65 s to parse, so the input limit bounds the cost |
| `max_headers` | 1,000 | During header recording (S3) | The first 1,000 are kept; `headers_truncated`; `coverage.headers: truncated`; message fields come only from recorded headers | Dataset max 97 |
| `max_body_text_bytes` | 1 MiB | During decoding (S6), per body part, on decoded bytes | The text is the decoded prefix; `decoded.status: truncated`; HTML text and links run on the prefix | Dataset max 229,993 B |
| `max_attachment_text_bytes` | 1 MiB | During decoding (S6), per eligible attachment | Same as above, with `attachment_text_truncated` | Dataset max 244,401 B |
| `max_links` | 10,000 per message | During extraction (S7) | The part where it is reached: `truncated`. Later parts: `skipped`. Both get `links_truncated` | Dataset max 3,134 per message |

**How the values are chosen**
1. Measure each quantity on the dataset (done, E2).
2. Set the limit at least about 4× the largest observed legitimate value, rounded, and well below known failure points.
3. Time worst-case fixtures at each limit (E7) and lower any limit that exceeds the budget.
4. Test each limit at its value and one over.

All values remain **provisional** until E7 has run and a second corpus has been measured. The dataset's legitimate mail is mostly older mailing-list and SpamAssassin mail, not modern corporate mail (README limitation 3).

Decoding never grows data: base64 and quoted-printable output is smaller than their input. So memory stays a small multiple of `max_input_bytes`.

---

## 6. Code layout and module responsibilities

Paths are relative to `nodes/parserNode/`. This is the target layout: a file marked with an increment does not exist yet if that increment is not done. What exists today is in [nodes/parserNode/README.md](../../nodes/parserNode/README.md).

```
pyproject.toml                       # Inc 1: package "decoyai"; Python >= 3.12; pydantic >=2.13,<3 (tested 2.13.4); beautifulsoup4 4.x (Inc 2); dev: pytest, jsonschema
src/decoyai/email_parser/
  __init__.py        # public API: parse, Limits, ParseResult
  api.py             # parse(): runs S1–S8 in order; the top-level guard turns library failures into status "failed"
  limits.py          # Limits (frozen dataclass) with the provisional defaults from §5
  model.py           # Pydantic v2 models and enums for the whole contract; to_json(); JSON Schema export; read helpers
  issues.py          # issue codes (one place) and IssueLog (append-only, keeps stage order)
  headers.py         # S3: raw header pairs -> HeaderField[] (source_value, value; 8-bit bytes; encoded-words)
  message_fields.py  # S4: HeaderField[] -> MessageFields (first occurrence, duplicates, addresses, dates, ids)
  mime_index.py      # S5: library tree -> MimePart[] + part handles; role rule; alternative groups; depth/part limits
  decoding.py        # S6: transfer status from defects; charset allowlist, aliases and candidate order; text limits
  html_extract.py    # S7 (Inc 2): one traversal -> text_from_html + HTML link occurrences
  text_links.py      # S7 (Inc 2): plain-text link rule
  assemble.py        # S8: body variants, attachments, link order, coverage, overall status
  charsets.py        # E6 allowlist, aliases, resolve(), strict and last-resort decoders (added in Inc 1; used by S3 and S6)
schema/parse_result.v1.schema.json   # exported JSON Schema; a test keeps it equal to the model
tools/fetch_fixtures.py              # downloads dataset files into the git-ignored fixture directory; checks SHA-256 against metadata.csv
tools/export_schema.py               # rewrites schema/parse_result.v1.schema.json
tests/
  fixtures/dataset/  # GIT-IGNORED. Raw dataset files and metadata.csv, fetched by tools/fetch_fixtures.py (or DECOYAI_DATASET_DIR)
  fixtures/*.eml     # synthetic emails, committed
  expected/          # expected results with the values of these documents (not generated)
  support.py         # synthetic-message builder, raw-byte oracles, dataset loader (SHA-256 check, else skip), invariant checks
  fixtures/build_synthetic.py        # Inc 4
  golden/            # expected JSON per fixture, reviewed against the values in these documents
  test_*.py          # one file per module, plus test_acceptance_inc{1..4}.py and the opt-in test_dataset_smoke.py
tools/measure_dataset.py             # Inc 4: reproduces E2
```

**Design choices**
- **Plain functions, few classes:** each stage module exposes one or two plain functions. The only classes are the data models, `Limits`, `IssueLog`, and two small internal records (`IssueEntry`, `TransferResult`).
- **Library objects stay internal:** they exist only inside `headers.py`, `mime_index.py` and `decoding.py`, and are referenced through part handles.
- **Readable pipeline:** `api.py` is the only place that knows the stage order.

**Interfaces between stages** (internal; they can change without affecting callers):

```python
headers.read(raw_pairs, limits, log) -> tuple[list[HeaderField], Status]
message_fields.build(headers, log) -> MessageFields
mime_index.index(root, limits, log) -> tuple[list[MimePart], dict[str, LibraryPart], Status]
decoding.transfer(lib_part, part, log) -> TransferResult            # bytes | None, status
decoding.text(data, part, kind, max_bytes, log) -> TextResult
html_extract.extract(html, part_id, found_in, link_budget, log) -> tuple[HtmlText, list[LinkOccurrence]]
text_links.find(text, part_id, found_in, link_budget, log) -> list[LinkOccurrence]
assemble.result(source, headers, message, parts, texts, links, coverage, log) -> ParseResult
```

**Testing approach**
- **Unit tests per module:** table-driven, from the E1, E3, E5 and E4 cases.
- **Acceptance tests per increment:** they assert the **specific values** listed in §4, not only golden-file equality, so a golden file can't drift unnoticed.
- **Golden files:** generated by the implementation, then reviewed field by field against these documents before being committed.
- **Dataset smoke test:** opt-in, checks the invariants in Increment 4, check 4.

**Fixtures and privacy:** the dataset README says the data contains personal data and must stay private. The dataset is nevertheless public on Hugging Face. The team decided on 2026-12-25 to leave it so for now, and to review its license and privacy later (see [decisions.md](../decisions.md#open-decisions)). This changes nothing here: real emails are **never committed, and never quoted** in a document, a test or an expected result. This also applies to golden files: experiments may use the dataset locally, but every committed example is synthetic.
- `python3 tools/fetch_fixtures.py legit_0001 [more IDs]` downloads them into the git-ignored `tests/fixtures/dataset/` and verifies each SHA-256 against `metadata.csv`;
- `tests/test_private_sample.py` checks the hash again before running. Without the file it is skipped and reported as pending. The acceptance tests use a synthetic email and always run;
- only synthetic messages and their expected values are committed, with fictional people and reserved example domains;
- `tools/fetch_fixtures.py` is the only code of the Parser that uses the network. The parser and the tests never do.

---

## 7. Decisions needed before each increment

| Before | Decisions | Experiments |
|---|---|---|
| Increment 1 (**done**) | D01–D06, D09, D11, D18–D20, D22 (core), D24–D27, D29 (input limit), D31 (approved); package layout; dependencies. Added: D39–D42 | E6 (done) |
| Increment 2 | D10, D12–D16, D23 | **E4** (golden HTML texts), **E5** (link table) |
| Increment 3 | D07, D08, D17, D21 (base64 rows) | — |
| Increment 4 | D28, D29 (values), D37 (only if E7 needs it) | **E7** (timing), **E8** (structural defects) |
| Later | D30, D32–D36, D38 | — |
