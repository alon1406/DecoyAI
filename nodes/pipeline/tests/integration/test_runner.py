"""Tests for execution/runner.py: one result per email, whatever happens. No network."""

import asyncio
import inspect
from dataclasses import replace
from types import SimpleNamespace

import langsmith
import pytest
from langsmith import utils as langsmith_utils
from decoyai.filter.filter import Filter

from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts import state as state_module
from decoyai_pipeline.contracts.results import Failure, FinalResult
from decoyai_pipeline.execution import runner
from decoyai_pipeline.execution.runner import MAX_CONCURRENT_EMAILS, run_batch, run_email
from decoyai_pipeline.graph.builder import build_graph
from decoyai_pipeline.nodes import analysis, finalize, intake, orchestrator, verification

SECRET = "text copied from the email"
NORMAL = b"From: friend@good.example\r\nSubject: Hi\r\n\r\nhello"
LISTED = b"From: a@evil.example\r\n\r\nhello"
BROKEN = b"From: a@good.example\r\n\r\nbreak the pipeline"


def real_graph(**agents):
    """The complete graph. agents: the placeholders to replace."""
    return build_graph(Filter([("evil.example", "test")], "2026-12-23T00:00:00Z"),
                       replace(PLACEHOLDERS, **agents))


def go(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, timeout=10))


class FakeGraph:
    """A graph with one step: `work(state)`. It records every State it was started with."""

    def __init__(self, work=None):
        self.work = work
        self.started: list[dict] = []

    async def ainvoke(self, state):
        self.started.append(state)
        if self.work:
            await self.work(state)
        return {**state, "final": FinalResult(
            email_id=state["email_id"], verdict="legitimate", decided_by="orchestrator",
            reason="orchestrator_decision", explanation=state["raw"].decode())}


def assert_emergency(run, error: str) -> None:
    final = run.final
    assert (final.verdict, final.reason, final.decided_by) == (
        "suspicious", "pipeline_error", "pipeline")
    assert final.explanation == runner.EMERGENCY_EXPLANATION
    assert final.failures == (Failure(component="pipeline", error=error),)
    assert final.limitations == ()


# ---------- one email ----------

def test_normal_run_returns_the_result_of_the_graph():
    run = go(run_email(real_graph(), LISTED))
    assert (run.final.verdict, run.final.reason) == ("phishing", "filter_match")
    assert run.duration_seconds >= 0


def raising(*args, **kwargs):
    raise KeyError(SECRET)


@pytest.mark.parametrize("module, name", [
    (intake, "parse"), (analysis, "to_linguistic_input"), (analysis, "to_attacker_input"),
    (verification, "to_verification_input"), (orchestrator, "to_orchestrator_input"),
    (finalize, "limitations_of"),
], ids=["parser", "linguistic node", "attacker node", "verification node", "orchestrator node",
        "finalize"])
def test_failure_in_any_node_gives_an_emergency_result(monkeypatch, capfd, caplog, module, name):
    monkeypatch.setattr(module, name, raising)
    run = go(run_email(real_graph(), NORMAL))
    assert_emergency(run, "KeyError")
    out, err = capfd.readouterr()
    assert SECRET not in run.model_dump_json() + out + err + caplog.text


def test_emergency_result_keeps_the_email_id_that_entered_the_state():
    async def fail(state):
        raise RuntimeError(SECRET)
    graph = FakeGraph(fail)
    run = go(run_email(graph, NORMAL))
    assert_emergency(run, "RuntimeError")
    assert run.final.email_id == graph.started[0]["email_id"]


def test_each_run_starts_with_its_own_new_state():
    graph = FakeGraph()
    runs = [go(run_email(graph, NORMAL)) for _ in range(2)]  # the same email twice
    first, second = graph.started
    assert [run.final.email_id for run in runs] == [first["email_id"], second["email_id"]]
    assert first["email_id"] != second["email_id"]
    for name in ("supervisor_decisions", "verification_requests"):
        assert first[name] == second[name] == [] and first[name] is not second[name]


@pytest.mark.parametrize("end, error", [
    ({}, "KeyError"),
    ({"final": None}, "ValidationError"),
    ({"final": FinalResult(email_id="another run", verdict="legitimate", explanation="Text.",
                           decided_by="orchestrator", reason="orchestrator_decision")},
     "ValueError"),
], ids=["no result", "not a result", "result of another run"])
def test_wrong_end_of_the_graph_gives_an_emergency_result(end, error):
    async def ainvoke(state):
        return end
    assert_emergency(go(run_email(SimpleNamespace(ainvoke=ainvoke), NORMAL)), error)


