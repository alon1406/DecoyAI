"""Tests for adapters/filter_input.py: ParseResult -> sender domain.

Every case is shown in the input / expected / got table at the end of the run.
"""

import pytest
from decoyai.email_parser import ParseResult, parse

from decoyai_pipeline.adapters.filter_input import sender_domain_of


def mail(from_header: str | None) -> ParseResult:
    """Build a tiny email with the given From header (None = no From) and parse it."""
    lines = []
    if from_header is not None:
        lines.append(f"From: {from_header}")
    lines += ["To: me@example.com", "Subject: test", "", "hello"]
    return parse("\r\n".join(lines).encode())


# (From header, expected sender domain); None = no From header at all
CASES = [
    ("security@mail.evil.com", "mail.evil.com"),                  # plain address
    ("Bank Support <support@bank-alerts.com>", "bank-alerts.com"),  # with display name
    (None, ""),                                                   # no From header
    # The approved rule: the first address of the first From header.
    ("a@one.example, b@two.example", "one.example"),
    ("a@one.example\r\nFrom: b@two.example", "one.example"),
    ('"b@two.example" <a@one.example>', "one.example"),            # a name is not an address
    ('"b@two.example"@one.example', "one.example"),               # split at the last @
    # The same rule, where it misses the real sender. Known: see docs/limitations.md.
    ("b@two.example <a@one.example>", "two.example"),
    ("Bank, Inc. <a@one.example>", ""),
]


def case_name(from_header: str | None, expected: str) -> str:
    """Name shown by pytest: input -> expected."""
    return f"{from_header or '(no From)'} -> {expected or '(empty)'}"


@pytest.mark.parametrize("from_header, expected", CASES,
                         ids=[case_name(*case) for case in CASES])
def test_sender_domain_of(record, from_header, expected):
    got = sender_domain_of(mail(from_header))
    record(f"From: {from_header}" if from_header else "(no From header)",
           f"domain {expected or '(empty)'}", f"domain {got or '(empty)'}")
    assert got == expected
