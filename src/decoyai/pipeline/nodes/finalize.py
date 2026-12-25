"""The last node of every path. The only one that writes `final`.

The cases and their order are in architecture.md, section 7.
"""

import re

from decoyai.contracts.results import Failure, FinalResult, SupervisorDecision
from decoyai.filter.template import decision_from_template
from decoyai.pipeline.adapters.agent_inputs import limitations_of
from decoyai.pipeline.state import State

# Limits of an explanation written by the Orchestrator.
MAX_SENTENCES = 3
MAX_WORDS = 60
# 60 English words take about 360 characters. 600 leaves room for long domain names and
# only stops what the other two limits cannot see, such as a long text without spaces.
MAX_CHARACTERS = 600

# Stops that do not end a sentence: after these always, and after "Inc." and similar only
# if the text goes on in lower case. A short list on purpose, not a language library.
_ABBREVIATION = re.compile(
    r"\b(?:(?:Dr|Mr|Mrs|Ms|Prof|St|U\.S|vs|[Ee]\.g|[Ii]\.e)\.(?=\s)"
    r"|(?:Inc|Ltd|Co|Corp|etc)\.(?=\s+[a-z]))")

# Fixed explanations: one per reason, and one per verdict of the Orchestrator.
EXPLANATIONS = {
    "parse_failed":
        "The email could not be read, so it was not analyzed. Treat it with caution.",
    "analysis_unavailable":
        "The email could not be analyzed because of a technical problem. Treat it with caution.",
    "agents_not_implemented":
        "The email was not classified, because the analysis agents are not implemented yet.",
    "orchestrator_failed":
        "No decision was reached because of a technical problem. Treat the email with caution.",
    "no_valid_decision":
        "The analysis ended without a clear decision. Treat the email with caution.",
    "insufficient_evidence":
        "There was not enough evidence to decide if this email is safe. Treat it with caution.",
    "conflicting_evidence":
        "The evidence about this email is contradictory. Treat it with caution.",
    "phishing":
        "The analysis concluded that this email is phishing. "
        "Do not open its links or attachments, and do not reply.",
    "legitimate":
        "The analysis concluded that this email is legitimate.",
}

# Agents that were not really asked. Neither is a failure, and neither is a clean result.
DID_NOT_RUN = {
    "not_implemented": "not implemented yet, so it analyzed nothing",
    "skipped": "skipped, because both analyses failed",
}


def finalize(state: State) -> dict:
    verdict, decided_by, reason, explanation, notes = _outcome(state)
    return {"final": FinalResult(
        email_id=state["email_id"],
        verdict=verdict,
        explanation=explanation,
        decided_by=decided_by,
        reason=reason,
        limitations=[*limitations_of(state), *_agent_limitations(state), *notes],
        failures=_failures(state),
    )}


def _outcome(state: State) -> tuple[str, str, str, str, list[str]]:
    """(verdict, decided_by, reason, explanation, extra limitations)"""

    def fixed(verdict: str, decided_by: str, reason: str) -> tuple[str, str, str, str, list[str]]:
        return verdict, decided_by, reason, EXPLANATIONS[reason], []

    if state["parsed"].status == "failed":
        return fixed("suspicious", "parser", "parse_failed")

    checked = state.get("filter_result")
    if checked is not None and checked.decision == "phishing":
        explanation = decision_from_template(checked).explanation
        return "phishing", "filter", "filter_match", explanation, []

    if state["verification_l1"].status == "skipped":  # both analysts failed
        return fixed("suspicious", "pipeline", "analysis_unavailable")

    # Nobody analyzed the email, and a placeholder is part of the reason. Whatever the
    # Orchestrator decided, it had no analysis to decide from.
    analyses = {state["linguistic_result"].status, state["attacker_result"].status}
    if "ok" not in analyses and "not_implemented" in analyses:
        return fixed("pending", "pipeline", "agents_not_implemented")

    decision = state["supervisor_decisions"][-1]
    if decision.status == "not_implemented":
        return fixed("pending", "pipeline", "agents_not_implemented")
    if decision.status != "ok":
        return fixed("suspicious", "pipeline", "orchestrator_failed")
    if decision.verdict is None:  # it asked for verification that is not available any more
        return fixed("suspicious", "pipeline", "no_valid_decision")
    explanation, notes = _explanation_of(decision)
    reason = decision.uncertainty or "orchestrator_decision"
    return decision.verdict, "orchestrator", reason, explanation, notes


def _explanation_of(decision: SupervisorDecision) -> tuple[str, list[str]]:
    """The Orchestrator's own text if it fits the limits, otherwise the fixed text."""
    text = decision.explanation.strip()
    if (text and len(text) <= MAX_CHARACTERS and len(text.split()) <= MAX_WORDS
            and _count_sentences(text) <= MAX_SENTENCES):
        return text, []
    problem = "is too long" if text else "is missing"
    return (EXPLANATIONS[decision.uncertainty or decision.verdict],
            [f"orchestrator: its explanation {problem}, so a fixed text is used"])


def _count_sentences(text: str) -> int:
    """A sentence ends at a stop before a space, or at a line break."""
    text = _ABBREVIATION.sub("", text)
    return len([part for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()])


def _agent_results(state: State) -> list[tuple[str, object]]:
    """(node name, result) of every agent call so far, in order."""
    decisions = [("orchestrator", decision) for decision in state["supervisor_decisions"]]
    named = [("linguistic", state.get("linguistic_result")),
             ("attacker", state.get("attacker_result")),
             ("verification_l1", state.get("verification_l1")),
             *decisions[:1],
             ("verification_l2", state.get("verification_l2")),
             *decisions[1:]]
    return [(name, result) for name, result in named if result is not None]


def _agent_limitations(state: State) -> list[str]:
    """Which agents did not run, and what the others say they could not check."""
    limitations = []
    for name, result in _agent_results(state):
        if result.status in DID_NOT_RUN:
            limitations.append(f"{name}: {DID_NOT_RUN[result.status]}")
        limitations += [f"{name}: {note}" for note in getattr(result, "limitations", ())]
    return limitations


def _failures(state: State) -> list[Failure]:
    """Every technical failure of this run, also those that did not stop a decision."""
    failures = []
    if state["parsed"].status == "failed":
        # The Parser does not raise. Its issue code, such as "input_too_large", is the name.
        failures += [Failure(component="parser", error=issue.code)
                     for issue in state["parsed"].issues if issue.severity == "error"]
    if "filter_error" in state:
        failures.append(Failure(component="filter", error=state["filter_error"]))
    failures += [Failure(component=name, error=result.error)
                 for name, result in _agent_results(state) if result.error]
    return failures
