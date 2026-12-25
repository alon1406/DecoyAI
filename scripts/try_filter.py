"""Manual run: sample domains against the real list (Stage 6).

Not a pytest test, because the real list changes every day.
Usage:  python scripts/try_filter.py  [--count 20] [--seed 1]
"""
import argparse
import random
import time
from pathlib import Path

from decoyai.filter.update import DEFAULT_DB
from decoyai.filter import db
from decoyai.filter.filter import Filter
from decoyai.filter.schemas import ParsedEmail

LEGIT_FILE = Path(__file__).resolve().parent.parent / "tests" / "filter" / "data" / "legit_domains.txt"


def defang(domain: str) -> str:
    """evil.com -> evil[.]com, so the terminal never shows a clickable link."""
    return domain.replace(".", "[.]")


def read_legit(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check sample domains against the real list")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="path to the SQLite file")
    parser.add_argument("--count", type=int, default=20, help="listed domains to pick")
    parser.add_argument("--seed", type=int, default=1, help="same seed, same pick")
    args = parser.parse_args(argv)

    conn = db.connect(args.db)
    try:
        rows = db.load_active(conn)
        the_filter = Filter(rows, db.last_update(conn))
    finally:
        conn.close()
    listed = sorted({domain for domain, _ in rows})
    if not listed:
        print("The list is empty. Run first: python -m decoyai.filter.update")
        return 1

    picked = random.Random(args.seed).sample(listed, min(args.count, len(listed)))
    cases = ([(d, "phishing") for d in picked]
             + [("mail." + d, "phishing") for d in picked[:5]]
             + [(d, "not_detected") for d in read_legit(LEGIT_FILE)])

    wrong, times = 0, []
    print(f"{'sender domain':45} {'expected':13} {'got':13}  ms")
    for domain, expected in cases:
        start = time.perf_counter()
        got = the_filter.check(ParsedEmail(sender_domain=domain)).decision
        times.append((time.perf_counter() - start) * 1000)
        mark = "" if got == expected else "  <-- check"
        wrong += got != expected
        print(f"{defang(domain)[:45]:45} {expected:13} {got:13} {times[-1]:.3f}{mark}")

    print(f"\n{len(cases)} domains, {wrong} different from expected, "
          f"average {sum(times) / len(times):.3f} ms, slowest {max(times):.3f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
