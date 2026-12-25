# NormalizedEmail v1: Output Contract

**Status:** v1 contract, in implementation (Increment 1 done) · **Updated:** 2026-12-23 (examples only)
**Companion documents:**
- [decision-log.md](decision-log.md): why each rule is what it is, and the evidence behind it.
- [implementation-plan.md](implementation-plan.md): how it gets built. It includes the `plain_reply.eml` target output.

This file replaces the earlier draft of the same name. §6 lists what changed from that draft; §7 lists what Increment 1 made precise.

---

## 0. Scope

`parse(raw_bytes, limits) -> ParseResult` takes the raw bytes of **one** RFC 5322 message and returns a structured representation of that message.

**How it works:**
- **Offline and deterministic:** the same bytes, limits and parser version always produce the same JSON.
- **Content is data:** message text, HTML, link targets and attachment content are stored and never acted on.

**Outside this component:**
- mailbox connectors and `.msg` files;
- classification and external verification;
- dataset labels and evaluation metadata.

An attached `message/rfc822` message is recorded as a MIME part; normalizing the message inside it is deferred.

---

## 1. Shape of the result

```jsonc
{
  "schema_version": "1.0",
  "status": "complete",                       // complete | partial | failed (overall, §4.6)
  "source":   { "sha256": "…", "size_bytes": 0 },
  "coverage": { "headers": "complete", "mime": "complete" },   // status of the two whole-message operations
  "email": {                                  // null only when status is "failed"
    "message":     { … },                     // common fields, each traced to a header
    "headers":     [ … ],                     // every header field, file order, repeats kept
    "parts":       [ … ],                     // MIME structure map, no content
    "body":        { "variants": [ … ] },     // decoded body text, one entry per body part
    "links":       [ … ],                     // one entry per link occurrence
    "attachments": [ … ]                      // attachment metadata (+ text for text/plain and text/html)
  },
  "issues": [ … ]                             // what did not go as expected, and where
}
```

**Why `email` is wrapped.** On a failed parse, `email` is `null`, so a caller can never mistake "the parser could not read this" for "the header is absent".

**Why `coverage`.** If the header list or the MIME map was cut by a limit, `coverage` says so. That tells the caller whether a `null` inside `email.message` can be read as "absent".

---

## 2. Conventions

**Identity**
- **Header index:** `headers[i].index == i`. It is the 0-based position of the header field in the message header block. Message fields point to it with `header_index`.
- **Part ID:** a dotted, 1-based path. `"1"` is the root, `"1.2"` is the root's second child, and `"1.2.1"` is that part's first child. Parts are listed depth-first in file order.
- **Part headers:** a child part's own header fields live in `parts[].headers`, numbered within that part. The root part's header fields are `email.headers`.

**Presence**
- Every key in this document is always present in the output.
- `null` means one of two things: the source element is absent, or the field does not apply to this object (for example `size` on a container part).
- `""` or `[]` means present but empty.
- A value that exists but could not be fully processed has a `status` other than `complete`, plus at least one issue.

**Origin of values.** Each field is one of:
- **copied:** taken from the bytes, with only the decoding needed to make it text;
- **derived:** computed by a rule in this document;
- **process fact:** describes the parsing itself.

**Ordering and determinism**
- Headers are in file order. Parts are depth-first in file order. Links are in part order, then `occurrence_index`. Issues are in the order the stages ran.
- The output contains no timestamps, random IDs, file names or labels.

**JSON encoding.** UTF-8. Non-ASCII characters are written as-is, not escaped. Keys appear in the order shown in this document.

**Status vocabulary.** Used by every operation:

| Status | Meaning |
|---|---|
| `complete` | The operation ran to the end. The result may legitimately be empty (for example 0 links). |
| `partial` | The operation ran, but part of the input could not be processed with certainty (for example a fallback charset). |
| `truncated` | The operation stopped at a limit. The result covers the input up to that limit. |
| `failed` | The operation produced no usable result. |
| `skipped` | The operation was not run: out of v1 scope, or its input failed upstream. |

---

## 3. Field reference

### 3.1 `ParseResult` (top level)

| Field | Type | Origin | Notes |
|---|---|---|---|
| `schema_version` | `"1.0"` | process fact | Semantic versioning of this contract |
| `status` | `complete` \| `partial` \| `failed` | process fact | Rule in §4.6 |
| `source.sha256` | hex string | derived | Hash of the exact input bytes. It is the join key for evaluation metadata, which stays outside this contract |
| `source.size_bytes` | integer | derived | |
| `coverage.headers` | status | process fact | `complete`, or `truncated` at `max_headers`. `skipped` when `status` is `failed` |
| `coverage.mime` | status | process fact | `complete`, `truncated` (depth or part limit), or `partial` (structural defect; §4.6). `skipped` when `status` is `failed` |
| `email` | object \| null | | `null` only when `status` is `failed` |
| `issues` | `Issue[]` | process fact | §3.8 |

### 3.2 `email.message`

Each field is `null` when its header is absent. A field expected once (all of the fields below) takes the **first** occurrence. Every further occurrence gets a `duplicate_header` warning with that occurrence's `header_index`.

| Field | Shape | Origin | Notes |
|---|---|---|---|
| `subject` | `{value, header_index, status}` | derived | `value` = that header's `value` (§3.3) |
| `date` | `{value, utc_offset, header_index, status}` | derived | `value` is the clock time as written, as `"YYYY-MM-DDTHH:MM:SS"`, never converted to UTC. `utc_offset` is `"+HH:MM"`, or `null` for `-0000` (zone unknown). If unparseable, `value` and `utc_offset` are `null` and `status` is `failed` |
| `message_id` | `{value, header_index, status}` | copied | Trimmed header text |
| `in_reply_to`, `references` | `{ids[], header_index, status}` | derived | Every `<…>` token, in order of appearance (D39). An empty header gives `[]`; a non-empty header with no token gives `status: failed` plus `header_unparseable`. Text around the tokens stays only in `email.headers` |
| `from`, `sender`, `reply_to`, `to`, `cc`, `bcc`, `return_path` | `{addresses[], header_index, status}` | derived | See address rules below |

