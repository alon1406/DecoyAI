"""Fetch raw dataset emails for the acceptance tests and verify them.

Usage:
    python3 tools/fetch_fixtures.py [ID ...] [--dest DIR]

Downloads ``metadata.csv`` and the raw ``.eml`` files for the given dataset
IDs (default: ``legit_0001``) from the HuggingFace dataset
``Daniel007sult/decoyai-raw-eml`` into ``tests/fixtures/dataset/``, keeping
the dataset's paths (for example ``emails/legit/legit_0001.eml``).

Each file's SHA-256 must equal the ``sha256`` column of its ``metadata.csv``
row; a file that does not match is deleted and the script exits non-zero.

This is the only code of the Parser package that uses the network. The parser
and the tests never do. The downloaded files are untrusted data: they are only
written to disk and hashed here, never opened as anything else. The
destination directory is git-ignored, so raw emails are never committed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE_URL = "https://huggingface.co/datasets/Daniel007sult/decoyai-raw-eml/resolve/main/"
DEFAULT_DEST = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "dataset"
TIMEOUT_S = 60


def _download(relative_path: str) -> bytes:
    request = urllib.request.Request(BASE_URL + relative_path, headers={"User-Agent": "decoyai-fixture-fetch"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return response.read()


def _metadata_rows(dest: Path) -> dict[str, dict[str, str]]:
    metadata_path = dest / "metadata.csv"
    if not metadata_path.exists():
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_bytes(_download("metadata.csv"))
    with metadata_path.open(newline="", encoding="utf-8") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def fetch(ids: list[str], dest: Path) -> int:
    rows = _metadata_rows(dest)
    failures = 0
    for item_id in ids:
        row = rows.get(item_id)
        if row is None:
            print(f"{item_id}: not in metadata.csv", file=sys.stderr)
            failures += 1
            continue
        target = dest / row["path"]
        data = target.read_bytes() if target.exists() else _download(row["path"])
        digest = hashlib.sha256(data).hexdigest()
        if digest != row["sha256"]:
            target.unlink(missing_ok=True)
            print(f"{item_id}: SHA-256 mismatch ({digest} != {row['sha256']}); file removed", file=sys.stderr)
            failures += 1
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print(f"{item_id}: {row['path']} ({len(data)} B) sha256 {digest} matches metadata.csv")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ids", nargs="*", default=["legit_0001"], help="dataset IDs (default: legit_0001)")
    parser.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="destination directory")
    args = parser.parse_args()
    return fetch(args.ids, args.dest)


if __name__ == "__main__":
    sys.exit(main())
