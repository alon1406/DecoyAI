# Pipeline (LangGraph) — Implementation Plan

Final project: multi-agent phishing detection (Afeka). Owners: Alon and Daniel.
Status legend: `[ ]` not started · `[x]` done.

**How to use this file (see RULE 1 in the root `CLAUDE.md`):**
- The current step is the **first unchecked step**. Work only on it.
- A step is done only when its **Check** passes. Tick it, then stop and wait for Alon.
- Every step has a page number in the Hebrew PDF `docs/langgraph-work-plan-he.pdf`, where each function and variable is explained.
- **Current scope (12.12): Parser + Filter only — Phase A.** It is the only open phase.
- Phase B and Phase C are **locked**. Do not start them, and do not write agent, `AgentSummary` or Orchestrator code, until Alon writes `UNLOCKED` next to the phase title.

## Goal of Phase A

Connect the Parser and the Filter in one LangGraph graph (matches the project diagram):

```
START -> parser --failed-----------> processing_failure -> END
                +-complete/partial-> filter --phishing------> filter_stop    -> END
                                            +-not_detected--> agents_pending -> END
```

- "Parser Status" and "Filter Decision" in the diagram are **routing functions** (`after_parser`, `after_filter`) on conditional edges, not nodes.
- `processing_failure`: the Parser returned `failed` -> verdict `suspicious` (decision 12.12). The Filter and the agents do not run.
- `agents_pending` is a placeholder: there are no agents yet. It only returns "pending".

Files of Phase A (all in `nodes/pipeline/`): `state.py`, `adapter.py`, `graph.py`, `main.py`, `pytest.ini`, `tests/test_adapter.py`, `tests/test_graph.py`.

---

## Phase A — Parser -> Filter

### Step 0 — Branch and environment (PDF p. 4)
- [x] Fetch both branches and merge `origin/parser` into a new branch `feature/orchestrator` (based on `origin/feature/filter-node`) — done 12.12
- [x] Virtual environment with Python 3.12+ at the repo root, made with the Windows Python (not MSYS2): `py -3.14 -m venv .venv`, then `.\.venv\Scripts\Activate.ps1`; git ignores `.venv` through the `.gitignore` that Python 3.13+ puts inside it — done 12.12 (Python 3.14.2)
- [x] `pip install -e "nodes/parserNode[dev]"`
- [x] `pip install -r nodes/filterNode/requirements.txt`
- [x] `pip install langgraph==1.3.1`
- **Check:** in `nodes/filterNode`: `python -m pytest -q` -> `179 passed`; in `nodes/parserNode`: `129 passed, 13 skipped`

### Step 0.5 — Warm-up: a tiny graph (PDF p. 5-6) — SKIPPED (Alon's decision, 12.12)
- [x] Run `hello_graph.py` from the PDF in a temp folder **outside the repo** — skipped
- [x] Understand the five ideas: State, Node, Edge, Conditional Edge, compile/invoke — skipped
- **Check:** prints `'label': 'short text'` for `"hi"` and `'label': 'long text'` for the long text

### Step 1 — Folders and empty files (PDF p. 7)
- [x] `git switch feature/orchestrator`
- [x] Create `nodes/pipeline/tests/` (`mkdir nodes\pipeline\tests`)
- [x] Create empty files in `nodes/pipeline`: `state.py`, `adapter.py`, `graph.py`, `main.py`, `pytest.ini` (`New-Item -ItemType File ...`)
- [x] Create empty files in `nodes/pipeline/tests`: `test_adapter.py`, `test_graph.py`
- [x] No `__init__.py` in `tests/` — done 12.12
- **Check:** `dir` in `nodes/pipeline` shows the five files and `tests/`

### Step 2 — The State: `state.py` (PDF p. 8)
- [x] `class State(TypedDict, total=False)` with four fields: `raw: bytes`, `parsed: ParseResult`, `filter_result: FilterResult`, `final: dict`
- [x] Imports: `ParseResult` from `decoyai.email_parser`, `FilterResult` from `phishfilter.schemas`
- [x] No agent fields yet (they are added in Phase B) — done 12.12
- **Check:** in `nodes/pipeline` with `$env:PYTHONPATH = "..\filterNode"`: `python -c "import state"` runs with no error

### Step 3 — The adapter: `adapter.py` (PDF p. 9)
- [x] `sender_domain_of(result: ParseResult) -> str`: `result.email` is `None` -> `""`; no `From` / no addresses -> `""`; else the part after the **last** `@` of `addresses[0].address` (`rpartition`); no `@` -> `""`
- [x] `to_filter_input(result) -> ParsedEmail(sender_domain=...)`
- [x] No normalizing in the adapter (the Filter runs `normalize_domain`) — code written 12.12
- **Check:** done together with Step 7 (`tests/test_adapter.py`) — passed 12.12 (3 adapter tests)