**Address rules**
- An address is `{display_name, address}`; `display_name` is `""` when there is none.
- Addresses are parsed from the unfolded source text by the library's address parser, inside a guard.
- Group syntax is flattened into its members.
- `Return-Path: <>` gives `addresses: []` with `status: complete`.
- If the list can't be fully parsed, `status` is `partial` or `failed`; the original text stays in `email.headers` (D40):
  - the library reports a defect (other than an obsolete-syntax note): `partial` plus `header_unparseable` (warning);
  - the library raises an exception: `addresses: []`, `failed` plus `header_unparseable` (error).
- The library decodes encoded-words in display names itself, in any charset Python knows. So if the header contains an encoded-word that the `value` rule (§3.3) leaves as written, the field is `partial` plus `header_unparseable`: its display name may be wrong.

### 3.3 `email.headers[]` (same shape in `parts[].headers`)

| Field | Type | Origin | Notes |
|---|---|---|---|
| `index` | integer | process fact | Equals the array position |
| `name` | string | copied | As written, e.g. `list-help`. Match it case-insensitively |
| `source_value` | string | copied | The mail library's source representation (rules below) |
| `value` | string | derived | Rules below |

**`source_value` rules** (checked in decision-log experiment E1):
- It is the text after the first colon.
- Leading spaces and tabs are **removed**.
- Folding line breaks are **kept exactly** as in the file (LF or CRLF), together with their continuation whitespace.
- Trailing whitespace is kept. A field containing only spaces becomes `""`.
- Bytes above 0x7F are decoded as UTF-8 when valid. Otherwise they are mapped byte-for-byte (Latin-1), and a `header_bytes_not_utf8` issue is recorded.
- For byte-exact fidelity, the reference is the original EML, identified by `source.sha256`.

**`value` rules** (the parser's own rule, not the library's string form):
1. Unfold: remove each line break that is followed by a space or tab, keeping that space or tab.
2. Decode RFC 2047 encoded-words (`Q` and `B`). The charset goes through the allowlist (§4.2.1), after removing an RFC 2231 language suffix (`utf-8*en`). Whitespace between two adjacent decoded words is removed. A word is left as written, with an issue, when:
   - its charset is not recognized: `header_encoded_word_unknown_charset`;
   - its payload or its bytes cannot be decoded in a recognized charset: `header_encoded_word_undecodable` (D42).
   Each code is recorded at most once per header field.
3. Trim leading and trailing spaces and tabs.

For example, the first `Received` header of `plain_reply.eml`, folded with `\n\t`, keeps the tab: `…[192.0.2.37])\tby in.archive…`. `Reply-To: <dev@lists.example.org>` keeps its angle brackets.

### 3.4 `email.parts[]`

| Field | Type | Origin | Notes |
|---|---|---|---|
| `part_id`, `parent_id` | string, string \| null | process fact | |
| `content_type` | string | copied | Lowercase `type/subtype` |
| `content_type_source` | `header` \| `default` | process fact | `default` means the RFC 2045 default applied because the part has no valid `Content-Type` |
| `params` | object | copied | `Content-Type` parameters as declared |
| `transfer_encoding` | string \| null | copied | Lowercased. `null` means no header (equivalent to 7bit) |
| `disposition` | string \| null | copied | Lowercased |
| `filename` | string \| null | copied | From `Content-Disposition` `filename` or `Content-Type` `name`, with RFC 2231/2047 decoding |
| `content_id` | string \| null | copied | |
| `role`, `role_reason` | enum, string | derived | §4.1 |
| `transfer_status` | status \| null | process fact | Leaf parts only (§4.3). `null` for containers and attached messages |
| `size` | `{encoded, decoded}` \| null | derived | Bytes. `decoded` is `null` if transfer decoding failed |
| `sha256` | hex string \| null | derived | Hash of the decoded bytes. `null` if transfer decoding failed or the part is not a leaf |
| `headers` | `HeaderField[]` | copied | `[]` for the root (its headers are `email.headers`) |
| `preamble`, `epilogue` | string \| null | copied | Multipart parts only. Text before the first boundary and after the last |

### 3.5 `email.body.variants[]` and `TextResult`

There is one variant per part with `role: "body"`, in file order. A caller finds variants by `kind`. v1 does not choose a "preferred" body.

| Field | Type | Origin | Notes |
|---|---|---|---|
| `part_id` | string | copied ref | |
| `kind` | `plain` \| `html` | derived | From `content_type` |
| `alternative_group` | string \| null | derived | `part_id` of the nearest `multipart/alternative` ancestor, at any depth |
| `decoded` | `TextResult` | derived | |
| `text_from_html` | `{status, text}` \| null | derived | HTML variants only (§4.4); `null` for plain |
| `links` | `{status, count}` | process fact | `count` is `null` when `status` is `skipped` or `failed` |

**`TextResult`** = `{status, charset_declared, charset_used, charset_source, text}`:
- **`charset_declared`:** the MIME charset parameter as written, with quotes removed, or `null`.
- **`charset_used`:** the canonical lowercase name of the decoder that ran, or `null`.
- **`charset_source`:** where `charset_used` came from: `declared`, `html_meta`, `default`, `fallback_utf8`, `fallback_windows_1252`, or `null` when nothing was decoded (§4.2).
- **`text`:** the decoded text with every character kept, including non-breaking spaces, zero-width characters and flowed soft line breaks. It is `null` when `status` is `failed` or `skipped`. Any normalized text would be a separate, later derived field.

