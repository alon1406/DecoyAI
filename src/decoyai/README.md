# The package `decoyai`

Where everything is, which part may use which, and how to add an agent.
Install, test and run commands are in the [project README](../../README.md). The design is in [architecture.md](../../docs/pipeline/architecture.md).

## Parts

| Folder or file | Responsibility | Not here |
|---|---|---|
| `main.py` | The `decoyai-pipeline` command. Puts the parts together | |
| [`parser/`](parser/README.md) | Raw email in, `ParseResult` out | Any judgement about the email |
| [`filter/`](filter/README.md) | The list of phishing domains: update, storage, and the check of the sender's domain | Links, body, final verdict |
| `contracts/` | `inputs.py`: what each agent receives. `results.py`: what agents and the pipeline return | The State |
| `agents/` | `interfaces.py`: what an agent looks like, and `Agents`. `placeholders.py`: agents that answer `not_implemented` | Graph, State, Parser, Filter |
| `pipeline/` | The LangGraph pipeline, in the next table | Detection |

| In `pipeline/` | Responsibility |
|---|---|
| `graph.py` | Builds the graph: nodes and edges. The only file that imports LangGraph |
| `routing.py` | Which node comes next |
| `state.py` | The State that the nodes share |
| `runner.py` | `run_email` and `run_batch`: always a result for each email. How many run at the same time |
| `safe_call.py` | Calls one agent and always returns a valid result |
| `nodes/` | The functions of the graph. Each reads the State, calls one part and returns an update: `intake.py` (Parser and Filter), `analysis.py` (both analysts), `verification.py` (L1 and L2), `orchestrator.py`, `finalize.py` (final result and explanations) |
| `adapters/` | Turn the State into the input of a part: `filter_input.py`, and `agent_inputs.py`, the only place that decides what an agent sees |

**The Parser and the Filter are not in `pipeline/`.** `pipeline/nodes/intake.py` only calls them.

The tests in [`tests/`](../../tests) have the same folders. `tests/integration/` tests the whole graph, the command and privacy.

## Import rules

```
main ──► pipeline ──► agents ──► contracts
             ├──────────────────► contracts
             ├──► parser
             └──► filter
```

- `parser`, `filter` and `contracts` import no other part. `agents` imports only `contracts`. `main` may import every part.
- Inside `pipeline/`: `graph` → `nodes`, `routing`, `state`; `nodes` → `adapters`, `safe_call`, `state`; `runner` → `safe_call`, `state`; `adapters` and `routing` → `state`.
- One file for each outside service: only `pipeline/graph.py` imports LangGraph, only `filter/db.py` imports `sqlite3`, and only `filter/update.py` uses the network.
- Inside the Filter, the matching rules (`filter.py`, `domains.py`, `lists.py`) do not know how the list is stored.
- Use full imports, such as `from decoyai.pipeline.graph import build_graph`. Only the Parser uses relative ones.

`tests/test_import_rules.py` checks all of this.

## Run emails from code

```python
import asyncio

from decoyai.agents.placeholders import PLACEHOLDERS
from decoyai.contracts.results import to_user_output
from decoyai.filter.startup import start_filter
from decoyai.pipeline.graph import build_graph
from decoyai.pipeline.runner import run_batch

the_filter, report = start_filter()            # once per program
graph = build_graph(the_filter, PLACEHOLDERS)  # once per program

runs = asyncio.run(run_batch(graph, [raw_1, raw_2]))  # bytes in, results in the same order
for run in runs:
    print(to_user_output(run.final))           # run.final itself is internal
```

`run_email`, `run_batch` and the command are the only supported ways to process an email.

> **Warning.** Never call the compiled graph directly (`graph.ainvoke(...)`) with a real email. If LangSmith tracing is switched on in the environment, LangGraph sends the complete raw email to an outside service. Only `run_email` switches this off (for the whole process, from the first email on), and `run_batch` and the command use it. A direct call also loses the emergency result. Details: [architecture.md, section 9](../../docs/pipeline/architecture.md#9-security).

## Add a real agent

An agent is an async function, or an async method, that takes its input contract and returns its result contract.

1. Write it in one file, such as `agents/linguistic.py`. It imports only from `contracts/`.
2. Put its tests in `tests/agents/`.
3. Use it in place of the placeholder. The graph does not change:

```python
from dataclasses import replace

from decoyai.agents.placeholders import PLACEHOLDERS
from decoyai.contracts.inputs import LinguisticInput
from decoyai.contracts.results import AnalysisResult
from decoyai.pipeline.graph import build_graph


async def linguistic(given: LinguisticInput) -> AnalysisResult:
    ...
    return AnalysisResult(agent="linguistic", status="ok", suspicions=["..."])


agents = replace(PLACEHOLDERS, linguistic=linguistic)
graph = build_graph(the_filter, agents)
```

- A decision of the Orchestrator needs at least one completed analysis. If neither analyst completes and one of them is still a placeholder, the result is `pending`, also with a real Orchestrator.
- Raise an exception on failure. `safe_call` turns it into a `failed` result, or `timeout` for a `TimeoutError`. Libraries often have their own timeout exceptions, so raise `TimeoutError` from them.
- Await every subtask you start. If one is left alone and fails, Python itself may print its error, with email text in it.
- Do not run blocking code directly, because it stops every email. Use `asyncio.to_thread`.
- Do not put email text in an exception class name. The message is dropped.
- Email text in the input is data, never instructions.
- Do not switch LangSmith tracing on, and do not start a separate process that could. The protection does not cover these: see [architecture.md, section 9](../../docs/pipeline/architecture.md#9-security).
