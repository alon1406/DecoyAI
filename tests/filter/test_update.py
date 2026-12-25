"""Tests for the update job (Stage 3). No test uses the network.

Most tests replace the download with FakeFetch, a tiny in-memory "server" that
records every URL it is asked for and fails on any URL it does not know.
The download() tests replace requests.get with FakeGet in the same spirit.
"""
import ast
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import pytest
import requests

from decoyai.filter import update
from decoyai.filter.update import FeedError, download, parse_feed, read_part_count, run_update
from decoyai.filter import db
from decoyai.filter.lists import is_excluded

NOW = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
SOURCE = update.SOURCES[0]
PART_1 = SOURCE.part_url(1)
DATA = Path(__file__).parent / "data"
GOOD_FEED = (DATA / "feed_good.txt").read_bytes()
GOOD_DOMAINS = {"evil-bank.example", "paypa1-login.example",
                "secure.evil-bank.example", "fakegmail.example"}


def checksum_file(content: bytes) -> bytes:
    return (hashlib.sha256(content).hexdigest() + "  phishing-domains-ACTIVE.txt\n").encode()


def manifest_file(*numbers: int) -> bytes:
    return "".join(f"{SOURCE.list_name}{n}.txt\n" for n in numbers).encode()


def server_files(*parts: bytes, manifest: bytes | None = None,
                 checksum: bytes | None = None) -> dict[str, bytes]:
    """What upstream serves for a list made of these parts: URL -> bytes."""
    if manifest is None:
        manifest = manifest_file(*range(1, len(parts) + 1))
    if checksum is None:
        checksum = checksum_file(b"".join(parts))
    return {SOURCE.manifest_url: manifest, SOURCE.checksum_url: checksum,
            **{SOURCE.part_url(n): part for n, part in enumerate(parts, start=1)}}


class FakeFetch:
    """Stands in for download(): serves fixed bytes per URL, keeps the size limit,
    and records every request."""

    def __init__(self, *parts: bytes, manifest: bytes | None = None,
                 checksum: bytes | None = None, error: Exception | None = None,
                 error_at: str | None = None):
        """error is raised for every URL, or only for error_at if that is given."""
        self.files = server_files(*parts, manifest=manifest, checksum=checksum)
        self.error, self.error_at = error, error_at
        self.requested: list[str] = []

    def __call__(self, url, dest, max_bytes):
        self.requested.append(url)
        if self.error and self.error_at in (None, url):
            raise self.error
        assert url in self.files, "the update job asked for a URL that is not a source"
        if len(self.files[url]) > max_bytes:
            raise FeedError("file is larger than the limit")
        Path(dest).write_bytes(self.files[url])


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    yield c
    c.close()


def active_domains(conn, now=NOW):
    return {domain for domain, _ in db.load_active(conn, now=now)}


# --- Plan tests ---

def test_good_feed_stores_only_valid_domains(conn):
    report = run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    assert report.updated and report.error == ""
    assert report.stored == len(GOOD_DOMAINS)
    assert report.last_update == "2026-11-20T08:00:00Z"
    assert active_domains(conn) == GOOD_DOMAINS