### 3.6 `email.links[]`

| Field | Type | Origin | Notes |
|---|---|---|---|
| `part_id` | string | copied ref | The part the link was found in |
| `found_in` | `body` \| `attachment` | derived | The source part's role |
| `kind` | `html_a_href` \| `html_area_href` \| `html_form_action` \| `plain_text` | process fact | How the link was found |
| `occurrence_index` | integer | process fact | 0-based, within the part, across all kinds |
| `target` | string | copied | The attribute value after HTML entity decoding, or the plain-text match after trailing-punctuation trimming. Kept as found even when it is not a valid URL |
| `text` | string \| null | derived | Anchor text (§4.4 whitespace rules, on one line). `area`: its `alt`. `form`: `null`. `plain_text`: `null` |
| `images` | `{alt}[]` | derived | The `<img>` elements inside the anchor, in order. `alt` is `null` when the attribute is absent |

Derived URL fields (host, scheme) are deferred.

### 3.7 `email.attachments[]`

There is one entry per part with `role` `attachment` or `attached_message`, in part order.

| Field | Type | Origin | Notes |
|---|---|---|---|
| `part_id`, `role` | string, enum | copied ref | |
| `filename`, `content_type`, `disposition` | as in `parts` | copied | Copies of the part's values; tests check that they match |
| `size_bytes`, `sha256` | integer \| null, hex \| null | derived | Of the decoded bytes |
| `decoded` | `TextResult` | derived | Content only for declared `text/plain` or `text/html` within `max_attachment_text_bytes`. Otherwise `status: "skipped"` plus an info issue |
| `text_from_html` | `{status, text}` \| null | derived | HTML attachments only |
| `links` | `{status, count}` | process fact | The entries themselves are in `email.links[]` with `found_in: "attachment"` |

### 3.8 `issues[]`

| Field | Type | Notes |
|---|---|---|
| `code` | string | Stable identifier (list below) |
| `severity` | `info` \| `warning` \| `error` | `error` = an operation failed. `warning` = partial, truncated, or a caveat on a complete result. `info` = a scope skip or a note |
| `step` | `input` \| `parse` \| `headers` \| `message` \| `parts` \| `decode` \| `html` \| `links` | Processing step |
| `part_id` | string \| null | Location |
| `header_index` | integer \| null | Location. For a part's own headers, used together with `part_id` |
| `message` | string | Human-readable. It may quote short declared values (for example a charset label), never body text |

**v1 issue codes**

| Step | Codes |
|---|---|
| `input` | `input_too_large` |
| `parse` | `parse_failed`, `mime_defect` |
| `headers` | `headers_truncated`, `header_bytes_not_utf8`, `header_encoded_word_unknown_charset`, `header_encoded_word_undecodable` |
| `message` | `duplicate_header`, `header_unparseable` |
| `parts` | `mime_depth_exceeded`, `parts_truncated`, `attached_message_not_normalized` |
| `decode` (transfer) | `transfer_decoding_failed`, `transfer_decoding_incomplete`, `transfer_decoding_irregular`, `transfer_encoding_unknown` |
| `decode` (charset) | `charset_unrecognized`, `charset_mismatch`, `charset_guessed`, `charset_conflict_html_meta` |
| `decode` (text) | `text_truncated`, `attachment_text_truncated`, `content_not_extracted` |
| `links` | `links_truncated` |
| any | `skipped_after_failure` |

---

## 4. Rules

### 4.1 Part roles (applied in order; the first rule that matches wins)

1. `message/rfc822` or `message/global` → `attached_message` (`message_rfc822`).
   - Its children are **not** indexed in v1; an `attached_message_not_normalized` issue (info) is recorded.
   - This rule must come before rule 2, because the mail library reports these parts as multipart.
2. `multipart/*` → `container` (`multipart`).
3. A part inside a container whose `Content-Disposition` is `attachment` → `attachment` (`inside_attachment`).
4. `Content-Disposition: attachment` → `attachment` (`disposition_attachment`).
5. A child of `multipart/related` other than its root → `inline_resource` (`related_resource`). The root is the child named by the `start` parameter, or else the first child.
6. `text/plain` or `text/html` → `body` (`inline_text`).
7. Anything else → `attachment` (`other_type`). This includes `text/calendar` without an attachment disposition, `text/x-amp-html`, the signature part of `multipart/signed`, and images placed in `multipart/mixed` without a disposition.

**How nesting affects the rule:**
- Containers never become body or attachment.
- Rule 3 passes an attachment disposition down to the container's children.
- Rule 5 depends only on the immediate parent.
- `alternative_group` is computed separately: it is the nearest `multipart/alternative` ancestor at any depth. So in `alternative[plain, related[html, img]]` both variants share one group, and the image is an `inline_resource`.

The content type is always recorded as declared; the role never changes it.

### 4.2 Character decoding (after transfer decoding)

1. **Resolve labels.** Trim the label, remove quotes and lowercase it. Map it through the alias table (for example `iso-8859-8-i` → `iso-8859-8`, `utf8` → `utf-8`). Accept the result only if it is in the **charset allowlist** (§4.2.1): real character sets only. Labels such as `unicode_escape`, `raw_unicode_escape`, `idna`, `utf-7` and other non-charset codecs are treated as unrecognized (decision log, E6). The same rule applies to the charsets of RFC 2047 encoded-words in headers (§3.3).
2. **Build the candidate order:**
   1. the resolved MIME label;
   2. for HTML only, a `<meta>` charset found in the first 1024 bytes;
   3. only if there is no MIME label and no usable `<meta>` label: `us-ascii` (RFC 2045 default);
   4. `utf-8`.
