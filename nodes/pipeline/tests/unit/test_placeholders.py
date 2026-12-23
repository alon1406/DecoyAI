"""Tests for agents/: the placeholders, and replacing them."""

import asyncio
from dataclasses import FrozenInstanceError, fields, replace

import pytest

from decoyai_pipeline.agents.interfaces import Agents
from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.inputs import (
    AttackerInput,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    SupervisorDecision,
    VerificationRequest,
    VerificationResult,
)
from decoyai_pipeline.execution.safe_call import (
    call_analyst,
    call_orchestrator,
    call_verification,
)

LINGUISTIC = LinguisticInput(subject="Hi", body="hello", limitations=())
ATTACKER = AttackerInput(subject="Hi", body="hello", sender=(), reply_to=None, links=None,
                         limitations=())
ANALYSES = {"linguistic_result": AnalysisResult(agent="linguistic", status="not_implemented"),
            "attacker_result": AnalysisResult(agent="attacker", status="not_implemented")}
L1 = VerificationInput(level="l1", sender_domain=None, links=None, limitations=(), **ANALYSES)
L1_RESULT = VerificationResult(level="l1", status="not_implemented")
L2 = VerificationInput(level="l2", sender_domain=None, links=None, limitations=(), **ANALYSES,
                       l1_result=L1_RESULT, requests=[VerificationRequest(question="Who?")])
ORCHESTRATOR = OrchestratorInput(verification_l1=L1_RESULT, verification_round=1,
                                 limitations=(), **ANALYSES)


def run_all(agents: Agents) -> list:
    """Call every agent the way the nodes will, and verification at both levels."""
    async def calls():
        return [await call_analyst("linguistic", agents.linguistic, LINGUISTIC),
                await call_analyst("attacker", agents.attacker, ATTACKER),
                await call_verification(agents.verification, L1),
                await call_verification(agents.verification, L2),
                await call_orchestrator(agents.orchestrator, ORCHESTRATOR)]
    return asyncio.run(calls())


def test_placeholders_return_valid_results_that_claim_nothing():
    assert run_all(PLACEHOLDERS) == [
        AnalysisResult(agent="linguistic", status="not_implemented"),
        AnalysisResult(agent="attacker", status="not_implemented"),
        VerificationResult(level="l1", status="not_implemented"),
        VerificationResult(level="l2", status="not_implemented"),
        SupervisorDecision(status="not_implemented", action="finish"),
    ]


def test_agents_needs_all_four_and_cannot_be_changed():
    assert [field.name for field in fields(Agents)] == [
        "linguistic", "attacker", "verification", "orchestrator"]
    with pytest.raises(TypeError):
        Agents(linguistic=PLACEHOLDERS.linguistic)
    with pytest.raises(FrozenInstanceError):
        PLACEHOLDERS.linguistic = PLACEHOLDERS.attacker


def test_one_agent_can_be_replaced_and_the_others_stay():
    async def real(given: LinguisticInput) -> AnalysisResult:
        return AnalysisResult(agent="linguistic", status="ok", suspicions=[f"Read: {given.body}"])

    agents = replace(PLACEHOLDERS, linguistic=real)
    results = run_all(agents)
    assert results[0].suspicions == ("Read: hello",)
    assert results[1:] == run_all(PLACEHOLDERS)[1:]


def test_an_agent_can_be_an_object_with_its_own_settings():
    """A real agent will hold a model client. It is still just an async callable."""
    class Analyst:
        def __init__(self, prefix: str):
            self.prefix = prefix

        async def analyze(self, given: AttackerInput) -> AnalysisResult:
            return AnalysisResult(agent="attacker", status="ok",
                                  suspicions=[self.prefix + given.subject])

    agents = replace(PLACEHOLDERS, attacker=Analyst("Subject: ").analyze)
    assert run_all(agents)[1].suspicions == ("Subject: Hi",)
