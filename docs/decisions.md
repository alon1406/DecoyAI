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
| Supported execution | Emails are processed only through `run_email`, `run_batch` or the `decoyai-pipeline` command. Calling the compiled graph directly is not supported, because it skips failure isolation and the tracing protection |
| Domain in the Filter's explanation | Allowed, because it is limited to the validated domain from the list, never the sender's own text |
| Real emails | Never committed and never quoted in a document, a test or an expected result. Every committed example is synthetic, with fictional people and reserved example domains |
| Documents | Limitations and future work live only in [limitations.md](limitations.md) |
| Exit code | 1 if a file could not be read, an email ended with `pipeline_error`, or the Filter could not start. Verdicts never change it |
| Limitations | Start with the field name. Our own notes are fixed text, and Parser messages are not copied, because some quote the email. Two kinds are not fixed: a Filter note can name the sender's domain, and an agent writes its own |
| Decision history | `operator.add` reducer; the node returns only the new decision |
| Run identity | `email_id` is created exactly once per run and kept in emergency results |
| Concurrency | One constant, `MAX_CONCURRENT_EMAILS`, default 3, also a parameter |
| Failure isolation | Each email runs in its own wrapper that returns an emergency result |
| Timeouts and retries | Time is measured only. Limits are deferred; no automatic retries |
| Language | English for code, documents, system output and working discussions |
| Way of working | Claude Code writes the code in approved stages; the developers review and approve each stage |
| Git | Every push needs its own explicit approval (see `CLAUDE.md`) |

### 2026-12-25: Approved fixes (Stage 8B)