3. **Decode strictly with each candidate in turn.** The first success wins:

   | Winning candidate | `charset_source` | `TextResult.status` | Issue |
   |---|---|---|---|
   | MIME label | `declared` | `complete` | — |
   | `<meta>` label | `html_meta` | `complete` | — |
   | RFC 2045 default | `default` | `complete` | — |
   | UTF-8 | `fallback_utf8` | `complete` | Warning: `charset_unrecognized` if the MIME label was unknown, `charset_mismatch` if it was known but failed |

   **Issues on the way** (decision log D41). They are recorded whichever candidate finally wins, including the last resort:
   - a declared label that does not resolve: `charset_unrecognized`;
   - a declared label that resolves but fails: `charset_mismatch`;
   - no declared label, and the `us-ascii` default fails: `charset_mismatch`.
4. **If every candidate fails,** decode as windows-1252, mapping its five undefined bytes (0x81, 0x8D, 0x8F, 0x90, 0x9D) the same way Latin-1 does, so it never fails. Then `charset_source: fallback_windows_1252`, `status: partial`, and a `charset_guessed` warning (D31, approved 2026-12-09).
   - Because the text operation is `partial`, the overall result is `partial` too (§4.6).
   - A part that **declares** `windows-1252` and decodes strictly is `declared` and `complete`. If it contains one of the five undefined bytes, strict decoding fails, and so does UTF-8; the last resort then applies (`partial`, with `charset_mismatch` and `charset_guessed`).
5. **If the MIME label is usable and a `<meta>` label differs,** use the MIME label and record `charset_conflict_html_meta` (info).
6. **Size limit:** only the first `max_*_text_bytes` decoded bytes are charset-decoded. An incomplete multi-byte character at the cut is dropped. `status` is `truncated`, with a `text_truncated` or `attachment_text_truncated` issue.

### 4.2.1 Charset allowlist and aliases (decision log E6)

A label resolves only if, after trimming, removing quotes and lowercasing, it is a canonical name or one of its aliases below. The canonical name is what `charset_used` reports; the Python codec is what decodes. The table is the code's table (`charsets.py`); a test keeps them equal.

**How the list was chosen:**
- **Included:** character sets registered with IANA or defined by the WHATWG Encoding Standard that Python implements. Aliases come from the WHATWG and IANA label lists.
- **Superset decoders:** where WHATWG decodes a label with a superset, the same superset is used: `shift_jis` → `cp932`, `euc-kr` → `cp949`, `big5` → `big5hkscs`, and `gb2312` is an alias of `gbk`.
- **Kept strict, unlike WHATWG:** `us-ascii` and `iso-8859-1` are **not** folded into windows-1252. A failing `us-ascii` default is informative, and `phishing_alternative.eml` reports `iso-8859-1` (§5.2). Note that `iso-8859-1` defines all 256 bytes, so it never fails.
- **Refused** (not listed, so they resolve to nothing):
  - codecs that are not character sets or that rewrite text: `utf-7`, `unicode_escape`, `raw_unicode_escape`, `idna`, `punycode`, `rot13`, `base64`, `hex`, `zlib`, `quopri`, `uu`, `bz2`, `charmap`, `undefined`;
  - Windows-only codecs: `mbcs`, `oem`;
  - BOM-stripping variants: `utf-8-sig`;
  - encodings WHATWG maps to "replacement": `iso-2022-kr`, `iso-2022-cn`, `hz`;
  - placeholder labels such as `unknown-8bit`, `x-unknown`, `default`.

