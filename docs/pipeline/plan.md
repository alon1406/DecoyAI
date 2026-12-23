# Pipeline Foundation Plan

**Status:** approved 2026-12-23 · **Branch:** `feature/pipeline-foundation`, from `origin/main` at `840279f`

This is the only active plan. What to build is defined in [architecture.md](architecture.md); how we work, including every Git rule, is in [CLAUDE.md](../../CLAUDE.md). Each stage ends with a review, and the next one starts only after explicit approval.

## Stages at a glance

| Stage | Subject | State |
|---|---|---|
| 0 | Branch, baseline and aligned instructions | Done, approved 2026-12-23 |
| 1 | Structure and packaging | Done, approved 2026-12-23 |
| 1.5 | Filter data source repair | Done, approved 2026-12-23 |
| 2 | Contracts, State and agent inputs | Done, approved 2026-12-23 |
| 3 | Placeholder agents and safe calls | Done, approved 2026-12-23 |
| 4 | Complete graph | Done, approved 2026-12-23 |
| 5 | Async execution and command line | Done, approved 2026-12-23 |
| 6 | End-to-end validation | Awaiting review |
| 7 | Documentation and cleanup | Not started |
| 8 | Final review and merge preparation | Not started |

## Scope

Today the pipeline connects only the Parser and the Filter, in a flat folder with no proper installation. Before real agents are built, the project needs a stable base: an installable package, the complete graph skeleton with placeholder agents, clear contracts, consistent failure handling, and one current set of documents.

At the end of this milestone, an email can take any path through the graph and get a consistent result, and a placeholder agent can be replaced by a real one without changing the graph.

**Out of scope:** LLMs, prompts, RAG, detection logic, evidence models, timeout enforcement, retries.

## Baseline (2026-12-23, commit `840279f`)

| Component | Result |
|---|---|
| Parser | 142 passed (129 passed and 13 skipped without the private sample emails) |
| Filter | 179 passed |
| Pipeline | 10 passed |

Measured on Linux with Python 3.12.3 and `langgraph` 1.3.1.

- The Filter was not installable (Stage 1 added a `pyproject.toml`). It finds `data/schema.sql` and its database relative to its own code, so it works only as an editable install.
- The Filter's list download returned 404 at this commit. Stage 1.5 repairs it.

## Target structure

```
DecoyAI/
├── requirements-dev.txt            new: installs all three packages (editable)
├── README.md                       project overview, install, run, test
├── CLAUDE.md                       short: working rules and pointers only
├── docs/                           all project documentation
│   ├── README.md                   index and status, in English
│   ├── decisions.md                new: project decisions log
│   ├── pipeline/                   architecture.md · plan.md
│   ├── parser/                     contract, decisions, implementation plan
│   ├── filter/                     instructions.md
│   └── archive/                    README.md + superseded documents
└── nodes/
    ├── parserNode/                 no change
    ├── filterNode/
    │   ├── pyproject.toml          new
    │   └── phishfilter/template.py English text
    └── pipeline/
        ├── pyproject.toml
        ├── README.md               package layout, import rules, how to add an agent
        ├── src/decoyai_pipeline/
        │   ├── main.py
        │   ├── contracts/          results.py · inputs.py · state.py
        │   ├── adapters/           filter_input.py · agent_inputs.py
        │   ├── agents/             interfaces.py · placeholders.py
        │   ├── execution/          safe_call.py · runner.py
        │   ├── nodes/              intake.py · analysis.py · verification.py
        │   │                       orchestrator.py · finalize.py
        │   └── graph/              routing.py · builder.py
        └── tests/                  conftest.py · unit/ · integration/ · data/
```

Each package folder has an `__init__.py` containing only a docstring.

### Structure choices

1. **No `nodes/pipeline/docs/`.** The repository already keeps documentation in `docs/<part>/`. Two locations would bring back the confusion we are removing.
2. **`State` lives in `contracts/`, not `graph/`.** Nodes need the State, and the graph needs the nodes. Keeping State in `graph/` would make the two folders depend on each other.
3. **Five node files for eight nodes.** Nodes with the same responsibility share a file, such as L1 and L2.

