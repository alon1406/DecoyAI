"""The Orchestrator node: the only agent that classifies or asks for more verification."""

from collections.abc import Awaitable, Callable

from decoyai_pipeline.adapters.agent_inputs import to_orchestrator_input
from decoyai_pipeline.agents.interfaces import OrchestratorAgent
from decoyai_pipeline.contracts.state import State
from decoyai_pipeline.execution.safe_call import call_orchestrator


def make_orchestrator_node(agent: OrchestratorAgent) -> Callable[[State], Awaitable[dict]]:
    async def orchestrator_node(state: State) -> dict:
        decision = await call_orchestrator(agent, to_orchestrator_input(state))
        return {
            "supervisor_decisions": [decision],  # only the new one: the State adds it
            "verification_requests": list(decision.requests),  # replaces the earlier ones
        }

    return orchestrator_node
