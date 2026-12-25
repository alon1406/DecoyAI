"""The synthetic email of contract §5.2, fixtures/phishing_alternative.eml.

Increment 1 cannot read its parts yet. These tests check what the contract says about it
(measured here with the standard library, not with the parser), and the fields that the
parser already reads.
"""

from __future__ import annotations

import hashlib
import json
from email import policy
from email.parser import BytesParser
from pathlib import Path

import pytest

from decoyai.parser import parse
from tests.parser.support import FIXTURES, assert_invariants, oracle_headers

CONTRACT = (Path(__file__).resolve().parents[2] / "docs" / "parser" / "normalized-email-v1.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def raw() -> bytes:
    return (FIXTURES / "phishing_alternative.eml").read_bytes()


def test_the_contract_shows_the_measured_values(raw):
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert f'"sha256": "{hashlib.sha256(raw).hexdigest()}", "size_bytes": {len(raw)}' in CONTRACT
    assert f'"preamble": {json.dumps(message.preamble)}, "epilogue": {json.dumps(message.epilogue)}' in CONTRACT
    parts = list(message.iter_parts())
    assert [part.get_content_type() for part in parts] == ["text/plain", "text/html"]
    for part in parts:
        decoded = part.get_payload(decode=True)
        assert f'"size": {{ "encoded": {len(part.get_payload())}, "decoded": {len(decoded)} }}' in CONTRACT
        assert f'"sha256": "{hashlib.sha256(decoded).hexdigest()}"' in CONTRACT


def test_headers_and_message_fields(raw):
    email = parse(raw).email
    assert [(h.index, h.name, h.source_value, h.value) for h in email.headers] == oracle_headers(raw)
    assert len(email.headers) == 26
    assert [h.index for h in email.headers_named("Received")] == [3, 4, 12, 13, 14, 15]
    message = email.message
    assert (message.subject.value, message.subject.header_index) == ("Example Bank: Access Limited", 18)
    assert (message.date.value, message.date.utc_offset) == ("2026-03-13T10:09:16", "-05:00")
    [sender] = json.loads(parse(raw).to_json())["email"]["message"]["from"]["addresses"]
    assert sender == {"display_name": "Example Bank", "address": "Onlinesecure@mailer.example.net"}
    assert message.return_path.addresses[0].address == "onlinesecure@mailer.example.net"  # case is kept
    assert message.message_id is None


def test_invariants(raw):
    assert_invariants(parse(raw))
