"""Manual check of the update job against the real source (needs the network).

Not a pytest test, because the real list changes and the network can fail.
It runs two real updates in a temporary database, so data/filter.db is never
touched. It prints counts only, never a listed domain, and it never contacts a
listed domain: the only requests are those of the update job itself.

Usage:  python scripts/check_live_source.py
"""
import hashlib
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from decoyai.filter import update
from decoyai.filter import db
from decoyai.filter.domains import normalize_domain
from decoyai.filter.lists import is_excluded
from decoyai.filter.schemas import ParsedEmail
from decoyai.filter.startup import load_filter

CONTROL_DOMAIN = "google.com"   # known legitimate; only looked up in the local list
CATEGORIES = ("empty line", "comment", "too long", "invalid domain", "excluded domain",
              "duplicate after normalization", "accepted")


class RecordingFetch:
    """The real download(), which also keeps a copy of every file it received."""

    def __init__(self):
        self.files: dict[str, bytes] = {}

    def __call__(self, url, dest, max_bytes):
        update.download(url, dest, max_bytes)
        self.files[url] = Path(dest).read_bytes()


def classify(lines) -> tuple[Counter, set[str]]:
    """Put every line in exactly one category, with the same rules as parse_feed()."""
    counts, accepted = Counter(), set()
    for line in lines:
        domain = normalize_domain(line)
        if not line:
            counts["empty line"] += 1
        elif line.startswith(("#", "!")):
            counts["comment"] += 1
        elif len(line) > update.MAX_LINE_LENGTH:
            counts["too long"] += 1
        elif not domain:
            counts["invalid domain"] += 1
        elif is_excluded(domain):
            counts["excluded domain"] += 1
        elif domain in accepted:
            counts["duplicate after normalization"] += 1
        else:
            counts["accepted"] += 1
            accepted.add(domain)
    return counts, accepted


def main() -> int:
    source = update.SOURCES[0]
    failed = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
        if not ok:
            failed.append(name)

    first_time = datetime.now(timezone.utc)
    second_time = first_time + timedelta(hours=13)   # past the 12-hour rule, without force
    with tempfile.TemporaryDirectory() as tmp:
        conn = db.connect(Path(tmp) / "filter.db")
        try:
            print("First update")
            fetch = RecordingFetch()
            report = update.run_update(conn, now=first_time, fetch=fetch)
            check("update stored a list", report.updated and report.stored > 0,
                  report.error or f"{report.stored} domains")
            if not report.updated:
                return 1

            # Repeat the integrity check here, without the update job's own code.
            names = set(fetch.files[source.manifest_url].decode("ascii").split())
            urls = [source.part_url(n) for n in range(1, len(names) + 1)]
            check("every part in the manifest was downloaded",
                  names == {url.rsplit("/", 1)[1] for url in urls if url in fetch.files},
                  f"{len(names)} parts")
            check("nothing else was requested",
                  set(fetch.files) == {source.manifest_url, source.checksum_url, *urls})
            whole = b"".join(fetch.files[url] for url in urls)
            published = fetch.files[source.checksum_url].decode("ascii").split()[0]
            check("whole-list checksum matches",
                  hashlib.sha256(whole).hexdigest() == published, f"{len(whole)} bytes")

            the_filter = load_filter(conn)
            stored = {domain for domain, _ in db.load_active(conn)}
            listed = min(stored)
            check("Filter is available", the_filter.available)
            check("a listed domain is detected",
                  the_filter.check(ParsedEmail(listed)).decision == "phishing")
            check(f"{CONTROL_DOMAIN} is not flagged",
                  the_filter.check(ParsedEmail(CONTROL_DOMAIN)).decision == "not_detected")

            print("Second update, 13 hours later on the job's clock")
            again = RecordingFetch()
            second = update.run_update(conn, now=second_time, fetch=again)
            check("it really ran", second.updated and set(again.files) >= {source.part_url(1)},
                  second.error or f"{len(again.files)} files downloaded")
            check("the update time moved forward",
                  report.last_update < (second.last_update or ""))
            after = [domain for domain, _ in db.load_active(conn)]
            check("no duplicates", len(after) == len(set(after)), f"{len(after)} rows")
            print(f"  info  new since the first update: {len(set(after) - stored)}")
        finally:
            conn.close()

        # Read the lines exactly as parse_feed() does.
        feed = Path(tmp) / "feed.txt"
        feed.write_bytes(whole)
        with open(feed, encoding="utf-8", errors="replace") as f:
            lines = [line.strip() for line in f]
        parsed = update.parse_feed(feed)

    # dict.fromkeys keeps the first copy of each line, in the original order.
    unique = list(dict.fromkeys(lines))
    all_counts, accepted = classify(lines)
    unique_counts, _ = classify(unique)
    print("\nWhat happened to every line (first update)")
    print(f"  {'':32}{'all lines':>12}{'unique lines':>14}")
    print(f"  {'total':32}{len(lines):>12}{len(unique):>14}")
    for name in CATEGORIES:
        print(f"  {name:32}{all_counts[name]:>12}{unique_counts[name]:>14}")
    print(f"  {'stored in the database':32}{len(stored):>12}{len(stored):>14}")
    skipped = [sum(c[name] for name in CATEGORIES[:-1]) for c in (all_counts, unique_counts)]
    print(f"  {'unexplained difference':32}{len(lines) - skipped[0] - len(stored):>12}"
          f"{len(unique) - skipped[1] - len(stored):>14}")
    check("accepted, parsed and stored domains are the same set",
          accepted == parsed == stored)

    print(f"\n{'FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
