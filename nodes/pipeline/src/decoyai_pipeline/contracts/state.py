"""The shared State that flows through the graph.

Every node receives the whole State and returns a dict with ONLY the
fields it filled. LangGraph merges that dict into the State.
"""

from typing import TypedDict

from decoyai.email_parser import ParseResult
from phishfilter.schemas import FilterResult


class State(TypedDict, total=False):
    raw: bytes  # the raw .eml bytes (input of the graph)
    parsed: ParseResult  # filled by the parser node
    filter_result: FilterResult  # filled by the filter node, if it could check
    filter_error: str  # filled by the filter node instead, if it could not check
    final: dict  # filled by the last node (the verdict)