### File responsibilities

| File | Responsibility |
|---|---|
| `contracts/results.py` | `AnalysisResult`, `VerificationRequest`, `VerificationResult`, `SupervisorDecision`, `Failure`, `FinalResult`, `UserOutput` and its projection |
| `contracts/inputs.py` | `LinguisticInput`, `AttackerInput`, `VerificationInput`, `OrchestratorInput` |
| `contracts/state.py` | `State` and `initial_state(email_id, raw)` |
| `adapters/filter_input.py` | The existing `adapter.py`, same logic |
| `adapters/agent_inputs.py` | Builds the four agent inputs; the only place that decides what an agent sees |
| `agents/interfaces.py` | Agent types and `Agents` |
| `agents/placeholders.py` | Agents that return `not_implemented` |
| `execution/safe_call.py` | Calls an agent and turns exceptions into structured results |
| `execution/runner.py` | `run_email`, `run_batch`, emergency result |
| `nodes/intake.py` | `parser` and `filter` nodes |
| `nodes/analysis.py` | `linguistic` and `attacker` nodes |
| `nodes/verification.py` | `verification_l1` and `verification_l2` nodes |
| `nodes/orchestrator.py` | `orchestrator` node; records the decision and the active requests |
| `nodes/finalize.py` | `finalize` node and the English explanation templates |
| `graph/routing.py` | Pure routing functions |
| `graph/builder.py` | `build_graph(the_filter, agents)` |
| `main.py` | Command line |

### Module dependencies

```
main      -> graph, execution, agents
graph     -> nodes, agents, contracts
nodes     -> adapters, execution.safe_call, agents.interfaces, contracts
agents    -> contracts
adapters  -> contracts
execution -> contracts        (the runner receives the compiled graph as an argument)
contracts -> Parser and Filter public types only
```

Only `graph/` imports LangGraph. An automated test checks that `agents/` never imports LangGraph, `nodes` or `graph`.

## Target installation and use

```
python -m venv .venv                     # then activate
pip install -r requirements-dev.txt      # from the repo root
decoyai-pipeline a.eml b.eml c.eml
```

Tests run separately in each of the three folders with `python -m pytest`, because the Filter has its own package named `tests`. `PYTHONPATH` is no longer needed, and the commands are the same on Windows and Linux.

## Migration

| Today | After |
|---|---|
| `state.py` | `contracts/state.py` |
| `adapter.py` | `adapters/filter_input.py` |
| `graph.py` | `graph/builder.py`, `graph/routing.py`, `nodes/` |
| `main.py` | `src/decoyai_pipeline/main.py` |
| `pytest.ini` | `pyproject.toml` |
| `tests/test_adapter.py` | `tests/unit/test_filter_input.py` |
| `tests/test_graph.py` | `tests/integration/test_graph.py` |

- Files move with `git mv` to keep their history. Imports change from `from graph import ...` to `from decoyai_pipeline.graph.builder import ...`.
- Stage 1 changes no behavior: the same 10 tests pass with only their imports updated.
- In Stage 4 the graph tests move to `ainvoke`, because `invoke` does not support async nodes, and `final` changes from a dict to `FinalResult`.
- Reused as they are: `start_filter()`, `Filter.check()`, `parse()`, `sender_domain_of()`, the results table in `conftest.py`, and the three sample `.eml` files. `decision_from_template()` is reused with English text.

## Stage details

Failure handling is built together with the component it protects, and tests are written in every stage.

