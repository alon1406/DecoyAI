# Filter

A fast local check of the sender domain against known phishing domains. It runs after the Parser and before the agents.
Rules and decisions are in [docs/filter/instructions.md](../../../docs/filter/instructions.md). Install commands are in the [project README](../../../README.md).

## Layout

| File | Responsibility |
|---|---|
| `startup.py` | `start_filter()`: update the list if needed, then load the Filter. Call it once |
| `filter.py` | `Filter`: `check()` for one email, `available` to know whether there is a usable list |
| `schemas.py` | `ParsedEmail` (input: `sender_domain`) and `FilterResult` |
| `template.py` | The English explanation of a `phishing` result |
| `domains.py` | `normalize_domain`: one written form for every domain |
| `lists.py` | Shared-hosting and free-mail domains that never count as a match |
| `update.py` | The list update, and the only code that uses the network |
| `db.py`, `schema.sql` | SQLite storage |
| `urls.py` | URL helpers, not used today (see the open decisions in the rules document) |

| Outside this folder | Content |
|---|---|
| `data/filter.db` | The list, created on the first run. Never committed. See [data/README.md](../../../data/README.md) |
| `tests/filter/` | Automated tests. None of them uses the network |

It works only as an editable install, because the code finds the `data/` folder of the repository from its own place.

## Commands

Run in the repository root:

| Command | Action |
|---|---|
| `python -m pytest tests/filter` | Automated tests |
| `python -m decoyai.filter.update` | Update the list now, if the last update is over 12 hours old. `--force` updates anyway |
| `python scripts/try_filter.py --count 20` | Compare sample domains with the stored list |
| `python scripts/check_live_source.py` | Check the real download in a temporary database |