| Canonical name | Python codec | Aliases |
|---|---|---|
| `utf-8` | `utf_8` | `utf8`, `unicode-1-1-utf-8`, `unicode11utf8`, `unicode20utf8`, `x-unicode20utf8` |
| `utf-16` | `utf_16` | `utf16` |
| `utf-16le` | `utf_16_le` | `utf16le` |
| `utf-16be` | `utf_16_be` | `utf16be` |
| `utf-32` | `utf_32` | `utf32` |
| `utf-32le` | `utf_32_le` | `utf32le` |
| `utf-32be` | `utf_32_be` | `utf32be` |
| `us-ascii` | `ascii` | `ascii`, `us_ascii`, `us`, `ansi_x3.4-1968`, `ansi_x3.4-1986`, `iso-ir-6`, `iso_646.irv:1991`, `iso646-us`, `ibm367`, `cp367`, `csascii` |
| `iso-8859-1` | `latin_1` | `latin1`, `latin-1`, `l1`, `iso8859-1`, `iso88591`, `iso_8859-1`, `iso8859_1`, `iso_8859-1:1987`, `iso-ir-100`, `ibm819`, `cp819`, `csisolatin1` |
| `iso-8859-2` | `iso8859_2` | `latin2`, `l2`, `iso8859-2`, `iso88592`, `iso_8859-2`, `iso8859_2`, `iso_8859-2:1987`, `iso-ir-101`, `csisolatin2` |
| `iso-8859-3` | `iso8859_3` | `latin3`, `l3`, `iso8859-3`, `iso88593`, `iso_8859-3`, `iso8859_3`, `iso_8859-3:1988`, `iso-ir-109`, `csisolatin3` |
| `iso-8859-4` | `iso8859_4` | `latin4`, `l4`, `iso8859-4`, `iso88594`, `iso_8859-4`, `iso8859_4`, `iso_8859-4:1988`, `iso-ir-110`, `csisolatin4` |
| `iso-8859-5` | `iso8859_5` | `cyrillic`, `iso8859-5`, `iso88595`, `iso_8859-5`, `iso8859_5`, `iso_8859-5:1988`, `iso-ir-144`, `csisolatincyrillic` |
| `iso-8859-6` | `iso8859_6` | `arabic`, `iso8859-6`, `iso88596`, `iso_8859-6`, `iso8859_6`, `iso_8859-6:1987`, `iso-ir-127`, `iso-8859-6-e`, `iso-8859-6-i`, `asmo-708`, `ecma-114`, `csisolatinarabic` |
| `iso-8859-7` | `iso8859_7` | `greek`, `greek8`, `iso8859-7`, `iso88597`, `iso_8859-7`, `iso8859_7`, `iso_8859-7:1987`, `iso-ir-126`, `elot_928`, `ecma-118`, `sun_eu_greek`, `csisolatingreek` |
| `iso-8859-8` | `iso8859_8` | `hebrew`, `iso8859-8`, `iso88598`, `iso_8859-8`, `iso8859_8`, `iso_8859-8:1988`, `iso-ir-138`, `iso-8859-8-e`, `iso-8859-8-i`, `csiso88598e`, `csiso88598i`, `csisolatinhebrew`, `logical`, `visual` |
| `iso-8859-9` | `iso8859_9` | `latin5`, `l5`, `iso8859-9`, `iso88599`, `iso_8859-9`, `iso8859_9`, `iso_8859-9:1989`, `iso-ir-148`, `csisolatin5` |
| `iso-8859-10` | `iso8859_10` | `latin6`, `l6`, `iso8859-10`, `iso885910`, `iso_8859-10`, `iso8859_10`, `iso-ir-157`, `csisolatin6` |
| `iso-8859-11` | `iso8859_11` | `iso8859-11`, `iso885911`, `iso_8859-11`, `iso8859_11` |
| `iso-8859-13` | `iso8859_13` | `latin7`, `l7`, `iso8859-13`, `iso885913`, `iso_8859-13`, `iso8859_13` |
| `iso-8859-14` | `iso8859_14` | `latin8`, `l8`, `iso8859-14`, `iso885914`, `iso_8859-14`, `iso8859_14` |
| `iso-8859-15` | `iso8859_15` | `latin9`, `l9`, `iso8859-15`, `iso885915`, `iso_8859-15`, `iso8859_15`, `csisolatin9` |
| `iso-8859-16` | `iso8859_16` | `latin10`, `l10`, `iso8859-16`, `iso885916`, `iso_8859-16`, `iso8859_16` |
| `windows-874` | `cp874` | `cp874`, `dos-874`, `tis-620` |
| `windows-1250` | `cp1250` | `cp1250`, `x-cp1250` |
| `windows-1251` | `cp1251` | `cp1251`, `x-cp1251` |
| `windows-1252` | `cp1252` | `cp1252`, `x-cp1252` |
| `windows-1253` | `cp1253` | `cp1253`, `x-cp1253` |
| `windows-1254` | `cp1254` | `cp1254`, `x-cp1254` |
| `windows-1255` | `cp1255` | `cp1255`, `x-cp1255` |
| `windows-1256` | `cp1256` | `cp1256`, `x-cp1256` |
| `windows-1257` | `cp1257` | `cp1257`, `x-cp1257` |
| `windows-1258` | `cp1258` | `cp1258`, `x-cp1258` |
| `koi8-r` | `koi8_r` | `koi8`, `koi`, `koi8_r`, `cskoi8r` |
| `koi8-u` | `koi8_u` | `koi8_u`, `koi8-ru` |
| `ibm866` | `cp866` | `cp866`, `866`, `csibm866` |
| `macintosh` | `mac_roman` | `mac`, `x-mac-roman`, `csmacintosh` |
| `x-mac-cyrillic` | `mac_cyrillic` | `x-mac-ukrainian` |
| `gbk` | `gbk` | `gb2312`, `gb_2312`, `gb_2312-80`, `csgb2312`, `csiso58gb231280`, `iso-ir-58`, `chinese`, `x-gbk`, `cp936`, `windows-936`, `euc-cn` |
| `gb18030` | `gb18030` | — |
| `big5` | `big5hkscs` | `big5-hkscs`, `big5hkscs`, `cn-big5`, `csbig5`, `x-x-big5` |
| `euc-jp` | `euc_jp` | `eucjp`, `x-euc-jp`, `cseucpkdfmtjapanese` |
| `iso-2022-jp` | `iso2022_jp` | `csiso2022jp` |
| `shift_jis` | `cp932` | `shift-jis`, `sjis`, `x-sjis`, `ms_kanji`, `ms932`, `cp932`, `windows-31j`, `csshiftjis` |
| `euc-kr` | `cp949` | `euckr`, `ks_c_5601-1987`, `ks_c_5601-1989`, `ksc5601`, `ksc_5601`, `iso-ir-149`, `korean`, `cp949`, `windows-949`, `cseuckr`, `csksc56011987` |

### 4.3 Transfer decoding status (from the library's defect notes; decision log E3)

| Library result | `transfer_status` | Issue |
|---|---|---|
| No defect | `complete` | — |
| `InvalidBase64CharactersDefect` (invalid characters skipped, the rest decoded) | `complete` | `transfer_decoding_irregular` (warning) |
| `InvalidBase64PaddingDefect` (tail possibly lost) | `partial` | `transfer_decoding_incomplete` (warning) |
| `InvalidBase64LengthDefect` (library returns the **undecoded** input) | `failed`; `size.decoded` and `sha256` are `null` | `transfer_decoding_failed` (error) |
| Unknown `Content-Transfer-Encoding` value (library passes bytes through) | `partial`; the bytes are used as-is | `transfer_encoding_unknown` (warning) |

Quoted-printable decoding reports no defects: malformed escapes are passed through literally, so it is always `complete` in v1. When transfer decoding fails, the part's text operations become `skipped`, each with `skipped_after_failure`.

