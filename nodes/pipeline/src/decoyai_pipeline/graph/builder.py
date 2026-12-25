"""Build the LangGraph pipeline. The design is in architecture.md, sections 1 and 5.

build_graph() gets a Filter that was loaded ONCE at startup, and the agents.
Agents are async, so the graph is run with ainvoke(), not invoke().
"""

from langgraph.graph import END, START, StateGraph
from decoyai.filter.filter import Filter

from decoyai_pipeline.agents.interfaces import Agents
from decoyai_pipeline.contracts.state import State
from decoyai_pipeline.graph.routing import (
    ANALYSTS,
    after_filter,
    after_orchestrator,
    after_parser,
    after_verification_l1,
)
from decoyai_pipeline.nodes.analysis import make_attacker_node, make_linguistic_node
from decoyai_pipeline.nodes.finalize import finalize
from decoyai_pipeline.nodes.intake import make_filter_node, parser_node
from decoyai_pipeline.nodes.orchestrator import make_orchestrator_node
from decoyai_pipeline.nodes.verification import (
    make_verification_l1_node,
    make_verification_l2_node,
)


def build_graph(the_filter: Filter, agents: Agents):
    g = StateGraph(State)

    g.add_node("parser", parser_node)
    g.add_node("filter", make_filter_node(the_filter))
    g.add_node("linguistic", make_linguistic_node(agents.linguistic))
    g.add_node("attacker", make_attacker_node(agents.attacker))
    g.add_node("verification_l1", make_verification_l1_node(agents.verification))
    g.add_node("orchestrator", make_orchestrator_node(agents.orchestrator))
    g.add_node("verification_l2", make_verification_l2_node(agents.verification))
    g.add_node("finalize", finalize)

    g.add_edge(START, "parser")
    g.add_conditional_edges("parser", after_parser, ["filter", "finalize"])
    g.add_conditional_edges("filter", after_filter, [*ANALYSTS, "finalize"])
    g.add_edge(ANALYSTS, "verification_l1")  # a list means: wait for both, then run once
    g.add_conditional_edges("verification_l1", after_verification_l1, ["orchestrator", "finalize"])
    g.add_conditional_edges("orchestrator", after_orchestrator, ["verification_l2", "finalize"])
    g.add_edge("verification_l2", "orchestrator")
    g.add_edge("finalize", END)

    return g.compile()
