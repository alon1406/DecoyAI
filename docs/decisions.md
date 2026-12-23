# DecoyAI Decisions Log

The only log of project-level and pipeline decisions. Component decisions live in [parser/decision-log.md](parser/decision-log.md) and [filter/instructions.md](filter/instructions.md).

- A new decision is added here before the code that depends on it.
- A replaced decision stays in the table, marked **Superseded**, with what replaced it. Do not follow superseded rows.

## Active decisions

### 2026-12-23: Pipeline Foundation

| Topic | Decision |
|---|---|
| Source of truth | [pipeline/architecture.md](pipeline/architecture.md) and [pipeline/plan.md](pipeline/plan.md). Older plans are historical |
| Flow | Eight nodes: `parser`, `filter`, `linguistic`, `attacker`, `verification_l1`, `orchestrator`, `verification_l2`, `finalize` |
| Classification | Analysts raise suspicions only. Only the Orchestrator decides on the agent path |
| Verdicts | `phishing`, `legitimate`, `suspicious`; `pending` during development only |
| Deeper verification | L2 runs only on an explicit Orchestrator request, at most once per email |
| Final result | Only `finalize` writes it. The user sees only `UserOutput` (verdict and explanation) |
| Models | Pydantic, unknown fields rejected, immutable |
| `SupervisorDecision` | Inconsistent combinations are rejected and end as `suspicious` |
| Uncertainty reason | When the Orchestrator itself decides `suspicious`, it must state `insufficient_evidence` or `conflicting_evidence`. Technical failures keep their own reasons |
| Filter data source | The manifest and numbered parts in the official GitHub repository, verified against the published checksum of the whole list. Details in [filter/instructions.md](filter/instructions.md) |
| Filter failure | Separate `filter_error` field; the Filter's contract does not change. It holds `FilterUnavailable` when there is no usable list, otherwise the exception class name |
| Filter availability | `Filter.available` is true when at least one active domain is loaded. A Filter with no usable list is a processing limitation, never a clean check. Availability is separate from a failed update and from the age of the list |
| Skipped L1 | `skipped` status, for verification only; `verification_round` stays 0 |
| Agents | Async functions injected through `Agents`, each with its own input model |
| `error` and status | `error` is required for `failed` and `timeout`, and only for them |
| Final verdict and reason | Each reason allows only its approved verdicts, so a failure that prevents a decision can never become `legitimate`. A partial failure does not overrule a decision the Orchestrator still made |
| Agent calls | Every agent call goes through `safe_call`: always a valid result, one attempt, only the exception class name is kept |
| Duration | Kept in `EmailRun`, next to the `FinalResult`. It is internal and not printed |
| Outside tracing | Privacy requirement: email content and internal processing data must not be transmitted to external services through telemetry, tracing, or debugging mechanisms. LangSmith tracing is therefore always off |
| Command output | Standard output has only file names and `UserOutput`. Everything else goes to standard error |
| Exit code | 1 if a file could not be read or an email ended with `pipeline_error`. Verdicts never change it |
| Limitations | Fixed text that starts with the field name. Parser messages are not copied, because some quote the email |
| Decision history | `operator.add` reducer; the node returns only the new decision |
| Run identity | `email_id` is created exactly once per run and kept in emergency results |
| Concurrency | One constant, `MAX_CONCURRENT_EMAILS`, default 3, also a parameter |
| Failure isolation | Each email runs in its own wrapper that returns an emergency result |
| Timeouts and retries | Time is measured only. Limits are deferred; no automatic retries |
| Package | `decoyai_pipeline`, an installable package organized by responsibility |
| Filter packaging | The Filter gets a `pyproject.toml`, installed in editable mode, so `PYTHONPATH` is no longer needed |
| Language | English for code, documents, system output and working discussions |
| Way of working | Claude Code writes the code in approved stages; the developers review and approve each stage |
| Git | Every push needs its own explicit approval (see `CLAUDE.md`) |

### Earlier decisions still in force