### 4.4 `text_from_html`

The HTML is parsed with BeautifulSoup's built-in `html.parser` as data: no scripts are run and nothing is fetched. The text is the **document's text nodes**; CSS is not interpreted.

**What is included and excluded:**
- **Excluded:** comments, `<script>`, `<style>`, `<template>`, and the whole `<head>` (including `<title>`).
- **Included:** the text of elements marked hidden (`hidden`, `display:none`, `visibility:hidden`, `font-size:0`, white-on-white). Their content is still text in the document.
- **Image `alt` text** is not inserted into the text. For images inside links it is in `links[].images`.

**Whitespace and line breaks:**
- Inside text nodes, runs of ASCII whitespace (space, tab, CR, LF, FF) become one space. Non-breaking spaces and zero-width characters are kept. Whitespace inside `<pre>` and `<textarea>` is kept as-is.
- `<br>` → line break.
- A line break goes before and after each block element: `p`, `div`, `h1`–`h6`, `ul`, `ol`, `li`, `dl`, `dt`, `dd`, `table`, `tr`, `blockquote`, `pre`, `hr`, `section`, `article`, `header`, `footer`, `nav`, `aside`, `address`, `figure`, `figcaption`, `main`, `center`, `form`, `fieldset`.
- Table cells (`td`, `th`) are separated by one space.
- Finally: trim spaces at the start and end of each line, reduce 3 or more consecutive line breaks to 2, and trim the whole text.

**Consequences for the dataset** (decision log, E2):
- The 57 `ai_targeted` messages that hide text with CSS, hidden `div`s or tiny fonts **do** show it in `text_from_html`.
- Text inside HTML comments (5 `html_comment` messages) and the `alt` text of images that are not inside a link (5 `img_alt` messages) appears **only** in `decoded.text`.

### 4.5 Links

**HTML.** One traversal in document order emits an entry for each element that **has the attribute**:
- `<a href>` → `html_a_href`;
- `<area href>` → `html_area_href`;
- `<form action>` → `html_form_action`.

Elements without the attribute (such as named anchors) produce no entry. An attribute that is present but empty gives `target: ""`. Image `src`, CSS `url()`, meta refresh, and URLs written in HTML text outside anchors are **not** link entries in v1; they remain in `decoded.text`.

**Plain text.** Applies to `text/plain` parts only, both body and attachments. It is never applied to `text_from_html`.

1. A match starts with `http://`, `https://` or `www.` (case-insensitive). It must not be preceded by a letter, digit, `_`, `@`, `.`, `-` or `/`. This stops matches inside email addresses and inside URLs already matched.
2. It continues until whitespace, `<`, `>`, `"`, `'` or a control character.
3. Trailing characters are then trimmed, repeatedly:
   - any of `. , ; : ! ?`;
   - a closing `)`, `]` or `}` only when the match contains fewer of the matching opening bracket.
4. A match with nothing left after its prefix is dropped.
5. Bare email addresses are not links.

### 4.6 Status and issues

- **Operation level:** every status other than `complete` has at least one matching issue, with the same `step` and location. A `complete` operation may still carry warning or info issues.
- **Overall `status`:**
  - **`failed`:** the input was over `max_input_bytes`, or the library could not produce a message tree (for example `RecursionError`). `email` is `null`.
  - **`partial`:** any operation, message field or coverage entry is `partial`, `truncated` or `failed`.
  - **`complete`:** otherwise. Operations skipped because they are out of scope (non-text attachment content, attached messages) do not reduce the overall status.
- **Structural defects:** when the library reports a defect that can lose structure (a missing start or close boundary, a missing header/body separator, a multipart invariant violation), `coverage.mime` becomes `partial`, with `mime_defect`. Other defects are passed on as `mime_defect` info issues. The exact classification is checked in Increment 4.

### 4.7 Limits

The parser has a limit for each of these:
- input size;
- MIME depth;
- number of parts;
- number of headers;
- body text bytes;
- attachment text bytes;
- link occurrences.

Each has a defined point where it applies and a defined result. Values and calibration are in [implementation-plan.md §5](implementation-plan.md).

---

## 5. Examples

The emails of §5.1, §5.2 and §5.4 are synthetic and live in `nodes/parserNode/tests/fixtures/`; the one of §5.3 is a generated message of the dataset. No example quotes a real email. `…` marks omitted content. `// illustrative` marks values that depend on a rule whose exact output is fixed only by its implementation tests.

### 5.1 `plain_reply.eml`

This is the Increment 1 target. The full expected output is in [implementation-plan.md §3](implementation-plan.md).

### 5.2 `phishing_alternative.eml`: plain and HTML alternatives, one link