### Stage 0: Branch, baseline and aligned instructions
- **Objective:** start from the latest code, with no active instruction that contradicts the approved architecture.
- **Files:** `CLAUDE.md`, `docs/README.md`, `README.md`, `docs/decisions.md`, `docs/pipeline/architecture.md`, `docs/pipeline/plan.md`, `docs/archive/`.
- **Approach:** check Git state, `git fetch`, review anything newer than `840279f`, create the branch from `origin/main` while keeping all local work, run the three test suites. Then write the English architecture and plan, archive the superseded pipeline documents, move the decisions log out of `CLAUDE.md`, and rewrite `CLAUDE.md` with the new rules.
- **Expected behavior:** no code change.
- **Validation:** all three suites pass on the new base; a search of the active documents finds no locked Phase B, `AgentSummary`, agent timeouts or second active plan. The archive index maps every section of the two Hebrew source documents to its new place.
- **Depends on:** approval of this plan.
- **Done when:** the baseline is recorded and the active instructions match this plan.

### Stage 1: Structure and packaging
- **Objective:** an installable, modular package with unchanged behavior.
- **Files:** `pyproject.toml` for Pipeline and Filter, `requirements-dev.txt`, `README.md` (new commands), all existing pipeline files and tests.
- **Approach:** move files with `git mv`, update imports, add the `decoyai-pipeline` command.
- **Expected behavior:** identical to today.
- **Validation:** install into a clean environment, then run all suites without `PYTHONPATH` and the three sample emails.
- **Depends on:** Stage 0.
- **Done when:** all baseline tests pass and the samples give the same verdicts as before.

### Stage 1.5: Filter data source repair
- **Objective:** a Filter that updates from the current upstream source, and never presents a missing list as a clean check.
- **Files:** in the Filter, `offline/update.py`, `offline/check_live_source.py` (new) and `phishfilter/filter.py`; in the pipeline, the State, `filter` node, routing, `pending` result and command; tests of both; the related documents.
- **Approach (approved 2026-12-23):** download the manifest and every part from the same official GitHub repository, and verify the joined parts against the published checksum of the whole list. `filter_error` enters the State now instead of in Stage 2. The repair must:
  - support the multi-part list format;
  - keep the ACTIVE-domain policy and the existing download security and integrity checks;
  - never let an incomplete or invalid update replace a valid local database, and keep the last valid list when an update fails;
  - distinguish an operational Filter from a Filter with no usable list.
- **Expected behavior:** detection rules do not change. An unavailable Filter is recorded as a processing limitation, not as a successful clean check.
- **Validation:** regression tests without network access, and a separate manual check against the live source (`python -m offline.check_live_source`).
- **Depends on:** Stage 1, and approval of the proposal.
- **Done when:** the regression tests and the live validation pass, and the "no usable list" case is visible to the pipeline.

### Stage 2: Contracts, State and agent inputs
- **Objective:** define exactly what data moves between components.
- **Files:** `contracts/`, `adapters/agent_inputs.py`, unit tests.
- **Approach:** add the models of [architecture.md](architecture.md), section 4, and one builder function per agent input.
- **Expected behavior:** the graph does not change yet.
- **Validation:** unknown fields and statuses are rejected; `error` rejects free text; marker text planted in the email body never reaches the Orchestrator input; every invalid `SupervisorDecision` combination is rejected; empty, missing and unsupported data give different inputs; `UserOutput` has exactly two fields.
- **Depends on:** Stage 1.5.
- **Done when:** these tests pass and every State field has one documented writer.

### Stage 3: Placeholder agents and safe calls
- **Objective:** replaceable agents whose failures cannot break the graph.
- **Files:** `agents/`, `execution/safe_call.py`, unit tests.
- **Approach:** define `Agents`, the placeholders and one shared wrapper for every agent call.
- **Expected behavior:** an exception, wrong output type or inconsistent decision becomes `failed`; `TimeoutError` becomes `timeout`.
- **Validation:** each case is tested; the exception message never appears in the result; the import rule for `agents/` holds.
- **Depends on:** Stage 2.
- **Done when:** all placeholders return valid results and all failure cases pass.

