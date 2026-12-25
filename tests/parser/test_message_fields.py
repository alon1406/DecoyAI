"""S4 message fields (contract §3.2; D02–D04, D24, D39, D40). All messages are synthetic."""

from __future__ import annotations

import pytest

from decoyai.parser import parse
from tests.parser.support import assert_invariants, codes, eml


def _message(*header_lines: str | bytes):
    result = parse(eml(*header_lines))
    assert_invariants(result)
    return result, result.email.message


@pytest.mark.parametrize(
    ("date", "value", "offset"),
    [
        ("Thu, 15 Feb 2024 09:28:26 +0100", "2024-02-15T09:28:26", "+01:00"),
        ("Wed, 25 Nov 2026 10:12:00 -0000", "2026-11-25T10:12:00", None),  # zone unknown: clock kept
        ("Mon, 1 Jan 2024 10:00:00 EST", "2024-01-01T10:00:00", "-05:00"),
        ("Mon, 1 Jan 2024 10:00:00 -0530", "2024-01-01T10:00:00", "-05:30"),
        ("1 Jan 2024 23:59:59 +0000 (UTC)", "2024-01-01T23:59:59", "+00:00"),
    ],
)
def test_date_keeps_clock_time_and_offset(date, value, offset):
    result, message = _message("From: a@example.org", f"Date: {date}")
    assert (message.date.value, message.date.utc_offset, message.date.header_index, message.date.status) == (
        value, offset, 1, "complete",
    )
    assert result.status == "complete"


def test_unparseable_date_fails_that_field_only():
    result, message = _message("Subject: hi", "Date: sometime next week")
    assert (message.date.value, message.date.utc_offset, message.date.status) == (None, None, "failed")
    issue = next(i for i in result.issues if i.code == "header_unparseable")
    assert (issue.step, issue.header_index, issue.severity) == ("message", 1, "error")
    assert message.subject.value == "hi"
    assert result.status == "partial"


def test_absent_fields_are_null_and_empty_fields_are_present():
    result, message = _message("From:", "Subject:", "References:")
    assert message.from_.addresses == [] and message.from_.status == "complete"
    assert message.subject.value == "" and message.subject.header_index == 1
    assert message.references.ids == [] and message.references.status == "complete"
    for name in ("date", "message_id", "in_reply_to", "sender", "reply_to", "to", "cc", "bcc", "return_path"):
        assert getattr(message, name) is None, name
    assert result.status == "complete"


def test_duplicate_singleton_header_uses_first_occurrence():
    result, message = _message("From: First <first@example.org>", "To: b@example.org", "From: Second <second@example.org>")
    assert message.from_.addresses[0].address == "first@example.org"
    assert message.from_.header_index == 0
    issue = next(i for i in result.issues if i.code == "duplicate_header")
    assert (issue.step, issue.header_index, issue.severity) == ("message", 2, "warning")
    assert result.email.headers_named("from")[1].value == "Second <second@example.org>"
    assert result.status == "complete"


def test_address_forms():
    _, message = _message(
        'From: "Doe, Jane" <jane@example.org>',
        "To: team: a@example.org, B <b@example.org>;, c@example.org",
        "Cc: =?utf-8?q?Zo=C3=AB?= <zoe@example.org>",
        "Return-Path: <>",
        "Reply-To: <reply@example.org>",
    )
    assert [(a.display_name, a.address) for a in message.from_.addresses] == [("Doe, Jane", "jane@example.org")]
    assert [(a.display_name, a.address) for a in message.to.addresses] == [
        ("", "a@example.org"), ("B", "b@example.org"), ("", "c@example.org"),
    ]
    assert [(a.display_name, a.address) for a in message.cc.addresses] == [("Zoë", "zoe@example.org")]
    assert (message.return_path.addresses, message.return_path.status) == ([], "complete")
    assert [(a.display_name, a.address) for a in message.reply_to.addresses] == [("", "reply@example.org")]
    for field in (message.from_, message.to, message.cc, message.reply_to):
        assert field.status == "complete"


def test_malformed_address_list_is_partial():
    result, message = _message("From: a@example.org", "To: broken <<a@example.org")
    assert message.to.status == "partial"
    issue = next(i for i in result.issues if i.code == "header_unparseable")
    assert (issue.step, issue.header_index, issue.severity) == ("message", 1, "warning")
    assert result.email.headers[1].value == "broken <<a@example.org"  # source text kept
    assert result.status == "partial"


def test_display_name_with_refused_charset_is_partial():
    # The library decodes this display name with Python's unicode_escape codec and reports no defect.
    result, message = _message("From: =?unicode_escape?q?caf\\u00e9?= <a@example.org>")
    assert message.from_.status == "partial"
    assert message.from_.addresses[0].address == "a@example.org"
    assert {"header_encoded_word_unknown_charset", "header_unparseable"} <= set(codes(result))
    assert result.status == "partial"


def test_message_ids():
    _, message = _message(
        "Message-ID:  <abc@example.org> ",
        "In-Reply-To: <one@example.org> (message from someone)",
        "References: <one@example.org>",
        " <two@example.org>\t<three@example.org>",
    )
    assert message.message_id.value == "<abc@example.org>"
    assert message.in_reply_to.ids == ["<one@example.org>"]
    assert message.references.ids == ["<one@example.org>", "<two@example.org>", "<three@example.org>"]


def test_ids_without_any_token_fail():
    result, message = _message("Subject: x", "In-Reply-To: your message of Monday")
    assert (message.in_reply_to.ids, message.in_reply_to.status) == ([], "failed")
    assert "header_unparseable" in codes(result)
    assert result.status == "partial"
