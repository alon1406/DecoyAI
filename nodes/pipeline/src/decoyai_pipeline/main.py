"""Run the pipeline on one .eml file from the terminal.

Usage:
    decoyai-pipeline mail.eml
"""

import asyncio
import sys
from pathlib import Path
from uuid import uuid4

from phishfilter.startup import start_filter

from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.results import to_user_output
from decoyai_pipeline.contracts.state import initial_state
from decoyai_pipeline.graph.builder import build_graph


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: decoyai-pipeline <file.eml>")
        return 2

    the_filter, report = start_filter()  # ONCE, before the graph
    if report.error:
        used = "using the old list" if the_filter.available else "and there is no usable list"
        print(f"note: list update failed, {used} ({report.error})")

    app = build_graph(the_filter, PLACEHOLDERS)

    raw = Path(sys.argv[1]).read_bytes()  # bytes, not text
    state = asyncio.run(app.ainvoke(initial_state(uuid4().hex, raw)))

    print("parser status:", state["parsed"].status)
    if "filter_result" in state:
        print("filter decision:", state["filter_result"].decision)
    elif "filter_error" in state:
        print(f"filter decision: (could not check: {state['filter_error']})")
    else:
        print("filter decision: (filter did not run)")
    print(to_user_output(state["final"]).model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
