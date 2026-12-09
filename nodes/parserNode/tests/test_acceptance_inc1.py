"""Increment 1 acceptance on the real dataset file legit_0001.eml (implementation plan §3 and §4).

The file is loaded from the git-ignored fixture directory after its SHA-256
is checked against metadata.csv (tests/support.py). Without it, these tests
are skipped and the real-file acceptance check is pending.

Expected values come from two sources, both independent of the parser:
- tests/expected/legit_0001.inc1.json, transcribed by hand from plan §3;
- a raw-byte oracle below, for the 35 headers and the body text that §3 omits.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

from decoyai.email_parser import Limits, ParseResult, parse
from support import assert_invariants, dataset_email

EXPECTED = json.loads((Path(__file__).parent / "expected" / "legit_0001.inc1.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "schema" / "parse_result.v1.schema.json").read_text(encoding="utf-8"))
SECTION3_SHA256 = "64e71a6389c2868865ae955a0f6d67ca63a2fea5a91d1161388e3fc078d765e4"
SECTION3_PART_SHA256 = "2204a12fc32ec23b153833a9c0e62056a42269311a1d3fdaeadf78068629ade0"

# message field (JSON key) -> header name
FIELD_HEADERS = {
    "subject": "subject", "date": "date", "message_id": "message-id", "in_reply_to": "in-reply-to",
    "references": "references", "from": "from", "sender": "sender", "reply_to": "reply-to", "to": "to",
    "cc": "cc", "bcc": "bcc", "return_path": "return-path",
}


@pytest.fixture(scope="module")
def raw() -> bytes:
    data = dataset_email("legit_0001")  # SHA-256 checked against metadata.csv, or skipped
    assert hashlib.sha256(data).hexdigest() == SECTION3_SHA256
    return data


@pytest.fixture(scope="module")
def result(raw) -> ParseResult:
    return parse(raw, Limits())


def _oracle_headers(raw: bytes) -> list[tuple[int, str, str, str]]:
    """Independent header split of an LF-only, ASCII header block without encoded-words."""
    block = raw.split(b"\n\n", 1)[0]
    assert block.isascii() and b"\r" not in block and b"=?" not in block, "oracle preconditions"
    fields: list[list[str]] = []
    for line in block.decode("ascii").split("\n"):
        if line[:1] in (" ", "\t"):
            fields[-1][1] += "\n" + line  # continuation line
        else:
            name, rest = line.split(":", 1)
            fields.append([name, rest])
    out = []
    for index, (name, rest) in enumerate(fields):
        source_value = rest.lstrip(" \t")
        value = source_value.replace("\n", "").strip(" \t")  # every "\n" here precedes a space or tab
        out.append((index, name, source_value, value))
    return out


def _oracle_body(raw: bytes) -> bytes:
    return raw.split(b"\n\n", 1)[1]


# The expected JSON from §3 -------------------------------------------------------------


def test_matches_the_section3_expected_json(result):
    actual = json.loads(result.to_json())
    headers = actual["email"]["headers"]
    assert len(headers) == EXPECTED["header_count"]
    documented = [entry["index"] for entry in EXPECTED["result"]["email"]["headers"]]
    actual["email"]["headers"] = [headers[index] for index in documented]
    decoded = actual["email"]["body"]["variants"][0]["decoded"]
    text, decoded["text"] = decoded["text"], "$body_text"

    assert actual == EXPECTED["result"]
    # Same JSON text: also checks key order and array order.
    assert json.dumps(actual, ensure_ascii=False) == json.dumps(EXPECTED["result"], ensure_ascii=False)

    body = EXPECTED["body_text"]
    assert text.startswith(body["prefix"])
    assert text.endswith(body["suffix"])
    assert len(text) == body["length"]
    assert text.count(" ") == body["nbsp_count"]


def test_all_46_headers_match_the_raw_byte_oracle(raw, result):
    actual = [(h.index, h.name, h.source_value, h.value) for h in result.email.headers]
    assert actual == _oracle_headers(raw)


def test_invariants(result):
    assert_invariants(result)


# Plan §4, Increment 1, checks 1-10 ------------------------------------------------------


def test_1_status_and_source(result):
    assert result.status == "complete"
    assert (result.source.sha256, result.source.size_bytes) == (SECTION3_SHA256, 8089)
    assert [i for i in result.issues if i.severity in ("warning", "error")] == []


def test_2_header_list(result):
    assert len(result.email.headers) == 46
    assert all(header.index == i for i, header in enumerate(result.email.headers))


def test_3_received_in_order(result):
    received = result.email.headers_named("Received")
    assert [h.index for h in received] == [3, 4, 5, 14, 15, 17, 24, 26, 27, 33]


def test_4_empty_vs_absent(result):
    spam_level = result.email.headers[21]
    assert (spam_level.name, spam_level.source_value, spam_level.value) == ("X-Spam-Level", "", "")
    assert result.email.headers_named("X-Spam-Level") == [spam_level]
    assert result.email.headers_named("Cc") == []
    assert result.email.message.cc is None


def test_5_folding(result):
    received = result.email.headers[3]
    assert "\n\t" in received.source_value
    assert "\t" in received.value and "\n" not in received.value


def test_6_tracing(result):
    message = json.loads(result.to_json())["email"]["message"]
    traced = 0
    for field, header_name in FIELD_HEADERS.items():
        if message[field] is None:
            assert result.email.headers_named(header_name) == [], field
            continue
        header = result.email.headers[message[field]["header_index"]]
        assert header.name.lower() == header_name, field
        traced += 1
    assert traced == 9
    assert result.email.message.subject.value == result.email.headers[38].value == "Re: reset in proxy_balancer_method"


def test_7_part(result):
    assert len(result.email.parts) == 1
    part = result.email.part("1")
    assert (part.role, part.role_reason, part.content_type) == ("body", "inline_text", "text/plain")
    assert (part.size.encoded, part.size.decoded) == (2063, 2063)
    assert part.sha256 == SECTION3_PART_SHA256


def test_8_body_variant(raw, result):
    assert len(result.email.body.variants) == 1
    variant = result.email.body.variants[0]
    assert variant.part_id == "1" and result.email.part(variant.part_id) is not None
    decoded = variant.decoded
    assert (decoded.charset_declared, decoded.charset_used, decoded.charset_source) == ("UTF-8", "utf-8", "declared")
    assert len(decoded.text) == 2038
    assert decoded.text.count(" ") == 24
    assert "Rüdiger" in decoded.text
    body = _oracle_body(raw)
    assert hashlib.sha256(body).hexdigest() == SECTION3_PART_SHA256
    assert decoded.text.encode("utf-8") == body  # every byte preserved


def test_9_json(raw, result):
    first = result.to_json()
    assert parse(raw, Limits()).to_json() == first
    assert ParseResult.model_validate_json(first) == result
    jsonschema.validate(json.loads(first), SCHEMA)


def test_10_error_paths(raw):
    with pytest.raises(TypeError):
        parse(raw.decode("utf-8"))
    failed = parse(raw, Limits(max_input_bytes=1000))
    assert (failed.status, failed.email) == ("failed", None)
    assert [i.code for i in failed.issues] == ["input_too_large"]
    assert failed.source.sha256 == SECTION3_SHA256
