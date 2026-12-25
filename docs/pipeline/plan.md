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
| 6 | End-to-end validation | Done, approved 2026-12-23 |
| 7 | Documentation and cleanup | Done, approved 2026-12-23 |
| 7.5 | Repository cleanup and data hygiene | Done, approved 2026-12-23 |
| 8A | Final review | Done, approved 2026-12-25 |
| 8B | Approved fixes | Done, approved 2026-12-25 |
| 8B.2 | Repository restructuring | Done, approved 2026-12-25 |
| 8B.3 | Final adjustments | Awaiting review |
| 8C | Final validation and PR preparation | Not started |

## Scope

Before this milestone, the pipeline connected only the Parser and the Filter, in a flat folder with no proper installation. Before real agents are built, the project needs a stable base: an installable package, the complete graph skeleton with placeholder agents, clear contracts, consistent failure handling, and one current set of documents.

At the end of this milestone, an email can take any path through the graph and get a consistent result, and a placeholder agent can be replaced by a real one without changing the graph.

**Out of scope:** LLMs, prompts, RAG, detection logic, evidence models, timeout enforcement, retries. What is left for later is in [limitations.md](../limitations.md).

## Baseline (2026-12-23, commit `840279f`)

| Component | Result |
|---|---|
| Parser | 142 passed (129 passed and 13 skipped without the private sample emails) |
| Filter | 179 passed |
| Pipeline | 10 passed |

Measured on Linux with Python 3.12.3 and `langgraph` 1.3.1.

- The Filter was not installable (Stage 1 added a `pyproject.toml`). It finds `data/schema.sql` and its database relative to its own code, so it works only as an editable install.
- The Filter's list download returned 404 at this commit. Stage 1.5 repairs it.

## Structure

The layout, the responsibility of each part and the import rules are in [src/decoyai/README.md](../../src/decoyai/README.md); the commands are in the [project README](../../README.md); the reasons are in [decisions.md](../decisions.md).

**Where the files were before Stage 8B.2.** The stage details below use the names of their time.

| Before | Now |
|---|---|
| `nodes/parserNode/src/decoyai/email_parser/` | `src/decoyai/parser/` |
| `nodes/filterNode/phishfilter/`, `offline/update.py`, `data/schema.sql` | `src/decoyai/filter/` |
| `nodes/pipeline/src/decoyai_pipeline/main.py` | `src/decoyai/main.py` |
| `decoyai_pipeline/contracts/inputs.py`, `results.py` | `src/decoyai/contracts/` |
| `decoyai_pipeline/agents/` | `src/decoyai/agents/` |
| `decoyai_pipeline/contracts/state.py` | `src/decoyai/pipeline/state.py` |
| `decoyai_pipeline/graph/builder.py`, `graph/routing.py` | `src/decoyai/pipeline/graph.py`, `routing.py` |
| `decoyai_pipeline/execution/`, `nodes/`, `adapters/` | `src/decoyai/pipeline/` (`runner.py`, `safe_call.py`), `pipeline/nodes/`, `pipeline/adapters/` |
| `parserNode/tools/`, `filterNode/offline/try_filter.py`, `check_live_source.py` | `scripts/` |
| `parserNode/schema/` | `docs/parser/` |
| `parserNode/tests/`, `filterNode/tests/`, `pipeline/tests/unit/`, `pipeline/tests/integration/` | `tests/`, by part, and `tests/integration/` |
| Three `pyproject.toml`, `pytest.ini`, `requirements-dev.txt` | `pyproject.toml` |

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
- **Files:** the remaining documents in Document classification, `docs/limitations.md` (new), a README in each component folder, and `nodes/filterNode/requirements.txt`, which repeats the dependencies in `pyproject.toml` (removed in Stage 7.5).
- **Approach:** update or archive each remaining document, and check `CLAUDE.md` and `architecture.md` against the finished code. The Windows validation checklist was written in Stage 6.
- **Expected behavior:** no functional change.
- **Validation:** documented commands are run exactly as written; links work; no topic has two authorities; no Hebrew remains in active documents, code or output, except the Parser's encoding test.
- **Depends on:** Stage 6.
- **Done when:** a developer can install, run and explain the system from the documents alone.

