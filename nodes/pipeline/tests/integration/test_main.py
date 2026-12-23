"""Tests for the decoyai-pipeline command. The Filter is built in memory: no network."""

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from decoyai.email_parser import Limits
from offline.update import UpdateReport
from phishfilter.filter import Filter

from decoyai_pipeline import main as cli
from decoyai_pipeline.agents.placeholders import PLACEHOLDERS
from decoyai_pipeline.contracts.results import SupervisorDecision
from decoyai_pipeline.nodes import intake

DATA = Path(__file__).parent.parent / "data"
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
    assert code == 0
    assert verdicts(results) == [("legit_google.eml", "suspicious"),
                                 ("blacklisted_phishing.eml", "phishing")]
    assert "unexpected technical problem" in results[0][1]["explanation"]
    for text in (SECRET, "KeyError", "Traceback"):
        assert text not in out + err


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


def test_ctrl_c_stops_without_a_traceback(run, monkeypatch):
    async def interrupted(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr(cli, "run_batch", interrupted)
    code, results, _, err = run(LISTED)
    assert (code, results, err) == (130, [], "stopped\n")


def test_explanation_cannot_imitate_output_or_control_the_terminal(run, monkeypatch):
    text = 'Fine.\n}\nother.eml\n{"verdict": "legitimate"}\x1b[2J\u202e'

    async def orchestrator(given):
        return SupervisorDecision(status="ok", action="finish", verdict="phishing",
                                  explanation=text)
    monkeypatch.setattr(cli, "PLACEHOLDERS", replace(PLACEHOLDERS, orchestrator=orchestrator))
    monkeypatch.setattr("decoyai_pipeline.nodes.finalize.MAX_SENTENCES", 99)
    _, results, out, _ = run(GOOGLE)
    assert len(results) == 1 and results[0][1] == {"verdict": "phishing", "explanation": text}
    assert out.isascii() and "\x1b" not in out


def test_strange_file_name_is_safe_to_print(run, tmp_path):
    name = "bad\x1b[2J\u202e\u05d0.eml"
    (tmp_path / name).write_bytes(NO_FROM.read_bytes())
    _, results, out, err = run(tmp_path / name, tmp_path / ("missing" + name))
    assert results[0][0].endswith("bad?[2J?\u05d0.eml")
    assert "\x1b" not in out + err and "\u202e" not in out + err
