"""Run emails through the compiled graph. Every email ends with a result, whatever happens.

One failed email never affects another. Nothing is retried, and the duration is only
measured: there is no time limit yet (architecture.md, section 11).
"""

import asyncio
import time
from collections.abc import Sequence
from typing import Protocol
from uuid import uuid4

import langsmith

from decoyai_pipeline.contracts.results import EmailRun, Failure, FinalResult
from decoyai_pipeline.contracts.state import State, initial_state
from decoyai_pipeline.execution.safe_call import error_name

MAX_CONCURRENT_EMAILS = 3

EMERGENCY_EXPLANATION = (
    "The email could not be analyzed because of an unexpected technical problem. "
    "Treat it with caution."
)


class Graph(Protocol):
    """The compiled graph, as the runner sees it. Built once, used for every email."""

    async def ainvoke(self, state: State) -> dict: ...


async def run_email(graph: Graph, raw: bytes) -> EmailRun:
    """Run one email. The only place that creates an email_id.

    An exception that escapes the graph becomes an emergency result with the same
    email_id. Only its class name is kept, because its message may quote the email.
    A cancelled run is not a failed email, so CancelledError passes through.
    """
    state = initial_state(uuid4().hex, raw)
    try:
        # LangGraph sends the whole State, with the email, to an outside service if
        # LANGSMITH_TRACING is set on this computer. Emails must never leave it that way.
        # A thread started by an agent does not inherit the setting of this run and may
        # outlive it, so tracing is switched off for the whole process and stays off. The
        # context gives a caller that set its own tracing that setting back after the run.
        # What this does not cover is in architecture.md, section 9.
        with langsmith.tracing_context(enabled=False):
            langsmith.configure(enabled=False)
            end = await graph.ainvoke(state)
        final = FinalResult.model_validate(end["final"])
        if final.email_id != state["email_id"]:
            raise ValueError
    except Exception as error:
        final = _emergency_result(state["email_id"], error)
    return EmailRun(final=final, duration_seconds=time.monotonic() - state["started_at"])


def _emergency_result(email_id: str, error: Exception) -> FinalResult:
    return FinalResult(
        email_id=email_id,
        verdict="suspicious",
        explanation=EMERGENCY_EXPLANATION,
        decided_by="pipeline",
        reason="pipeline_error",
        failures=[Failure(component="pipeline", error=error_name(error))],
    )


async def run_batch(graph: Graph, emails: Sequence[bytes],
                    max_concurrent: int = MAX_CONCURRENT_EMAILS) -> list[EmailRun]:
    """Run several emails, at most max_concurrent at the same time.

    Result number i belongs to email number i, in whatever order they finish.
    """
    if max_concurrent < 1:
        raise ValueError("max_concurrent must be at least 1")
    free = asyncio.Semaphore(max_concurrent)

    async def run_when_free(raw: bytes) -> EmailRun:
        async with free:  # the duration does not include the wait
            return await run_email(graph, raw)

    return await asyncio.gather(*(run_when_free(raw) for raw in emails))
