"""Call an agent so that nothing it does can break the run of an email.

Every call returns a valid result contract. If the agent raises, returns the wrong
type or returns an invalid result, the caller gets a result that says so. Only the
exception class name is kept: an exception message may quote the email.

Nothing is retried and there is no time limit yet (architecture.md, section 11).
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from decoyai_pipeline.contracts.inputs import (
    AttackerInput,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai_pipeline.contracts.results import (
    AgentResult,
    AnalysisResult,
    SupervisorDecision,
    VerificationResult,
)


def error_name(error: BaseException) -> str:
    """The class name, or "Exception" if the name does not fit the ErrorName contract."""
    name = type(error).__name__
    return name if name.isascii() and name.isidentifier() and len(name) <= 100 else "Exception"


async def safe_call[Given, Result: AgentResult](
    agent: Callable[[Given], Awaitable[Result]],
    given: Given,
    contract: type[Result],
    failure_fields: dict[str, str],
    fits: Callable[[Result], bool] = lambda result: True,
) -> Result:
    """Run agent(given) and return a valid `contract`, whatever happens.

    failure_fields: what a failed result needs besides status and error.
    fits: a last check that the result answers this call.

    A cancelled run is not a failure of the agent, so its CancelledError passes through.
    """
    try:
        result = await agent(given)
        if not isinstance(result, contract):
            raise TypeError
        result = contract.model_validate(result)  # also re-checks unvalidated objects
        if not fits(result):
            raise ValueError
        return result
    except asyncio.CancelledError as error:
        # cancelling() counts the requests to cancel this task. With none, the agent let the
        # cancellation of its own subtask escape, and that is a failure like any other.
        if asyncio.current_task().cancelling():
            raise
        return contract(status="failed", error=error_name(error), **failure_fields)
    except TimeoutError as error:
        return contract(status="timeout", error=error_name(error), **failure_fields)
    except Exception as error:
        return contract(status="failed", error=error_name(error), **failure_fields)


# --- One function per kind of agent ---

async def call_analyst[Given: (LinguisticInput, AttackerInput)](
    name: Literal["linguistic", "attacker"],
    agent: Callable[[Given], Awaitable[AnalysisResult]],
    given: Given,
) -> AnalysisResult:
    return await safe_call(agent, given, AnalysisResult, {"agent": name},
                           fits=lambda result: result.agent == name)


async def call_verification(
    agent: Callable[[VerificationInput], Awaitable[VerificationResult]],
    given: VerificationInput,
) -> VerificationResult:
    # "skipped" means the verifier was not called, so the verifier cannot say it.
    return await safe_call(
        agent, given, VerificationResult, {"level": given.level},
        fits=lambda result: result.level == given.level and result.status != "skipped")


async def call_orchestrator(
    agent: Callable[[OrchestratorInput], Awaitable[SupervisorDecision]],
    given: OrchestratorInput,
) -> SupervisorDecision:
    return await safe_call(agent, given, SupervisorDecision, {"action": "finish"})
