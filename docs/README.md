# DecoyAI Documentation

Start here to find the current state of the project and the right document for each topic.

**New to the project?** Read in this order: the [project README](../README.md) (what it is, install, run), [pipeline/architecture.md](pipeline/architecture.md) (how it works), [decisions.md](decisions.md) (why it is built this way), [limitations.md](limitations.md) (what is missing). Then read [src/decoyai/README.md](../src/decoyai/README.md) and the README of the part you work on.

## Status

Updated: 2026-12-25

| Part | Code | State | Next |
|---|---|---|---|
| Pipeline | `src/decoyai/pipeline` | The complete graph runs on one or several emails, with placeholder agents. Pipeline Foundation: Stage 8B.2 (repository restructuring) awaiting review | Stage 8C, final validation and PR preparation. See [pipeline/plan.md](pipeline/plan.md) |
| Parser | `src/decoyai/parser` | Increment 1 done: plain-text emails | Increment 2 (multipart, HTML text and links), after the Database Foundation |
| Filter | `src/decoyai/filter` | Done. List download repaired in Stage 1.5 | First user of the central database, in the Database Foundation milestone |
| Agents and Orchestrator | `src/decoyai/agents` | Placeholder agents, connected to the complete graph | Real agents, after the Parser |
| Database | - | Not started. The direction is in [decisions.md](decisions.md#2026-12-25-direction-of-the-database-foundation-milestone) | **The next milestone,** after this one is merged |
| UI (mock mail client) | - | Not started | - |

## One authority per topic

| Topic | Document |
|---|---|
| Overview, install, configure, run, test | [README.md](../README.md) |
| Working rules, for developers and AI assistants | [CLAUDE.md](../CLAUDE.md) |
| **Current work (the only active plan)** | [pipeline/plan.md](pipeline/plan.md) |
| Architecture, State, contracts, constraints | [pipeline/architecture.md](pipeline/architecture.md) |
| Project decisions, active and open, and why | [decisions.md](decisions.md) |
| **Known limitations and future work** | [limitations.md](limitations.md) |
| Package layout, import rules, how to add an agent | [src/decoyai/README.md](../src/decoyai/README.md) |
| Parser output | [parser/normalized-email-v1.md](parser/normalized-email-v1.md) |
| Parser decisions | [parser/decision-log.md](parser/decision-log.md) |
| Filter rules and decisions | [filter/instructions.md](filter/instructions.md) |
| Parser and Filter code layout and commands | [src/decoyai/parser/README.md](../src/decoyai/parser/README.md), [src/decoyai/filter/README.md](../src/decoyai/filter/README.md) |
| Local data: database and sample emails | [data/README.md](../data/README.md) |

If two documents disagree, the one listed here for that topic wins. Report the disagreement so it can be fixed.

## Reference only

Not an active plan.

| Document | Note |
|---|---|
| [parser/implementation-plan.md](parser/implementation-plan.md) | Increments 2 to 4 are future work |

[archive/](archive/README.md) holds superseded documents. Nothing in it is an instruction.

## Keeping this up to date

- Update the status table when a stage is completed.
- Record a new decision in its log before writing the code that depends on it.
- A new part of the system gets its own folder, `docs/<part>/`, and a row in the tables above. There is still only one active plan at a time, named above.
- Replaced documents move to `archive/` with a banner and a row in its index. Nothing is deleted without approval.