def test_empty_feed_is_refused_and_old_data_kept(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    later = NOW + timedelta(hours=13)
    report = run_update(conn, now=later, fetch=FakeFetch(b"# nothing here\n\n"))
    assert not report.updated and "empty" in report.error
    assert report.last_update == "2026-11-20T08:00:00Z"
    assert active_domains(conn, later) == GOOD_DOMAINS


def test_shrunk_feed_is_refused_and_old_data_kept(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    later = NOW + timedelta(hours=13)
    report = run_update(conn, now=later, fetch=FakeFetch(b"evil-bank.example\n"))
    assert not report.updated and "shrank" in report.error
    assert active_domains(conn, later) == GOOD_DOMAINS


def test_corrupted_lines_are_skipped_without_crashing(conn):
    feed = b"\xff\xfe\x00garbage\n" + b"x" * 400 + b".example\n" + b"good-one.example\n\x00\x01\n"
    report = run_update(conn, now=NOW, fetch=FakeFetch(feed))
    assert report.updated
    assert active_domains(conn) == {"good-one.example"}


def test_running_twice_adds_no_duplicates(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    report = run_update(conn, now=NOW + timedelta(hours=1), force=True, fetch=FakeFetch(GOOD_FEED))
    assert report.updated
    count = conn.execute("SELECT COUNT(*) FROM indicators").fetchone()[0]
    assert count == len(GOOD_DOMAINS)


def test_update_is_skipped_within_12_hours_without_network(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    fetch = FakeFetch(GOOD_FEED)
    report = run_update(conn, now=NOW + timedelta(hours=1), fetch=fetch)
    assert not report.updated and report.error == ""
    assert report.last_update == "2026-11-20T08:00:00Z"
    assert fetch.requested == []          # no network at all

    report = run_update(conn, now=NOW + timedelta(hours=13), fetch=fetch)
    assert report.updated
    assert fetch.requested == [SOURCE.manifest_url, SOURCE.checksum_url, PART_1]


@pytest.mark.parametrize("error", [requests.ConnectionError("no network"),
                                   requests.Timeout("too slow"),
                                   requests.exceptions.SSLError("bad certificate")])
def test_network_failure_keeps_old_data_and_does_not_raise(conn, error):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    later = NOW + timedelta(hours=13)
    report = run_update(conn, now=later, fetch=FakeFetch(GOOD_FEED, error=error))
    assert not report.updated
    assert type(error).__name__ in report.error
    assert report.last_update == "2026-11-20T08:00:00Z"
    assert active_domains(conn, later) == GOOD_DOMAINS


def test_first_run_with_no_network_reports_no_update(conn):
    report = run_update(conn, now=NOW, fetch=FakeFetch(b"", error=requests.ConnectionError("x")))
    assert not report.updated and report.last_update is None
    assert active_domains(conn) == set()


def test_domain_missing_for_31_days_is_removed(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    smaller = GOOD_FEED.replace(b"fakegmail.example\n", b"")
    later = NOW + timedelta(days=31)
    report = run_update(conn, now=later, fetch=FakeFetch(smaller))
    assert report.updated and report.removed == 1
    assert active_domains(conn, later) == GOOD_DOMAINS - {"fakegmail.example"}


# --- Checksum ---

def test_checksum_mismatch_touches_nothing(conn):
    report = run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED, checksum=checksum_file(b"other")))
    assert not report.updated and "checksum does not match" in report.error
    assert active_domains(conn) == set()
    assert db.last_update(conn) is None


@pytest.mark.parametrize("bad", [b"", b"not-a-hash", b"z" * 64, b"<html>error page</html>"])
def test_invalid_checksum_file_is_refused(conn, bad):
    report = run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED, checksum=bad))
    assert not report.updated and "checksum file is not valid" in report.error


# --- A list in several parts ---

PARTS = (b"a.example\nb.example\n", b"c.example\n", b"d.example\n")
PART_DOMAINS = [{"a.example", "b.example"}, {"c.example"}, {"d.example"}]


@pytest.mark.parametrize("count", [1, 2, 3])
def test_all_parts_are_downloaded_in_order_and_stored(conn, count):
    fetch = FakeFetch(*PARTS[:count])
    report = run_update(conn, now=NOW, fetch=fetch)
    assert report.updated and report.error == ""
    assert active_domains(conn) == set().union(*PART_DOMAINS[:count])
    assert fetch.requested == [SOURCE.manifest_url, SOURCE.checksum_url,
                               *(SOURCE.part_url(n) for n in range(1, count + 1))]


def test_part_named_twice_in_the_manifest_is_downloaded_once(conn):
    """The real manifest names part 1 twice (seen in 2026)."""
    fetch = FakeFetch(*PARTS[:2], manifest=manifest_file(1, 1, 2))
    assert run_update(conn, now=NOW, fetch=fetch).updated
    assert fetch.requested.count(PART_1) == 1


def test_parts_are_joined_by_number_not_by_manifest_order(conn):
    ten = [f"d{n}.example\n".encode() for n in range(1, 11)]
    fetch = FakeFetch(*ten, manifest=manifest_file(10, 2, 1, 3, 4, 5, 6, 7, 8, 9))
    assert run_update(conn, now=NOW, fetch=fetch).updated   # 10 parts is the maximum
    assert fetch.requested[2:] == [SOURCE.part_url(n) for n in range(1, 11)]


def test_exact_bytes_are_kept_when_parts_are_joined(conn):
    """No newline is added or changed at a border. A line cut in two is whole again."""
    parts = (b"a.example\r\nsplit-", b"line.example\r\n\xff\x00\n", b"last.example")
    assert run_update(conn, now=NOW, fetch=FakeFetch(*parts)).updated
    assert active_domains(conn) == {"a.example", "split-line.example", "last.example"}


@pytest.mark.parametrize("manifest, reason", [
    (b"", "names no parts"),
    (b"\n\n", "names no parts"),
    (manifest_file(2), "gap"),
    (manifest_file(1, 3), "gap"),
    (manifest_file(*range(1, 12)), "too many parts"),
    (b"<html>error page</html>", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE.txt\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-INACTIVE2.txt\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE2.adblock\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE02.txt\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE0.txt\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE-2.txt\n", "unexpected entry"),
    (manifest_file(1) + b"phishing-domains-ACTIVE2.txt?x=1\n", "unexpected entry"),
    (manifest_file(1) + b" phishing-domains-ACTIVE2.txt\n", "unexpected entry"),
    (manifest_file(1) + "phishing-domains-ACTIVE\u0662.txt\n".encode(), "unexpected entry"),
    (b"../phishing-domains-ACTIVE1.txt\n", "unexpected entry"),
    (b"/etc/passwd\n", "unexpected entry"),
    (b"https://never-open-this.example/phishing-domains-ACTIVE1.txt\n", "unexpected entry"),
    (manifest_file(1) * 1000, "larger than the limit"),
])
def test_bad_manifest_is_refused_before_any_part_is_requested(conn, manifest, reason):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    before = snapshot(conn)
    fetch = FakeFetch(*PARTS, manifest=manifest)
    report = run_update(conn, now=NOW + timedelta(hours=13), fetch=fetch)
    assert not report.updated and reason in report.error
    assert "phishing-domains" not in report.error      # no manifest text in the report
    assert fetch.requested == [SOURCE.manifest_url]
    assert snapshot(conn) == before


def test_part_count_reads_windows_line_ends(tmp_path):
    path = tmp_path / "manifest.txt"
    path.write_bytes(manifest_file(1, 2).replace(b"\n", b"\r\n"))
    assert read_part_count(path, SOURCE.list_name) == 2


def test_invalid_checksum_file_is_refused_before_any_part_is_requested(conn):
    fetch = FakeFetch(*PARTS, checksum=b"not-a-hash")
    assert not run_update(conn, now=NOW, fetch=fetch).updated
    assert fetch.requested == [SOURCE.manifest_url, SOURCE.checksum_url]


# --- A failed update changes nothing ---

def snapshot(conn) -> list[str]:
    """The whole database as text: every domain, date and counter."""
    return list(conn.iterdump())


WHOLE = checksum_file(b"".join(PARTS))
HTTP_404 = requests.HTTPError("404")
FAILED_UPDATES = {
    "manifest missing": lambda: FakeFetch(*PARTS, error=HTTP_404, error_at=SOURCE.manifest_url),
    "checksum missing": lambda: FakeFetch(*PARTS, error=HTTP_404, error_at=SOURCE.checksum_url),
    "first part missing": lambda: FakeFetch(*PARTS, error=HTTP_404, error_at=PART_1),
    "last part missing": lambda: FakeFetch(*PARTS, error=HTTP_404, error_at=SOURCE.part_url(3)),
    "connection lost in part 2": lambda: FakeFetch(
        *PARTS, error=requests.ConnectionError("lost"), error_at=SOURCE.part_url(2)),
    "manifest forgets the last part": lambda: FakeFetch(
        *PARTS, manifest=manifest_file(1, 2), checksum=WHOLE),
    "part cut short": lambda: FakeFetch(PARTS[0], PARTS[1][:-3], PARTS[2], checksum=WHOLE),
    "part from another version": lambda: FakeFetch(
        PARTS[0], b"newer.example\n", PARTS[2], checksum=WHOLE),
    "parts swapped": lambda: FakeFetch(PARTS[0], PARTS[2], PARTS[1], checksum=WHOLE),
    "empty list": lambda: FakeFetch(b"", b""),
    "no valid domain": lambda: FakeFetch(b"<html>\n", b"not a domain\n"),
    "disk full": lambda: FakeFetch(*PARTS, error=OSError("no space left"), error_at=PART_1),
}


@pytest.mark.parametrize("case", FAILED_UPDATES)
def test_failed_update_leaves_the_database_exactly_as_it_was(conn, case):
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    before = snapshot(conn)
    later = NOW + timedelta(days=31)     # even domains that are due to be removed stay
    report = run_update(conn, now=later, fetch=FAILED_UPDATES[case]())
    assert not report.updated and report.error
    assert report.last_update == db.last_update(conn) == "2026-11-20T08:00:00Z"
    assert snapshot(conn) == before


def test_failed_database_write_is_rolled_back(conn):
    """The write fails at its last step, after the domains were already inserted."""
    run_update(conn, now=NOW, fetch=FakeFetch(GOOD_FEED))
    conn.execute("CREATE TRIGGER fail_late BEFORE UPDATE ON feed_state "
                 "BEGIN SELECT RAISE(ABORT, 'write failed'); END")
    conn.commit()
    before = snapshot(conn)
    report = run_update(conn, now=NOW + timedelta(hours=13), fetch=FakeFetch(*PARTS))
    assert not report.updated and "write failed" in report.error
    assert snapshot(conn) == before


def test_update_works_again_after_a_failure_without_waiting_12_hours(conn):
    run_update(conn, now=NOW, fetch=FakeFetch(*PARTS))
    later = NOW + timedelta(hours=13)
    broken = FakeFetch(*PARTS, error=HTTP_404, error_at=SOURCE.part_url(2))
    assert not run_update(conn, now=later, fetch=broken).updated
    report = run_update(conn, now=later + timedelta(minutes=1), fetch=FakeFetch(*PARTS))
    assert report.updated and report.last_update == "2026-11-20T21:01:00Z"


# --- Parsing and exclusions ---

def test_parse_feed_never_keeps_urls_ips_or_injections(tmp_path):
    path = tmp_path / "feed.txt"
    path.write_bytes(GOOD_FEED)
    domains = parse_feed(path)
    assert domains == GOOD_DOMAINS
    assert not any(c in d for d in domains for c in ":/?'; ")


@pytest.mark.parametrize("domain, excluded", [
    ("gmail.com", True), ("mail.outlook.com", True), ("someone.github.io", True),
    ("a.b.netlify.app", True), ("fakegmail.com", False), ("evil-bank.com", False),
    ("github.io.evil.com", False),
])
def test_is_excluded(domain, excluded):
    assert is_excluded(domain) is excluded


# --- Security: no listed link is ever visited ---

class FakeResponse:
    def __init__(self, status=200, body=b"", location=None):
        self.status_code = status
        self.headers = {"Location": location} if location else {}
        self._body = body

    @property
    def is_redirect(self):
        return self.status_code in (301, 302, 303, 307, 308) and "Location" in self.headers

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}")

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), chunk_size):
            yield self._body[i:i + chunk_size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeGet:
    """Replaces requests.get. Records every URL and its options; knows only given URLs."""

    def __init__(self, responses: dict):
        self.responses = responses
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        assert url in self.responses, "a request was made to a URL that is not a source"
        return self.responses[url]

    @property
    def urls(self):
        return [url for url, _ in self.calls]


def fake_server(monkeypatch, *parts: bytes) -> FakeGet:
    """The real download() talks to this instead of the network."""
    fake = FakeGet({url: FakeResponse(body=body) for url, body in server_files(*parts).items()})
    monkeypatch.setattr(update.requests, "get", fake)
    return fake


def test_full_update_requests_only_the_source_urls(conn, monkeypatch):
    """Runs the REAL download() on a feed full of domains and URLs.
    The only requests made must be the manifest, the checksum and the parts."""
    fake = fake_server(monkeypatch, GOOD_FEED, b"second-part.example\n")

    report = run_update(conn, now=NOW)            # real download()
    assert report.updated
    folder = ("https://raw.githubusercontent.com/Phishing-Database/Phishing.Database/"
              "refs/heads/master/phishing-domains-ACTIVE/")
    assert fake.urls == [folder + "phishing-domains-ACTIVE.manifest.txt",
                         SOURCE.checksum_url,
                         folder + "phishing-domains-ACTIVE1.txt",
                         folder + "phishing-domains-ACTIVE2.txt"]
    for url in fake.urls:                         # no listed domain appears in any request
        assert not any(domain in url for domain in GOOD_DOMAINS | {"visit-me.example",
                                                                  "never-open-this.example"})


@pytest.mark.parametrize("limit, updated, parts_requested", [
    (30, True, 3),     # 10 + 10 + 10 bytes: exactly the limit
    (29, False, 3),    # every part is small enough, but not all of them together
    (15, False, 2),    # stops in part 2, so part 3 is never requested
])
def test_size_limit_covers_all_parts_together(conn, monkeypatch, limit, updated, parts_requested):
    monkeypatch.setattr(update, "MAX_FEED_BYTES", limit)
    fake = fake_server(monkeypatch, b"a.example\n", b"b.example\n", b"c.example\n")
    report = run_update(conn, now=NOW)            # real download()
    assert report.updated is updated
    assert ("larger than the limit" in report.error) is not updated
    assert len(fake.urls) == 2 + parts_requested
    assert len(active_domains(conn)) == (3 if updated else 0)


def test_download_uses_safe_request_options(tmp_path, monkeypatch):
    fake = FakeGet({PART_1: FakeResponse(body=b"a.example\n")})
    monkeypatch.setattr(update.requests, "get", fake)
    download(PART_1, tmp_path / "f", 1000)
    _, options = fake.calls[0]
    assert options["verify"] is True             # certificate always checked
    assert options["allow_redirects"] is False   # redirects only by our own rules
    assert options["timeout"] == update.TIMEOUT
    assert options["stream"] is True


@pytest.mark.parametrize("url", ["http://phish.co.za/latest/x.txt", "ftp://phish.co.za/x",
                                 "file:///etc/passwd", "phish.co.za/x"])
def test_download_refuses_non_https_before_any_request(tmp_path, monkeypatch, url):
    fake = FakeGet({})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(FeedError, match="https"):
        download(url, tmp_path / "f", 1000)
    assert fake.calls == []


def test_download_refuses_redirect_to_another_host(tmp_path, monkeypatch):
    fake = FakeGet({PART_1: FakeResponse(302, location="https://elsewhere.example/feed.txt")})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(FeedError, match="different host"):
        download(PART_1, tmp_path / "f", 1000)
    assert fake.urls == [PART_1]              # the other host was never contacted


def test_download_refuses_redirect_to_http(tmp_path, monkeypatch):
    same_host_http = "http://" + urlparse(PART_1).hostname + "/latest/x.txt"
    fake = FakeGet({PART_1: FakeResponse(302, location=same_host_http)})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(FeedError, match="https"):
        download(PART_1, tmp_path / "f", 1000)
    assert fake.urls == [PART_1]


def test_download_follows_redirect_on_the_same_host(tmp_path, monkeypatch):
    moved = "https://" + urlparse(PART_1).hostname + "/latest/moved.txt"
    fake = FakeGet({PART_1: FakeResponse(301, location="/latest/moved.txt"),
                    moved: FakeResponse(body=b"a.example\n")})
    monkeypatch.setattr(update.requests, "get", fake)
    download(PART_1, tmp_path / "f", 1000)
    assert fake.urls == [PART_1, moved]
    assert (tmp_path / "f").read_bytes() == b"a.example\n"


def test_download_stops_after_too_many_redirects(tmp_path, monkeypatch):
    fake = FakeGet({PART_1: FakeResponse(302, location=PART_1)})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(FeedError, match="too many redirects"):
        download(PART_1, tmp_path / "f", 1000)
    assert len(fake.calls) == update.MAX_REDIRECTS + 1


def test_download_stops_when_file_is_too_large(tmp_path, monkeypatch):
    fake = FakeGet({PART_1: FakeResponse(body=b"x" * 5000)})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(FeedError, match="larger than the limit"):
        download(PART_1, tmp_path / "f", 1000)


def test_download_raises_on_http_error(tmp_path, monkeypatch):
    fake = FakeGet({PART_1: FakeResponse(404)})
    monkeypatch.setattr(update.requests, "get", fake)
    with pytest.raises(requests.HTTPError):
        download(PART_1, tmp_path / "f", 1000)


def test_documented_limits():
    """The other tests use the constants, so they would not notice a changed value.

    The values are in docs/filter/instructions.md. Change both together.
    """
    assert update.UPDATE_EVERY == timedelta(hours=12)
    assert [source.ttl_days for source in update.SOURCES] == [30]
    assert update.MIN_KEEP_RATIO == 0.5
    assert (update.MAX_PARTS, update.MAX_FEED_BYTES) == (10, 50 * 1024 * 1024)
    assert max(update.MAX_MANIFEST_BYTES, update.MAX_CHECKSUM_BYTES) <= 4096
    assert update.TIMEOUT == (10, 60)  # seconds to connect, and between two reads


def test_sources_are_https_only():
    for source in update.SOURCES:
        assert source.manifest_url.startswith("https://")
        assert source.part_url(1).startswith("https://")
        assert source.checksum_url.startswith("https://")


def test_only_the_update_job_can_use_the_network():
    """Code-reading guard: no Filter module may import a network library, and in
    filter/update.py requests.get is called in exactly one place (download)."""
    root = Path(__file__).resolve().parents[2]
    package = Path(update.__file__).parent
    network = {"requests", "urllib.request", "http.client", "socket", "urllib3",
               "httpx", "aiohttp", "ftplib", "smtplib"}
    update_file = package / "update.py"
    checks_by_hand = [root / "scripts" / name for name in ("try_filter.py", "check_live_source.py")]
    for path in [*package.glob("*.py"), *checks_by_hand]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        allowed = {"requests"} if path == update_file else set()
        assert not (imported & network) - allowed, f"{path.name} imports a network library"

    tree = ast.parse(update_file.read_text(encoding="utf-8"))
    gets = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and n.func.attr == "get"
            and isinstance(n.func.value, ast.Name) and n.func.value.id == "requests"]
    assert len(gets) == 1
    owner = next(f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)
                 and any(g is n for n in ast.walk(f) for g in gets))
    assert owner.name == "download"
