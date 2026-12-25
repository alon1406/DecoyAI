"""The output model: JSON determinism, key order, schema. All messages are synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from decoyai.parser import Limits, ParseResult, json_schema, parse
from decoyai.parser.model import json_schema_text
from tests.parser.support import eml

SCHEMA_FILE = Path(__file__).resolve().parents[2] / "docs" / "parser" / "parse_result.v1.schema.json"

SAMPLES = {
    "plain": eml("From: Zoë <zoe@example.org>", "Subject: Grüße", body="Grüße aus Köln\n".encode()),
    "html": eml("Content-Type: text/html", body=b"<b>x</b>"),
    "partial": eml("Date: never", "Content-Type: text/plain; charset=utf-8", body=b"caf\xe9"),
    "failed": b"x" * 100,
}


def _parse(name: str) -> ParseResult:
    limits = Limits(max_input_bytes=10) if name == "failed" else Limits()
    return parse(SAMPLES[name], limits)


@pytest.mark.parametrize("name", SAMPLES)
def test_json_is_deterministic_and_revalidates(name):
    first = _parse(name).to_json()
    assert _parse(name).to_json() == first
    assert ParseResult.model_validate_json(first) == _parse(name)
    jsonschema.validate(json.loads(first), json.loads(SCHEMA_FILE.read_text(encoding="utf-8")))


def test_non_ascii_is_written_as_is():
    text = _parse("plain").to_json()
    assert "Grüße" in text and "Zoë" in text and "\\u" not in text
    text.encode("utf-8")


def test_keys_follow_the_contract_order():
    data = json.loads(_parse("plain").to_json())
    assert list(data) == ["schema_version", "status", "source", "coverage", "email", "issues"]
    assert list(data["email"]) == ["message", "headers", "parts", "body", "links", "attachments"]
    assert list(data["email"]["message"]) == [
        "subject", "date", "message_id", "in_reply_to", "references", "from",
        "sender", "reply_to", "to", "cc", "bcc", "return_path",
    ]
    assert list(data["email"]["parts"][0]) == [
        "part_id", "parent_id", "content_type", "content_type_source", "params", "transfer_encoding",
        "disposition", "filename", "content_id", "role", "role_reason", "transfer_status", "size",
        "sha256", "headers", "preamble", "epilogue",
    ]
    assert list(data["email"]["body"]["variants"][0]) == [
        "part_id", "kind", "alternative_group", "decoded", "text_from_html", "links",
    ]
    assert list(data["email"]["body"]["variants"][0]["decoded"]) == [
        "status", "charset_declared", "charset_used", "charset_source", "text",
    ]
    assert list(data["issues"][0]) == ["code", "severity", "step", "part_id", "header_index", "message"]


def test_failed_result_shape():
    data = json.loads(_parse("failed").to_json())
    assert data["email"] is None
    assert data["coverage"] == {"headers": "skipped", "mime": "skipped"}


def test_committed_schema_is_up_to_date():
    assert SCHEMA_FILE.read_text(encoding="utf-8") == json_schema_text(), "run: python3 scripts/export_schema.py"
    assert json_schema()["title"] == "ParseResult"


def test_read_helpers_only_filter():
    email = _parse("plain").email
    assert email.headers_named("SUBJECT") == [email.headers[1]]
    assert email.headers_named("Cc") == []
    assert email.part("1") is email.parts[0]
    assert email.part("9") is None
    assert email.variants("plain") == email.body.variants
    assert email.variants("html") == []
    assert email.links_in("1") == []
    assert email.attachment("1") is None
