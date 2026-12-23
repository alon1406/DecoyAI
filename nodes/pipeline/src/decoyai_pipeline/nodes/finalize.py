"""The nodes that end the graph and write the final result."""

from decoyai_pipeline.contracts.state import State


def processing_failure(state: State) -> dict:
    messages = [issue.message for issue in state["parsed"].issues]
    return {"final": {
        "verdict": "suspicious",
        "decided_by": "parser",
        "explanation": ["The email could not be analyzed."] + messages,
    }}


def filter_stop(state: State) -> dict:
    result = state["filter_result"]
    return {"final": {
        "verdict": "phishing",
        "decided_by": "filter",
        "explanation": result.findings,
        "sources": result.sources,
    }}


def agents_pending(state: State) -> dict:
    final = {
        "verdict": "pending",
        "decided_by": "none yet",
    }
    if "filter_error" in state:
        final["limitations"] = [
            "The sender domain was not checked: the phishing-domain list was unavailable."
        ]
    return {"final": final}
