"""Tests for execution/safe_call.py: whatever an agent does, the caller gets a valid result."""

import asyncio

import pytest

from decoyai_pipeline.contracts.inputs import (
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

SECRET = "text copied from the email"
GIVEN = LinguisticInput(subject="Hi", body=SECRET, limitations=())
OK = AnalysisResult(agent="linguistic", status="ok", suspicions=["Urgent tone."])
FAILED = AnalysisResult(agent="attacker", status="failed", error="KeyError")
L1_OK = VerificationResult(level="l1", status="ok")
ASK = VerificationRequest(question="Who owns the domain?")
L1 = VerificationInput(level="l1", sender_domain=None, links=None, linguistic_result=OK,
                       attacker_result=FAILED, limitations=())
L2 = VerificationInput(level="l2", sender_domain=None, links=None, linguistic_result=OK,
                       attacker_result=FAILED, limitations=(), l1_result=L1_OK, requests=[ASK])


def orchestrator_input(**changes) -> OrchestratorInput:
    return OrchestratorInput(**{
        "linguistic_result": OK, "attacker_result": OK, "verification_l1": L1_OK,
        "verification_round": 1, "limitations": (), **changes})


def returns(value):
    async def agent(given):
        return value
    return agent


def raises(error):
    async def agent(given):
        raise error
    return agent


def analyst(agent) -> AnalysisResult:
    return asyncio.run(call_analyst("linguistic", agent, GIVEN))


def verify(agent, given=L1) -> VerificationResult:
    return asyncio.run(call_verification(agent, given))


def decide(agent, given=None) -> SupervisorDecision:
    return asyncio.run(call_orchestrator(agent, given or orchestrator_input()))


# ---------- a successful call ----------

def test_agent_gets_its_input_and_its_result_is_returned_unchanged():
    seen = []

    async def agent(given):
        seen.append(given)
        return OK

    assert analyst(agent) == OK
    assert seen == [GIVEN]  # called once, never retried


def test_result_that_reports_its_own_failure_is_kept():
    own = AnalysisResult(agent="linguistic", status="failed", error="RateLimitError")
    assert analyst(returns(own)) == own


# ---------- exceptions ----------

class RateLimitError(Exception):
    pass


@pytest.mark.parametrize("error, status, name", [
    (KeyError(SECRET), "failed", "KeyError"),
    (RateLimitError(SECRET), "failed", "RateLimitError"),
    (ExceptionGroup(SECRET, [ValueError(SECRET)]), "failed", "ExceptionGroup"),
    (TimeoutError(SECRET), "timeout", "TimeoutError"),
    (asyncio.TimeoutError(SECRET), "timeout", "TimeoutError"),
    (type("SlowModel", (TimeoutError,), {})(SECRET), "timeout", "SlowModel"),
], ids=lambda value: type(value).__name__ if isinstance(value, Exception) else value)
def test_exception_becomes_a_result_for_every_kind_of_agent(caplog, capfd, error, status, name):
    results = [analyst(raises(error)), verify(raises(error)), verify(raises(error), L2),
               decide(raises(error))]
    assert results == [
        AnalysisResult(agent="linguistic", status=status, error=name),
        VerificationResult(level="l1", status=status, error=name),
        VerificationResult(level="l2", status=status, error=name),
        SupervisorDecision(status=status, action="finish", error=name),
    ]
    out, err = capfd.readouterr()
    shown = "".join(result.model_dump_json() for result in results) + caplog.text + out + err
    assert SECRET not in shown


@pytest.mark.parametrize("class_name", [SECRET, "E" * 101, "Err\u05d0r", ""])
def test_strange_exception_class_name_is_replaced(class_name):
    error = type(class_name, (Exception,), {})()
    assert analyst(raises(error)) == AnalysisResult(
        agent="linguistic", status="failed", error="Exception")


def test_ctrl_c_is_not_hidden_as_an_agent_failure():
    with pytest.raises(KeyboardInterrupt):
        analyst(raises(KeyboardInterrupt()))


# ---------- cancellation: of the run, or only inside the agent ----------

async def cancels_its_own_subtask(given):
    subtask = asyncio.create_task(asyncio.sleep(60))
    subtask.cancel()
    await subtask


@pytest.mark.parametrize("agent", [cancels_its_own_subtask, raises(asyncio.CancelledError(SECRET))],
                         ids=["own subtask", "raised by the agent"])
def test_cancellation_inside_the_agent_is_its_own_failure(agent):
    assert [analyst(agent), verify(agent), verify(agent, L2), decide(agent)] == [
        AnalysisResult(agent="linguistic", status="failed", error="CancelledError"),
        VerificationResult(level="l1", status="failed", error="CancelledError"),
        VerificationResult(level="l2", status="failed", error="CancelledError"),
        SupervisorDecision(status="failed", action="finish", error="CancelledError"),
    ]


async def waits(given):
    await asyncio.sleep(60)


async def waits_for_a_subtask(given):
    await asyncio.create_task(asyncio.sleep(60))


async def cancels_its_subtask_while_stopping(given):
    try:
        await asyncio.sleep(60)
    finally:
        await cancels_its_own_subtask(given)


@pytest.mark.parametrize("agent", [waits, waits_for_a_subtask, cancels_its_subtask_while_stopping])
def test_cancelling_the_run_is_passed_on_wherever_the_agent_is(agent):
    async def scenario():
        call = asyncio.create_task(call_analyst("linguistic", agent, GIVEN))
        await asyncio.sleep(0.01)  # the agent is waiting now
        call.cancel()
        await asyncio.wait([call], timeout=5)
        return call.cancelled()
    assert asyncio.run(scenario())


# ---------- wrong or invalid results ----------

def not_async(given):
    return OK


@pytest.mark.parametrize("agent, name", [
    (returns(None), "TypeError"),
    (returns(SECRET), "TypeError"),
    (returns(OK.model_dump()), "TypeError"),           # a dict is not a validated result
    (returns(L1_OK), "TypeError"),                     # the contract of another agent
    (not_async, "TypeError"),
    (returns(FAILED), "ValueError"),                   # an answer in the name of the attacker
    (returns(AnalysisResult.model_construct(agent="linguistic", status=SECRET)),
     "ValidationError"),
    (returns(AnalysisResult.model_construct(agent="linguistic", status="failed", error=SECRET)),
     "ValidationError"),
], ids=["None", "text", "dict", "other contract", "not async", "other agent", "bad status",
        "text in error"])
def test_wrong_result_becomes_failed(agent, name):
    result = analyst(agent)
    assert result == AnalysisResult(agent="linguistic", status="failed", error=name)


@pytest.mark.parametrize("answer", [
    VerificationResult(level="l1", status="skipped"),  # it was called, so it was not skipped
    VerificationResult(level="l2", status="ok"),       # the answer to another level
])
def test_verifier_must_answer_the_level_it_was_asked(answer):
    assert verify(returns(answer)) == VerificationResult(
        level="l1", status="failed", error="ValueError")


@pytest.mark.parametrize("fields", [
    {"action": "finish", "verdict": None},
    {"action": "finish", "verdict": "suspicious", "uncertainty": None},
    {"action": "finish", "verdict": "legitimate", "requests": (ASK,)},
    {"action": "request_verification", "requests": ()},
    {"action": "request_verification", "requests": (ASK,), "verdict": "legitimate"},
])
def test_inconsistent_decision_becomes_failed_and_keeps_no_verdict(fields):
    fake = SupervisorDecision.model_construct(status="ok", **fields)
    assert decide(returns(fake)) == SupervisorDecision(
        status="failed", action="finish", error="ValidationError")


# ---------- a partial failure does not block a decision ----------

@pytest.mark.parametrize("decision", [
    SupervisorDecision(status="ok", action="finish", verdict="phishing"),
    SupervisorDecision(status="ok", action="finish", verdict="legitimate"),
    SupervisorDecision(status="ok", action="request_verification", requests=[ASK]),
], ids=["phishing", "legitimate", "more verification"])
@pytest.mark.parametrize("partial_failure", [
    {"attacker_result": FAILED},
    {"verification_l1": VerificationResult(level="l1", status="timeout", error="TimeoutError")},
    {"verification_l2": VerificationResult(level="l2", status="failed", error="KeyError"),
     "verification_round": 2},
    {"limitations": ["filter: the sender domain was not checked (FilterUnavailable)"]},
], ids=["one analyst", "l1", "l2", "filter"])
def test_orchestrator_can_decide_after_a_partial_failure(partial_failure, decision):
    assert decide(returns(decision), orchestrator_input(**partial_failure)) == decision


# ---------- calls at the same time ----------

def test_one_failing_call_does_not_disturb_another_that_is_running():
    async def both():
        failed = asyncio.Event()

        async def slow(given):
            await failed.wait()  # finishes only after the other one has failed
            return OK

        async def broken(given):
            failed.set()
            raise KeyError(SECRET)

        return await asyncio.gather(call_analyst("linguistic", slow, GIVEN),
                                    call_analyst("linguistic", broken, GIVEN))
    good, bad = asyncio.run(asyncio.wait_for(both(), timeout=5))
    assert good == OK
    assert bad.status == "failed"
