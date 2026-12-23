"""Tests for the graph: every path through the graph.

The Filter is built in memory with two listed domains: no database, no network.
Every case is shown in the input / expected / got table at the end of the run.
"""

from pathlib import Path

import pytest
from phishfilter.filter import Filter

from decoyai_pipeline.graph.builder import build_graph

DATA = Path(__file__).parent.parent / "data"

LISTED = [
    ("evil-login.com", "test"),
    # made-up domain for tests/data/blacklisted_phishing.eml; the reserved
    # ".example" ending can never be a real site (no real phishing domains here)
    ("secure-account-verify.example", "test"),
]


@pytest.fixture
def app():
    the_filter = Filter(LISTED, "2026-12-12T00:00:00Z")
    return build_graph(the_filter)


def email_from(sender: str | None) -> bytes:
    """A tiny raw email (bytes) with the given sender (None = no From header)."""
    lines = []
    if sender is not None:
        lines.append(f"From: {sender}")
    lines += ["To: me@example.com", "Subject: test", "", "hello"]
    return "\r\n".join(lines).encode()


# The three paths, in plain words (used for both "expected" and "got")
STOPPED = "Filter: PHISHING -> stopped"
NEXT = "Filter: not phishing -> next stage"
PARSER_FAILED = "Parser failed -> suspicious, Filter did not run"


def outcome(state: dict) -> str:
    """Which path the email really took, in the same words as above."""
    if "filter_result" not in state:
        return PARSER_FAILED
    if state["filter_result"].decision == "phishing":
        return STOPPED
    return NEXT


def test_listed_subdomain_stops_at_filter(app, record):
    state = app.invoke({"raw": email_from("security@mail.evil-login.com")})
    record("From: security@mail.evil-login.com", STOPPED, outcome(state))
    assert state["filter_result"].decision == "phishing"
    assert state["final"]["verdict"] == "phishing"
    assert state["final"]["decided_by"] == "filter"
    assert state["final"]["sources"] == ["test"]


def test_gmail_continues_to_agents(app, record):
    state = app.invoke({"raw": email_from("friend@gmail.com")})
    record("From: friend@gmail.com", NEXT, outcome(state))
    assert state["filter_result"].decision == "not_detected"
    assert state["final"]["verdict"] == "pending"


def test_parser_failure_is_suspicious_and_filter_never_runs(app, record):
    too_big = b"x" * (25 * 1024 * 1024 + 1)  # 1 byte over the 25 MiB limit
    state = app.invoke({"raw": too_big})
    record("file of 25 MiB + 1 byte", PARSER_FAILED, outcome(state))
    assert state["parsed"].status == "failed"
    assert "filter_result" not in state  # the Filter did not run
    assert state["final"]["verdict"] == "suspicious"
    assert state["final"]["decided_by"] == "parser"


def test_no_from_continues_with_empty_limitation(app, record):
    state = app.invoke({"raw": email_from(None)})
    result = state["filter_result"]
    has_empty_note = any("empty" in note for note in result.limitations)
    record("(no From header)", NEXT + " (domain empty)",
           outcome(state) + (" (domain empty)" if has_empty_note else ""))
    assert result.decision == "not_detected"
    assert has_empty_note
    assert state["final"]["verdict"] == "pending"


# ---------- sample .eml files in tests/data (synthetic, no links) ----------

# (file name, expected path, expected verdict)
SAMPLE_EMAILS = [
    ("blacklisted_phishing.eml", STOPPED, "phishing"),  # sender domain on the list
    ("legit_google.eml", NEXT, "pending"),              # accounts.google.com
    ("no_from.eml", NEXT, "pending"),                   # no From header
]


@pytest.mark.parametrize("file_name, path, verdict", SAMPLE_EMAILS,
                         ids=[f"{name} -> {verdict}" for name, _, verdict in SAMPLE_EMAILS])
def test_sample_email_file(app, record, file_name, path, verdict):
    raw = (DATA / file_name).read_bytes()  # bytes, like main.py
    state = app.invoke({"raw": raw})
    record(f"file {file_name}", path, outcome(state))
    assert state["parsed"].status == "complete"
    assert outcome(state) == path
    assert state["final"]["verdict"] == verdict