| Date | Decision |
|---|---|
| 2026-11-20 | The Parser gives the Filter only `sender_domain`. Links go from the Parser straight to the agents |
| 2026-11-20 | The supervisor agent is called **Orchestrator** |
| 2026-12-10 | The pipeline uses LangGraph (`StateGraph`, nodes and edges only; no checkpointers, no LangGraph Platform), pinned to `langgraph==1.3.1` |
| 2026-12-10 | The Filter is loaded once at startup, outside the graph, and passed to `build_graph` |
| 2026-12-10 | `raw` in the State is `bytes` |
| 2026-12-12 | The pipeline code lives in `nodes/pipeline/` |
| 2026-12-12 | `sender_domain` comes from the first address of the `From` header (still open, see below) |
| 2026-12-12 | Python 3.12 or newer for the whole project |
| 2026-12-12 | An email that cannot be parsed is `suspicious`, never cleared. `complete` and `partial` continue to the Filter |
| 2026-12-12 | On Windows, the virtual environment is made with the Windows Python, not the MSYS2 Python |
| 2026-12-12 | Pipeline tests print a table of input, expected and actual results |
| 2026-12-16 | The two analysts run in parallel, and verification starts only after both finish |
| 2026-12-21 | Documentation lives under `docs/<part>/`; `nodes/` holds code |

## Superseded decisions

| Date | Decision | Replaced by |
|---|---|---|
| 2026-12-10 | Alon and Daniel write the pipeline by hand to learn LangGraph | 2026-12-23, way of working |
| 2026-12-12 | All pipeline work happens on `feature/orchestrator` | 2026-12-23, `feature/pipeline-foundation` |
| 2026-12-12 | Phases A, B and C, with generic agents in parallel | 2026-12-23, stages in the plan |
| 2026-12-12 | Separate finish nodes (`processing_failure`, `filter_stop`) | 2026-12-23, one `finalize` node |
| 2026-12-12 | Phase B locked, Parser and Filter only | Unlocked 2026-12-21, replaced 2026-12-23 |
| 2026-12-12 | Skip the warm-up graph (Step 0.5) | No longer relevant |
| 2026-12-16 | "Round 2" repeats the same verification node when key evidence is missing | 2026-12-23, `verification_l2` on Orchestrator request |
| 2026-12-21 | Phase B plan with `AgentSummary`, agent verdicts, most-severe-verdict rule and per-node timeouts | 2026-12-23, architecture |
| Before 2026-12-23 | Two final classes, "Phishing" and "Legitimate" | 2026-12-23, verdicts |

## Open decisions

Do not assume an answer to these.

| Topic | State |
|---|---|
| Source of `sender_domain` | `From` is used today. `Return-Path`, or both, is still possible |
| Numeric confidence score | The architecture has none. Whether the course requires one is to be confirmed with the supervisor |
| Response-time target | The constraints say under 30 seconds. The archived Phase B plan says 30 seconds in 90% of cases and never over 60. Kept open for the real-agents phase (Phase C). No timeout is enforced before then |
| Machine-readable batch output | For future consideration: the whole batch as JSON or JSONL. Today each result is a separate JSON object under its file name. Not implemented |
| Age of the upstream list | The Filter knows when it downloaded the list, not when upstream last changed it. Recorded as a known limitation, for future consideration |
| Listed shared-hosting subdomains | **For Phase C, when designing the Verification agent and its URL and domain checks.** The Filter skips 24,915 upstream entries under shared hosting (such as `vercel.app` and `github.io`), and nearly all are specific subdomains. Whether to treat a listed subdomain differently from its parent domain is open. The current exclusion policy stays until a decision is approved. Counts are in [filter/instructions.md](filter/instructions.md) |
| Other Filter source concerns | Checksum timing and trust in the upstream account: known limitations in [filter/instructions.md](filter/instructions.md), for future consideration |
| Platforms | Tested on Linux with Python 3.12 and 3.14. Windows is checked by the team before the merge, with the steps in the [project README](../README.md) |
| Shape of a link for the agents | Only the target is passed today. The Parser should extract both the target and the visible text, which helps reveal disguised links. The input changes when the Parser extracts links |
| Parser Increments 2 and 3 | Needed before real agents are useful: multipart, HTML, quoted-printable and base64 bodies cannot be read yet. Not part of the current milestone |
| Parser coverage on our dataset | Not measured. Count how many emails give a readable body, before and after the Parser increments |
| Email text that reaches the Orchestrator | Two ways exist: a Filter note can name the sender's domain, and a real agent may quote the email in its suspicions or findings. Review both when the prompts are designed |
| Details of agent failures | Only the exception class name is kept. For real agents, decide on a safe way to record more without email text (Phase C) |
| Text for the Verification agent | It receives the suspicions, but not the subject or the body. Review whether it needs selected text to verify linguistic suspicions |
