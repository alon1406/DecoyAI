"""S3 header rules (contract §3.3; decision log E1, D18–D20). All messages are synthetic."""

from __future__ import annotations

import pytest

from decoyai.parser import parse
from decoyai.parser.headers import header_value
from tests.parser.support import assert_invariants, codes, eml


def _headers(raw: bytes):
    result = parse(raw)
    assert_invariants(result)
    return result, result.email.headers


def test_lf_folding_is_kept_in_source_value_and_unfolded_in_value():
    _, headers = _headers(eml("Subject: first line", "\tsecond line", " third"))
    assert headers[0].source_value == "first line\n\tsecond line\n third"
    assert headers[0].value == "first line\tsecond line third"


def test_crlf_folding_is_kept_in_source_value():
    raw = eml("Subject: first", " second", "To: a@example.org", newline=b"\r\n")
    _, headers = _headers(raw)
    assert headers[0].source_value == "first\r\n second"
    assert headers[0].value == "first second"
    assert headers[1].source_value == "a@example.org"


def test_leading_whitespace_dropped_trailing_kept_value_trimmed():
    _, headers = _headers(eml("X-Padded:   padded value  \t", "X-Blank:     ", "X-Empty:"))
    assert headers[0].source_value == "padded value  \t"
    assert headers[0].value == "padded value"
    assert (headers[1].source_value, headers[1].value) == ("", "")
    assert (headers[2].source_value, headers[2].value) == ("", "")


def test_every_occurrence_in_file_order_with_names_as_written():
    _, headers = _headers(eml("Received: one", "list-help: <mailto:x@example.org>", "Received: two", "RECEIVED: three"))
    assert [(h.index, h.name, h.value) for h in headers] == [
        (0, "Received", "one"),
        (1, "list-help", "<mailto:x@example.org>"),
        (2, "Received", "two"),
        (3, "RECEIVED", "three"),
    ]


@pytest.mark.parametrize(
    ("source", "value"),
    [
        ("=?utf-8?q?caf=C3=A9_ok?=", "café ok"),
        ("=?UTF-8?B?w6l0w6k=?=", "été"),
        ("=?utf-8?b?w6l0w6k?=", "été"),  # missing padding is tolerated
        ("=?utf-8?q?a?= =?utf-8?q?b?=", "ab"),  # whitespace between encoded-words is dropped
        ("=?utf-8?q?a?=\n =?utf-8?q?b?=", "ab"),  # also when it was a fold
        ("Re: =?iso-8859-1?q?Caf=E9?= now", "Re: Café now"),
        ("=?utf-8*en?q?hi?=", "hi"),  # RFC 2231 language suffix
        ("=?windows-1255?b?+ezl7Q==?=", "שלום"),
        ("plain text only", "plain text only"),
    ],
)
def test_encoded_words_decode_through_the_allowlist(source, value):
    issues = []
    assert header_value(source, lambda code, label: issues.append(code)) == value
    assert issues == []


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("=?x-unknown?q?abc?=", "header_encoded_word_unknown_charset"),
        ("=?unicode_escape?q?caf\\u00e9?=", "header_encoded_word_unknown_charset"),
        ("=?utf-7?q?+AGEAYgBj-?=", "header_encoded_word_unknown_charset"),
        ("=?utf-8?b?/w==?=", "header_encoded_word_undecodable"),  # 0xFF is not UTF-8
        ("=?utf-8?q?a=ZZ?=", "header_encoded_word_undecodable"),  # malformed Q escape
        ("=?utf-8?b?a$bc?=", "header_encoded_word_undecodable"),  # not base64
    ],
)
def test_problem_encoded_words_are_kept_as_written(source, code):
    issues = []
    assert header_value(source, lambda c, label: issues.append(c)) == source
    assert issues == [code]


def test_unknown_charset_issue_is_recorded_at_the_header():
    result, headers = _headers(eml("From: a@example.org", "Subject: =?unicode_escape?q?caf\\u00e9?= =?x-unknown?q?b?="))
    assert headers[1].value == "=?unicode_escape?q?caf\\u00e9?= =?x-unknown?q?b?="
    problems = [issue for issue in result.issues if issue.step == "headers"]
    assert [(i.code, i.header_index, i.part_id, i.severity) for i in problems] == [
        ("header_encoded_word_unknown_charset", 1, None, "warning")
    ]
    assert result.email.message.subject.value == headers[1].value
    assert result.status == "complete"


def test_raw_utf8_bytes_are_decoded_without_issue():
    result, headers = _headers(eml(b"Subject: caf\xc3\xa9 \xe2\x80\x93 ok"))
    assert headers[0].source_value == "café – ok"
    assert "header_bytes_not_utf8" not in codes(result)


def test_non_utf8_bytes_are_mapped_as_latin1_with_an_issue():
    result, headers = _headers(eml("From: a@example.org", b"Subject: caf\xe9"))
    assert headers[1].source_value == "café"
    assert headers[1].value == "café"
    issue = next(i for i in result.issues if i.code == "header_bytes_not_utf8")
    assert (issue.step, issue.header_index, issue.severity) == ("headers", 1, "warning")
