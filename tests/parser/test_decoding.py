"""S6 charset decoding (contract §4.2; D22, D31 approved, D41). All messages are synthetic."""

from __future__ import annotations

from decoyai.parser import parse
from tests.parser.support import assert_invariants, codes, eml

CP1252_TEXT = b"caf\xe9 \x93quoted\x94"  # valid windows-1252, not valid UTF-8


def _text_message(body: bytes, content_type: str | None):
    lines = ["From: a@example.org", "Subject: test"]
    if content_type is not None:
        lines.append(f"Content-Type: {content_type}")
    result = parse(eml(*lines, body=body))
    assert_invariants(result)
    return result, result.email.body.variants[0].decoded


def _decode_issues(result):
    return [(i.code, i.severity, i.part_id) for i in result.issues if i.step == "decode"]


def test_declared_charset():
    result, decoded = _text_message("café\n".encode(), "text/plain; charset=utf-8")
    assert (decoded.status, decoded.charset_declared, decoded.charset_used, decoded.charset_source) == (
        "complete", "utf-8", "utf-8", "declared",
    )
    assert decoded.text == "café\n"
    assert _decode_issues(result) == []
    assert result.status == "complete"


def test_alias_reports_canonical_name():
    _, decoded = _text_message(b"caf\xe9\n", 'text/plain; charset="Latin1"')
    assert (decoded.charset_declared, decoded.charset_used, decoded.charset_source) == ("Latin1", "iso-8859-1", "declared")
    assert decoded.text == "café\n"


def test_no_charset_uses_the_us_ascii_default():
    result, decoded = _text_message(b"plain ascii\n", "text/plain")
    assert (decoded.charset_declared, decoded.charset_used, decoded.charset_source) == (None, "us-ascii", "default")
    assert result.status == "complete"


def test_no_content_type_uses_the_rfc2045_default():
    result, decoded = _text_message(b"plain ascii\n", None)
    part = result.email.part("1")
    assert (part.content_type, part.content_type_source, part.params) == ("text/plain", "default", {})
    assert (decoded.charset_used, decoded.charset_source) == ("us-ascii", "default")


def test_unknown_label_falls_back_to_utf8():
    result, decoded = _text_message("café\n".encode(), "text/plain; charset=x-unknown")
    assert (decoded.status, decoded.charset_declared, decoded.charset_used, decoded.charset_source) == (
        "complete", "x-unknown", "utf-8", "fallback_utf8",
    )
    assert _decode_issues(result) == [("charset_unrecognized", "warning", "1")]
    assert result.status == "complete"


def test_unicode_escape_label_is_refused_and_text_is_not_rewritten():
    result, decoded = _text_message(b"caf\\u00e9\n", "text/plain; charset=unicode_escape")
    assert decoded.text == "caf\\u00e9\n"  # unicode_escape would have produced "café"
    assert (decoded.charset_used, decoded.charset_source) == ("utf-8", "fallback_utf8")
    assert _decode_issues(result) == [("charset_unrecognized", "warning", "1")]


def test_known_label_that_fails_falls_back_to_utf8_with_mismatch():
    result, decoded = _text_message("café\n".encode(), "text/plain; charset=us-ascii")
    assert (decoded.status, decoded.charset_used, decoded.charset_source) == ("complete", "utf-8", "fallback_utf8")
    assert _decode_issues(result) == [("charset_mismatch", "warning", "1")]


def test_undeclared_utf8_falls_back_with_mismatch():
    result, decoded = _text_message("café\n".encode(), "text/plain")
    assert (decoded.charset_used, decoded.charset_source) == ("utf-8", "fallback_utf8")
    assert _decode_issues(result) == [("charset_mismatch", "warning", "1")]
    assert result.status == "complete"


# D31 (approved 2026-12-09) -------------------------------------------------------------


def test_d31_last_resort_is_partial_and_makes_the_result_partial():
    result, decoded = _text_message(CP1252_TEXT, "text/plain; charset=utf-8")
    assert decoded.status == "partial"
    assert (decoded.charset_declared, decoded.charset_used, decoded.charset_source) == (
        "utf-8", "windows-1252", "fallback_windows_1252",
    )
    assert decoded.text == "café “quoted”"
    assert _decode_issues(result) == [("charset_mismatch", "warning", "1"), ("charset_guessed", "warning", "1")]
    assert result.status == "partial"


def test_d31_last_resort_without_declaration():
    result, decoded = _text_message(CP1252_TEXT, "text/plain")
    assert (decoded.status, decoded.charset_used, decoded.charset_source) == (
        "partial", "windows-1252", "fallback_windows_1252",
    )
    assert _decode_issues(result) == [("charset_mismatch", "warning", "1"), ("charset_guessed", "warning", "1")]
    assert result.status == "partial"


def test_d31_last_resort_with_unrecognized_label():
    result, decoded = _text_message(CP1252_TEXT, "text/plain; charset=unknown-8bit")
    assert (decoded.status, decoded.charset_used) == ("partial", "windows-1252")
    assert _decode_issues(result) == [("charset_unrecognized", "warning", "1"), ("charset_guessed", "warning", "1")]


def test_d31_declared_windows_1252_that_decodes_is_complete():
    result, decoded = _text_message(CP1252_TEXT, "text/plain; charset=windows-1252")
    assert (decoded.status, decoded.charset_declared, decoded.charset_used, decoded.charset_source) == (
        "complete", "windows-1252", "windows-1252", "declared",
    )
    assert decoded.text == "café “quoted”"
    assert _decode_issues(result) == []
    assert result.status == "complete"


def test_d31_declared_windows_1252_with_undefined_byte_is_partial():
    result, decoded = _text_message(b"caf\xe9 \x81", "text/plain; charset=windows-1252")
    assert (decoded.status, decoded.charset_used, decoded.charset_source) == (
        "partial", "windows-1252", "fallback_windows_1252",
    )
    assert decoded.text == "café \x81"  # the undefined byte is kept as U+0081
    assert _decode_issues(result) == [("charset_mismatch", "warning", "1"), ("charset_guessed", "warning", "1")]
    assert result.status == "partial"
    assert "charset_guessed" in codes(result)
