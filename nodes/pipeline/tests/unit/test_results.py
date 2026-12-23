"""Tests for contracts/results.py: what an agent and the pipeline may return."""

from itertools import product

import pytest
from pydantic import ValidationError

from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    Failure,
    FinalResult,
    SupervisorDecision,
    UserOutput,
    VerificationRequest,
    VerificationResult,
    to_user_output,
)

QUESTION = VerificationRequest(question="Does the link match the sender?")
EXAMPLES = [
    AnalysisResult(agent="linguistic", status="ok", suspicions=["Urgent tone."]),
    AnalysisResult(agent="attacker", status="timeout", error="TimeoutError"),
    QUESTION,
    VerificationResult(level="l1", status="skipped"),
    SupervisorDecision(status="ok", action="request_verification", requests=[QUESTION]),
    Failure(component="filter", error="FilterUnavailable"),
    FinalResult(email_id="run-1", verdict="phishing", explanation="Listed domain.",
                decided_by="filter", reason="filter_match"),
    UserOutput(verdict="pending", explanation="Not finished."),
]


# ---------- rules shared by every contract ----------

@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: type(e).__name__)
def test_json_round_trip_unknown_fields_and_immutability(example):
    contract = type(example)
    assert contract.model_validate_json(example.model_dump_json()) == example
    with pytest.raises(ValidationError, match="extra_forbidden"):
        contract.model_validate({**example.model_dump(), "surprise": 1})
    with pytest.raises(ValidationError, match="frozen"):
        setattr(example, next(iter(contract.model_fields)), "changed")


def test_lists_become_tuples_so_their_content_cannot_change():
    suspicions = ["Urgent tone."]
    result = AnalysisResult(agent="linguistic", status="ok", suspicions=suspicions)
    suspicions.append("added later")
    assert result.suspicions == ("Urgent tone.",)


def test_validation_error_does_not_quote_the_input():
    with pytest.raises(ValidationError) as caught:
        AnalysisResult(agent="linguistic", status="SECRET-EMAIL-TEXT")
    assert "SECRET" not in str(caught.value)


def test_object_built_without_validation_is_caught_when_validated_again():
    fake = AnalysisResult.model_construct(agent="attacker", status="failed",
                                          error="could not read the text")
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(fake)


# ---------- status and error ----------

@pytest.mark.parametrize("status, error, valid", [
    ("ok", None, True), ("not_implemented", None, True),
    ("failed", "KeyError", True), ("timeout", "TimeoutError", True),
    ("failed", None, False), ("timeout", None, False),
    ("ok", "KeyError", False), ("not_implemented", "KeyError", False),
])
def test_error_goes_only_with_failed_and_timeout(status, error, valid):
    def build():
        return AnalysisResult(agent="attacker", status=status, error=error)
    if valid:
        assert build().error == error
    else:
        with pytest.raises(ValidationError, match="error is required"):
            build()


@pytest.mark.parametrize("text", ["could not read hello@x.example", "KeyError: 'x'", "KeyError\n",
                                  "two words", "", "1Error", "E" * 101])
def test_error_refuses_free_text(text):
    with pytest.raises(ValidationError):
        AnalysisResult(agent="attacker", status="failed", error=text)
    with pytest.raises(ValidationError):
        Failure(component="filter", error=text)


def test_skipped_exists_only_for_verification():
    assert VerificationResult(level="l1", status="skipped").status == "skipped"
    with pytest.raises(ValidationError):
        AnalysisResult(agent="linguistic", status="skipped")
    with pytest.raises(ValidationError):
        SupervisorDecision(status="skipped", action="finish")


def test_analyst_cannot_return_a_verdict():
    with pytest.raises(ValidationError, match="extra_forbidden"):
        AnalysisResult(agent="linguistic", status="ok", verdict="phishing")


@pytest.mark.parametrize("question", ["", "   "])
def test_verification_request_needs_a_question(question):
    with pytest.raises(ValidationError):
        VerificationRequest(question=question)


# ---------- SupervisorDecision: the whole table ----------

VALID = {
    # (status ok?, action, verdict, has requests?, uncertainty)
    (True, "finish", "phishing", False, None),
    (True, "finish", "legitimate", False, None),
    (True, "finish", "suspicious", False, "insufficient_evidence"),
    (True, "finish", "suspicious", False, "conflicting_evidence"),
    (True, "request_verification", None, True, None),
    (False, "finish", None, False, None),
}
COMBINATIONS = list(product(
    ["ok", "not_implemented", "failed", "timeout"],
    ["finish", "request_verification"],
    ["phishing", "legitimate", "suspicious", None],
    [False, True],
    ["insufficient_evidence", "conflicting_evidence", None],
))


def test_every_decision_combination_is_accepted_or_rejected_as_approved():
    accepted = 0
    for status, action, verdict, has_requests, uncertainty in COMBINATIONS:
        values = {"status": status, "action": action, "verdict": verdict,
                  "requests": [QUESTION] if has_requests else [], "uncertainty": uncertainty,
                  "error": "SomeError" if status in ("failed", "timeout") else None}
        if (status == "ok", action, verdict, has_requests, uncertainty) in VALID:
            SupervisorDecision(**values)
            accepted += 1
        else:
            with pytest.raises(ValidationError):
                SupervisorDecision(**values)
    assert (accepted, len(COMBINATIONS)) == (8, 192)  # 5 with ok, 1 for each other status


# ---------- FinalResult and UserOutput ----------

SUSPICIOUS = ["parse_failed", "analysis_unavailable", "orchestrator_failed",
              "insufficient_evidence", "conflicting_evidence", "no_valid_decision",
              "pipeline_error"]
ALLOWED = {(reason, "suspicious") for reason in SUSPICIOUS} | {
    ("filter_match", "phishing"), ("agents_not_implemented", "pending"),
    ("orchestrator_decision", "phishing"), ("orchestrator_decision", "legitimate")}


@pytest.mark.parametrize("reason", sorted({reason for reason, _ in ALLOWED}))
@pytest.mark.parametrize("verdict", ["phishing", "legitimate", "suspicious", "pending"])
def test_reason_and_verdict_must_agree(reason, verdict):
    values = {"email_id": "run-1", "verdict": verdict, "explanation": "Text.",
              "decided_by": "pipeline", "reason": reason}
    if (reason, verdict) in ALLOWED:
        FinalResult(**values)
    else:
        with pytest.raises(ValidationError, match="does not allow"):
            FinalResult(**values)


PARTIAL_FAILURES = [Failure(component="attacker", error="KeyError"),
                    Failure(component="verification_l2", error="TimeoutError"),
                    Failure(component="filter", error="FilterUnavailable")]


@pytest.mark.parametrize("verdict", ["phishing", "legitimate"])
def test_partial_failures_do_not_overrule_a_decision_of_the_orchestrator(verdict):
    final = FinalResult(email_id="run-1", verdict=verdict, explanation="Text.",
                        decided_by="orchestrator", reason="orchestrator_decision",
                        failures=PARTIAL_FAILURES)
    assert (final.verdict, len(final.failures)) == (verdict, 3)


def test_user_output_has_only_the_verdict_and_the_explanation():
    final = FinalResult(
        email_id="run-1", verdict="suspicious", explanation="The email could not be analyzed.",
        decided_by="parser", reason="parse_failed", limitations=["internal note"],
        failures=[Failure(component="parser", error="ValueError")])
    assert set(UserOutput.model_fields) == {"verdict", "explanation"}
    assert to_user_output(final).model_dump() == {
        "verdict": "suspicious", "explanation": "The email could not be analyzed."}