### Step 4 — The nodes: `graph.py` part 1 (PDF p. 10-11)
- [x] `build_graph(the_filter: Filter)`; all nodes are defined **inside** it (closure over `the_filter`)
- [x] `parser_node`: returns `{"parsed": parse(state["raw"])}`
- [x] `processing_failure`: returns `{"final": {...}}` with `verdict="suspicious"`, `decided_by="parser"`, `explanation` = "the email could not be analyzed" + the messages from `parsed.issues`
- [x] `filter_node`: returns `{"filter_result": the_filter.check(to_filter_input(state["parsed"]))}`
- [x] `filter_stop`: returns `{"final": {...}}` with `verdict="phishing"`, `decided_by="filter"`, `explanation=findings`, `sources`
- [x] `agents_pending`: returns `{"final": {...}}` with `verdict="pending"`, `decided_by="none yet"`
- [x] `after_parser`: returns `"processing_failure"` if `parsed.status == "failed"`, else `"filter"` (`complete` and `partial` both continue)
- [x] `after_filter`: returns the string `"filter_stop"` if `decision == "phishing"`, else `"agents_pending"`
- [x] Every node **returns** a dict with only its own fields (never changes `state` in place) — done 12.12
- **Check:** `python -c "import graph"` runs with no error

### Step 5 — Wiring the graph: `graph.py` part 2 (PDF p. 12)
- [x] `g = StateGraph(State)` and `add_node` for the five nodes (`parser`, `processing_failure`, `filter`, `filter_stop`, `agents_pending`)
- [x] `add_edge(START, "parser")`
- [x] `add_conditional_edges("parser", after_parser, ["filter", "processing_failure"])` (no fixed `parser -> filter` edge)
- [x] `add_conditional_edges("filter", after_filter, ["filter_stop", "agents_pending"])`
- [x] `add_edge("processing_failure", END)`, `add_edge("filter_stop", END)`, `add_edge("agents_pending", END)`
- [x] `return g.compile()` — done 12.12
- **Check:** draw the graph (PDF p. 17, step 8.1): the Mermaid output shows two dotted edges out of `parser` (`filter`, `processing_failure`), two dotted edges out of `filter`, and three edges into `__end__`

### Step 6 — Run from the terminal: `main.py` (PDF p. 13-14)
- [x] `start_filter()` called **once**, before `build_graph`
- [x] Read the file with `Path(...).read_bytes()` (bytes, not text)
- [x] `app.invoke({"raw": ...})`; print parser status, filter decision and `final` as JSON
- [x] Usage message and exit code 2 when no file is given — done 12.12
- **Check:** `$env:PYTHONPATH = "..\filterNode"; python main.py some.eml` prints `parser status`, `filter decision` and a `final` JSON (first run downloads the list, needs internet)

