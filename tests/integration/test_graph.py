"""Tests for the complete graph: every path, with scripted agents.

The Filter is built in memory with two listed domains: no database, no network.
The path of the main cases is shown in the input / expected / got table.
"""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest
from decoyai.agents.interfaces import Agents
from decoyai.agents.placeholders import PLACEHOLDERS
from decoyai.contracts.inputs import (
    AttackerInput,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai.contracts.results import (
    AnalysisResult,
    Failure,
    FinalResult,
    SupervisorDecision,
    VerificationRequest,
    VerificationResult,
    to_user_output,
)
from decoyai.filter.filter import Filter
from decoyai.pipeline.graph import build_graph
from decoyai.pipeline.nodes.finalize import EXPLANATIONS
from decoyai.pipeline.state import initial_state

DATA = Path(__file__).parent / "data"
LISTED = [
    ("evil-login.com", "test"),
    # made-up domain for tests/integration/data/blacklisted_phishing.eml; the reserved
    # ".example" ending can never be a real site (no real phishing domains here)
    ("secure-account-verify.example", "test"),
]
FILTER = Filter(LISTED, "2026-12-12T00:00:00Z")
SECRET = "text copied from the email"
TOO_BIG = b"x" * (25 * 1024 * 1024 + 1)  # 1 byte over the 25 MiB limit


def email_from(sender: str | None) -> bytes:
    """A tiny raw email (bytes) with the given sender (None = no From header)."""
    lines = [] if sender is None else [f"From: {sender}"]
    return "\r\n".join([*lines, "To: me@example.com", "Subject: test", "", "hello"]).encode()


NORMAL = email_from("friend@gmail.com")

# ---------- scripted agents ----------

LINGUISTIC = AnalysisResult(agent="linguistic", status="ok", suspicions=["Urgent tone."])
ATTACKER = AnalysisResult(agent="attacker", status="ok", suspicions=["Asks for a password."])
L1 = VerificationResult(level="l1", status="ok", findings=["The domain is new."])
L2 = VerificationResult(level="l2", status="ok", findings=["The owner is hidden."])
QUESTION = VerificationRequest(question="Who owns the domain?")
ASK = SupervisorDecision(status="ok", action="request_verification", requests=[QUESTION])
ASK_AGAIN = SupervisorDecision(status="ok", action="request_verification",
                               requests=[VerificationRequest(question="Anything else?")])


def decided(verdict, uncertainty=None, explanation="The reason in one sentence."):
    return SupervisorDecision(status="ok", action="finish", verdict=verdict,
                              uncertainty=uncertainty, explanation=explanation)


class Script:
    """Four agents that give prepared answers and record every call.

    An answer that is an exception is raised. The orchestrator gets one answer per call.
    """

    def __init__(self, *decisions, linguistic=LINGUISTIC, attacker=ATTACKER, l1=L1, l2=L2):
        self.answers = {"linguistic": linguistic, "attacker": attacker, "l1": l1, "l2": l2}
        self.decisions = list(decisions)
        self.calls: list[tuple[str, object]] = []

    @property
    def names(self) -> list[str]:
        return [name for name, _ in self.calls]

    def given_to(self, name: str) -> list:
        return [given for called, given in self.calls if called == name]

    def _answer(self, name, given, answer):
        self.calls.append((name, given))
        if isinstance(answer, BaseException):
            raise answer
        return answer

    @property
    def agents(self) -> Agents:
        async def linguistic(given):
            return self._answer("linguistic", given, self.answers["linguistic"])

        async def attacker(given):
            return self._answer("attacker", given, self.answers["attacker"])

        async def verification(given):
            return self._answer(given.level, given, self.answers[given.level])

        async def orchestrator(given):
            return self._answer("orchestrator", given, self.decisions.pop(0))

        return Agents(linguistic, attacker, verification, orchestrator)


def run(agents: Agents, raw: bytes = NORMAL, the_filter: Filter = FILTER) -> tuple[list, dict]:
    """Run one email. Returns the nodes in the order they finished, and the last State.

    The two analysts run together and may finish in any order, so they are sorted.
    """
    async def stream():
        nodes, state = [], {}
        app = build_graph(the_filter, agents)
        async for mode, data in app.astream(initial_state("run-1", raw),
                                            stream_mode=["updates", "values"]):
            if mode == "updates":
                nodes += data
            else:
                state = data
        return nodes, state

    nodes, state = asyncio.run(asyncio.wait_for(stream(), timeout=10))
    if "attacker" in nodes:
        first = min(nodes.index("attacker"), nodes.index("linguistic"))
        assert sorted(nodes[first:first + 2]) == ["attacker", "linguistic"]
        nodes[first:first + 2] = ["linguistic+attacker"]
    assert type(state["final"]) is FinalResult  # on every path, never a dict
    assert state["final"].email_id == "run-1"
    return nodes, state


# ---------- the path of every kind of email ----------

START = ["parser", "filter"]
ANALYSIS = [*START, "linguistic+attacker", "verification_l1"]
SHORT = [*ANALYSIS, "orchestrator", "finalize"]
LONG = [*ANALYSIS, "orchestrator", "verification_l2", "orchestrator", "finalize"]
ERROR = KeyError(SECRET)

# name: (raw email, agents, expected path, verdict, reason, decided by)
PATHS = {
    "not parsed": (TOO_BIG, Script(), ["parser", "finalize"],
                   "suspicious", "parse_failed", "parser"),
    "listed sender": (email_from("security@mail.evil-login.com"), Script(), [*START, "finalize"],
                      "phishing", "filter_match", "filter"),
    "placeholders": (NORMAL, PLACEHOLDERS, SHORT,
                     "pending", "agents_not_implemented", "pipeline"),
    "decided phishing": (NORMAL, Script(decided("phishing")), SHORT,
                         "phishing", "orchestrator_decision", "orchestrator"),
    "decided legitimate": (NORMAL, Script(decided("legitimate")), SHORT,
                           "legitimate", "orchestrator_decision", "orchestrator"),
    "not enough evidence": (NORMAL, Script(decided("suspicious", "insufficient_evidence")), SHORT,
                            "suspicious", "insufficient_evidence", "orchestrator"),
    "conflicting evidence": (NORMAL, Script(decided("suspicious", "conflicting_evidence")), SHORT,
                             "suspicious", "conflicting_evidence", "orchestrator"),
    "decided after L2": (NORMAL, Script(ASK, decided("phishing")), LONG,
                         "phishing", "orchestrator_decision", "orchestrator"),
    "asks for L2 twice": (NORMAL, Script(ASK, ASK_AGAIN), LONG,
                          "suspicious", "no_valid_decision", "pipeline"),
    "both analysts failed": (NORMAL, Script(linguistic=ERROR, attacker=TimeoutError()),
                             [*ANALYSIS, "finalize"],
                             "suspicious", "analysis_unavailable", "pipeline"),
    "orchestrator failed": (NORMAL, Script(ERROR), SHORT,
                            "suspicious", "orchestrator_failed", "pipeline"),
    "orchestrator failed after L2": (NORMAL, Script(ASK, ERROR), LONG,
                                     "suspicious", "orchestrator_failed", "pipeline"),
}


@pytest.mark.parametrize("name", PATHS)
def test_path_and_result(record, name):
    raw, agents, path, verdict, reason, decided_by = PATHS[name]
    nodes, state = run(agents.agents if isinstance(agents, Script) else agents, raw)
    final = state["final"]
    record(name, f"{len(path)} steps -> {verdict}, {reason}",
           f"{len(nodes)} steps -> {final.verdict}, {final.reason}")
    assert nodes == path
    assert (final.verdict, final.reason, final.decided_by) == (verdict, reason, decided_by)
    # The user gets two fields and none of the internal ones.
    assert to_user_output(final).model_dump() == {
        "verdict": verdict, "explanation": final.explanation}
    assert SECRET not in final.model_dump_json()


@pytest.mark.parametrize("sender, path, verdict", [
    ("a@evil-login.com", [*START, "finalize"], "phishing"),
    ("friend@gmail.com", SHORT, "pending"),
], ids=["listed sender", "other sender"])
def test_partly_read_email_still_passes_through_the_filter(sender, path, verdict):
    nodes, state = run(PLACEHOLDERS, b"Reply-To: junk\r\n" + email_from(sender))
    assert state["parsed"].status == "partial"
    assert (nodes, state["final"].verdict) == (path, verdict)
    assert "filter_result" in state


@pytest.mark.parametrize("decisions, failures", [
    ([ERROR], ["KeyError"]),
    ([TimeoutError()], ["TimeoutError"]),
    ([SupervisorDecision.model_construct(status="ok", action="finish", verdict=None)],
     ["ValidationError"]),
    ([ASK, ERROR], ["KeyError"]),
], ids=["raised", "timed out", "invalid decision", "raised after L2"])
def test_orchestrator_failure_is_kept_in_the_final_result(decisions, failures):
    final = run(Script(*decisions).agents)[1]["final"]
    assert (final.verdict, final.reason) == ("suspicious", "orchestrator_failed")
    assert final.failures == tuple(
        Failure(component="orchestrator", error=error) for error in failures)


# ---------- what each agent really receives in the graph ----------

BODY, SENDER, REPLY_TO = "marker-in-the-body", "marker-sender", "marker-reply"
MARKED = (f"From: {SENDER}@x.example\r\nReply-To: {REPLY_TO}@y.example\r\n"
          f"Subject: marker-subject\r\nX-Other: marker-header\r\n\r\n{BODY}").encode()
INPUTS = {
    "linguistic": (LinguisticInput, {"subject", "body", "limitations"}),
    "attacker": (AttackerInput, {"subject", "body", "sender", "reply_to", "links",
                                 "limitations"}),
    "l1": (VerificationInput, {"level", "sender_domain", "links", "linguistic_result",
                               "attacker_result", "l1_result", "requests", "limitations"}),
    "orchestrator": (OrchestratorInput, {"linguistic_result", "attacker_result",
                                         "verification_l1", "verification_l2", "decisions",
                                         "verification_round", "limitations"}),
}
INPUTS["l2"] = INPUTS["l1"]


@pytest.fixture(scope="module")
def received() -> Script:
    """Every input of a run in which each agent was called, L2 included."""
    script = Script(ASK, decided("legitimate"))
    run(script.agents, MARKED)
    return script


@pytest.mark.parametrize("name", INPUTS)
def test_each_agent_receives_exactly_its_approved_input(received, name):
    contract, fields = INPUTS[name]
    inputs = received.given_to(name)
    assert len(inputs) == (2 if name == "orchestrator" else 1)
    for given in inputs:
        assert type(given) is contract
        assert set(vars(given)) == fields  # also finds a field that skipped validation


def test_orchestrator_never_receives_the_email(received):
    for given in received.given_to("orchestrator"):
        assert "marker" not in repr(vars(given))


def test_linguistic_agent_does_not_receive_who_sent_the_email(received):
    given = repr(vars(received.given_to("linguistic")[0]))
    assert BODY in given
    assert SENDER not in given and REPLY_TO not in given


@pytest.mark.parametrize("raw", [TOO_BIG, email_from("a@evil-login.com")],
                         ids=["not parsed", "listed sender"])
def test_early_paths_call_no_agent(raw):
    script = Script()
    run(script.agents, raw)
    assert script.calls == []


# ---------- the two analysts, and one shared verification ----------

def test_analysts_run_at_the_same_time():
    """Each analyst waits until the other has started. One after the other would hang."""
    async def scenario():
        both_started = asyncio.Barrier(2)

        async def linguistic(given):
            await both_started.wait()
            return LINGUISTIC

        async def attacker(given):
            await both_started.wait()
            return ATTACKER

        rest = Script(decided("legitimate")).agents
        app = build_graph(FILTER, Agents(linguistic, attacker, rest.verification,
                                         rest.orchestrator))
        return await app.ainvoke(initial_state("run-1", NORMAL))

    state = asyncio.run(asyncio.wait_for(scenario(), timeout=10))
    assert (state["linguistic_result"], state["attacker_result"]) == (LINGUISTIC, ATTACKER)


@pytest.mark.parametrize("slow", ["linguistic", "attacker"])
@pytest.mark.parametrize("slow_one_fails", [False, True])
def test_l1_runs_once_after_the_slower_analyst(slow, slow_one_fails):
    events = []

    async def scenario():
        fast_is_done = asyncio.Event()

        def analyst(name, answer):
            async def agent(given):
                if name == slow:
                    await fast_is_done.wait()
                    await asyncio.sleep(0.05)  # time for L1 to start too early, if it could
                    events.append(name)
                    if slow_one_fails:
                        raise ERROR
                else:
                    events.append(name)
                    fast_is_done.set()
                return answer
            return agent

        async def verification(given):
            events.append(given)
            return L1

        app = build_graph(FILTER, Agents(
            analyst("linguistic", LINGUISTIC), analyst("attacker", ATTACKER), verification,
            Script(decided("legitimate")).agents.orchestrator))
        return await app.ainvoke(initial_state("run-1", NORMAL))

    state = asyncio.run(asyncio.wait_for(scenario(), timeout=10))
    fast = {"linguistic": "attacker", "attacker": "linguistic"}[slow]
    assert events[:2] == [fast, slow]
    assert len(events) == 3  # one shared verification
    given = events[2]
    assert given.linguistic_result == state["linguistic_result"]
    assert given.attacker_result == state["attacker_result"]
    assert getattr(given, f"{slow}_result").status == ("failed" if slow_one_fails else "ok")


def test_l1_is_an_explicit_joint_wait():
    """Two separate edges would behave the same today, but would run L1 twice as soon as
    one analyst branch became a node longer than the other."""
    app = build_graph(FILTER, PLACEHOLDERS)
    assert app.builder.waiting_edges == {(("linguistic", "attacker"), "verification_l1")}


def test_both_analysts_failed_means_no_verifier_and_no_orchestrator():
    script = Script(linguistic=ERROR, attacker=TimeoutError(SECRET))
    _, state = run(script.agents)
    assert sorted(script.names) == ["attacker", "linguistic"]
    assert state["verification_l1"] == VerificationResult(level="l1", status="skipped")
    assert state["verification_round"] == 0
    assert state["supervisor_decisions"] == []
    assert state["final"].failures == (
        Failure(component="linguistic", error="KeyError"),
        Failure(component="attacker", error="TimeoutError"))


def test_a_placeholder_is_not_a_failure():
    """One analyst failed and the other is a placeholder: that is not "both failed"."""
    script = Script(decided("legitimate"), linguistic=ERROR, attacker=waiting("attacker"))
    nodes, _ = run(script.agents)
    assert nodes == SHORT


# ---------- no analysis, and a placeholder is part of the reason: always pending ----------

def waiting(name: str) -> AnalysisResult:
    return AnalysisResult(agent=name, status="not_implemented")


# name: (linguistic, attacker, failures)
NOT_ANALYZED = {
    "both are placeholders": (waiting("linguistic"), waiting("attacker"), []),
    "linguistic failed": (ERROR, waiting("attacker"), [("linguistic", "KeyError")]),
    "linguistic timed out": (TimeoutError(SECRET), waiting("attacker"),
                             [("linguistic", "TimeoutError")]),
    "attacker failed": (waiting("linguistic"), ERROR, [("attacker", "KeyError")]),
    "attacker timed out": (waiting("linguistic"), TimeoutError(SECRET),
                           [("attacker", "TimeoutError")]),
}
NO_DECISION = SupervisorDecision(status="not_implemented", action="finish")
# name: (answers of the Orchestrator, path, its own failure)
ORCHESTRATORS = {
    "phishing": ([decided("phishing")], SHORT, []),
    "legitimate": ([decided("legitimate")], SHORT, []),
    "suspicious": ([decided("suspicious", "insufficient_evidence")], SHORT, []),
    "legitimate after L2": ([ASK, decided("legitimate")], LONG, []),
    "asks for L2 twice": ([ASK, ASK_AGAIN], LONG, []),
    "failed": ([ERROR], SHORT, [("orchestrator", "KeyError")]),
    "failed after L2": ([ASK, ERROR], LONG, [("orchestrator", "KeyError")]),
    "placeholder": ([NO_DECISION], SHORT, []),
}


@pytest.mark.parametrize("answers", ORCHESTRATORS)
@pytest.mark.parametrize("name", NOT_ANALYZED)
def test_an_email_that_nobody_analyzed_is_pending(name, answers):
    """Whatever the Orchestrator says. Its answers and every failure stay visible inside."""
    linguistic, attacker, failures = NOT_ANALYZED[name]
    decisions, path, own_failure = ORCHESTRATORS[answers]
    script = Script(*decisions, linguistic=linguistic, attacker=attacker)
    nodes, state = run(script.agents)
    final = state["final"]
    assert nodes == path  # the rule changes the result, never the path
    assert (final.verdict, final.reason, final.decided_by) == (
        "pending", "agents_not_implemented", "pipeline")
    assert to_user_output(final).model_dump() == {
        "verdict": "pending", "explanation": EXPLANATIONS["agents_not_implemented"]}

    assert [(failure.component, failure.error) for failure in final.failures] == (
        failures + own_failure)
    placeholders = [agent for agent, answer in [("linguistic", linguistic), ("attacker", attacker)]
                    if isinstance(answer, AnalysisResult)]
    notes = [note for note in agent_notes(final) if not note.startswith("orchestrator")]
    assert notes == [f"{agent}: {PLACEHOLDER}" for agent in placeholders]

    kept = state["supervisor_decisions"]
    assert len(kept) == len(decisions)
    assert [decision for decision in kept if decision.status != "failed"] == [
        decision for decision in decisions if decision is not ERROR]


@pytest.mark.parametrize("verdict, uncertainty", [
    ("phishing", None), ("legitimate", None), ("suspicious", "conflicting_evidence")])
@pytest.mark.parametrize("other", ["placeholder", "failed"])
@pytest.mark.parametrize("missing", ["linguistic", "attacker"])
def test_one_completed_analysis_is_enough_for_a_decision(missing, other, verdict, uncertainty):
    answer = waiting(missing) if other == "placeholder" else ERROR
    script = Script(decided(verdict, uncertainty), **{missing: answer})
    final = run(script.agents)[1]["final"]
    assert (final.verdict, final.reason, final.decided_by) == (
        verdict, uncertainty or "orchestrator_decision", "orchestrator")


@pytest.mark.parametrize("raw, verdict, reason", [
    (TOO_BIG, "suspicious", "parse_failed"),
    (email_from("a@evil-login.com"), "phishing", "filter_match"),
], ids=["not parsed", "listed sender"])
def test_early_results_do_not_depend_on_the_analysts(raw, verdict, reason):
    script = Script(linguistic=waiting("linguistic"), attacker=waiting("attacker"))
    final = run(script.agents, raw)[1]["final"]
    assert script.calls == []
    assert (final.verdict, final.reason) == (verdict, reason)


# ---------- a partial failure does not stop the run or overrule a decision ----------

class BrokenFilter(Filter):
    def check(self, email):
        raise ERROR


WORKING, EMPTY = FILTER, Filter([], None)
BROKEN = BrokenFilter(LISTED, None)
PARTIAL = {
    "linguistic": ({"linguistic": ERROR}, WORKING, [("linguistic", "KeyError")]),
    "attacker": ({"attacker": TimeoutError()}, WORKING, [("attacker", "TimeoutError")]),
    "analyst cancelled its own work": ({"linguistic": asyncio.CancelledError()}, WORKING,
                                       [("linguistic", "CancelledError")]),
    "l1": ({"l1": ERROR}, WORKING, [("verification_l1", "KeyError")]),
    "l2": ({"l2": TimeoutError()}, WORKING, [("verification_l2", "TimeoutError")]),
    "filter without a list": ({}, EMPTY, [("filter", "FilterUnavailable")]),
    "filter broken": ({}, BROKEN, [("filter", "KeyError")]),
    "almost everything": ({"linguistic": ERROR, "l1": ERROR, "l2": ERROR}, EMPTY,
                          [("filter", "FilterUnavailable"), ("linguistic", "KeyError"),
                           ("verification_l1", "KeyError"), ("verification_l2", "KeyError")]),
}


@pytest.mark.parametrize("verdict", ["phishing", "legitimate"])
@pytest.mark.parametrize("name", PARTIAL)
def test_partial_failure_reaches_the_orchestrator_whose_decision_stands(name, verdict):
    answers, the_filter, failures = PARTIAL[name]
    script = Script(ASK, decided(verdict), **answers)
    nodes, state = run(script.agents, the_filter=the_filter)
    assert nodes == LONG
    final = state["final"]
    assert (final.verdict, final.reason) == (verdict, "orchestrator_decision")
    assert [(failure.component, failure.error) for failure in final.failures] == failures

    last = script.given_to("orchestrator")[-1]
    assert last.linguistic_result == state["linguistic_result"]
    assert last.attacker_result == state["attacker_result"]
    assert (last.verification_l1, last.verification_l2) == (
        state["verification_l1"], state["verification_l2"])


@pytest.mark.parametrize("the_filter, error", [(EMPTY, "FilterUnavailable"), (BROKEN, "KeyError")],
                         ids=["no list", "broken"])
def test_filter_that_could_not_check_is_never_a_clean_check(the_filter, error):
    script = Script(decided("legitimate"))
    _, state = run(script.agents, email_from("a@evil-login.com"), the_filter)
    assert state["filter_error"] == error
    assert "filter_result" not in state
    note = f"filter: the sender domain was not checked ({error})"
    assert note in script.given_to("l1")[0].limitations
    assert note in script.given_to("orchestrator")[0].limitations
    assert note in state["final"].limitations


def test_old_list_after_a_failed_update_still_stops_a_listed_sender():
    the_filter = Filter(LISTED, "2026-12-12T00:00:00Z", update_failed=True)
    nodes, state = run(Script().agents, email_from("a@evil-login.com"), the_filter)
    assert nodes == [*START, "finalize"]
    assert "filter_error" not in state


# ---------- deeper verification only on request, and only once ----------

def test_l2_gets_the_questions_and_the_l1_result():
    script = Script(ASK, decided("phishing"))
    run(script.agents)
    assert script.names[2:] == ["l1", "orchestrator", "l2", "orchestrator"]
    given = script.given_to("l2")[0]
    assert (given.requests, given.l1_result) == ((QUESTION,), L1)
    first, second = script.given_to("orchestrator")
    assert (first.verification_round, first.verification_l2, first.decisions) == (1, None, ())
    assert (second.verification_round, second.verification_l2, second.decisions) == (2, L2, (ASK,))


def test_no_l2_without_a_request():
    script = Script(decided("suspicious", "insufficient_evidence"))
    _, state = run(script.agents)
    assert "l2" not in script.names
    assert "verification_l2" not in state
    assert state["verification_round"] == 1


@pytest.mark.parametrize("l2", [L2, ERROR], ids=["l2 worked", "l2 failed"])
def test_second_request_is_refused_and_the_history_is_complete(l2):
    script = Script(ASK, ASK_AGAIN, l2=l2)
    _, state = run(script.agents)
    assert script.names.count("l2") == 1
    assert script.names.count("orchestrator") == 2
    assert state["supervisor_decisions"] == [ASK, ASK_AGAIN]
    assert state["verification_requests"] == list(ASK_AGAIN.requests)
    assert state["verification_round"] == 2


# ---------- emails, limitations and runs at the same time ----------

def test_missing_sender_continues_with_a_limitation():
    nodes, state = run(PLACEHOLDERS, email_from(None))
    assert nodes == SHORT
    assert state["filter_result"].decision == "not_detected"
    assert "sender: missing from the email" in state["final"].limitations


def test_limitations_of_every_agent_reach_the_final_result():
    _, state = run(Script(
        ASK, decided("legitimate"),
        linguistic=AnalysisResult(agent="linguistic", status="ok", limitations=["Short text."]),
        attacker=AnalysisResult(agent="attacker", status="ok", limitations=["No links."]),
        l1=VerificationResult(level="l1", status="ok", limitations=["No owner."]),
        l2=VerificationResult(level="l2", status="ok", limitations=["Still no owner."])).agents)
    assert state["final"].limitations[-4:] == (
        "linguistic: Short text.", "attacker: No links.", "verification_l1: No owner.",
        "verification_l2: Still no owner.")


# ---------- the final result says which agents did not run ----------

NOTHING = AnalysisResult(agent="linguistic", status="ok")  # it ran and found nothing
PLACEHOLDER = "not implemented yet, so it analyzed nothing"


def agent_notes(final) -> list[str]:
    names = ("linguistic: ", "attacker: ", "verification_l1: ", "verification_l2: ",
             "orchestrator: ")
    return [note for note in final.limitations if note.startswith(names)]


@pytest.mark.parametrize("linguistic, note, error", [
    (NOTHING, None, None),
    (ERROR, None, "KeyError"),
    (AnalysisResult(agent="linguistic", status="not_implemented"), PLACEHOLDER, None),
], ids=["ran and found nothing", "failed", "placeholder"])
def test_a_clean_a_failed_and_a_missing_analyst_are_told_apart(linguistic, note, error):
    _, state = run(Script(decided("legitimate"), linguistic=linguistic).agents)
    final = state["final"]
    assert agent_notes(final) == ([f"linguistic: {note}"] if note else [])
    assert final.failures == (
        (Failure(component="linguistic", error=error),) if error else ())
    assert final.verdict == "legitimate"  # the note does not change the decision


def test_a_skipped_verification_is_a_limitation_and_not_a_failure():
    _, state = run(Script(linguistic=ERROR, attacker=ERROR).agents)
    assert agent_notes(state["final"]) == [
        "verification_l1: skipped, because both analyses failed"]
    assert [failure.component for failure in state["final"].failures] == ["linguistic", "attacker"]


def test_every_placeholder_is_listed_when_nothing_is_implemented():
    _, state = run(PLACEHOLDERS)
    assert agent_notes(state["final"]) == [
        f"{name}: {PLACEHOLDER}"
        for name in ("linguistic", "attacker", "verification_l1", "orchestrator")]
    assert state["final"].failures == ()


def test_a_real_orchestrator_with_placeholders_lists_what_did_not_run():
    script = Script(ASK, decided("legitimate"))
    _, state = run(replace(PLACEHOLDERS, orchestrator=script.agents.orchestrator))
    assert agent_notes(state["final"]) == [
        f"{name}: {PLACEHOLDER}"
        for name in ("linguistic", "attacker", "verification_l1", "verification_l2")]


@pytest.mark.parametrize("raw", [TOO_BIG, email_from("a@evil-login.com")],
                         ids=["not parsed", "listed sender"])
def test_early_paths_do_not_mention_agents(raw):
    _, state = run(PLACEHOLDERS, raw)
    assert agent_notes(state["final"]) == []


def test_two_emails_in_the_same_graph_do_not_mix():
    async def scenario():
        both_started = asyncio.Barrier(2)

        async def linguistic(given):
            await both_started.wait()  # both emails are now inside the graph
            return AnalysisResult(agent="linguistic", status="ok", suspicions=[given.body])

        async def orchestrator(given):
            return decided("legitimate", explanation=given.linguistic_result.suspicions[0])

        rest = Script().agents
        app = build_graph(FILTER, Agents(linguistic, rest.attacker, rest.verification,
                                         orchestrator))
        return await asyncio.gather(*(
            app.ainvoke(initial_state(name, f"From: a@x.example\r\n\r\nbody of {name}".encode()))
            for name in ("one", "two")))

    states = asyncio.run(asyncio.wait_for(scenario(), timeout=10))
    assert [(s["final"].email_id, s["final"].explanation) for s in states] == [
        ("one", "body of one"), ("two", "body of two")]
    assert [len(s["supervisor_decisions"]) for s in states] == [1, 1]


# ---------- sample .eml files in tests/integration/data (synthetic, no links) ----------

@pytest.mark.parametrize("file_name, path, verdict", [
    ("blacklisted_phishing.eml", [*START, "finalize"], "phishing"),  # sender on the list
    ("legit_google.eml", SHORT, "pending"),                          # accounts.google.com
    ("no_from.eml", SHORT, "pending"),                               # no From header
])
def test_sample_email_file(record, file_name, path, verdict):
    nodes, state = run(PLACEHOLDERS, (DATA / file_name).read_bytes())
    record(f"file {file_name}", f"{len(path)} steps -> {verdict}",
           f"{len(nodes)} steps -> {state['final'].verdict}")
    assert state["parsed"].status == "complete"
    assert (nodes, state["final"].verdict) == (path, verdict)


# ---------- the graph against the approved architecture ----------

# (from, to, is the edge conditional?), from architecture.md, sections 1 and 5
APPROVED_EDGES = {
    ("__start__", "parser", False),
    ("parser", "filter", True), ("parser", "finalize", True),
    ("filter", "linguistic", True), ("filter", "attacker", True), ("filter", "finalize", True),
    ("linguistic", "verification_l1", False), ("attacker", "verification_l1", False),
    ("verification_l1", "orchestrator", True), ("verification_l1", "finalize", True),
    ("orchestrator", "verification_l2", True), ("orchestrator", "finalize", True),
    ("verification_l2", "orchestrator", False),
    ("finalize", "__end__", False),
}


def test_graph_has_exactly_the_approved_nodes_and_edges():
    graph = build_graph(FILTER, PLACEHOLDERS).get_graph()
    assert set(graph.nodes) - {"__start__", "__end__"} == {
        "parser", "filter", "linguistic", "attacker", "verification_l1", "orchestrator",
        "verification_l2", "finalize"}
    assert {(e.source, e.target, e.conditional) for e in graph.edges} == APPROVED_EDGES
    assert len(graph.edges) == len(APPROVED_EDGES)


def test_diagram_in_the_architecture_document_is_the_real_graph():
    """If this fails after an approved change, paste the new diagram into the document."""
    document = Path(__file__).parents[2] / "docs" / "pipeline" / "architecture.md"
    diagram = build_graph(FILTER, PLACEHOLDERS).get_graph().draw_mermaid().strip()
    assert diagram in document.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["linguistic", "attacker", "verification", "orchestrator"])
def test_any_single_placeholder_can_be_replaced(name):
    """Only the Agents object changes. The graph is built and run in the same way."""
    script = Script(decided("legitimate"))
    nodes, state = run(replace(PLACEHOLDERS, **{name: getattr(script.agents, name)}))
    assert nodes == SHORT
    assert script.names == ["l1" if name == "verification" else name]
    # A decision needs an analysis, and here at most one agent of the four is real.
    assert state["final"].verdict == "pending"
