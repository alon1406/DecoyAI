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
decoyai-pipeline first.eml second.eml third.eml
```

Up to three emails are analyzed at the same time. For each file, the output has its name and the result:

```
first.eml
{
  "verdict": "pending",
  "explanation": "The email was not classified, because the analysis agents are not implemented yet."
}
```

Results go to standard output. Notes and errors, such as a file that could not be read, go to standard error and do not stop the other files. PowerShell does not expand `*.eml`, so name the files.

| Exit code | Meaning |
|---|---|
| 0 | Every file was analyzed, whatever the verdicts |
| 1 | A file could not be read, an email could not be analyzed because of an unexpected technical problem, or the Filter could not start. All available results are still printed |
| 2 | No file was given |
| 130 | Stopped with Ctrl+C |

There are synthetic sample emails in `nodes/pipeline/tests/data/`.

The first run downloads the phishing-domain list (about 11 MB), and later runs refresh it at most once every 12 hours. If the download fails, the Filter keeps using the last valid list. If there is no usable list, a note says that sender domains are not checked, and the emails are still analyzed.

To check the real download separately, in a temporary database, run this in `nodes/filterNode`:

```bash
python -m offline.check_live_source
```

If every email ends with "an unexpected technical problem", check that the obsolete environment variables `LANGCHAIN_TRACING` and `LANGCHAIN_HANDLER` are not set.

## Validate on Windows and on Python 3.14

To be done by the team on Windows before the merge. Use PowerShell, and Python from python.org, not from MSYS2.

1. Install from the repository root:

   ```powershell
   py -3.12 -m venv .venv
   .venv\Scripts\Activate.ps1
   python --version
   pip install -r requirements-dev.txt
   pip check
   ```

   If PowerShell blocks the activation script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first. It affects only the open window. Expected from `pip check`: `No broken requirements found.`

2. Run the tests:

   ```powershell
   cd nodes\parserNode;  python -m pytest -q; cd ..\..
   cd nodes\filterNode;  python -m pytest -q; cd ..\..
   cd nodes\pipeline;    python -m pytest -q; cd ..\..
   ```

   Expected: no failures. Some tests are skipped: Parser tests that need private emails, and tests that Windows does not allow.

3. Run the samples:

   ```powershell
   cd nodes\pipeline\tests\data
   decoyai-pipeline blacklisted_phishing.eml legit_google.eml no_from.eml; $LASTEXITCODE
   decoyai-pipeline legit_google.eml missing.eml; $LASTEXITCODE
   cd ..\..\..\..
   ```

   Expected from the first command: three times `pending`, then 0. The domain in `blacklisted_phishing.eml` is made up, so it is only on the list of the tests. Expected from the second: one `pending`, one error about `missing.eml`, then 1.

4. Repeat with Python 3.14 in a second environment. Run `deactivate`, then the steps above with these two lines in place of the first two:

   ```powershell
   py -3.14 -m venv .venv314
   .venv314\Scripts\Activate.ps1
   ```

   On Linux: `python3.14 -m venv .venv314` and `source .venv314/bin/activate`. Do not commit `.venv314`.

Write down the Windows version, both Python versions, and the last line of each test run.