def test_input_that_is_not_bytes_gives_an_emergency_result():
    assert_emergency(go(run_email(real_graph(), "text")), "TypeError")


# ---------- cancellation, with the complete graph ----------

class Waiting:
    """An agent that never answers. It records which emails it started and stopped."""

    def __init__(self, waits_for=lambda body: True):
        self.waits_for = waits_for
        self.started, self.stopped = [], []

    async def __call__(self, given):
        if self.waits_for(given.body):
            self.started.append(given.body)
            try:
                await asyncio.sleep(60)
            finally:
                self.stopped.append(given.body)
        return await PLACEHOLDERS.linguistic(given)

    async def until(self, count: int) -> None:
        while len(self.started) < count:
            await asyncio.sleep(0.01)


def test_cancelling_a_run_is_passed_on_and_leaves_nothing_running():
    async def scenario():
        agent = Waiting()
        before = asyncio.all_tasks()
        run = asyncio.create_task(run_email(real_graph(linguistic=agent), NORMAL))
        await agent.until(1)
        run.cancel()
        await asyncio.wait([run])
        return run.cancelled(), agent.stopped, asyncio.all_tasks() - before
    assert go(scenario()) == (True, ["hello"], set())


def test_a_time_limit_around_a_run_still_works():
    async def scenario():
        async with asyncio.timeout(0.2):
            await run_email(real_graph(linguistic=Waiting()), NORMAL)
    with pytest.raises(TimeoutError):
        go(scenario())


def test_cancelling_one_run_does_not_touch_the_others():
    async def scenario():
        agent = Waiting(lambda body: body == "break the pipeline")
        graph = real_graph(linguistic=agent)
        first, stuck, last = [asyncio.create_task(run_email(graph, raw))
                              for raw in (LISTED, BROKEN, NORMAL)]
        await agent.until(1)
        stuck.cancel()
        await asyncio.wait([first, stuck, last])
        assert stuck.cancelled()
        return first.result(), last.result()
    assert [run.final.verdict for run in go(scenario())] == ["phishing", "pending"]


def test_cancelling_a_batch_stops_every_run_and_starts_no_other():
    async def scenario():
        agent = Waiting()
        batch = asyncio.create_task(run_batch(
            real_graph(linguistic=agent), [NORMAL] * 5, max_concurrent=2))
        await agent.until(2)
        batch.cancel()
        await asyncio.wait([batch])
        return batch.cancelled(), len(agent.started), len(agent.stopped)
    assert go(scenario()) == (True, 2, 2)


@pytest.mark.parametrize("name", ["linguistic", "attacker", "verification", "orchestrator"])
def test_cancellation_inside_an_agent_stays_a_failure_of_that_agent(name):
    """Every other email, and the other agents of the same email, go on."""
    calls = 0

    async def agent(given):
        nonlocal calls
        calls += 1
        if calls == 2:
            subtask = asyncio.create_task(asyncio.sleep(60))
            subtask.cancel()
            await subtask
        return await getattr(PLACEHOLDERS, name)(given)
    runs = go(run_batch(real_graph(**{name: agent}), [NORMAL] * 3, max_concurrent=1))
    failed = runs.pop(1).final
    component = "verification_l1" if name == "verification" else name
    assert failed.failures == (Failure(component=component, error="CancelledError"),)
    assert failed.reason == (
        "orchestrator_failed" if name == "orchestrator" else "agents_not_implemented")
    assert [(run.final.reason, run.final.failures) for run in runs] == [
        ("agents_not_implemented", ())] * 2


def test_cancellation_that_leaves_the_graph_is_not_hidden_as_a_result():
    async def cancelled(state):
        raise asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        go(run_email(FakeGraph(cancelled), NORMAL))


def test_emails_are_never_sent_to_a_tracing_service(monkeypatch):
    """What really leaves the process is tested in test_privacy.py."""
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    langsmith_utils.get_env_var.cache_clear()
    langsmith.configure(enabled=None)  # forget the setting of earlier tests
    try:
        assert langsmith_utils.tracing_is_enabled()  # what this computer asks for
        seen = []

        async def look(state):
            seen.append(langsmith_utils.tracing_is_enabled())
            await asyncio.get_running_loop().run_in_executor(  # a thread without the context
                None, lambda: seen.append(langsmith_utils.tracing_is_enabled()))
        go(run_batch(FakeGraph(look), [NORMAL, NORMAL]))
        assert seen == [False] * 4
        assert not langsmith_utils.tracing_is_enabled()  # and it stays off
    finally:
        langsmith_utils.get_env_var.cache_clear()


