# Archive

**Nothing in this folder is an instruction.** These documents record how the project got here. They contain outdated architecture, plans and commands. Developers and AI assistants must follow the replacements below.

## Archived documents

| Archived | Original location | Language | Why | Replaced by |
|---|---|---|---|---|
| `pipeline/GRAPH_ARCHITECTURE.md` | repository root (never committed) | Hebrew | Translated and extended | [pipeline/architecture.md](../pipeline/architecture.md) |
| `pipeline/CLAUDE_HANDOFF.md` | repository root (never committed) | Hebrew | Instructions absorbed | [pipeline/plan.md](../pipeline/plan.md) |
| `pipeline/plan-phase-a-b.md` | `docs/pipeline/plan.md` | English | Phase A is done; the Phase B draft was replaced | [pipeline/plan.md](../pipeline/plan.md) |
| `pipeline/phase-b-guide-he.md` | `docs/pipeline/` | Hebrew | Explains the replaced Phase B draft | [pipeline/architecture.md](../pipeline/architecture.md) |
| `pipeline/langgraph-work-plan-he.pdf` | `docs/pipeline/` | Hebrew | Explains Phase A and an older draft with three parallel agents | [pipeline/plan.md](../pipeline/plan.md) |

Markdown files carry a banner at the top; the rest of their text is unchanged. PDF files are byte-identical to the originals.

## Where the original architecture went

`GRAPH_ARCHITECTURE.md` to [architecture.md](../pipeline/architecture.md):

| Original section | Now in |
|---|---|
| Work goal | Introduction |
| Flow of one email, and the joint wait | Section 1 |
| Node responsibilities, and why verification is shared | Section 2 |
| The agreed State | Section 3 |
| What moves between components | Section 4; limits on L2 and retries in Section 5 |
| Edge-case behavior | Section 6 |
| Meaning of the output | Section 7 |
| Work left for real models | Section 11 |

`CLAUDE_HANDOFF.md`:

| Original section | Now in |
|---|---|
| First task, and the starting point to verify | Done during planning; results in [plan.md](../pipeline/plan.md), Baseline |
| Older draft compared with the current decisions | [decisions.md](../decisions.md), Superseded decisions |
| Suggested order of progress | plan.md, stages 2 to 6 |
| Main acceptance example | plan.md, Stage 4 validation |
| Open implementation details | Settled: architecture.md, Sections 3, 4 and 7; [decisions.md](../decisions.md) |
| Limits of the phase | plan.md, Scope; architecture.md, Section 11 |
