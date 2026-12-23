"""The two analyst nodes. They run at the same time, and neither sees the other's result."""

from collections.abc import Awaitable, Callable

from decoyai_pipeline.adapters.agent_inputs import to_attacker_input, to_linguistic_input
from decoyai_pipeline.agents.interfaces import AttackerAgent, LinguisticAgent
from decoyai_pipeline.contracts.state import State
from decoyai_pipeline.execution.safe_call import call_analyst


def make_linguistic_node(agent: LinguisticAgent) -> Callable[[State], Awaitable[dict]]:
    async def linguistic_node(state: State) -> dict:
        given = to_linguistic_input(state["parsed"])
        return {"linguistic_result": await call_analyst("linguistic", agent, given)}

    return linguistic_node


def make_attacker_node(agent: AttackerAgent) -> Callable[[State], Awaitable[dict]]:
    async def attacker_node(state: State) -> dict:
        given = to_attacker_input(state["parsed"])
        return {"attacker_result": await call_analyst("attacker", agent, given)}

    return attacker_node
