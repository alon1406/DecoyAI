"""The first two nodes: the Parser and the Filter."""

from collections.abc import Callable

from decoyai.email_parser import parse
from phishfilter.filter import Filter

from decoyai_pipeline.adapters.filter_input import to_filter_input
from decoyai_pipeline.contracts.state import State
from decoyai_pipeline.execution.safe_call import error_name

# Written to filter_error when the Filter has no usable list.
FILTER_UNAVAILABLE = "FilterUnavailable"


def parser_node(state: State) -> dict:
    return {"parsed": parse(state["raw"])}


def make_filter_node(the_filter: Filter) -> Callable[[State], dict]:
    """Build the filter node around a Filter that was loaded once at startup."""

    def filter_node(state: State) -> dict:
        # With no list, check() would answer "not_detected" without comparing
        # anything. That must never look like a clean check.
        if not the_filter.available:
            return {"filter_error": FILTER_UNAVAILABLE}
        try:
            return {"filter_result": the_filter.check(to_filter_input(state["parsed"]))}
        except Exception as error:  # the email still continues to the analysts
            return {"filter_error": error_name(error)}

    return filter_node
