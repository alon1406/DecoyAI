"""parse(): intake, failure handling and the Increment 1 placeholders. All messages are synthetic."""

from __future__ import annotations

import pytest

from decoyai.parser import Limits, parse
from decoyai.parser import api
from tests.parser.support import assert_invariants, codes, eml


@pytest.mark.parametrize("value", ["text", bytearray(b"From: a@example.org\n\nx"), memoryview(b"x"), None])
def test_non_bytes_input_raises_type_error(value):
    with pytest.raises(TypeError):
        parse(value)


def test_input_over_the_limit_fails_before_parsing():
    raw = eml("Subject: x", body=b"0123456789")
    result = parse(raw, Limits(max_input_bytes=len(raw) - 1))
    assert (result.status, result.email) == ("failed", None)
    assert (result.coverage.headers, result.coverage.mime) == ("skipped", "skipped")
    assert result.source.size_bytes == len(raw)
    assert [(i.code, i.severity, i.step) for i in result.issues] == [("input_too_large", "error", "input")]
    assert_invariants(result)


def test_input_at_the_limit_is_parsed():
    raw = eml("Subject: x")
    result = parse(raw, Limits(max_input_bytes=len(raw)))
    assert result.status == "complete"


def test_library_exception_becomes_a_failed_result(monkeypatch):
    class Exploding:
        def __init__(self, **kwargs):
            pass

        def parsebytes(self, raw):
            raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(api, "BytesParser", Exploding)
    result = parse(eml("Subject: x"))
    assert (result.status, result.email) == ("failed", None)
    assert [(i.code, i.step, i.severity) for i in result.issues] == [("parse_failed", "parse", "error")]
    assert "RecursionError" in result.issues[0].message
    assert_invariants(result)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\x00\xff\xfe binary garbage \r\n\r\n\x80",
        b"no header separator at all",
        b"Subject: only headers",
        b"Content-Type: text/plain; charset=\n\nx",
        b"Content-Type: ;;;\nContent-Transfer-Encoding: \n\n\xff",
    ],
)
def test_odd_input_never_raises(raw):
    result = parse(raw)
    assert result.status in ("complete", "partial")
    assert_invariants(result)
    assert parse(raw).to_json() == result.to_json()


def test_html_root_has_html_and_link_placeholders():
    result = parse(eml("Content-Type: text/html; charset=utf-8", body=b"<p>Hi</p>\n"))
    assert_invariants(result)
    variant = result.email.body.variants[0]
    assert (variant.kind, variant.decoded.text) == ("html", "<p>Hi</p>\n")
    assert (variant.text_from_html.status, variant.text_from_html.text) == ("skipped", None)
    assert (variant.links.status, variant.links.count) == ("skipped", None)
    assert [(i.code, i.step) for i in result.issues] == [("not_yet_implemented", "html"), ("not_yet_implemented", "links")]
    assert result.status == "complete"


def test_quoted_printable_root_is_a_placeholder():
    result = parse(eml("Content-Type: text/plain", "Content-Transfer-Encoding: Quoted-Printable", body=b"caf=E9\n"))
    assert_invariants(result)
    part = result.email.part("1")
    assert (part.transfer_encoding, part.transfer_status, part.size.encoded, part.size.decoded, part.sha256) == (
        "quoted-printable", "skipped", 7, None, None,
    )
    assert result.email.body.variants[0].decoded.status == "skipped"
    assert codes(result) == ["not_yet_implemented", "not_yet_implemented"]


def test_multipart_root_is_a_container_placeholder():
    raw = eml(
        'Content-Type: multipart/alternative; boundary="b"',
        body=b"preamble\n--b\nContent-Type: text/plain\n\nhi\n--b--\n",
    )
    result = parse(raw)
    assert_invariants(result)
    assert [(p.part_id, p.role, p.transfer_status, p.size) for p in result.email.parts] == [("1", "container", None, None)]
    assert result.email.parts[0].params == {"boundary": "b"}
    assert result.coverage.mime == "skipped"
    assert result.email.body.variants == []
    assert [(i.code, i.step, i.part_id) for i in result.issues] == [("not_yet_implemented", "parts", "1")]


def test_attachment_root_gets_an_attachment_entry():
    raw = eml(
        "Content-Type: application/octet-stream",
        'Content-Disposition: attachment; filename="data.bin"',
        body=b"\x00\x01\x02",
    )
    result = parse(raw)
    assert_invariants(result)
    part = result.email.part("1")
    assert (part.role, part.role_reason, part.filename, part.disposition) == (
        "attachment", "disposition_attachment", "data.bin", "attachment",
    )
    attachment = result.email.attachment("1")
    assert (attachment.size_bytes, attachment.sha256, attachment.decoded.status) == (3, part.sha256, "skipped")
    assert result.email.body.variants == []


def test_message_rfc822_root_is_an_attached_message():
    result = parse(eml("Content-Type: message/rfc822", body=b"Subject: inner\n\ninner body\n"))
    assert_invariants(result)
    part = result.email.part("1")
    assert (part.role, part.role_reason, part.transfer_status, part.size) == ("attached_message", "message_rfc822", None, None)
    assert result.email.attachment("1").role == "attached_message"
    assert codes(result) == ["attached_message_not_normalized"]
    assert result.status == "complete"


@pytest.mark.parametrize(
    "raw",
    [
        b"Content-Type: message/delivery-status\n\nReporting-MTA: dns; mx.example.org\n\nAction: failed\n",
        b"Content-Type: message/partial; id=abc; number=1\n\nSubject: inner\n\nbody\n",
        b"Content-Type: message/external-body; access-type=URL\n\nContent-Type: text/plain\n\n",
    ],
)
def test_other_message_types_do_not_fail(raw):
    # Regression: the library parses these bodies as nested headers; this used to end in parse_failed.
    result = parse(raw)
    assert_invariants(result)
    assert result.status == "complete"
    part = result.email.part("1")
    assert (part.role, part.role_reason, part.transfer_status, part.size, part.sha256) == (
        "attachment", "other_type", "skipped", None, None,
    )
    assert result.email.attachment("1").decoded.status == "skipped"
    assert "parse_failed" not in codes(result)


@pytest.mark.parametrize(
    ("declared", "content_type", "source"),
    [
        ("text/plain (a comment); charset=utf-8", "text/plain", "header"),  # regression: comment was kept
        ("Text/Plain ; charset=utf-8", "text/plain", "header"),
        ("text/html;charset=utf-8", "text/html", "header"),
        ("garbage", "text/plain", "default"),
        ("text/", "text/plain", "default"),
        ("text/plain/extra", "text/plain", "default"),
        ('"text/plain"', "text/plain", "default"),
        ("", "text/plain", "default"),
    ],
)
def test_content_type_and_its_source(declared, content_type, source):
    result = parse(eml(f"Content-Type: {declared}", body=b"hi\n"))
    assert_invariants(result)
    part = result.email.part("1")
    assert (part.content_type, part.content_type_source, part.role) == (content_type, source, "body")
