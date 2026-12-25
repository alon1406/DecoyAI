"""Start the Filter at system startup (Stage 5).

First update the phishing-domain list if the last update is older than
12 hours, then load the Filter into memory. Never blocks startup.
"""
from pathlib import Path

from decoyai.filter import db
from decoyai.filter.filter import Filter
from decoyai.filter.update import UpdateReport, download, run_update


def load_filter(conn: db.Connection, update_failed: bool = False) -> Filter:
    """Build the Filter from the active domains in the database."""
    return Filter(db.load_active(conn), db.last_update(conn), update_failed)


def start_filter(db_path: str | Path = db.DEFAULT_DB,
                 fetch=download) -> tuple[Filter, UpdateReport]:
    """Run the update if needed, then build the Filter once."""
    conn = db.connect(db_path)
    try:
        report = run_update(conn, fetch=fetch)
        the_filter = load_filter(conn, update_failed=bool(report.error))
    finally:
        conn.close()
    return the_filter, report
