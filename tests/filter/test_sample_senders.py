"""Sample sender domains, as if the Parser had returned them (Stage 6).

The blacklist here is a small fake list, so the test needs no network
and does not change when the real list changes.
"""
import csv
from pathlib import Path

import pytest

from decoyai.filter.domains import normalize_domain
from decoyai.filter.filter import Filter
from decoyai.filter.schemas import ParsedEmail
from decoyai.filter.template import decision_from_template

DATA = Path(__file__).parent / "data"


def read_blacklist():
    lines = (DATA / "sample_blacklist.txt").read_text(encoding="utf-8").splitlines()
    return [normalize_domain(line) for line in lines
            if line.strip() and not line.startswith("#")]


def read_senders():
    with open(DATA / "sample_senders.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


FILTER = Filter([(d, "phishing_database") for d in read_blacklist()],
                "2026-12-09T08:00:00Z")
ROWS = read_senders()


def case_name(row):
    """Name shown by pytest: input -> expected (case)."""
    sender = row["sender_domain"] or "(empty)"
    return f'{sender} -> {row["expected"]} ({row["case"]})'


@pytest.mark.parametrize("row", ROWS, ids=[case_name(row) for row in ROWS])
def test_sample_sender(row):
    result = FILTER.check(ParsedEmail(sender_domain=row["sender_domain"]))
    assert result.decision == row["expected"]
    if result.decision == "phishing":
        assert decision_from_template(result).classification == "Phishing"


def test_samples_cover_both_outcomes():
    assert {row["expected"] for row in ROWS} == {"phishing", "not_detected"}
