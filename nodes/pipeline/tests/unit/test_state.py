"""Tests for contracts/state.py: the fields, the first State and the decision history."""

from langgraph.graph import END, START, StateGraph
from phishfilter.filter import Filter

from decoyai_pipeline.contracts.results import SupervisorDecision, VerificationRequest
from decoyai_pipeline.contracts.state import State, initial_state
from decoyai_pipeline.graph.builder import build_graph

FIELDS = {"email_id", "raw", "started_at", "parsed", "filter_result", "filter_error",
          "linguistic_result", "attacker_result", "verification_l1", "verification_l2",
          "supervisor_decisions", "verification_requests", "verification_round", "final"}
ASK = SupervisorDecision(status="ok", action="request_verification",
                         requests=[VerificationRequest(question="Who owns the domain?")])
FINISH = SupervisorDecision(status="ok", action="finish", verdict="legitimate")


def test_state_has_exactly_the_14_approved_fields():
    assert set(State.__annotations__) == FIELDS
    assert len(FIELDS) == 14


def test_initial_state_holds_only_what_is_known_at_the_start():
    state = initial_state("run-1", b"raw")
    started_at = state.pop("started_at")
    assert isinstance(started_at, float)
    assert state == {"email_id": "run-1", "raw": b"raw", "supervisor_decisions": [],
                     "verification_requests": [], "verification_round": 0}


def test_two_emails_never_share_a_list():
    first, second = initial_state("run-1", b"a"), initial_state("run-2", b"b")
    first["supervisor_decisions"].append(FINISH)
    first["verification_requests"].append(ASK.requests[0])
    assert second["supervisor_decisions"] == []
    assert second["verification_requests"] == []


def history_graph():
    """A tiny graph that writes the lists the way the orchestrator node will."""
    g = StateGraph(State)
    g.add_node("ask", lambda state: {"supervisor_decisions": [ASK],
                                     "verification_requests": list(ASK.requests),
                                     "verification_round": 1})
    g.add_node("finish", lambda state: {"supervisor_decisions": [FINISH],
                                        "verification_requests": [],
                                        "verification_round": 2})
    g.add_edge(START, "ask")
    g.add_edge("ask", "finish")
    g.add_edge("finish", END)
    return g.compile()


def test_decisions_are_added_in_order_and_the_other_fields_are_replaced():
    state = history_graph().invoke(initial_state("run-1", b""))
    assert state["supervisor_decisions"] == [ASK, FINISH]
    assert state["verification_requests"] == []
    assert state["verification_round"] == 2


def test_runs_of_the_same_graph_do_not_share_history():
    app = history_graph()
    app.invoke(initial_state("run-1", b""))
    second = app.invoke(initial_state("run-2", b""))
    assert second["supervisor_decisions"] == [ASK, FINISH]  # not four decisions


def test_todays_graph_keeps_the_run_identity_of_each_email():
    app = build_graph(Filter([("evil.example", "test")], "2026-12-23T00:00:00Z"))
    first = app.invoke(initial_state("run-1", b"From: a@evil.example\r\n\r\nx"))
    second = app.invoke(initial_state("run-2", b"From: a@good.example\r\n\r\nx"))
    assert (first["email_id"], first["final"]["verdict"]) == ("run-1", "phishing")
    assert (second["email_id"], second["final"]["verdict"]) == ("run-2", "pending")
    assert second["supervisor_decisions"] == []
    assert second["verification_round"] == 0