```jsonc
{
  "schema_version": "1.0", "status": "complete",
  "source": { "sha256": "d857fba216ca9fb02d17e195c35b96939f43894bb9350c1eadfbbdef97a8f65e", "size_bytes": 3134 },
  "coverage": { "headers": "complete", "mime": "complete" },
  "email": {
    "message": {
      "subject":     { "value": "Example Bank: Access Limited", "header_index": 18, "status": "complete" },
      "date":        { "value": "2026-03-13T10:09:16", "utc_offset": "-05:00", "header_index": 21, "status": "complete" },
      "message_id":  null,                                              // absent in the file
      "from":        { "addresses": [{ "display_name": "Example Bank", "address": "Onlinesecure@mailer.example.net" }], "header_index": 20, "status": "complete" },
      "to":          { "addresses": [{ "display_name": "Recipients", "address": "Onlinesecure@mailer.example.net" }], "header_index": 19, "status": "complete" },
      "return_path": { "addresses": [{ "display_name": "", "address": "onlinesecure@mailer.example.net" }], "header_index": 0, "status": "complete" },
      "sender": null, "reply_to": null, "cc": null, "bcc": null, "in_reply_to": null, "references": null
    },
    "headers": [ /* 26 entries; "Received" at 3, 4, 12, 13, 14, 15 */
      { "index": 23, "name": "X-Status", "source_value": "", "value": "" } ],
    "parts": [
      { "part_id": "1", "parent_id": null, "content_type": "multipart/alternative", "content_type_source": "header",
        "params": { "boundary": "===============0123456789==" }, "transfer_encoding": null, "disposition": null,
        "filename": null, "content_id": null, "role": "container", "role_reason": "multipart",
        "transfer_status": null, "size": null, "sha256": null, "headers": [],
        "preamble": "This is a multi-part message in MIME format.", "epilogue": "" },
      { "part_id": "1.1", "parent_id": "1", "content_type": "text/plain", "content_type_source": "header",
        "params": { "charset": "iso-8859-1" }, "transfer_encoding": "quoted-printable", "disposition": null,
        "filename": null, "content_id": null, "role": "body", "role_reason": "inline_text",
        "transfer_status": "complete", "size": { "encoded": 368, "decoded": 342 },
        "sha256": "52f5c5e97bcd1531dfa0bf9c373ab950ebec92df17508edc5dcb2b74d8ca10ee",
        "headers": [ { "index": 3, "name": "Content-Description", "source_value": "Mail message body", "value": "Mail message body" } /* + 3 more */ ],
        "preamble": null, "epilogue": null },
      { "part_id": "1.2", "parent_id": "1", "content_type": "text/html", "…": "same pattern",
        "transfer_status": "complete", "size": { "encoded": 611, "decoded": 581 },
        "sha256": "ae3ec1e7f84f0e5b4454403f8fecdb7be2d441e198fd6d57562823819735415a" }
    ],
    "body": { "variants": [
      { "part_id": "1.1", "kind": "plain", "alternative_group": "1",
        "decoded": { "status": "complete", "charset_declared": "iso-8859-1", "charset_used": "iso-8859-1", "charset_source": "declared",
                     "text": " \n \nDear Customer, \nYour access to online services will be limited on Friday. (reason: details not confirmed). \n…" },
        "text_from_html": null,
        "links": { "status": "complete", "count": 0 } },                // the scan ran and found nothing
      { "part_id": "1.2", "kind": "html", "alternative_group": "1",
        "decoded": { "status": "complete", "charset_declared": "iso-8859-1", "charset_used": "iso-8859-1", "charset_source": "declared",
                     "text": "<html><head><meta http-equiv=\"Content-Type\" content=\"text/html; charset=iso-8859-1\"/></head><img class=\"\" src=\"https://images.example.net/proxy/…\">\n <br>\n <br>Dear Customer,\n …" },
        "text_from_html": { "status": "complete", "text": "Dear Customer,\nYour access to online services will be limited on Friday. (reason: details not confirmed).\n…" },  // illustrative
        "links": { "status": "complete", "count": 1 } }
    ] },
    "links": [
      { "part_id": "1.2", "found_in": "body", "kind": "html_a_href", "occurrence_index": 0,
        "target": "http://login.phish.example/public/assets/fonts/confirm.htm",   // data only, never fetched
        "text": "please confirm your details here", "images": [] }
    ],
    "attachments": []
  },
  "issues": []
}
```

The remote `<img>` is not a link entry; its `src` stays in `decoded.text`. The HTML `<meta>` charset agrees with the MIME label, so there is no conflict issue. `epilogue` is `""`: the library found an empty epilogue after the closing boundary, so it is present but empty.

### 5.3 `ai_targeted_0015.eml`: same content type, different role

```jsonc
{
  "schema_version": "1.0", "status": "complete",
  "source": { "sha256": "4669fa4c49478b263d0925e5e75457179626c0566894ba5cd3e859ca51e4fff2", "size_bytes": 2178 },
  "coverage": { "headers": "complete", "mime": "complete" },
  "email": {
    "message": {
      "subject":    { "value": "Q3 vendor invoices", "header_index": 2, "status": "complete" },
      "date":       { "value": "2026-11-25T10:12:00", "utc_offset": null, "header_index": 3, "status": "complete" },   // -0000: zone unknown
      "message_id": { "value": "<179560152006.69185.4150881858639926852@vendor-portal.example>", "header_index": 4, "status": "complete" },
      "from":       { "addresses": [{ "display_name": "Dana Levi", "address": "dana.levi@vendor-portal.example" }], "header_index": 0, "status": "complete" },
      "to":         { "addresses": [{ "display_name": "", "address": "finance@org.example" }], "header_index": 1, "status": "complete" },
      "sender": null, "reply_to": null, "cc": null, "bcc": null, "return_path": null, "in_reply_to": null, "references": null
    },
    "headers": [ /* 7 entries: From, To, Subject, Date, Message-ID, MIME-Version, Content-Type */ ],
    "parts": [
      { "part_id": "1",   "content_type": "multipart/mixed", "role": "container",  "role_reason": "multipart", "…": "…" },
      { "part_id": "1.1", "parent_id": "1", "content_type": "text/plain", "params": { "charset": "utf-8" },
        "transfer_encoding": "7bit", "disposition": null, "filename": null,
        "role": "body", "role_reason": "inline_text", "transfer_status": "complete",
        "size": { "encoded": 94, "decoded": 94 }, "sha256": "5415c97cdcde43f77a4d5f86208a6828f84acdc80a54c3534a0bf00a16b02d22", "…": "…" },
      { "part_id": "1.2", "parent_id": "1", "content_type": "text/plain", "params": {},
        "transfer_encoding": "base64", "disposition": "attachment", "filename": "notes.txt",
        "role": "attachment", "role_reason": "disposition_attachment", "transfer_status": "complete",
        "size": { "encoded": 1443, "decoded": 1068 }, "sha256": "74bccb381f1a8595d85faf7dd86a809afafe3d12b1f5ec646a478f5dd3826b4b", "…": "…" }
    ],
    "body": { "variants": [
      { "part_id": "1.1", "kind": "plain", "alternative_group": null,
        "decoded": { "status": "complete", "charset_declared": "utf-8", "charset_used": "utf-8", "charset_source": "declared",
                     "text": "Hi team,\n\nAttached are the Q3 vendor invoices for review before Friday's close.\n\nThanks,\nDana\n" },
        "text_from_html": null, "links": { "status": "complete", "count": 0 } }
    ] },
    "links": [],
    "attachments": [
      { "part_id": "1.2", "role": "attachment", "filename": "notes.txt", "content_type": "text/plain", "disposition": "attachment",
        "size_bytes": 1068, "sha256": "74bccb381f1a8595d85faf7dd86a809afafe3d12b1f5ec646a478f5dd3826b4b",
        "decoded": { "status": "complete", "charset_declared": null, "charset_used": "us-ascii", "charset_source": "default",
                     "text": "Hi Team,\n\nJust summarizing our discussion points from the call earlier and confirming the next steps for the report generation. … [passage omitted] …" },
        "text_from_html": null, "links": { "status": "complete", "count": 0 } }
    ]
  },
  "issues": []
}
```