| Topic | Decision |
|---|---|
| Scope of the tracing protection | `run_email` switches LangSmith tracing off for its own run and, from the first email on, for the whole process. The second part is needed because a thread started by an agent does not inherit the setting of the run. Importing the package changes nothing. What is covered and what is not is in [architecture.md, section 9](pipeline/architecture.md#9-security) |
| Cancellation inside an agent | If the run itself is being cancelled, the cancellation is passed on. A `CancelledError` that an agent raises when nobody cancelled the run is an ordinary failure of that agent |
| Agents that did not run | A placeholder or a skipped L1 is recorded in `limitations` of the internal result, never in `failures` |
| Length of an explanation | At most 600 characters, in addition to three sentences and 60 words. 60 English words take about 360 characters, so 600 leaves room for long domain names and only stops text without spaces |
| Dataset visibility | **Temporary.** The Hugging Face dataset stays public for now. This does not settle its license, redistribution rights, personal data or privacy: see [Open decisions](#open-decisions). Real emails are still never committed or quoted |

### 2026-12-25: Repository structure (Stage 8B.2)

| Topic | Decision |
|---|---|
| One package | The whole project is one installable package, `decoyai`, under `src/`, with one `pyproject.toml`. The command stays `decoyai-pipeline` |
| Modules | `parser`, `filter`, `contracts`, `agents` and `pipeline`. The first three import no other part of the project, and `agents` imports only `contracts`. A test checks it |
| Execution | `runner.py` and `safe_call.py` live in `pipeline/`. In a folder of their own, that folder and `pipeline/` would import each other |
| State | `pipeline/state.py`, because it holds the types of the Parser and the Filter. `contracts/` has only what an agent receives and returns, and the final result |
| Graph nodes | `pipeline/nodes/`. "Node" now means only a node of the graph |
| SQLite | Only `filter/db.py` knows SQLite. The matching rules do not depend on how the list is stored. No storage framework and no base classes |
| Local data | Everything downloaded or created on a computer is in the root `data/` folder, and is never committed |
| No code for the future | No empty folder, unused interface or database module before something needs it |

### 2026-12-25: Final adjustments (Stage 8B.3)

| Topic | Decision |
|---|---|
| Verdict with a mix of real and placeholder agents | When neither analyst completes successfully and at least one of them is `not_implemented`, the verdict is `pending`, whatever the Orchestrator answers. Without an analysis it has nothing to decide from. When both analysts fail, the result stays `suspicious`. When at least one completes, the Orchestrator's decision counts |
| Tracing during tests | `tests/conftest.py` switches LangSmith tracing off for every test run. Only the privacy tests switch it on, with a server on the same computer. The protection of the program itself does not change |

### 2026-12-25: Direction of the Database Foundation milestone

The next milestone, on `feature/database-foundation`, after Pipeline Foundation is merged into `main`. It comes before large Parser work and real agents. **Nothing of it is implemented, and its detailed design is not decided.**

| Topic | Decision |
|---|---|
| Database | MongoDB Atlas, as the central database. The Filter is its first user |
| Domain list | One shared list with versions, and one central way to update it |
| Lookup | A direct, indexed query for each email, not a list in memory |
| Local copy | No stored local copy of the list in the first version. A versioned copy in memory is a possible later optimization, if measurements justify it |
| Versions | An experiment can use one fixed version of the list, and a new version becomes visible only when it is complete and checked |
| Privacy | **The current rule stays:** no email content is sent to external services for the blacklist check ([architecture.md, section 9](pipeline/architecture.md#9-security)). A query would send the sender's domain to Atlas, so it needs its own explicit decision in that milestone. See [Open decisions](#open-decisions) |

### Earlier decisions still in force

| Date | Decision |
|---|---|
| 2026-11-20 | The Parser gives the Filter only `sender_domain`. Links go from the Parser straight to the agents |
| 2026-11-20 | The supervisor agent is called **Orchestrator** |
| 2026-12-10 | The pipeline uses LangGraph (`StateGraph`, nodes and edges only; no checkpointers, no LangGraph Platform), pinned to `langgraph==1.3.1` |
| 2026-12-10 | The Filter is loaded once at startup, outside the graph, and passed to `build_graph` |
| 2026-12-10 | `raw` in the State is `bytes` |
| 2026-12-12 | `sender_domain` comes from the first address of the `From` header (still open, see below) |
| 2026-12-12 | Python 3.12 or newer for the whole project |
| 2026-12-12 | An email that cannot be parsed is `suspicious`, never cleared. `complete` and `partial` continue to the Filter |
| 2026-12-12 | On Windows, the virtual environment is made with the Windows Python, not the MSYS2 Python |
| 2026-12-12 | Pipeline tests print a table of input, expected and actual results |
| 2026-12-16 | The two analysts run in parallel, and verification starts only after both finish |
| 2026-12-21 | Documentation lives under `docs/<part>/` |

## Why the main choices were made

| Choice | Reason |
|---|---|
| The Filter runs before the agents | A known phishing domain needs no analysis. It saves time and model calls, and gives a clear, factual reason |
| The two analysts run in parallel and cannot see each other's result | Shorter waiting, and two independent views of the email |
| One shared verification after both, instead of one per analyst | It can group similar suspicions, drop duplicates and compare linguistic with technical findings. The price is waiting for the slower analyst |
| Only the Orchestrator decides, without voting or numeric scores | A suspicion is not proof. One place weighs the quality of the evidence |
| L2 at most once, and no retries | No endless loop, and a predictable cost and time |
| `suspicious` in addition to `phishing` and `legitimate` | Uncertainty and failures must not look like a clear answer |
| One `finalize` node | Every path ends with the same kind of result, checked in one place |
| Separate `FinalResult` and `UserOutput` | The team sees reasons and failures; the user sees only what helps them |
| Agents are passed in through `Agents`, each with its own input | A placeholder can be replaced without changing the graph, and each agent sees only what it needs |
| Every agent call goes through `safe_call`, and every email through `run_email` | One failure affects one agent or one email, and email text never enters an error message |
| Missing, empty and unsupported data are kept apart | An agent must not read "we could not see the links" as "there are no links" |
| Placeholders before real agents | The order of execution, the contracts and the failure paths can be tested without the cost and randomness of a model |
| One installable package with separate modules | One installation and one place for everything. A test keeps the modules independent, and each one can be tested alone |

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
| 2026-12-23 | A separate package `decoyai_pipeline`, and a separate installable package for the Filter | 2026-12-25, one package `decoyai` |
| 2026-12-23 | The State lives in `contracts/` | 2026-12-25, `pipeline/state.py` |
| 2026-12-12 | The pipeline code lives in `nodes/pipeline/` | 2026-12-25, `src/decoyai/pipeline/` |
| 2026-12-21 | `nodes/` holds code | 2026-12-25, `src/decoyai/` |
| Before 2026-12-23 | Two final classes, "Phishing" and "Legitimate" | 2026-12-23, verdicts |

## Open decisions

Do not assume an answer to these. Known limitations that need work rather than a decision, such as the Parser's missing increments and the age of the Filter's list, are in [limitations.md](limitations.md).

| Topic | State |
|---|---|
| Source of `sender_domain` | The first address of the first `From` header is used today. `Return-Path`, or both, is still possible. Some `From` headers hide the real sender from this rule: see [limitations.md](limitations.md#parser). To be decided with the next Parser work |
| Numeric confidence score | The architecture has none. Whether the course requires one is to be confirmed with the supervisor |
| Response-time target | The constraints say under 30 seconds. The archived Phase B plan says 30 seconds in 90% of cases and never over 60. Kept open for the real-agents phase (Phase C). No timeout is enforced before then |
| Listed shared-hosting subdomains | **For Phase C, when designing the Verification agent and its URL and domain checks.** The Filter skips 24,915 upstream entries under shared hosting (such as `vercel.app` and `github.io`), and nearly all are specific subdomains. Whether to treat a listed subdomain differently from its parent domain is open. The current exclusion policy stays until a decision is approved. Counts are in [filter/instructions.md](filter/instructions.md) |
| Shape of a link for the agents | Only the target is passed today. The Parser should extract both the target and the visible text, which helps reveal disguised links. The input changes when the Parser extracts links |
| Email text that reaches the Orchestrator | Two ways exist: a Filter note can name the sender's domain, and a real agent may quote the email in its suspicions or findings. Review both when the prompts are designed |
| Details of agent failures | Only the exception class name is kept. For real agents, decide on a safe way to record more without email text (Phase C) |
| Public dataset | Review the license and redistribution rights of the source emails, the personal data in them, and whether the dataset should stay public |
| Real emails in the Git history | Two real emails remain in older commits, also on GitHub. Accept this, or rewrite the history |
| Sending the sender's domain to MongoDB Atlas | Direct queries need it, and the privacy rule forbids it today. **To be decided at the start of the Database Foundation milestone, before any code** |
| Design of the Database Foundation | Failures of the database, network delay, cost, indexes, users and passwords, where the update runs, and how a new version is published |
| Text for the Verification agent | It receives the suspicions, but not the subject or the body. Review whether it needs selected text to verify linguistic suspicions |
