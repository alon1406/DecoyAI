# Known Limitations and Future Work

The only list of what the project cannot do yet and what comes next. Updated: 2026-12-23.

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

A subject, body, sender, reply-to address, link or attachment that the agents cannot see is reported to them as a limitation, never as empty. Other problems in the email, such as a repeated `To` header, are not.

### Filter

| Limitation | Effect today |
|---|---|
| **Age of the upstream list is unknown.** "Last updated" is the time of our last download. Upstream sometimes does not change the list for weeks, and downloading an unchanged list still renews every domain for 30 days | An old list can look new |
| **The connection is not closed if the database file is damaged.** `db.connect` opens the file, fails, and does not close it | Small: the command exits at once. In a long-running program, or on Windows, the file could stay locked. Fix it before the Filter runs in a service |
| A damaged database file stops the startup | A person must delete `nodes/filterNode/data/filter.db`; the next run downloads the list again |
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
| The command prints a separate JSON object for each file, not one JSON or JSONL document | Hard to read by another program |

### Project

| Limitation | Effect today |
|---|---|
| **Two real emails remain in the Git history.** They were quoted in Parser documents and removed from the current files on 2026-12-23 | Older commits, also on GitHub, still show them. Only rewriting the history would remove them, and that needs a team decision |
| Windows is not tested yet | The team runs the checklist in the [project README](../README.md#validate-on-windows-and-on-python-314) before the merge |
| The Filter works only as an editable install | Fine for development, not for distribution |
| No lock file. Only `langgraph` is pinned to an exact version | Two installs at different times can get different versions of the other libraries |

## Future work

Nothing here starts without its own approved plan. The order is a proposal.

**1. Parser Increments 2 and 3** ([implementation-plan.md](parser/implementation-plan.md)): multipart, HTML text, links, quoted-printable, base64 and attachments. Real agents are of little use before this. Measure coverage on the dataset before and after.

**2. Before real agents**

- Time limits for each agent and for the whole email, and their enforcement. An agent must also convert its library's own timeout exceptions to `TimeoutError`.
- A safe way to record why an agent failed, without email text.
- The open decisions on agents: what email text may reach the Orchestrator, what text the Verification agent needs, and the response-time target.

**3. Real agents (Phase C)**

- Provider and model choice, prompts, RAG and the vector database.
- The detailed suspicion and evidence model, and the professional decision logic.
- The Verification agent, with URL and domain checks, including listed subdomains of shared hosting.

**4. Evaluation:** detection quality on the dataset, the Filter's hit rate, and how often the system answers `suspicious`.

**5. Later**

- The UI, a mock mail client.
- One JSON or JSONL document for a whole batch.
- Detecting that the upstream list has not changed for a long time.
- Parser Increment 4: partial results and all limits.
