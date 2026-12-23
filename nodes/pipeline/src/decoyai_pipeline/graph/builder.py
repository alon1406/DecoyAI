"""Build the LangGraph pipeline: Parser -> Filter.

build_graph() gets a Filter that was loaded ONCE at startup.
"""

from langgraph.graph import END, START, StateGraph
from phishfilter.filter import Filter

from decoyai_pipeline.contracts.state import State
from decoyai_pipeline.graph.routing import after_filter, after_parser
from decoyai_pipeline.nodes.finalize import agents_pending, filter_stop, processing_failure
from decoyai_pipeline.nodes.intake import make_filter_node, parser_node


def build_graph(the_filter: Filter):
    g = StateGraph(State)

    g.add_node("parser", parser_node)
    g.add_node("processing_failure", processing_failure)
    g.add_node("filter", make_filter_node(the_filter))
    g.add_node("filter_stop", filter_stop)
    g.add_node("agents_pending", agents_pending)

    g.add_edge(START, "parser")
    g.add_conditional_edges("parser", after_parser, ["filter", "processing_failure"])
    g.add_conditional_edges("filter", after_filter, ["filter_stop", "agents_pending"])
    g.add_edge("processing_failure", END)
    g.add_edge("filter_stop", END)
    g.add_edge("agents_pending", END)

    return g.compile()
