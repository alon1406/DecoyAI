"""The shared State that flows through the graph.

Every node receives the whole State and returns a dict with ONLY the
fields it filled. LangGraph merges that dict into the State.
"""

import operator
import time
from typing import Annotated, TypedDict

from decoyai.email_parser import ParseResult
from phishfilter.schemas import FilterResult

from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    FinalResult,
    SupervisorDecision,
    VerificationRequest,
    VerificationResult,
)


class State(TypedDict, total=False):
    """One run of one email. A field is missing until its node has run."""

    # Set by initial_state()
    email_id: str  # names this run; not the Message-ID of the email
    raw: bytes  # the raw .eml bytes
    started_at: float  # time.monotonic() at the start, for measurement only

    # Set by the parser node
    parsed: ParseResult

    # Set by the filter node: exactly one of the two
    filter_result: FilterResult  # the Filter could check
    filter_error: str  # it could not: "FilterUnavailable" or an exception class name

    # Set by the agent nodes
    linguistic_result: AnalysisResult
    attacker_result: AnalysisResult
    verification_l1: VerificationResult
    verification_l2: VerificationResult

    # These three start empty in initial_state()
    supervisor_decisions: Annotated[list[SupervisorDecision], operator.add]  # orchestrator adds
    verification_requests: list[VerificationRequest]  # orchestrator replaces: active ones only
    verification_round: int  # verification attempts: l1 sets 1, l2 sets 2

    # Set once, by the last node. A dict until finalize replaces the old nodes in Stage 4
    final: FinalResult | dict


def initial_state(email_id: str, raw: bytes) -> State:
    """The State at the start of one run. The caller creates email_id, exactly once.

    The lists are new objects on every call, so two emails never share them.
    """
    return State(
        email_id=email_id,
        raw=raw,
        started_at=time.monotonic(),
        supervisor_decisions=[],
        verification_requests=[],
        verification_round=0,
    )
