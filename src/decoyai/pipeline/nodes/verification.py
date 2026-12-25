"""The two verification nodes. Both use the same agent, at a different level."""

from collections.abc import Awaitable, Callable

from decoyai.agents.interfaces import VerificationAgent
from decoyai.contracts.results import VerificationResult
from decoyai.pipeline.adapters.agent_inputs import to_verification_input
from decoyai.pipeline.safe_call import call_verification
from decoyai.pipeline.state import State

FAILED = ("failed", "timeout")


def make_verification_l1_node(agent: VerificationAgent) -> Callable[[State], Awaitable[dict]]:
    """One shared verification of what both analysts found."""

    async def verification_l1_node(state: State) -> dict:
        analyses = (state["linguistic_result"], state["attacker_result"])
        if all(analysis.status in FAILED for analysis in analyses):
            # Nothing to verify. The round stays 0, because the verifier was not called.
            return {"verification_l1": VerificationResult(level="l1", status="skipped")}
        result = await call_verification(agent, to_verification_input(state, "l1"))
        return {"verification_l1": result, "verification_round": 1}

    return verification_l1_node


def make_verification_l2_node(agent: VerificationAgent) -> Callable[[State], Awaitable[dict]]:
    """A deeper verification of the questions the Orchestrator asked."""

    async def verification_l2_node(state: State) -> dict:
        result = await call_verification(agent, to_verification_input(state, "l2"))
        # Also after a failure, so the extra round can be used only once.
        return {"verification_l2": result, "verification_round": 2}

    return verification_l2_node
