# decoyai-pipeline

The LangGraph pipeline that connects the Parser, the Filter and, in later stages, the agents.
Install, test and run commands are in the [project README](../../README.md). The design is in [architecture.md](../../docs/pipeline/architecture.md).

## Layout

| Folder or file | Responsibility |
|---|---|
| `main.py` | The `decoyai-pipeline` command |
| `contracts/` | Shared data: `state.py` (the State), `inputs.py` (what each agent receives), `results.py` (what agents and the pipeline return) |
| `adapters/` | Turn State data into the input a component expects: `filter_input.py`, `agent_inputs.py` (the only place that decides what an agent sees) |
| `nodes/` | LangGraph node functions: `intake.py` (Parser and Filter), `finalize.py` (final result) |
| `graph/` | `builder.py` builds the graph; `routing.py` names the next node |
| `tests/unit/` | One module at a time |
| `tests/integration/` | The whole graph |
| `tests/data/` | Synthetic sample emails. Never add real ones |

All code is under `src/decoyai_pipeline/`. Folders for agents and execution are added when the [plan](../../docs/pipeline/plan.md) reaches them.

## Import rules

```
main      -> graph, contracts
graph     -> nodes, contracts
nodes     -> adapters, contracts
adapters  -> contracts
contracts -> public types of the Parser and the Filter
```

- Imports go only in the direction shown, so there are no cycles.
- Only `graph/` imports LangGraph.
- Use full imports, such as `from decoyai_pipeline.graph.builder import build_graph`.
