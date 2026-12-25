"""Tests for the decoyai-pipeline command. The Filter is built in memory: no network."""

import json
import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from decoyai import main as cli
from decoyai.agents.placeholders import PLACEHOLDERS
from decoyai.contracts.results import AnalysisResult, SupervisorDecision
from decoyai.filter.filter import Filter
from decoyai.filter.update import UpdateReport
from decoyai.parser import Limits
from decoyai.pipeline.nodes import intake

DATA = Path(__file__).parent / "data"
LISTED = DATA / "blacklisted_phishing.eml"
GOOGLE = DATA / "legit_google.eml"
NO_FROM = DATA / "no_from.eml"
ROWS = [("secure-account-verify.example", "test")]
SECRET = "text copied from the email"


@pytest.fixture
def run(monkeypatch, capsys):
    """run(files...) runs the command. Returns (exit code, results, stdout, stderr).

    results: [(file name, shown result), ...], read back from the standard output.
    """
    def run_command(*files, rows=ROWS, error="", start=None):
        def start_filter():
            the_filter = Filter(rows, None, update_failed=bool(error))
            return the_filter, UpdateReport(updated=False, last_update=None, error=error)
        monkeypatch.setattr(cli, "start_filter", start or start_filter)
        monkeypatch.setattr("sys.argv", ["decoyai-pipeline", *map(str, files)])
        code = cli.main()
        out, err = capsys.readouterr()
        results, rest = [], out
        while rest:
            name, rest = rest.split("\n", 1)
            shown, end = json.JSONDecoder().raw_decode(rest)
            results.append((name, shown))
            rest = rest[end:].removeprefix("\n")
        return code, results, out, err
    return run_command


def verdicts(results):
    return [(Path(name).name, shown["verdict"]) for name, shown in results]


# ---------- normal use ----------

def test_one_file(run):
    code, results, _, err = run(LISTED)
    assert (code, err) == (0, "")
    assert verdicts(results) == [("blacklisted_phishing.eml", "phishing")]


def test_several_files_keep_their_order(run):
    code, results, _, err = run(GOOGLE, LISTED, NO_FROM, LISTED)  # one of them twice
    assert (code, err) == (0, "")
    assert verdicts(results) == [("legit_google.eml", "pending"),
                                 ("blacklisted_phishing.eml", "phishing"),
                                 ("no_from.eml", "pending"),
                                 ("blacklisted_phishing.eml", "phishing")]


def test_output_has_only_the_two_user_fields(run, monkeypatch):
    seen = []
    real = cli.run_batch

    async def spy(*args):
        seen.extend(await real(*args))
        return seen
    monkeypatch.setattr(cli, "run_batch", spy)
    _, results, out, _ = run(LISTED, GOOGLE)
    for _, shown in results:
        assert set(shown) == {"verdict", "explanation"}
    for item in seen:
        assert item.final.email_id not in out
        assert item.final.reason not in out
        assert not any(note in out for note in item.final.limitations)


def test_filter_and_graph_are_prepared_once_for_all_files(run, monkeypatch):
    calls = []
    real = cli.build_graph
    monkeypatch.setattr(cli, "build_graph", lambda *args: calls.append("graph") or real(*args))

    def start():
        calls.append("filter")
        return Filter(ROWS, None), UpdateReport(updated=False, last_update=None)
    run(LISTED, GOOGLE, NO_FROM, start=start)
    assert calls == ["filter", "graph"]


def test_no_files_shows_the_usage(run):
    code, results, _, err = run()
    assert (code, results) == (2, [])
    assert err.startswith("usage:")


# ---------- files that cannot be read ----------

def test_unreadable_files_do_not_stop_the_others(run, tmp_path):
    missing = tmp_path / "missing.eml"
    code, results, _, err = run(LISTED, missing, tmp_path, GOOGLE)
    assert code == 1
    assert verdicts(results) == [("blacklisted_phishing.eml", "phishing"),
                                 ("legit_google.eml", "pending")]
    assert f"{missing} could not be read (FileNotFoundError)" in err
    assert err.count("could not be read") == 2  # a folder is not a file


def test_nothing_starts_when_no_file_can_be_read(run, tmp_path):
    def start():
        raise AssertionError("the Filter must not start")
    code, results, _, _ = run(tmp_path / "missing.eml", start=start)
    assert (code, results) == (1, [])


