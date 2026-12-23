# DecoyAI

A multi-agent system that detects, classifies and explains AI-generated phishing emails.
Final project, Afeka. Authors: Alon Atoos and Daniel Sultan. Supervisor: Julia Diamant.

An email goes through a Parser, a local Filter of known phishing domains, and then a group of agents led by an Orchestrator. Today the Parser and the Filter are real and the agents are not built yet, so an email that passes the Filter ends as `pending`.

Documentation starts at [docs/README.md](docs/README.md).

## Install

Python 3.12 or newer, from the repository root.

```bash
python3 -m venv .venv              # Windows: py -3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -e "nodes/parserNode[dev]"
pip install -r nodes/filterNode/requirements.txt
pip install langgraph==1.3.1
```

## Test

Run in each of `nodes/parserNode`, `nodes/filterNode` and `nodes/pipeline`:

```bash
python -m pytest -q
```

Some Parser tests need private sample emails and are skipped when those are missing.

## Run

```bash
cd nodes/pipeline
PYTHONPATH=../filterNode python main.py mail.eml     # Linux and macOS
```

```powershell
cd nodes/pipeline
$env:PYTHONPATH = "..\filterNode"                    # Windows
python main.py mail.eml
```

The first run tries to download the phishing-domain list. The download currently fails, and the Filter then works with an empty or older list (see the open decisions in [docs/decisions.md](docs/decisions.md)).
