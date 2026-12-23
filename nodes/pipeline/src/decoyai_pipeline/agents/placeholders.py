"""Agents that do nothing yet. They answer "not_implemented", which is not a failure.

They raise no suspicion and give no verdict, so nothing can mistake them for an analysis.
"""

from decoyai_pipeline.agents.interfaces import Agents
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


async def linguistic(given: LinguisticInput) -> AnalysisResult:
    return AnalysisResult(agent="linguistic", status="not_implemented")


async def attacker(given: AttackerInput) -> AnalysisResult:
    return AnalysisResult(agent="attacker", status="not_implemented")


async def verification(given: VerificationInput) -> VerificationResult:
    return VerificationResult(level=given.level, status="not_implemented")


async def orchestrator(given: OrchestratorInput) -> SupervisorDecision:
    return SupervisorDecision(status="not_implemented", action="finish")


PLACEHOLDERS = Agents(
    linguistic=linguistic,
    attacker=attacker,
    verification=verification,
    orchestrator=orchestrator,
)
