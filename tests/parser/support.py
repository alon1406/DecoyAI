"""Test helpers: synthetic messages, dataset fixtures and the issue invariant."""

from __future__ import annotations

import csv
import hashlib
import os
from pathlib import Path

import pytest

from decoyai.parser import ParseResult

FIXTURES = Path(__file__).parent / "fixtures"  # synthetic emails, committed
DATASET_DIR = Path(os.environ.get("DECOYAI_DATASET_DIR", Path(__file__).resolve().parents[2] / "data" / "dataset"))


def eml(*header_lines: str | bytes, body: bytes = b"Hello.\n", newline: bytes = b"\n") -> bytes:
    """Build a SYNTHETIC message from header lines and a body (test data only)."""
    lines = [line if isinstance(line, bytes) else line.encode("utf-8") for line in header_lines]
    return newline.join(lines) + newline + newline + body


def dataset_email(item_id: str) -> bytes:
    """Load a raw dataset email after checking its SHA-256 against metadata.csv.

    Real emails are private and never committed. Skips (does not fail) when the
    file is not available locally: the real-file check is then pending. Never put
    the email's content into a test, a document or an expected result. Fetch the files
    with ``python3 scripts/fetch_fixtures.py``.
    """
    metadata = DATASET_DIR / "metadata.csv"
    if not metadata.exists():
        pytest.skip(f"real-file acceptance pending: {metadata} not found (run scripts/fetch_fixtures.py)")
    with metadata.open(newline="", encoding="utf-8") as handle:
        row = next((r for r in csv.DictReader(handle) if r["id"] == item_id), None)
    if row is None:
        pytest.skip(f"real-file acceptance pending: {item_id} not in metadata.csv")
    path = DATASET_DIR / row["path"]
    if not path.exists():
        pytest.skip(f"real-file acceptance pending: {path} not found (run scripts/fetch_fixtures.py)")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != row["sha256"]:
        pytest.skip(f"real-file acceptance pending: {item_id} SHA-256 {digest} does not match metadata.csv")
    return raw


def oracle_headers(raw: bytes) -> list[tuple[int, str, str, str]]:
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


def oracle_body(raw: bytes) -> bytes:
    """Everything after the first empty line."""
    return raw.split(b"\n\n", 1)[1]


def codes(result: ParseResult) -> list[str]:
    return [issue.code for issue in result.issues]


def assert_invariants(result: ParseResult) -> None:
    """Contract §2 and §4.6 invariants that must hold for every result."""
    issues = result.issues

    def has_issue(steps: set[str], part_id: str | None = None, header_index: int | None = None) -> bool:
        return any(
            issue.step in steps
            and (part_id is None or issue.part_id == part_id)
            and (header_index is None or issue.header_index == header_index)
            for issue in issues
        )

    if result.status == "failed":
        assert result.email is None
        assert result.coverage.headers == "skipped" and result.coverage.mime == "skipped"
        assert any(issue.severity == "error" for issue in issues)
        return
    email = result.email
    assert email is not None
    assert [header.index for header in email.headers] == list(range(len(email.headers)))
    if result.coverage.headers != "complete":
        assert has_issue({"headers"})
    if result.coverage.mime != "complete":
        assert has_issue({"parts", "parse"})
    for _, field in email.message:
        if field is not None:
            assert email.headers[field.header_index] is not None
            if field.status != "complete":
                assert has_issue({"message"}, header_index=field.header_index), field
    attached = {part.part_id for part in email.parts if part.role == "attached_message"}
    for part in email.parts:
        if part.transfer_status not in (None, "complete"):
            assert has_issue({"decode"}, part_id=part.part_id), part.part_id
    for item in [*email.body.variants, *email.attachments]:
        scope = {"parts"} if item.part_id in attached else set()
        if item.decoded.status != "complete":
            assert has_issue({"decode"} | scope, part_id=item.part_id), item.part_id
        if item.text_from_html is not None and item.text_from_html.status != "complete":
            assert has_issue({"html"} | scope, part_id=item.part_id), item.part_id
        if item.links.status != "complete":
            assert has_issue({"links"} | scope, part_id=item.part_id), item.part_id
        if item.decoded.status in ("failed", "skipped"):
            assert item.decoded.text is None
    reducing = {"partial", "truncated", "failed"}
    statuses = [result.coverage.headers, result.coverage.mime]
    statuses += [field.status for _, field in email.message if field is not None]
    statuses += [part.transfer_status for part in email.parts]
    for item in [*email.body.variants, *email.attachments]:
        statuses += [item.decoded.status, item.links.status]
        statuses += [item.text_from_html.status] if item.text_from_html is not None else []
    expected = "partial" if any(status in reducing for status in statuses) else "complete"
    assert result.status == expected
