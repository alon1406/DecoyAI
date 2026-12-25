# Known Limitations and Future Work

The only list of what the project cannot do yet and what comes next. Updated: 2026-12-25.

**How this relates to the current milestone.** Pipeline Foundation delivers the package, the complete graph with placeholder agents, failure handling, batch execution, tests and documents. Its state is in [pipeline/plan.md](pipeline/plan.md). The items below are outside that scope. They are known, accepted for a skeleton, and not forgotten work of the milestone.

Questions that still need a decision are in [decisions.md](decisions.md#open-decisions).

## Placeholders

The Linguistic, Attacker, Verification and Orchestrator agents are placeholders that answer `not_implemented`. So the system does not detect phishing yet, except for sender domains on the Filter's list. Every other email that can be parsed ends as `pending`.

## Known limitations

### Parser

| Limitation | Effect today |
|---|---|
| Does not read the parts of a multipart email | No body for most real emails |
| Does not read HTML text, base64 or quoted-printable bodies | The same |
| Does not extract links | `links` is `None` for every agent, with a "not supported" note |
| Does not extract attachments | Agents are told that an email has an attachment, but not what is in it. For a multipart email they are told only that nobody looked |
| Enforces only the input size limit (25 MiB) | The other limits in the Parser plan are defined but not enforced yet |
| Coverage on our dataset is not measured | We do not know how many emails give a readable body |
| **The sender can be read wrongly.** The rule is the first address of the first `From` header. See the table below | A sender on the Filter's list can pass unchecked, or another domain is checked instead |
| **Long headers are slow.** The time to read an address header grows with the square of its length: about 3.5 seconds for a 32 KB `From` header | One small crafted email can keep the program busy. None of the limits in the Parser plan covers the length of one header |
| Headers after a line that is not a header are read as body text, and `status` is still `complete` | The agents get a note that the headers may have been lost, but the Filter has no sender domain to check |

`From` headers that the sender rule does not read correctly. In each one, the real sender is `a@evil.example`:

| Header | Checked domain | What the agents are told |
|---|---|---|
| `security@bank.example <a@evil.example>` | `bank.example` | "read only partly" |
| `Bank, Inc. <a@evil.example>` | none | the first address has no usable domain |
| `a@bank.example, a@evil.example` | `bank.example` | nothing, but the Attacker sees both addresses |
| Two `From` headers, the real one second | the first one | the header appears more than once |
| `a@evil.example.` (with a final dot) | none | "read only partly" |
| `a@x_y.evil.example` (with an underscore) | none | not checked by the Filter |

The first, second and fifth are how the Parser reads the header, the last one is a rule of the Filter, and the others follow from the sender rule, which is an [open decision](decisions.md#open-decisions).

A subject, body, sender, reply-to address, link or attachment that the agents cannot see is reported to them as a limitation, never as empty. Other problems in the email, such as a repeated `To` header, are not.

### Filter

| Limitation | Effect today |
|---|---|
| **Age of the upstream list is unknown.** "Last updated" is the time of our last download. Upstream sometimes does not change the list for weeks, and downloading an unchanged list still renews every domain for 30 days | An old list can look new |
| **The connection is not closed if the database file is damaged.** `db.connect` opens the file, fails, and does not close it | Small: the command exits at once. In a long-running program, or on Windows, the file could stay locked. Fix it before the Filter runs in a service |
| **The Filter cannot start** if its database file is damaged, locked by another program, or in a folder without write permission | The command prints `the Filter could not start` with the name of the error, and analyzes nothing. `DatabaseError`: delete `data/filter.db`, and the next run downloads the list again. `OperationalError`: do not delete it. Close the other program, or fix the permission |
| **A real reduction of the upstream list is refused.** A new list with under half of the domains of the last one is treated as damaged, and nothing resets the comparison | Updates fail until a person deletes `data/filter.db`. After 30 days without an update, the Filter has no usable list |
| **The download has no total time limit.** Only connecting (10 seconds) and each read (60 seconds) are limited | A very slow server can hold up the start of the command for a long time, without a message |
| **The check for redirects to another host can be tricked** by an address written in an unusual way, because the check and the download library read it differently | Small: only a hostile answer from GitHub itself could use it, and the checksum is still compared. Fix: refuse every redirect, after checking that upstream does not use any |
| Upstream publishes the list and its checksum a few seconds apart, and GitHub caches files for up to 5 minutes | An update in that window can fail. It is safe, and the next start tries again |
| The list and its checksum come from the same GitHub organization | The checksum detects damage, not a compromise of the upstream account |
| Only the sender domain is checked, and 24,915 listed shared-hosting entries are skipped on purpose | Many phishing emails pass to the agents. The hit rate is not measured |

### Pipeline

| Limitation | Effect today |
|---|---|
| **No time limits.** Time is measured only | A stuck agent blocks its own email forever, and the command prints nothing until the whole batch ends |
| **Failures are hard to diagnose.** Only the exception class name is kept, so that no email text leaks | The cause of a failure can be unclear |
| **Tracing.** If the obsolete variable `LANGCHAIN_TRACING` or `LANGCHAIN_HANDLER` is set, LangChain refuses to run while tracing is off | Nothing is sent, but every email ends with `pipeline_error` until the variable is removed |
| **Tracing.** The compiled graph has no protection of its own | Running it directly can send emails outside. See [architecture.md, section 9](pipeline/architecture.md#9-security) |
| **The tracing protection has limits.** It does not cover an agent that switches tracing on itself, uses its own client, or starts another process | To be checked when a real agent is reviewed. See [architecture.md, section 9](pipeline/architecture.md#9-security) |
| With a real Orchestrator and placeholder analysts, the verdict can be `legitimate` although nothing was analyzed | The internal result lists the placeholders, but the user sees only the verdict. Whether this should be `pending` waits for a decision |
| **Tests can be traced.** Some tests call the graph directly, and nothing switches tracing off for the whole test run | On a computer where LangSmith tracing is switched on, the tests send their **made-up** emails to the service. No real email is involved. To be fixed in a separate change, before real agents |
| An agent that calls `sys.exit` ends the whole command | No result is printed, and the exit code is the one of the agent, possibly 0 |
| The command reads all files into memory before it starts | Up to 25 MiB for each file |
| The command prints a separate JSON object for each file, not one JSON or JSONL document | Hard to read by another program |

### Project

| Limitation | Effect today |
|---|---|
| **Two real emails remain in the Git history.** They were quoted in Parser documents and removed from the current files on 2026-12-23 | Older commits, also on GitHub, still show them. Only rewriting the history would remove them, and that needs a team decision |
| **The dataset on Hugging Face is public.** This is a temporary decision of 2026-12-25 | Its license, the right to redistribute the emails, and the personal data in them have not been reviewed. See [decisions.md](decisions.md#open-decisions) |
| Windows is not tested yet, only its line endings were simulated on Linux | The team runs the checklist in the [project README](../README.md#validate-on-windows-and-on-python-314) before the merge |
| The Filter works only as an editable install | Fine for development, not for distribution |
| No lock file. Only `langgraph` is pinned to an exact version | Two installs at different times can get different versions of the other libraries |

## Future work

Nothing here starts without its own approved plan. The order was decided on 2026-12-25 for the first two points. The rest is a proposal.

**1. Database Foundation**, the next milestone, on `feature/database-foundation`: MongoDB Atlas as the central database, with the Filter as its first user. The direction is in [decisions.md](decisions.md#2026-12-25-direction-of-the-database-foundation-milestone). To be answered in its plan, before any code:

- privacy: a direct query sends the sender's domain to Atlas, which today's rule forbids;
- what happens when the database cannot be reached, at the start and in the middle of a batch;
- network delay for each email, compared with today's 0.03 ms, and the limits and cost of the service;
- the index that answers one query for a domain and its parent domains, and the 30-day rule;
- one central update, and how a complete, checked version becomes visible at once;
- experiments with one fixed version of the list;
- users and passwords, and what someone without a password can do;
- a versioned copy of the list in memory, as an alternative if measurements justify it.

**2. Parser Increments 2 and 3** ([implementation-plan.md](parser/implementation-plan.md)): multipart, HTML text, links, quoted-printable, base64 and attachments. Real agents are of little use before this. Measure coverage on the dataset before and after.

Decide and fix in the same phase, before or together with Increment 2:

- how the sender is found in an unusual `From` header, and what a repeated one means;
- a limit for the length of one header, because of the slow address parsing;
- the status of an email whose headers were cut short.

**3. Before real agents**

- The verdict when only some agents are real: see the open decision in [decisions.md](decisions.md#open-decisions).
- Switch tracing off for the whole test run.
- Time limits for each agent and for the whole email, and their enforcement. An agent must also convert its library's own timeout exceptions to `TimeoutError`.
- A safe way to record why an agent failed, without email text.
- The open decisions on agents: what email text may reach the Orchestrator, what text the Verification agent needs, and the response-time target.

**4. Real agents (Phase C)**

- Provider and model choice, prompts, RAG and the vector database.
- The detailed suspicion and evidence model, and the professional decision logic.
- The Verification agent, with URL and domain checks, including listed subdomains of shared hosting.

**5. Evaluation:** detection quality on the dataset, the Filter's hit rate, and how often the system answers `suspicious`.

**6. The Filter's download**

- A total time limit for the update.
- A way to accept a list that really became much smaller.
- Refuse every redirect, or compare the host in the same way as the download library.

**7. Before the dataset is used or published further:** review its license, redistribution rights, personal data and visibility.

**8. Later**

- The UI, a mock mail client.
- One JSON or JSONL document for a whole batch.
- Detecting that the upstream list has not changed for a long time.
- Parser Increment 4: partial results and all limits.
