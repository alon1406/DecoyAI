"""Tests for starting the Filter at system startup (Stage 5). No test uses the network."""
from datetime import datetime, timedelta, timezone

import pytest
import requests

from decoyai.filter import db
from decoyai.filter.schemas import ParsedEmail
from decoyai.filter.startup import load_filter, start_filter
from tests.filter.test_update import GOOD_FEED, FakeFetch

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


def offline_fetch():
    return FakeFetch(b"", error=requests.ConnectionError("down"))


def test_successful_update_then_filter_stops_listed_domain(db_path):
    the_filter, report = start_filter(db_path, fetch=FakeFetch(GOOD_FEED))
    assert the_filter.available
    assert report.updated and report.error == ""
    assert check(the_filter, "evil-bank.example").decision == "phishing"
    assert not has_note(check(the_filter, "a.com"), FAILED_NOTE)


def test_failed_update_keeps_old_data_and_says_so(db_path):
    store_old_data(db_path)
    the_filter, report = start_filter(db_path, fetch=offline_fetch())
    assert not report.updated and report.error
    assert the_filter.available          # an old list can still be used
    result = check(the_filter, "old-evil.example")
    assert result.decision == "phishing"
    assert has_note(result, FAILED_NOTE)


def test_first_start_without_network_gives_an_unavailable_filter(db_path):
    the_filter, report = start_filter(db_path, fetch=offline_fetch())
    assert report.error and report.last_update is None
    assert not the_filter.available
    result = check(the_filter, "evil-bank.example")
    assert result.checked == []          # nothing was compared
    assert has_note(result, "never downloaded")
    assert has_note(result, FAILED_NOTE)
    assert not has_note(result, "older data is used")   # there is no older data


def test_expired_list_without_network_gives_an_unavailable_filter(db_path):
    store_old_data(db_path, hours_ago=31 * 24)          # domains are kept for 30 days
    the_filter, report = start_filter(db_path, fetch=offline_fetch())
    assert report.error and report.last_update          # there was an update once
    assert not the_filter.available
    result = check(the_filter, "old-evil.example")
    assert result.checked == []
    assert has_note(result, "no active domains left")
    assert not has_note(result, "older data is used")


def test_old_list_that_has_not_expired_is_still_available(db_path):
    store_old_data(db_path, hours_ago=29 * 24)
    the_filter, _ = start_filter(db_path, fetch=offline_fetch())
    assert the_filter.available
    assert check(the_filter, "old-evil.example").decision == "phishing"


def test_filter_becomes_available_again_when_the_source_returns(db_path):
    first, _ = start_filter(db_path, fetch=offline_fetch())
    second, report = start_filter(db_path, fetch=FakeFetch(GOOD_FEED))
    assert not first.available
    assert report.updated and second.available


def test_second_start_within_12_hours_does_not_download(db_path):
    start_filter(db_path, fetch=FakeFetch(GOOD_FEED))
    second_fetch = FakeFetch(GOOD_FEED)
    the_filter, report = start_filter(db_path, fetch=second_fetch)
    assert second_fetch.requested == []
    assert not report.updated and report.error == ""
    assert check(the_filter, "evil-bank.example").decision == "phishing"


def test_load_filter_uses_active_domains_and_last_update():
    conn = db.connect(":memory:")
    now = datetime.now(timezone.utc)
    db.store_update(conn, [("phishing_database", {"evil.com"}, 30)], now)
    db.insert(conn, "old.com", "second_source", 1, now=now - timedelta(days=5))  # already expired
    the_filter = load_filter(conn)
    conn.close()
    assert check(the_filter, "evil.com").decision == "phishing"
    assert check(the_filter, "old.com").decision == "not_detected"
    assert any(db._fmt(now) in note for note in check(the_filter, "a.com").limitations)
