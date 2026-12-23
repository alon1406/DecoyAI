# decoyai-filter

A fast local check of the sender domain against known phishing domains. It runs after the Parser and before the agents.
Rules and decisions are in [docs/filter/instructions.md](../../docs/filter/instructions.md). Install commands are in the [project README](../../README.md).

## Layout

| Folder or file | Responsibility |
|---|---|
| `phishfilter/startup.py` | `start_filter()`: update the list if needed, then load the Filter. Call it once |
| `phishfilter/filter.py` | `Filter`: `check()` for one email, `available` to know whether there is a usable list |
| `phishfilter/schemas.py` | `ParsedEmail` (input: `sender_domain`) and `FilterResult` |
| `phishfilter/template.py` | The English explanation of a `phishing` result |
| `phishfilter/domains.py` | `normalize_domain`: one written form for every domain |
| `phishfilter/lists.py` | Shared-hosting and free-mail domains that never count as a match |
| `phishfilter/db.py` | SQLite storage |
| `phishfilter/urls.py` | URL helpers, not used today (see the open decisions in the rules document) |
| `offline/update.py` | The list update, and the only code that uses the network |
| `offline/try_filter.py`, `offline/check_live_source.py` | Checks by hand |
| `data/schema.sql` | Database schema. `data/filter.db` is created next to it on the first run (about 70 MB, never committed) |
| `tests/` | Automated tests. None of them uses the network |

It works only as an editable install, because the code finds `data/` next to itself.

## Commands

Run in this folder:

| Command | Action |
|---|---|
| `python -m pytest -q` | Automated tests |
| `python -m offline.update` | Update the list now, if the last update is over 12 hours old. `--force` updates anyway |
| `python -m offline.try_filter --count 20` | Compare sample domains with the stored list |
| `python -m offline.check_live_source` | Check the real download in a temporary database |
