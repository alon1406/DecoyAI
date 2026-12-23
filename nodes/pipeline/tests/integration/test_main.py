"""Tests for the decoyai-pipeline command. The Filter is built in memory: no network."""

import json
from pathlib import Path

import pytest
from offline.update import UpdateReport
from phishfilter.filter import Filter

from decoyai_pipeline import main as cli

SAMPLE = Path(__file__).parent.parent / "data" / "blacklisted_phishing.eml"
LISTED = [("secure-account-verify.example", "test")]


@pytest.fixture
def run(monkeypatch, capsys):
    """run(rows, error) runs the command on the sample email and returns its output."""
    def run_command(rows, error=""):
        the_filter = Filter(rows, None, update_failed=bool(error))
        report = UpdateReport(updated=False, last_update=None, error=error)
        monkeypatch.setattr(cli, "start_filter", lambda: (the_filter, report))
        monkeypatch.setattr("sys.argv", ["decoyai-pipeline", str(SAMPLE)])
        assert cli.main() == 0
        return capsys.readouterr().out
    return run_command


def test_unavailable_filter_is_never_printed_as_not_detected(run):
    out = run([], error="HTTPError: 404")
    assert "not_detected" not in out
    assert "could not check: FilterUnavailable" in out
    assert "there is no usable list" in out
    assert "using the old list" not in out


def test_old_list_is_named_when_the_update_failed(run):
    out = run(LISTED, error="HTTPError: 404")
    assert "using the old list" in out
    assert "filter decision: phishing" in out


def test_working_filter_prints_no_note(run):
    out = run(LISTED)
    assert "note:" not in out
    assert "filter decision: phishing" in out


def test_command_shows_only_the_user_output_as_the_result(run):
    for rows, verdict in ((LISTED, "phishing"), ([("other.example", "test")], "pending")):
        out = run(rows)
        shown = json.loads(out[out.index("{"):])
        assert set(shown) == {"verdict", "explanation"}
        assert shown["verdict"] == verdict


def test_command_starts_each_run_with_a_full_state_and_a_new_email_id(run, monkeypatch):
    started = []
    real = cli.initial_state
    monkeypatch.setattr(cli, "initial_state",
                        lambda *args: started.append(real(*args)) or started[-1])
    out = run(LISTED) + run(LISTED)
    assert len(started) == 2  # once per run
    first, second = (state["email_id"] for state in started)
    assert first and second and first != second
    assert first not in out  # internal, not shown to the user
