"""The LangGraph pipeline: Parser -> Filter (Phase A).

build_graph() gets a Filter that was loaded ONCE at startup.
All nodes are defined inside it, so they can use that Filter.
Every node returns a dict with ONLY the fields it fills.
"""

from decoyai.email_parser import parse
from langgraph.graph import END, START, StateGraph
from phishfilter.filter import Filter

from adapter import to_filter_input
from state import State


def build_graph(the_filter: Filter):

    # ---------- nodes ----------

    def parser_node(state: State) -> dict:
        return {"parsed": parse(state["raw"])}

    def processing_failure(state: State) -> dict:
        messages = [issue.message for issue in state["parsed"].issues]
        return {"final": {
            "verdict": "suspicious",
            "decided_by": "parser",
            "explanation": ["The email could not be analyzed."] + messages,
        }}

    def filter_node(state: State) -> dict:
        email = to_filter_input(state["parsed"])
        return {"filter_result": the_filter.check(email)}

    def filter_stop(state: State) -> dict:
        result = state["filter_result"]
        return {"final": {
            "verdict": "phishing",
            "decided_by": "filter",
            "explanation": result.findings,
            "sources": result.sources,
        }}

    def agents_pending(state: State) -> dict:
        return {"final": {
            "verdict": "pending",
            "decided_by": "none yet",
        }}

    # ---------- routing functions (not nodes) ----------

    def after_parser(state: State) -> str:
        if state["parsed"].status == "failed":
            return "processing_failure"
        return "filter"  # "complete" and "partial" both continue

    def after_filter(state: State) -> str:
        if state["filter_result"].decision == "phishing":
            return "filter_stop"
        return "agents_pending"

    # ---------- wiring the graph ----------

    g = StateGraph(State)

    g.add_node("parser", parser_node)
    g.add_node("processing_failure", processing_failure)
    g.add_node("filter", filter_node)
    g.add_node("filter_stop", filter_stop)
    g.add_node("agents_pending", agents_pending)

    g.add_edge(START, "parser")
    g.add_conditional_edges("parser", after_parser, ["filter", "processing_failure"])
    g.add_conditional_edges("filter", after_filter, ["filter_stop", "agents_pending"])
    g.add_edge("processing_failure", END)
    g.add_edge("filter_stop", END)
    g.add_edge("agents_pending", END)

    return g.compile()