### Stage 4: Complete graph
- **Objective:** the full approved flow, with one finish node.
- **Files:** `nodes/`, `graph/`, `phishfilter/template.py` and its test docstring, `main.py` (async run, prints `UserOutput`), graph tests.
- **Approach:** add the eight nodes, the routing functions and `finalize`; remove the three old finish nodes. Remove the temporary `FinalResult | dict` type of `final` in the State, so that only `FinalResult` is allowed.
- **Expected behavior:** as in [architecture.md](architecture.md), sections 5 to 7; placeholders give `pending`.
- **Validation:**
  - L1 runs once, after the slower analyst, and sees both results.
  - Both analysts are active at the same time, checked with synchronization events rather than timing.
  - L2 runs once even if requested again, and both decisions are kept in order.
  - Early paths run no agents, and a double analyst failure does not call the verifier.
  - A Filter failure continues to analysis and appears in `failures`.
  - Every row of the `finalize` table is tested, including the explanation limits.
  - `final` is a `FinalResult` on every path, and no node writes a dict.
  - A partial failure does not overrule a decision the Orchestrator still made.
- **Depends on:** Stage 3.
- **Done when:** every path passes, and Filter tests still pass with the English template.

### Stage 5: Async execution and command line
- **Objective:** run several emails safely.
- **Files:** `execution/runner.py`, `main.py`, tests.
- **Approach:** `run_email` creates `email_id` once, measures time and catches graph failures; `run_batch` limits concurrency with `MAX_CONCURRENT_EMAILS`. The command prints only `UserOutput` under each file name.
- **Expected behavior:** one result per email; an unreadable file is reported and does not stop the others.
- **Validation:** one failing email of three leaves the others correct; results match their emails; the limit holds for the default and for another value; a `finalize` failure gives `pipeline_error` with the same `email_id` that entered the State; no internal field appears in the output.
- **Depends on:** Stage 4.
- **Done when:** these tests pass and the command works on one and on three files.

### Stage 6: End-to-end validation
- **Objective:** prove that the whole system matches the design.
- **Files:** integration tests, the generated diagram in `docs/pipeline/architecture.md`, the exit code in `main.py`, the validation steps in the root `README.md`, and a root `.gitignore` for virtual environments.
- **Approach:** clean install, real run with `start_filter()`, Mermaid diagram generated from the graph.
- **Expected behavior:** as in [architecture.md](architecture.md) and in End-to-end verification below.
- **Validation:** a test compares nodes and edges with the approved list; replacing a placeholder needs no change in `graph/`.
- **Depends on:** Stage 5.
- **Done when:** End-to-end verification passes on Linux. The Windows and Python 3.14 steps are in the root `README.md`, for the team to perform before the merge.

### Stage 7: Documentation and cleanup
- **Objective:** documents that describe the system as it is, with one authority per topic.
- **Files:** the remaining documents in Document classification, both READMEs, and `nodes/filterNode/requirements.txt`, which repeats the dependencies in `pyproject.toml` (decide whether to keep it).
- **Approach:** update or archive each remaining document, and check `CLAUDE.md` and `architecture.md` against the finished code. The Windows validation checklist was written in Stage 6.
- **Expected behavior:** no functional change.
- **Validation:** documented commands are run exactly as written; links work; no topic has two authorities; no Hebrew remains in active documents, code or output, except the Parser's encoding test.
- **Depends on:** Stage 6.
- **Done when:** a developer can install, run and explain the system from the documents alone.

### Stage 8: Final review and merge preparation
- **Objective:** a branch ready for team review.
- **Files:** the full diff; no new features.
- **Approach:** review the diff, check for secrets, `.venv`, databases and private emails, and draft the PR.
- **Expected behavior:** no functional change.
- **Validation:** the milestone Definition of Done below, item by item, and the result of the team's Windows checklist, including Python 3.14.
- **Depends on:** Stage 7.
- **Done when:** every item passes and the PR draft is ready for the team. Pushing, opening the PR and merging are three separate approvals.

## Document classification