def test_huge_file_is_refused_without_reading_all_of_it(run, tmp_path, monkeypatch):
    sizes = []
    real = intake.parse
    monkeypatch.setattr(intake, "parse", lambda raw: sizes.append(len(raw)) or real(raw))
    huge = tmp_path / "huge.eml"
    with open(huge, "wb") as file:
        file.truncate(200 * 1024 * 1024)  # takes no real disk space
    code, results, _, _ = run(huge, LISTED)
    assert (code, verdicts(results)) == (
        0, [("huge.eml", "suspicious"), ("blacklisted_phishing.eml", "phishing")])
    assert max(sizes) == Limits().max_input_bytes + 1


# ---------- failures, and what may be shown ----------

def test_unexpected_failure_shows_a_safe_result_and_no_details(run, monkeypatch):
    real = intake.parse

    def parse(raw):
        if raw == GOOGLE.read_bytes():
            raise KeyError(SECRET)
        return real(raw)
    monkeypatch.setattr(intake, "parse", parse)
    code, results, out, err = run(GOOGLE, LISTED)
    assert code == 1
    assert verdicts(results) == [("legit_google.eml", "suspicious"),
                                 ("blacklisted_phishing.eml", "phishing")]
    assert "unexpected technical problem" in results[0][1]["explanation"]
    for text in (SECRET, "KeyError", "Traceback"):
        assert text not in out + err


async def completed(given):
    """One analysis that was completed. Without it, no decision of the Orchestrator counts."""
    return AnalysisResult(agent="linguistic", status="ok")


@pytest.mark.parametrize("decision, verdict", [
    (SupervisorDecision(status="ok", action="finish", verdict="phishing"), "phishing"),
    (SupervisorDecision(status="ok", action="finish", verdict="legitimate"), "legitimate"),
    (SupervisorDecision(status="ok", action="finish", verdict="suspicious",
                        uncertainty="conflicting_evidence"), "suspicious"),
    (SupervisorDecision(status="not_implemented", action="finish"), "pending"),
    (SupervisorDecision(status="failed", action="finish", error="KeyError"), "suspicious"),
], ids=["phishing", "legitimate", "suspicious", "pending", "orchestrator failed"])
def test_a_verdict_never_changes_the_exit_code(run, monkeypatch, decision, verdict):
    """Only an emergency result does. A failed agent was handled inside the graph."""
    async def orchestrator(given):
        return decision
    monkeypatch.setattr(cli, "PLACEHOLDERS", replace(
        PLACEHOLDERS, linguistic=completed, orchestrator=orchestrator))
    code, results, _, _ = run(GOOGLE)
    assert (code, results[0][1]["verdict"]) == (0, verdict)


def test_unparsed_email_is_a_normal_result(run, tmp_path, monkeypatch):
    too_big = tmp_path / "big.eml"
    too_big.write_bytes(b"x" * (Limits().max_input_bytes + 1))
    code, results, _, _ = run(too_big)
    assert (code, results[0][1]["verdict"]) == (0, "suspicious")


@pytest.mark.parametrize("rows, note", [
    (ROWS, "was not updated (HTTPError)"),
    ([], "sender domains are not checked"),
], ids=["old list", "no list"])
def test_filter_problems_are_notes_without_the_raw_message(run, rows, note):
    _, results, out, err = run(LISTED, rows=rows, error="HTTPError: 404 for https://x.example")
    assert note in err
    assert "404" not in out + err and "x.example" not in err
    assert ("there is no usable" in err) is (rows == [])
    assert verdicts(results)[0][1] == ("phishing" if rows else "pending")


def test_filter_that_cannot_start_stops_the_command_without_a_traceback(run):
    def start():
        raise sqlite3.DatabaseError("file is not a database")
    code, results, _, err = run(LISTED, start=start)
    assert (code, results) == (1, [])
    assert err == "error: the Filter could not start (DatabaseError)\n"


