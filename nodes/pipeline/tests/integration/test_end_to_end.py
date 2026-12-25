"""The whole way: list download -> database -> Filter -> graph -> printed result.

Only the download itself is replaced, by files in memory. The database is temporary.
The same way with the real download is checked by hand (see the project README).
"""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

import pytest
import requests
from decoyai.filter.update import SOURCES
from decoyai.filter.startup import start_filter

from decoyai_pipeline import main as cli

DATA = Path(__file__).parent.parent / "data"
FILES = [DATA / "blacklisted_phishing.eml", DATA / "legit_google.eml", DATA / "no_from.eml"]
PARTS = [b"other-evil.example\n", b"secure-account-verify.example\n"]


def online(url, dest, max_bytes):
    source = SOURCES[0]
    names = "".join(f"{source.list_name}{n}.txt\n" for n in (1, 1, 2))
    files = {source.manifest_url: names.encode(),
             source.checksum_url: hashlib.sha256(b"".join(PARTS)).hexdigest().encode(),
             source.part_url(1): PARTS[0], source.part_url(2): PARTS[1]}
    Path(dest).write_bytes(files[url])


def offline(url, dest, max_bytes):
    raise requests.ConnectionError("no network")


@pytest.fixture
def command(monkeypatch, capsys, tmp_path):
    """command(fetch) runs the command on the samples. Returns (code, verdicts, stderr)."""
    def run(fetch):
        monkeypatch.setattr(cli, "start_filter",
                            lambda: start_filter(tmp_path / "filter.db", fetch=fetch))
        monkeypatch.setattr("sys.argv", ["decoyai-pipeline", *map(str, FILES)])
        code = cli.main()
        out, err = capsys.readouterr()
        shown = [json.loads(part[part.index("{"):] + "}") for part in out.split("}\n")[:-1]]
        return code, [item["verdict"] for item in shown], err
    return run


def test_downloaded_list_stops_the_listed_sender(command):
    assert command(online) == (0, ["phishing", "pending", "pending"], "")


def test_stored_list_is_used_when_the_next_start_is_offline(command):
    command(online)
    assert command(offline) == (0, ["phishing", "pending", "pending"], "")


def test_without_any_list_every_email_is_still_analyzed(command):
    code, verdicts, err = command(offline)
    assert (code, verdicts) == (0, ["pending"] * 3)
    assert "was not updated (ConnectionError)" in err
    assert "sender domains are not checked" in err


def test_ctrl_c_during_the_download_stops_and_keeps_the_stored_list(command, monkeypatch):
    def pressed(url, dest, max_bytes):
        raise KeyboardInterrupt
    command(online)
    monkeypatch.setattr("decoyai.filter.update.UPDATE_EVERY", timedelta(0))  # an update is due again
    assert command(pressed) == (130, [], "stopped\n")
    assert command(offline)[1] == ["phishing", "pending", "pending"]


def test_damaged_database_stops_the_command_and_is_not_deleted(command, tmp_path):
    damaged = b"not a database" * 100
    (tmp_path / "filter.db").write_bytes(damaged)
    code, verdicts, err = command(online)
    assert (code, verdicts) == (1, [])
    assert "DatabaseError" in err and "Traceback" not in err
    assert (tmp_path / "filter.db").read_bytes() == damaged
