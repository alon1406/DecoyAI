# DecoyAI

A multi-agent system that detects, classifies and explains AI-generated phishing emails.
Final project, Afeka. Authors: Alon Atoos and Daniel Sultan. Supervisor: Julia Diamant.

An email goes through a Parser, a local Filter of known phishing domains, and then a group of agents led by an Orchestrator. Today the Parser, the Filter and the complete graph are real and the agents are placeholders, so an email that passes the Filter ends as `pending`.

Documentation starts at [docs/README.md](docs/README.md).

## Install

Python 3.12 or newer, from the repository root.

```bash
python3 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

This installs the Parser, the Filter and the pipeline in editable mode, so code changes take effect without reinstalling. `PYTHONPATH` is not needed.

## Test

Run in each of `nodes/parserNode`, `nodes/filterNode` and `nodes/pipeline`:

```bash
python -m pytest -q
```

Some Parser tests need private sample emails and are skipped when those are missing.

## Run

```bash
decoyai-pipeline mail.eml
```

There are synthetic sample emails in `nodes/pipeline/tests/data/`.

The first run downloads the phishing-domain list (about 11 MB), and later runs refresh it at most once every 12 hours. If the download fails, the Filter keeps using the last valid list. If there is no usable list, the output says that the Filter could not check, and the email still continues.

To check the real download separately, in a temporary database, run this in `nodes/filterNode`:

```bash
python -m offline.check_live_source
```
