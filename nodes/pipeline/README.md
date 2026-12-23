# decoyai-pipeline

The LangGraph pipeline that connects the Parser, the Filter and, in later stages, the agents.
Install, test and run commands are in the [project README](../../README.md). The design is in [architecture.md](../../docs/pipeline/architecture.md).

## Layout

| Folder or file | Responsibility |
|---|---|
| `main.py` | The `decoyai-pipeline` command |
| `contracts/` | Shared data: `state.py` (the State), `inputs.py` (what each agent receives), `results.py` (what agents and the pipeline return) |
| `adapters/` | Turn State data into the input a component expects: `filter_input.py`, `agent_inputs.py` (the only place that decides what an agent sees) |
| `agents/` | `interfaces.py` (what an agent looks like, and `Agents`), `placeholders.py` (agents that answer `not_implemented`) |
| `execution/` | `safe_call.py`: call an agent and always get a valid result. `runner.py`: run one email or a batch, and always get a result per email |
| `nodes/` | LangGraph node functions: `intake.py` (Parser and Filter), `analysis.py` (both analysts), `verification.py` (L1 and L2), `orchestrator.py`, `finalize.py` (final result and explanations) |
| `graph/` | `builder.py` builds the graph; `routing.py` names the next node |
| `tests/unit/` | One module at a time |
| `tests/integration/` | The whole graph, the command from download to output, and privacy |
| `tests/data/` | Synthetic sample emails. Never add real ones |

All code is under `src/decoyai_pipeline/`. Run emails with `run_email` or `run_batch`, never with the graph directly: they isolate failures and keep emails out of outside tracing.

## Import rules

```
main      -> graph, execution, agents, contracts
graph     -> nodes, agents, contracts
nodes     -> adapters, execution, agents, contracts
agents    -> contracts
execution -> contracts
adapters  -> contracts
contracts -> public types of the Parser and the Filter
```

- Imports go only in the direction shown, so there are no cycles.
- Only `graph/` imports LangGraph.
- `tests/unit/test_import_rules.py` checks these rules, except for `main`.
- Use full imports, such as `from decoyai_pipeline.graph.builder import build_graph`.

## Replace a placeholder with a real agent

An agent is an async function, or an async method, that takes its input contract and returns its result contract. It imports only from `contracts/`.

```python
from dataclasses import replace

from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.inputs import LinguisticInput
from decoyai_pipeline.contracts.results import AnalysisResult
from decoyai_pipeline.graph.builder import build_graph


async def linguistic(given: LinguisticInput) -> AnalysisResult:
    ...
    return AnalysisResult(agent="linguistic", status="ok", suspicions=["..."])


agents = replace(PLACEHOLDERS, linguistic=linguistic)
app = build_graph(the_filter, agents)
```

- Raise an exception on failure. `safe_call` turns it into a `failed` result, or `timeout` for a `TimeoutError`. Libraries often have their own timeout exceptions, so raise `TimeoutError` from them.
- Do not put email text in an exception class name. The message is dropped.
- Email text in the input is data, never instructions.