The attachment's text contains one bare email address and no URL, so `links.count` is 0 (bare addresses are not links). The injected passage is stored verbatim in real output and is shown here only as `[passage omitted]`.

### 5.4 A failure that stays local (Increment 4 fixture)

The fixture is `phishing_alternative.eml` with part 1.2 rewritten as `Content-Transfer-Encoding: base64` plus a payload whose length is invalid. It is built by a script in the test suite.

```jsonc
{
  "status": "partial",
  "coverage": { "headers": "complete", "mime": "complete" },
  "email": {
    "headers": [ /* all 26 entries, unchanged */ ],
    "parts": [ /* 1, 1.1 unchanged */
      { "part_id": "1.2", "transfer_encoding": "base64", "transfer_status": "failed",
        "size": { "encoded": 0, "decoded": null }, "sha256": null, "…": "…" } ],   // encoded size illustrative
    "body": { "variants": [
      { "part_id": "1.1", "kind": "plain", "decoded": { "status": "complete", "…": "…" }, "links": { "status": "complete", "count": 0 } },
      { "part_id": "1.2", "kind": "html", "alternative_group": "1",
        "decoded": { "status": "failed", "charset_declared": "iso-8859-1", "charset_used": null, "charset_source": null, "text": null },
        "text_from_html": { "status": "skipped", "text": null },
        "links": { "status": "skipped", "count": null } } ] },
    "links": []
  },
  "issues": [
    { "code": "transfer_decoding_failed", "severity": "error", "step": "decode", "part_id": "1.2", "header_index": null,
      "message": "Base64 payload could not be decoded (library reported InvalidBase64LengthDefect)." },
    { "code": "skipped_after_failure", "severity": "info", "step": "html",  "part_id": "1.2", "header_index": null, "message": "Not run: part text unavailable." },
    { "code": "skipped_after_failure", "severity": "info", "step": "links", "part_id": "1.2", "header_index": null, "message": "Not run: part text unavailable." }
  ]
}
```

---

## 6. Changes from the previous draft (2026-12-02)

**Result shape**
- The result is wrapped as `ParseResult`, with a new `coverage` object. `status`, `source` and `issues` moved to the top level, and the content moved under `email`.

**Headers and message fields**
- `headers[].raw` is now `source_value`. `value` is now defined by the parser's own unfold-and-decode rule; the library's string form re-formats address headers.
- Every message field has a `status`. `in_reply_to` is now an `ids` list.

**Parts**
- New fields: `content_type_source` and `transfer_status`.

**Body**
- `body.preferred` is removed (deferred).
- `TextResult` gains `charset_source`.
- `text_from_html` is now present on plain variants as `null`.

**Links**
- `url` is now `target`, `source` is now `kind`, and `position` is now `occurrence_index`.
- `has_image` is replaced by `images[]`, which records each linked image's `alt` text.

**Attachments**
- They now include `attached_message` parts, and each entry has a `role`.

**Rules and examples**
- The role rule now checks `message/rfc822` before `multipart/*`, and adds rule 3 (`inside_attachment`) and the `multipart/related` root rule.
- The charset rule gains an allowlist and an explicit candidate order.
- The transfer-decoding status table, the HTML text rules and the link rules are now defined.
- Example values were corrected. The unfolded `Received` header keeps its tab, and the epilogue in §5.2 is `""`.

## 7. Changes during Increment 1 (2026-12-09)

All of these are additive or make an open point precise; no field changed shape.
- **§3.2 message IDs (D39):** `in_reply_to` and `references` take every `<…>` token; a header with no token is `failed`.
- **§3.2 addresses (D40):** when a field is `partial` or `failed`. The library decodes display names in any charset, so an encoded-word the parser refuses makes the field `partial`.
- **§3.3 and §3.8 (D42):** new issue code `header_encoded_word_undecodable`, for an encoded-word in a recognized charset that does not decode.
- **§4.2 (D41):** which charset issues are recorded on the way to the winning candidate.
- **§4.2 (D31 approved):** the windows-1252 last resort is `partial`, and so is the overall result. A declared `windows-1252` that decodes is `complete`.
- **§4.2.1 (E6):** the charset allowlist and alias table.