### Stage 7.5: Repository cleanup and data hygiene
- **Objective:** no real email in the current files, and no redundant files, before the final review.
- **Files:** Parser documents, fixtures, expected results and tests; three redundant files.
- **Approach:** replace two real emails that the Parser documents and one expected result quoted with synthetic emails of the same structure; keep a private check that quotes nothing; scan every tracked file and the Git history for personal data and secrets.
- **Expected behavior:** no change in production code.
- **Validation:** the same Parser lines and branches are covered as before; deliberate breaks of the Parser are caught as before; all suites pass in a clean environment.
- **Depends on:** Stage 7.
- **Done when:** the current files hold no real email. **Not in scope:** the Git history, which still holds both emails.

### Stage 8A: Final review
- **Objective:** an independent, read-only review of the whole branch.
- **Result:** 15 findings, no defect in the design of the graph. No file changed.
- **Depends on:** Stage 7.5.

### Stage 8B: Approved fixes
- **Objective:** fix the findings approved on 2026-12-25, without changing the architecture, the routing, the contracts, the Parser's behavior or the Filter's rules.
- **Fixed:** line endings and the Windows checklist (finding 2); tracing in threads of an agent (3); notes about attachments, repeated and lost headers (4); tests for unprotected rules (5); cancellation inside an agent (7); placeholders in the internal result (8); documents (9); Ctrl+C at every step (10); length of an explanation (11).
- **Documented only,** in [limitations.md](../limitations.md): how the sender is read (6), slow headers (12), a list that shrinks (13), the time of the download (14), redirects (15).
- **Decided:** the dataset stays public for now (1). See [decisions.md](../decisions.md).
- **Validation:** every new rule was broken on purpose, and a test failed each time. All suites pass in a clean installation on both Python versions.
- **Depends on:** Stage 8A.
- **Done when:** the fixes are approved.

### Stage 8B.2: Repository restructuring
- **Objective:** one package, `decoyai`, in which every component has one obvious place. The review and plan (Stage 8B.1) were approved on 2026-12-25.
- **Approach:** in this order, each in its own commits: the shared configuration and the Parser; the Filter; contracts, agents and pipeline; SQLite only in `filter/db.py`; documents; validation. The decisions are in [decisions.md](../decisions.md).
- **Expected behavior:** no functional change. Only imports, packaging and the paths of local data change.
- **Validation:** the same tests before and after, the same code apart from imports and paths, the same graph, JSON Schema, command output and exit codes.
- **Depends on:** Stage 8B.
- **Done when:** the validation passes and the restructuring is approved.

### Stage 8B.3: Final adjustments
- **Objective:** close the two open points that the reviews left before Stage 8C.
- **Approach:** two separate changes. An email that no analyst could analyze is `pending` as long as one of them is a placeholder. Outside tracing is switched off for every test run. The decisions are in [decisions.md](../decisions.md).
- **Expected behavior:** only the result of that one case changes. The graph, the routing, the State, the contracts and the protection of `run_email` stay as they are.
- **Validation:** every combination of placeholder, failed and completed analysts; a test run with tracing switched on, with a control test that shows a leak; each new rule broken on purpose.
- **Depends on:** Stage 8B.2.
- **Done when:** the adjustments are approved.

### Stage 8C: Final validation and PR preparation
- **Objective:** a branch ready for the team to merge.
- **Approach:** in this order: an approved push of the feature branch, because the team needs it for the next step; the Windows checklist, on a real Windows computer; the Definition of Done below, item by item; a draft of the PR.
- **Expected behavior:** no functional change.
- **Depends on:** Stage 8B.3.
- **Done when:** every item passes and the PR draft is ready. Each push, the PR and the merge need their own approval.

## Document classification

