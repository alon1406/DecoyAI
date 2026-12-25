"""Tests for nodes/finalize.py: the explanations and the failure of the Parser.

The verdict and the reason of every path are tested in integration/test_graph.py.
"""

import re
from typing import get_args

import pytest
from decoyai.parser import parse
from decoyai.filter.schemas import FilterResult
from decoyai.filter.template import decision_from_template

from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    Failure,
    Reason,
    SupervisorDecision,
    VerificationResult,
)
from decoyai_pipeline.contracts.state import initial_state
from decoyai_pipeline.execution.runner import EMERGENCY_EXPLANATION
from decoyai_pipeline.nodes.finalize import EXPLANATIONS, MAX_CHARACTERS, finalize


def final_of(explanation: str, verdict: str = "legitimate", uncertainty: str | None = None):
    """The final result when the Orchestrator decided with this explanation."""
    raw = b"From: a@x.example\r\n\r\nhello"
    return finalize(initial_state("run-1", raw) | {
        "parsed": parse(raw), "filter_error": "FilterUnavailable",
        "linguistic_result": AnalysisResult(agent="linguistic", status="ok"),
        "attacker_result": AnalysisResult(agent="attacker", status="ok"),
        "verification_l1": VerificationResult(level="l1", status="ok"),
        "supervisor_decisions": [SupervisorDecision(
            status="ok", action="finish", verdict=verdict, uncertainty=uncertainty,
            explanation=explanation)],
    })["final"]


def explanation_notes(final) -> list[str]:
    return [note for note in final.limitations if note.startswith("orchestrator: ")]


@pytest.mark.parametrize("text", [
    "One. Two! Three?",
    "No final stop",
    "The link opens evil.example/login.php, version 2.5, not the bank.",  # dots inside words
    " ".join(["word"] * 60),
    " ".join(["wordwordw"] * 60),                                         # 599 characters
    "x" * 600,
    "Mail from Dr. Smith at Acme Inc. asks for payment. It is unusual. Do not pay.",
    "It names a service, e.g. a bank, i.e. a common trick. Mr. and Mrs. Lee are made up. Stop.",
    "It copies the U.S. Post. The link, the logo, etc. are fake. It came from Acme Inc.",
], ids=["3 sentences", "no stop", "dots inside words", "60 words", "60 long words",
        "600 characters", "titles and company", "Latin abbreviations", "ends with one"])
def test_explanation_within_the_limits_is_used(text):
    final = final_of(text)
    assert final.explanation == text
    assert explanation_notes(final) == []


@pytest.mark.parametrize("text, problem", [
    ("One. Two. Three. Four.", "is too long"),
    ("One\nTwo\nThree\nFour", "is too long"),
    (" ".join(["word"] * 61), "is too long"),
    ("x" * 601, "is too long"),                                           # no spaces
    ("https://evil.example/" + "a" * 5000, "is too long"),
    ("Ask Dr. Lee. Two. Three. Four.", "is too long"),
    ("It is from Acme Inc. It is fake. Do not pay. Stop.", "is too long"),
    ("", "is missing"),
    ("  \n ", "is missing"),
], ids=["4 sentences", "4 lines", "61 words", "601 characters", "long link",
        "4 sentences with a title", "4 sentences, one ends with Inc.", "empty", "blank"])
@pytest.mark.parametrize("verdict, uncertainty", [
    ("phishing", None), ("legitimate", None),
    ("suspicious", "insufficient_evidence"), ("suspicious", "conflicting_evidence")])
def test_other_explanations_are_replaced_and_the_verdict_stays(text, problem, verdict,
                                                              uncertainty):
    final = final_of(text, verdict, uncertainty)
    assert final.verdict == verdict
    assert final.explanation == EXPLANATIONS[uncertainty or verdict]
    assert explanation_notes(final) == [
        f"orchestrator: its explanation {problem}, so a fixed text is used"]


@pytest.mark.parametrize("name", EXPLANATIONS)
def test_fixed_explanations_keep_the_limits(name):
    text = EXPLANATIONS[name]
    assert text.isascii() and len(text.split()) <= 60 and len(text) <= MAX_CHARACTERS
    assert len(re.findall(r"[.!?](?:\s|$)", text)) <= 3


def test_explanation_of_the_filter_keeps_the_limits_with_the_longest_domain():
    longest = ".".join(["a" * 63] * 3 + ["b" * 61])  # 253 characters, the limit of DNS
    text = decision_from_template(FilterResult(
        decision="phishing", matched_domain=longest, sources=["phishing_database"])).explanation
    assert longest in text
    assert len(text) <= MAX_CHARACTERS and len(text.split()) <= 60


# The user sees only the verdict and this text, so they must never contradict each other.
# These words are written out here, not taken from the code.

def test_only_a_legitimate_decision_is_explained_as_legitimate():
    assert "is legitimate" in EXPLANATIONS["legitimate"]
    assert "is phishing" in EXPLANATIONS["phishing"]
    for name, text in {**EXPLANATIONS, "pipeline_error": EMERGENCY_EXPLANATION}.items():
        text = text.replace("not enough evidence to decide if this email is safe", "")
        if name != "legitimate":
            assert not re.search(r"legitimate|harmless|trust|safe|no problem", text)
        if name != "phishing":
            assert "is phishing" not in text


@pytest.mark.parametrize("name", ["parse_failed", "analysis_unavailable", "orchestrator_failed",
                                  "no_valid_decision", "insufficient_evidence",
                                  "conflicting_evidence", "pipeline_error"])
def test_explanation_of_every_uncertain_result_asks_for_caution(name):
    text = {**EXPLANATIONS, "pipeline_error": EMERGENCY_EXPLANATION}[name]
    assert text.endswith("with caution.")


def test_email_that_could_not_be_parsed_is_explained_as_not_analyzed():
    raw = b"x" * (25 * 1024 * 1024 + 1)
    final = finalize(initial_state("run-1", raw) | {"parsed": parse(raw)})["final"]
    assert (final.verdict, final.reason) == ("suspicious", "parse_failed")
    assert final.explanation == (
        "The email could not be read, so it was not analyzed. Treat it with caution.")


def test_every_reason_has_an_explanation():
    elsewhere = {"filter_match",           # the text comes from the Filter
                 "orchestrator_decision",  # one text per verdict
                 "pipeline_error"}         # set by the run wrapper, in Stage 5
    assert set(get_args(Reason)) - elsewhere <= set(EXPLANATIONS)


def test_parser_failure_is_named_by_its_issue_code():
    raw = b"x" * (25 * 1024 * 1024 + 1)
    final = finalize(initial_state("run-1", raw) | {"parsed": parse(raw)})["final"]
    assert final.failures == (Failure(component="parser", error="input_too_large"),)
