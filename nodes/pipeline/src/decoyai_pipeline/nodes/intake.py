"""The first two nodes: the Parser and the Filter."""

from collections.abc import Callable

from decoyai.email_parser import parse
from phishfilter.filter import Filter

from decoyai_pipeline.adapters.filter_input import to_filter_input
from decoyai_pipeline.contracts.state import State


def parser_node(state: State) -> dict:
    return {"parsed": parse(state["raw"])}


def make_filter_node(the_filter: Filter) -> Callable[[State], dict]:
    """Build the filter node around a Filter that was loaded once at startup."""

    def filter_node(state: State) -> dict:
        email = to_filter_input(state["parsed"])
        return {"filter_result": the_filter.check(email)}

    return filter_node