def test_the_callers_own_tracing_setting_comes_back_after_the_run():
    seen = []

    async def look(state):
        seen.append(langsmith_utils.tracing_is_enabled())

    async def caller():
        with langsmith.tracing_context(enabled=True):
            await run_email(FakeGraph(look), NORMAL)
            seen.append(langsmith_utils.tracing_is_enabled())
    go(caller())
    assert seen == [False, True]


# ---------- several emails ----------

@pytest.mark.parametrize("position", [0, 1, 2])
def test_one_broken_email_does_not_change_the_others(monkeypatch, position):
    real = intake.parse
    monkeypatch.setattr(intake, "parse",
                        lambda raw: raising() if raw == BROKEN else real(raw))
    emails = [LISTED, NORMAL]
    emails.insert(position, BROKEN)
    runs = go(run_batch(real_graph(), emails))
    assert_emergency(runs.pop(position), "KeyError")
    assert [run.final.verdict for run in runs] == ["phishing", "pending"]


def test_results_match_their_emails_when_they_finish_in_reverse_order():
    finished = []

    async def scenario():
        done = {name: asyncio.Event() for name in ("a", "b", "c", "none")}
        waits_for = {"a": "b", "b": "c", "c": "none"}
        done["none"].set()

        async def work(state):
            name = state["raw"].decode()
            await done[waits_for[name]].wait()
            finished.append(name)
            done[name].set()
        graph = FakeGraph(work)
        return graph, await run_batch(graph, [b"a", b"b", b"c"])

    graph, runs = go(scenario())
    assert finished == ["c", "b", "a"]
    assert [run.final.explanation for run in runs] == ["a", "b", "c"]
    ids = {state["raw"].decode(): state["email_id"] for state in graph.started}
    assert [run.final.email_id for run in runs] == [ids["a"], ids["b"], ids["c"]]


@pytest.mark.parametrize("limit", [None, 1, 2, 5])
def test_the_limit_is_reached_and_never_passed(limit):
    expected = limit or 3
    active, most = 0, 0

    async def scenario():
        full = asyncio.Barrier(expected)  # opens only when `expected` runs are active

        async def work(state):
            nonlocal active, most
            active += 1
            most = max(most, active)
            await full.wait()
            active -= 1
        options = {} if limit is None else {"max_concurrent": limit}
        return await run_batch(FakeGraph(work), [b"x"] * expected * 3, **options)

    assert len(go(scenario())) == expected * 3
    assert most == expected


def test_failed_runs_free_their_place():
    async def fail(state):
        raise RuntimeError
    runs = go(run_batch(FakeGraph(fail), [b"x"] * 7, max_concurrent=1))
    assert len(runs) == 7


def test_the_default_limit_is_one_constant():
    assert MAX_CONCURRENT_EMAILS == 3
    parameter = inspect.signature(run_batch).parameters["max_concurrent"]
    assert parameter.default is MAX_CONCURRENT_EMAILS


def test_empty_batch_and_impossible_limit():
    assert go(run_batch(FakeGraph(), [])) == []
    with pytest.raises(ValueError):
        go(run_batch(FakeGraph(), [b"x"], max_concurrent=0))


def test_many_emails_through_one_real_graph():
    emails = [LISTED if number % 3 == 0 else NORMAL for number in range(30)]
    runs = go(run_batch(real_graph(), emails, max_concurrent=10))
    assert [run.final.verdict for run in runs] == [
        "phishing" if number % 3 == 0 else "pending" for number in range(30)]
    assert len({run.final.email_id for run in runs}) == 30


def test_duration_covers_the_run_but_not_the_wait(monkeypatch):
    """With a clock moved by hand: one place, three emails, five seconds each."""
    clock = SimpleNamespace(now=100.0)
    fake_time = SimpleNamespace(monotonic=lambda: clock.now)
    monkeypatch.setattr(runner, "time", fake_time)
    monkeypatch.setattr(state_module, "time", fake_time)

    async def work(state):
        await asyncio.sleep(0)  # the other emails start to wait now
        clock.now += 5
        if state["raw"] == b"b":
            raise RuntimeError  # a failed run is measured too
    runs = go(run_batch(FakeGraph(work), [b"a", b"b", b"c"], max_concurrent=1))
    assert [run.duration_seconds for run in runs] == [5, 5, 5]