| Document | Class | Action | Stage |
|---|---|---|---|
| `docs/parser/normalized-email-v1.md` | Active | No change; a Parser test reads it | - |
| `docs/parser/decision-log.md` | Active | No change | - |
| `CLAUDE.md` | Needs update | Reduced to working rules and links | 0 |
| `docs/README.md` | Needs update | Rewritten in English | 0 |
| `README.md` | Needs update | Entry point with the current commands; updated as they change and completed in Stage 7 | 0, 1, 7 |
| `docs/parser/implementation-plan.md` | Needs update | Fix the old branch and "waiting for review" status; mark Increments 2-4 as future work, not the active plan | 7 |
| `docs/filter/instructions.md` | Needs update | English template, installation, and the rules still valid in the Filter plan | 7 |
| `GRAPH_ARCHITECTURE.md` | Superseded once translated | Becomes `architecture.md`; Hebrew original archived | 0 |
| `CLAUDE_HANDOFF.md` | Superseded once absorbed | Its content is in this plan; original archived | 0 |
| `docs/pipeline/plan.md` (current text) | Superseded | Archived; this plan takes its place | 0 |
| `docs/pipeline/phase-b-guide-he.md` | Superseded | Archived | 0 |
| `docs/pipeline/langgraph-work-plan-he.pdf` | Superseded | Archived | 0 |
| `docs/filter/plan.md` | Superseded | Its stages are finished or move to this plan. Safe-download rules move to `instructions.md`, then archived | 7 |
| Six Hebrew Filter PDFs (stages 2-6, run guide) | Superseded as instructions | Archived as background material | 7 |
| `docs/filter/Filter_Summary_Short.pdf` | Possibly redundant | Archived; confirm against `instructions.md` | 7 |

Each PDF is read before it is moved. No document is proposed for deletion. Archive rules are in [docs/README.md](../README.md).

## Trade-offs and risks

| Topic | Meaning |
|---|---|
| Small Filter changes | `pyproject.toml` and the English template, approved with this plan. The download repair is separate, in Stage 1.5. Detection rules do not change |
| Filter is editable-install only | Fine for development. A normal install would need changes to its data paths, which is out of scope |
| Local packages are not declared as Pipeline dependencies | Otherwise `pip` could download an unrelated PyPI package with the same name. `requirements-dev.txt` installs all three locally |
| Versions | `langgraph==1.3.1` is pinned, the rest use ranges. No lock file, because the team uses different operating systems and Python versions |
| More files | The cost of a modular structure, reduced by grouping nodes and having no empty folders |
| No timeout enforcement | A stuck agent blocks its own email. Acceptable for a skeleton; must be solved before real agents |

## End-to-end verification

1. New environment, installed with `requirements-dev.txt`.
2. `python -m pytest` in each of the three folders.
3. `decoyai-pipeline` on the three sample emails. With the real list all three should give `pending`, because the made-up domain `secure-account-verify.example` is only on the test list. The integration tests cover the `phishing` path.
4. A file over 25 MiB gives `suspicious` with `parse_failed`.
5. The generated Mermaid diagram matches `architecture.md`.

**Result, 2026-12-23, commit `a2eb9f0`, in a new clone on Linux:** all five passed.

| Suite | Python 3.12.3 | Python 3.14.11 |
|---|---|---|
| Parser | 129 passed, 13 skipped (they need private emails) | the same |
| Filter | 231 passed | the same |
| Pipeline | 344 passed | the same |

With the 13 private-email tests, the Parser has 142 passed. Not tested: Windows.

## Definition of done for the milestone

The checked items were verified in Stage 6 and are checked again in Stage 8.

- [x] The project installs in a clean environment
- [x] Existing Parser and Filter functionality is preserved
- [x] The approved architecture is implemented and every execution path works
- [x] Placeholder agents can be replaced without changing the graph
- [x] The two analysts run in parallel, and L1 runs once after both
- [x] L2 cannot create an infinite loop
- [x] Error handling is consistent, and one failed email does not affect the others
- [x] The user-facing output contains only the verdict and the explanation
- [x] All automated tests pass
- [x] The generated graph diagram matches the implementation and `architecture.md`
- [ ] Documentation is accurate, with one authority per topic
- [x] No secrets, virtual environments, temporary files or private email data are committed
- [ ] The Windows checklist was performed by the team, and the project was tested on Python 3.14
- [ ] Both developers can explain the system
- [ ] The branch is ready for a final code review
