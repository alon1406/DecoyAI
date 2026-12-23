"""Tests for graph/routing.py: the one rule that prevents an endless loop."""

import pytest

from decoyai_pipeline.contracts.results import SupervisorDecision, VerificationRequest
from decoyai_pipeline.graph.routing import after_orchestrator

REQUEST = VerificationRequest(question="Who owns the domain?")
ASK = SupervisorDecision(status="ok", action="request_verification", requests=[REQUEST])
FINISH = SupervisorDecision(status="ok", action="finish", verdict="legitimate")
FAILED = SupervisorDecision(status="failed", action="finish", error="KeyError")


@pytest.mark.parametrize("decisions, requests, verification_round, expected", [
    ([ASK], [REQUEST], 1, "verification_l2"),
    ([ASK, ASK], [REQUEST], 2, "finalize"),    # the extra round was used
    ([ASK], [REQUEST], 0, "finalize"),         # L1 never ran
    ([ASK], [], 1, "finalize"),                # no active request
    ([FINISH], [], 1, "finalize"),
    ([ASK, FINISH], [REQUEST], 1, "finalize"),  # only the last decision counts
    ([FAILED], [REQUEST], 1, "finalize"),
])
def test_l2_needs_a_new_request_and_an_unused_round(decisions, requests, verification_round,
                                                    expected):
    assert after_orchestrator({"supervisor_decisions": decisions,
                               "verification_requests": requests,
                               "verification_round": verification_round}) == expected
