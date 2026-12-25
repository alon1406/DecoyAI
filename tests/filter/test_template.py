"""Tests for the template decision (Stage 5)."""
import re

import pytest

from decoyai.filter.filter import Filter
from decoyai.filter.schemas import FilterResult, ParsedEmail
from decoyai.filter.template import decision_from_template


def phishing_result(domain="evil-bank.example", sources=("phishing_database",)):
    return FilterResult(decision="phishing", sources=list(sources), matched_domain=domain)


def test_phishing_result_gives_phishing_with_domain_and_source():
    decision = decision_from_template(phishing_result())
    assert decision.classification == "Phishing"
    assert "evil-bank.example" in decision.explanation
    assert "Phishing.Database" in decision.explanation


def test_explanation_is_at_most_3_sentences_and_60_words():
    explanation = decision_from_template(phishing_result()).explanation
    assert len(explanation.split()) <= 60
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", explanation) if s.strip()]
    assert len(sentences) <= 3


@pytest.mark.parametrize("result", [
    FilterResult(decision="not_detected"),
    FilterResult(decision="phishing"),  # phishing without a matched domain
])
def test_no_explanation_without_a_phishing_match(result):
    with pytest.raises(ValueError):
        decision_from_template(result)


def test_end_to_end_subdomain_sender_explains_listed_domain():
    the_filter = Filter([("evil-bank.com", "phishing_database")], "2026-11-26T08:00:00Z")
    result = the_filter.check(ParsedEmail(sender_domain="mail.evil-bank.com"))
    decision = decision_from_template(result)
    assert decision.classification == "Phishing"
    assert "evil-bank.com" in decision.explanation
    assert "mail.evil-bank.com" not in decision.explanation