| Document | Class | Action | Stage |
|---|---|---|---|
| `docs/parser/normalized-email-v1.md` | Active | Examples replaced by synthetic ones; a Parser test reads it | 7.5 |
| `docs/parser/decision-log.md` | Active | Examples replaced by synthetic ones | 7.5 |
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
| `docs/filter/plan.md` | Superseded | Its stages are finished or moved to this plan. Safe-download rules moved to `instructions.md`; archived | 7 |
| Six Hebrew Filter PDFs (stages 2-6, run guide) | Superseded as instructions | Archived as background material | 7 |
| `docs/filter/Filter_Summary_Short.pdf` | Possibly redundant | Archived; confirm against `instructions.md` | 7 |

All actions are done. Each PDF was read before it was moved, and no document was deleted. Archive rules are in [docs/README.md](../README.md).

## Trade-offs and risks

| Topic | Meaning |
|---|---|
| Small Filter changes | `pyproject.toml` and the English template, approved with this plan. The download repair is separate, in Stage 1.5. Detection rules do not change |
| Editable install only | Fine for development. The Filter finds `data/` in the repository from its own place, so a normal install would need another path |
| One package | Someone who works only on the Parser also installs LangGraph. In return there is one installation, and a test keeps the parts independent |
| Versions | `langgraph==1.3.1` is pinned, the rest use ranges. No lock file, because the team uses different operating systems and Python versions |
| More files | The cost of a modular structure, reduced by grouping nodes and having no empty folders |
| No timeout enforcement | A stuck agent blocks its own email. Acceptable for a skeleton; must be solved before real agents |

## End-to-end verification

1. New environment, installed with `pip install -e ".[dev]"`.
2. `python -m pytest` in the repository root.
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

**Parser tests since Stage 7.5:** 145 passed and 4 skipped without private emails, 149 passed with them. The 13 acceptance tests now run everywhere, on a synthetic email.

**Result after Stage 8B, 2026-12-25, commit `0b63832`, in a new clone on Linux:** all five passed again.

| Suite | Python 3.12.3 | Python 3.14.11 | Windows line endings, simulated on Linux |
|---|---|---|---|
| Parser | 145 passed, 4 skipped | the same | the same |
| Filter | 232 passed | the same | the same |
| Pipeline | 440 passed | the same | the same |

**Result after Stage 8B.2, 2026-12-25, commit `78d535a`, in new clones on Linux:** all five passed again, now with one test run for the whole project.

| Python 3.12.3 | Python 3.14.11 | Windows line endings, simulated on Linux |
|---|---|---|
| 835 passed, 4 skipped | the same | the same |

Before the restructuring there were 821 tests. All are still there, except that the 8 tests of the old import rules became 26 for the whole project. With the private sample email, 839 pass. The old and the new command gave the same output and exit codes for nine cases, and the graph and the JSON Schema are identical.

**Result after Stage 8B.3, 2026-12-25, commit `866db94`, in new clones on Linux:**

| Python 3.12.3 | Python 3.14.11 | Windows line endings, simulated on Linux |
|---|---|---|
| 894 passed, 4 skipped | the same | the same |

With the private sample email, 898 pass, also on a computer with tracing switched on, where a local stand-in for the service received nothing. The graph is identical, and the command gives the same output and exit codes as before the restructuring.

**Not tested: a real Windows computer.**

## Definition of done for the milestone

The checked items were verified again in Stage 8B, on Linux. They are checked once more in Stage 8C.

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
- [x] Documentation is accurate, with one authority per topic
- [x] The current files hold no secrets, virtual environments, temporary files or private email data (every tracked file scanned in Stage 7.5)
- [ ] Real emails in the Git history: **not resolved**. Commits already on GitHub, including `main`, still hold two real emails. Cleaning the current files does not remove them. The team must decide whether to accept this or to rewrite the history
- [x] The project was tested on Python 3.14 (on Linux)
- [ ] The Windows checklist was performed by the team, on a real Windows computer
- [ ] Both developers can explain the system
- [ ] Stage 8C is done, and the branch is ready to merge