# Runs the command in its own process, and presses Ctrl+C (a real signal) at one step.
INTERRUPTED = f"""
import signal, sys, time
from dataclasses import replace
from decoyai.filter.update import UpdateReport
from decoyai.filter.filter import Filter
from decoyai import main as cli

step = sys.argv.pop(1)

def press(at):
    if step == at:
        signal.raise_signal(signal.SIGINT)
        time.sleep(0)  # the signal arrives here at the latest

def at(name, function):
    def pressed(*args, **more):
        press(name)
        return function(*args, **more)
    return pressed

async def linguistic(given):
    press("analysis")
    return await waiting(given)

waiting = cli.PLACEHOLDERS.linguistic
cli.PLACEHOLDERS = replace(cli.PLACEHOLDERS, linguistic=linguistic)
cli._read_files = at("reading", cli._read_files)
cli.start_filter = at("startup", lambda: (Filter([("evil.example", "{SECRET}")], None),
                                          UpdateReport(False, None)))
cli.build_graph = at("graph", cli.build_graph)
cli.to_user_output = at("output", cli.to_user_output)
sys.exit(cli.main())
"""


@pytest.mark.parametrize("step", ["reading", "startup", "graph", "analysis", "output"])
def test_ctrl_c_at_any_step_stops_without_a_traceback(tmp_path, step):
    file = tmp_path / "mail.eml"
    file.write_text(f"From: a@x.example\n\n{SECRET}", encoding="utf-8")
    done = subprocess.run([sys.executable, "-c", INTERRUPTED, step, file, file], timeout=60,
                          capture_output=True, text=True, encoding="utf-8")
    assert (done.returncode, done.stderr) == (130, "stopped\n")
    assert SECRET not in done.stdout
    # Nothing is shown before the output starts, and then at most a file name.
    assert done.stdout.count("\n") == (1 if step == "output" else 0)


def test_the_same_command_ends_normally_without_ctrl_c(tmp_path):
    file = tmp_path / "mail.eml"
    file.write_bytes(NO_FROM.read_bytes())
    done = subprocess.run([sys.executable, "-c", INTERRUPTED, "never", file], timeout=60,
                          capture_output=True, text=True, encoding="utf-8")
    assert (done.returncode, done.stderr) == (0, "")
    assert '"pending"' in done.stdout


def test_explanation_cannot_imitate_output_or_control_the_terminal(run, monkeypatch):
    text = 'Fine.\n}\nother.eml\n{"verdict": "legitimate"}\x1b[2J\u202e'

    async def orchestrator(given):
        return SupervisorDecision(status="ok", action="finish", verdict="phishing",
                                  explanation=text)
    monkeypatch.setattr(cli, "PLACEHOLDERS", replace(
        PLACEHOLDERS, linguistic=completed, orchestrator=orchestrator))
    monkeypatch.setattr("decoyai.pipeline.nodes.finalize.MAX_SENTENCES", 99)
    _, results, out, _ = run(GOOGLE)
    assert len(results) == 1 and results[0][1] == {"verdict": "phishing", "explanation": text}
    assert out.isascii() and "\x1b" not in out


# (part of a file name, how it is shown)
STRANGE_NAMES = {
    "escape sequence": ("\x1b[2J", "?[2J"),
    "8-bit escape": ("\x9b2J", "?2J"),
    "new line": ("a\n{}", "a?{}"),
    "return": ("safe\rfake", "safe?fake"),
    "backspace and bell": ("a\b\a", "a??"),
    "right to left override": ("\u202egnp", "?gnp"),
    "bytes that are not text": ("\udcff", "?"),
    "Hebrew": ("\u05d0", "\u05d0"),
}


@pytest.mark.parametrize("name", STRANGE_NAMES)
def test_control_characters_in_a_file_name_are_not_printed(run, name):
    """With missing files, because not every system can create such a file."""
    raw, shown = STRANGE_NAMES[name]
    code, results, out, err = run(LISTED, f"x{raw}.eml")
    assert (code, len(results)) == (1, 1)
    assert err.startswith(f"error: x{shown}.eml could not be read (")
    assert err.count("\n") == 1  # still one line


@pytest.mark.skipif(os.name == "nt", reason="Windows does not allow such a file name")
def test_control_characters_in_the_name_of_a_real_file(run, tmp_path):
    name = "bad\x1b[2J\n\u202e\u05d0.eml"
    (tmp_path / name).write_bytes(NO_FROM.read_bytes())
    code, results, out, _ = run(tmp_path / name, LISTED)
    assert code == 0
    assert results[0][0].endswith("bad?[2J??\u05d0.eml")
    assert verdicts(results)[1] == ("blacklisted_phishing.eml", "phishing")


def test_file_name_that_the_terminal_cannot_show(monkeypatch):
    class Terminal:
        encoding = "cp1252"
    monkeypatch.setattr(cli.sys, "stdout", Terminal())
    assert cli._printable("a\u05d0.eml") == "a?.eml"
