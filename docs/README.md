# DecoyAI Documentation

Start here to find the current state of the project and the right document for each topic.

## Status

Updated: 2026-12-23

| Part | Code | State | Next |
|---|---|---|---|
| Pipeline | `nodes/pipeline` | The complete graph runs on one or several emails, with placeholder agents. Pipeline Foundation: end-to-end validation (Stage 6) awaiting review | See [pipeline/plan.md](pipeline/plan.md) |
| Parser | `nodes/parserNode` | Increment 1 done: plain-text emails | Increment 2 (HTML text and links), after the current milestone |
| Filter | `nodes/filterNode` | Done. List download repaired in Stage 1.5 | - |
| Agents and Orchestrator | - | Placeholder agents, connected to the complete graph | Real agents, after the current milestone |
| UI (mock mail client) | - | Not started | - |

## One authority per topic

| Topic | Document |
|---|---|
| Overview, install, run, test | [README.md](../README.md) |
| Working rules, for developers and AI assistants | [CLAUDE.md](../CLAUDE.md) |
| **Current work (the only active plan)** | [pipeline/plan.md](pipeline/plan.md) |
| Architecture, State, contracts, constraints | [pipeline/architecture.md](pipeline/architecture.md) |
| Project decisions, active and open | [decisions.md](decisions.md) |
| Pipeline package layout and import rules | [nodes/pipeline/README.md](../nodes/pipeline/README.md) |
| Parser output | [parser/normalized-email-v1.md](parser/normalized-email-v1.md) |
| Parser decisions | [parser/decision-log.md](parser/decision-log.md) |
| Filter rules and decisions | [filter/instructions.md](filter/instructions.md) |

If two documents disagree, the one listed here for that topic wins. Report the disagreement so it can be fixed.

## Reference only

These are not active plans. They will be updated or archived in Stage 7 of the current plan.

| Document | Note |
|---|---|
| [parser/implementation-plan.md](parser/implementation-plan.md) | Increments 2 to 4 are future work |
| [filter/plan.md](filter/plan.md) | Its stages are finished. Its open integration items are covered by the pipeline plan |
| `filter/*.pdf` | Background material on the Filter, in Hebrew |

[archive/](archive/README.md) holds superseded documents. Nothing in it is an instruction.

## Keeping this up to date

- Update the status table when a stage is completed.
- Record a new decision in its log before writing the code that depends on it.
- A new part of the system gets its own folder, `docs/<part>/`, and a row in the tables above. There is still only one active plan at a time, named above.
- Replaced documents move to `archive/` with a banner and a row in its index. Nothing is deleted without approval.
