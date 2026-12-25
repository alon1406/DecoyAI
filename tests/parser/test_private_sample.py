"""The checks of Increment 1 on a real email from the private dataset, if it is available.

Skipped without the file (see dataset_email in support.py). Nothing from the email is
quoted here: the expected values are computed from the file by the raw-byte oracles, so
this file can be public. The exact values are checked on a synthetic email with the same
structure, in test_acceptance_inc1.py.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import jsonschema
import pytest

from decoyai.parser import Limits, ParseResult, parse
from tests.parser.support import assert_invariants, dataset_email, oracle_body, oracle_headers

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "docs" / "parser" / "parse_result.v1.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def raw() -> bytes:
    return dataset_email("legit_0001")


@pytest.fixture(scope="module")
def result(raw) -> ParseResult:
    return parse(raw, Limits())


def test_status_source_and_invariants(raw, result):
    assert result.status == "complete"
    assert (result.source.sha256, result.source.size_bytes) == (hashlib.sha256(raw).hexdigest(), len(raw))
    assert_invariants(result)


def test_every_header_matches_the_raw_bytes(raw, result):
    actual = [(h.index, h.name, h.source_value, h.value) for h in result.email.headers]
    assert actual == oracle_headers(raw)


def test_every_body_byte_is_preserved(raw, result):
    body = oracle_body(raw)
    [variant] = result.email.body.variants
    assert variant.decoded.text.encode("utf-8") == body
    assert result.email.part(variant.part_id).sha256 == hashlib.sha256(body).hexdigest()


def test_json_is_deterministic_and_valid(raw, result):
    first = result.to_json()
    assert parse(raw, Limits()).to_json() == first
    assert ParseResult.model_validate_json(first) == result
    jsonschema.validate(json.loads(first), SCHEMA)
