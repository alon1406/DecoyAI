"""Increment 1 acceptance on tests/fixtures/plain_reply.eml (implementation plan §3 and §4).

The email is synthetic, with fictional people and reserved example domains. It has the
structure of a real mailing-list reply: 46 headers with three folding styles, ten
Received headers, an empty header, trailing whitespace, and a flowed UTF-8 body with
non-breaking spaces. The same checks run on a real email in test_private_sample.py.

Expected values come from two sources, both independent of the parser:
- tests/expected/plain_reply.inc1.json, the same values as plan §3;
- the raw-byte oracles in support.py, for the 35 headers and the body text that §3 omits.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

from decoyai.parser import Limits, ParseResult, parse
from tests.parser.support import FIXTURES, assert_invariants, oracle_body, oracle_headers

EXPECTED = json.loads((Path(__file__).parent / "expected" / "plain_reply.inc1.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "docs" / "parser" / "parse_result.v1.schema.json").read_text(encoding="utf-8"))
SECTION3_SHA256 = "5a0b2bf77f47173876da4c55684096718a84f2068b8c72a08764f2689e1f0a45"
SECTION3_PART_SHA256 = "03b3470ceb66c68a9d6bb1940397e6fc722caa97ec3593aa56fcfa70262ceece"

# message field (JSON key) -> header name
FIELD_HEADERS = {
    "subject": "subject", "date": "date", "message_id": "message-id", "in_reply_to": "in-reply-to",
    "references": "references", "from": "from", "sender": "sender", "reply_to": "reply-to", "to": "to",
    "cc": "cc", "bcc": "bcc", "return_path": "return-path",
}


@pytest.fixture(scope="module")
def raw() -> bytes:
    data = (FIXTURES / "plain_reply.eml").read_bytes()
    # If this fails after a checkout, Git changed the line endings (see fixtures/.gitattributes).
    assert hashlib.sha256(data).hexdigest() == SECTION3_SHA256
    return data


@pytest.fixture(scope="module")
def result(raw) -> ParseResult:
    return parse(raw, Limits())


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
    assert actual == oracle_headers(raw)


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
    assert result.email.message.subject.value == result.email.headers[38].value == "Re: counter cleared in cache_loader_attach"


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
    assert "Jürgen" in decoded.text
    body = oracle_body(raw)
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
