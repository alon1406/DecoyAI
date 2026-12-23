"""What an agent looks like to the pipeline.

An agent is an async function: it gets one input contract and returns one result
contract. It knows nothing about LangGraph, the State or the other agents, so any
agent can be replaced without touching the graph.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from decoyai_pipeline.contracts.inputs import (
    AttackerInput,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    SupervisorDecision,
    VerificationResult,
)

LinguisticAgent = Callable[[LinguisticInput], Awaitable[AnalysisResult]]
AttackerAgent = Callable[[AttackerInput], Awaitable[AnalysisResult]]
VerificationAgent = Callable[[VerificationInput], Awaitable[VerificationResult]]
OrchestratorAgent = Callable[[OrchestratorInput], Awaitable[SupervisorDecision]]


@dataclass(frozen=True)
class Agents:
    """The four agents of one pipeline. Passed in from outside, never imported by a node."""

    linguistic: LinguisticAgent
    attacker: AttackerAgent
    verification: VerificationAgent  # one agent for both levels, l1 and l2
    orchestrator: OrchestratorAgent