### Step 7 — Tests (PDF p. 15-16)
- [x] `pytest.ini`: `pythonpath = . ../filterNode`, `testpaths = tests`, `addopts = -p no:cacheprovider`
- [x] `tests/test_adapter.py`: helper `mail(from_header)`; 3 tests — plain address, address with display name, no `From`
- [x] `tests/test_graph.py`: in-memory `Filter([("evil-login.com", "test")], ...)`, no DB, no network; 4 tests — listed sub-domain stops at the filter, `gmail.com` continues, parser failure (input 1 byte over the 25 MiB limit) gives `suspicious` and the Filter never runs, no `From` continues with an "empty" limitation — done 12.12
- [x] Readable output (Alon's request, 12.12): every test records `input`, `expected` and `got` (actual) before its asserts, and `tests/conftest.py` prints them at the end of every run as one table (one line per case, with PASS/FAIL), like `offline/try_filter.py` in the Filter. Plain `python -m pytest` shows it; no extra flags
- [x] Sample emails (Alon's request, 12.12, instead of the dataset): 3 synthetic `.eml` files in `tests/data/`, plain text only, **no links**: `blacklisted_phishing.eml` (made-up sender domain `secure-account-verify.example`, put on the in-memory test list; no real phishing domain is committed, like the Filter's own tests) -> `phishing`; `legit_google.eml` (`accounts.google.com`) -> `pending`; `no_from.eml` -> `pending`. One parametrized test in `test_graph.py` runs all three; the listed domain is also added to the in-memory test Filter
- **Check:** in `nodes/pipeline`: `python -m pytest -q` -> `10 passed` (was 7 before the sample emails)

### Step 8 — Real run, graph picture, commit (PDF p. 17)
- [ ] Draw the graph with `draw_mermaid()` and look at it in mermaid.live
- [x] Run `main.py` on 3 real emails: a domain that is really on the list (find one with `python -m offline.try_filter` in `nodes/filterNode`) -> `filter_stop`; a gmail sender -> `agents_pending`; an email with no `From` -> `agents_pending`; a file over 25 MB -> `processing_failure` (`suspicious`) — done 12.12 (sample files outside the repo, with a domain from the real list; not committed)
- [ ] Commit only `nodes/pipeline` (plus doc changes): `feat(pipeline): parser -> filter graph with tests`
- [ ] Push `feature/orchestrator` (only when Alon decides)
- [x] Update the decisions log in the root `CLAUDE.md` if anything changed — done 12.12 (venv with Windows Python, Step 0.5 skipped, readable test output)
- [x] `nodes/pipeline/.gitignore` with `__pycache__/` and `*.pyc` (added 12.12, so the commit has no cache files)
- **Check:** all four inputs take the expected path; `10 passed`; the commit contains no `.venv`, `.db` or `.eml` with real personal data

**Phase A is done when:** Steps 0-8 are ticked. Then stop. Phase B stays locked until Alon unlocks it.

---

## Phase B — Full skeleton: generic agents in parallel + simple Orchestrator (LOCKED)

> **Locked on 12.12 (Alon): for now only the Parser and the Filter.**
> Before this phase is unlocked, the full State and the agent flow must be designed (see "Open decisions" in the root `CLAUDE.md`):
> the State groups (Input, Parsed Data, Filter Data, Analysis Results, Verification Requests, Verification Results, Supervisor State, Final Output),
> whether Verification L1 runs in parallel with the analysis agents or after them, and whether there is a Verification L2 round.
> The steps below are the earlier draft and will be rewritten after that design. Do not use them as instructions now.

Goal: the graph looks **exactly like the project diagram**. Everything up to and including the Filter is real (Phase A).
The agents cannot really work yet, so each one is a **generic placeholder**: it does no analysis and returns `status="not_implemented"`.
The Orchestrator uses a simple rule; with only placeholders the final verdict is `pending`.
No LLM, no prompts, no API keys. Phase C later swaps the placeholders one by one for real agents, without touching `graph.py`.

```
START -> parser --failed-----------> processing_failure -> END
                +-complete/partial-> filter --phishing------> filter_stop -> END
                                            +-not_detected--> linguistic   +
                                                              attacker     +-> orchestrator -> END
                                                              verification +
                                                             (in parallel)
```

### Step B0 — Decisions before code (with Daniel)
- [ ] Agree on the fields of `AgentSummary` (proposal: PDF p. 18-19: `agent`, `status` ok/failed/not_implemented, `verdict` legitimate/suspicious/phishing or `None`, `reasons` up to 5 x 200 chars, `error`; `extra="forbid"`). The fields can still be extended in Phase C; the minimum now is what the placeholders and the Orchestrator need
- [ ] Confirm async agents (`async def` nodes, `ainvoke` / `abatch`)
- [ ] Confirm `AGENT_TIMEOUT = 20` seconds as a starting value (whole pipeline must stay under 30 s)
- [ ] Write the three decisions in the decisions log of the root `CLAUDE.md`
- **Check:** the three decisions are in `CLAUDE.md`; nothing is coded yet

### Step B1 — New files and the `AgentSummary` model: `agents.py` part 1 (PDF p. 18-19)
- [ ] Create empty files in `nodes/pipeline`: `agents.py`, `orchestrator.py`, `tests/test_orchestrator.py` (`New-Item -ItemType File ...`)
- [ ] `AGENTS = ["linguistic", "attacker", "verification"]` — the one place with the three names
- [ ] `AGENT_TIMEOUT` constant
- [ ] `Reason` = string with `max_length=200`
- [ ] `class AgentSummary(BaseModel)` with the fields agreed in B0 and `model_config = ConfigDict(extra="forbid")`
- **Check:** `python -c "from agents import AgentSummary; print(AgentSummary(agent='linguistic', status='failed', error='TimeoutError'))"` works; adding an unknown field raises a `ValidationError`

### Step B2 — Safe wrapper and generic agents: `agents.py` part 2 (PDF p. 20)
- [ ] `make_agent_node(name, analyze)` returns an `async def node(state)` that runs `analyze` under `asyncio.wait_for(..., AGENT_TIMEOUT)`
- [ ] Any exception (timeout, 429, bad JSON) becomes `AgentSummary(status="failed", error=<exception class name>)` — never the exception message (it may contain email text)
- [ ] The node returns `{name: summary}` — each agent writes only its own field
- [ ] `placeholder(name)`: returns a generic `async def analyze(state)` that does no analysis and returns `AgentSummary(agent=name, status="not_implemented", reasons=["<name> agent is not built yet"])`
- [ ] `PLACEHOLDER_AGENTS = {name: placeholder(name) for name in AGENTS}` — one generic function for all three
- **Check:** `python -c "import agents"` runs with no error

### Step B3 — The Orchestrator: `orchestrator.py` (PDF p. 21-22)
- [ ] `orchestrator_input(state)` — the **only** function that reads the State for the Orchestrator; returns only the three `AgentSummary` objects (skips a missing one)
- [ ] `decide(summaries)` — simple rule, three cases in this order: (1) some agents `ok` -> the most severe verdict among them (`SEVERITY` dict; ready for Phase C); (2) none `ok`, some `failed` -> `suspicious`; (3) all `not_implemented` -> `pending`. Returns `final` with `verdict`, `decided_by="orchestrator"`, `explanation`, `failed_agents`
- [ ] `async def orchestrator_node(state)` returns `{"final": decide(orchestrator_input(state))}`
- [ ] `tests/test_orchestrator.py` (PDF p. 29): 4 tests — input has only summaries (with an injection text in `raw`), most severe verdict wins, all failed -> `suspicious`, all placeholders -> `pending`
- **Check:** `python -m pytest -q tests/test_orchestrator.py` -> `4 passed`

### Step B4 — Update the State and the graph (PDF p. 23-24)
- [ ] `state.py`: add `linguistic`, `attacker`, `verification: AgentSummary` (import from `agents`)
- [ ] `graph.py`: `build_graph(the_filter, agents=PLACEHOLDER_AGENTS)` — tests can pass slow or broken agents
- [ ] Remove the `agents_pending` node and its edge
- [ ] `after_filter` returns `AGENTS` (a list -> parallel) instead of `"agents_pending"`
- [ ] `for name in AGENTS: g.add_node(name, make_agent_node(name, agents[name]))`
- [ ] `g.add_node("orchestrator", orchestrator_node)`
- [ ] `add_conditional_edges("filter", after_filter, ["filter_stop", *AGENTS])` (never a list inside a dict: `TypeError: unhashable type: 'list'`)
- [ ] `add_edge(AGENTS, "orchestrator")` (waits for all three), `add_edge("orchestrator", END)`
- [ ] Keep `parser`, `after_parser` and `processing_failure` exactly as in Phase A
- **Check:** the Mermaid drawing shows 2 dotted edges out of `parser`, 4 dotted edges out of `filter`, 3 edges into `orchestrator`, 3 edges into `__end__` (`processing_failure`, `filter_stop`, `orchestrator`)

### Step B5 — Async `main.py` with several emails (PDF p. 25-26)
- [ ] `async def run(paths)`: `start_filter()` once, `build_graph`, then `await app.abatch(inputs)`
- [ ] Measure the time with `time.perf_counter()` and print it
- [ ] `main()` accepts one or more `.eml` paths and calls `asyncio.run(run(...))`
- **Check:** `python main.py a.eml b.eml c.eml` -> under 1 second for all three; every email that passes the Filter shows `"verdict": "pending"` (parallelism is checked by a test in B6)

### Step B6 — Update the graph tests (PDF p. 27-28)
- [ ] `tests/test_graph.py`: helper `run(raw, graph=app)` = `asyncio.run(graph.ainvoke(...))` (no pytest-asyncio plugin)
- [ ] The free-mail test now checks: all three agents `not_implemented`, `decided_by == "orchestrator"`, `verdict == "pending"`; the filter-stop test also checks that no agent ran
- [ ] New: test-only helper `slow(name)` (waits 1 s and answers `ok`) and `test_agents_run_in_parallel`: a graph with three slow agents finishes under 2.5 s
- [ ] New: `test_failing_agent_does_not_crash_graph` (a broken `attacker` -> `status == "failed"`, listed in `failed_agents`)
- [ ] The parser-failure test still passes unchanged in meaning
- **Check:** in `nodes/pipeline`: `python -m pytest -q` -> `13 passed` (3 adapter, 6 graph, 4 Orchestrator)

### Step B7 — Commit
- [ ] Commit: `feat(pipeline): full skeleton with generic agents and orchestrator`
- [ ] Update the decisions log in the root `CLAUDE.md` if anything changed
- **Check:** `13 passed`; the graph drawing matches the project diagram

**Phase B is done when:** Steps B0-B7 are ticked (after the redesign). Then stop and wait for Alon to unlock Phase C.

## Phase C — Real LLM agents, one at a time (LOCKED)

Do not start. Outline only (PDF p. 30). Needs Phase B done and the choice of LLM provider and model.
