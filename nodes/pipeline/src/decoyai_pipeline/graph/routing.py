"""Routing functions: read the State and name the next node. They are not nodes."""

from decoyai_pipeline.contracts.state import State

ANALYSTS = ["linguistic", "attacker"]


def after_parser(state: State) -> str:
    if state["parsed"].status == "failed":
        return "finalize"
    return "filter"  # "complete" and "partial" both continue


def after_filter(state: State) -> str | list[str]:
    result = state.get("filter_result")  # missing if the Filter could not check
    if result is not None and result.decision == "phishing":
        return "finalize"
    return ANALYSTS  # both, at the same time


def after_verification_l1(state: State) -> str:
    if state["verification_l1"].status == "skipped":  # both analysts failed
        return "finalize"
    return "orchestrator"


def after_orchestrator(state: State) -> str:
    """L2 only if the Orchestrator asked for it now, and it was not used yet."""
    asked = state["supervisor_decisions"][-1].action == "request_verification"
    if asked and state["verification_requests"] and state["verification_round"] == 1:
        return "verification_l2"
    return "finalize"
