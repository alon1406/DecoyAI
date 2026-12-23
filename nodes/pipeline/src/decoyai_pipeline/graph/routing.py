"""Routing functions: read the State and name the next node. They are not nodes."""

from decoyai_pipeline.contracts.state import State


def after_parser(state: State) -> str:
    if state["parsed"].status == "failed":
        return "processing_failure"
    return "filter"  # "complete" and "partial" both continue


def after_filter(state: State) -> str:
    if state["filter_result"].decision == "phishing":
        return "filter_stop"
    return "agents_pending"
