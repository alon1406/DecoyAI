"""Tests for starting the Filter at system startup (Stage 5). No test uses the network."""
from datetime import datetime, timedelta, timezone

import pytest
import requests

from phishfilter import db
from phishfilter.schemas import ParsedEmail
from phishfilter.startup import start_filter
from tests.test_update import GOOD_FEED, FakeFetch

FAILED_NOTE = "the list update failed at startup"


def check(the_filter, sender_domain):
    return the_filter.check(ParsedEmail(sender_domain=sender_domain))


def has_note(result, text):
    return any(text in note for note in result.limitations)


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "filter.db"


def store_old_data(db_path, hours_ago=13):
    """Old data in the database, last updated more than 12 hours ago."""
    conn = db.connect(db_path)
    then = datetime.now(timezone.utc) - timedelta(hours=hours_ago)
    db.store_update(conn, [("phishing_database", {"old-evil.example"}, 30)], then)
    conn.close()


def test_successful_update_then_filter_stops_listed_domain(db_path):
    the_filter, report = start_filter(db_path, fetch=FakeFetch(GOOD_FEED))
    assert report.updated and report.error == ""
    assert check(the_filter, "evil-bank.example").decision == "phishing"
    assert not has_note(check(the_filter, "a.com"), FAILED_NOTE)


def test_failed_update_keeps_old_data_and_says_so(db_path):
    store_old_data(db_path)
    the_filter, report = start_filter(db_path, fetch=FakeFetch(b"", error=requests.ConnectionError("down")))
    assert not report.updated and report.error
    result = check(the_filter, "old-evil.example")
    assert result.decision == "phishing"
    assert has_note(result, FAILED_NOTE)


def test_first_start_without_network_gives_an_empty_filter(db_path):
    the_filter, report = start_filter(db_path, fetch=FakeFetch(b"", error=requests.ConnectionError("down")))
    assert report.error and report.last_update is None
    result = check(the_filter, "evil-bank.example")
    assert result.decision == "not_detected"
    assert has_note(result, "never downloaded")
    assert has_note(result, FAILED_NOTE)


def test_second_start_within_12_hours_does_not_download(db_path):
    start_filter(db_path, fetch=FakeFetch(GOOD_FEED))
    second_fetch = FakeFetch(GOOD_FEED)
    the_filter, report = start_filter(db_path, fetch=second_fetch)
    assert second_fetch.requested == []
    assert not report.updated and report.error == ""
    assert check(the_filter, "evil-bank.example").decision == "phishing"
