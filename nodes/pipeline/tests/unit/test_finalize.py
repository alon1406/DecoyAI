"""Tests for nodes/finalize.py: the explanations and the failure of the Parser.

The verdict and the reason of every path are tested in integration/test_graph.py.
"""

import re
from typing import get_args

import pytest
from decoyai.email_parser import parse

from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    Failure,
    Reason,
    SupervisorDecision,
    VerificationResult,
)
from decoyai_pipeline.contracts.state import initial_state
from decoyai_pipeline.nodes.finalize import EXPLANATIONS, finalize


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
], ids=["3 sentences", "no stop", "dots inside words", "60 words"])
def test_explanation_within_the_limits_is_used(text):
    final = final_of(text)
    assert final.explanation == text
    assert explanation_notes(final) == []


@pytest.mark.parametrize("text, problem", [
    ("One. Two. Three. Four.", "is too long"),
    ("One\nTwo\nThree\nFour", "is too long"),
    (" ".join(["word"] * 61), "is too long"),
    ("", "is missing"),
    ("  \n ", "is missing"),
], ids=["4 sentences", "4 lines", "61 words", "empty", "blank"])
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
    assert text.isascii() and len(text.split()) <= 60
    assert len(re.findall(r"[.!?](?:\s|$)", text)) <= 3


def test_every_reason_has_an_explanation():
    elsewhere = {"filter_match",           # the text comes from the Filter
                 "orchestrator_decision",  # one text per verdict
                 "pipeline_error"}         # set by the run wrapper, in Stage 5
    assert set(get_args(Reason)) - elsewhere <= set(EXPLANATIONS)


def test_parser_failure_is_named_by_its_issue_code():
    raw = b"x" * (25 * 1024 * 1024 + 1)
    final = finalize(initial_state("run-1", raw) | {"parsed": parse(raw)})["final"]
    assert final.failures == (Failure(component="parser", error="input_too_large"),)
