# Local data

Everything in this folder except this file is created or downloaded on your computer. Git ignores it, and it must never be committed.

| Path | Content | Created by |
|---|---|---|
| `filter.db` | The Filter's list of phishing domains, in SQLite (about 70 MB) | The first run of `decoyai-pipeline` |
| `dataset/` | **Real emails** and `metadata.csv`, for the Parser's real-file tests | `python scripts/fetch_fixtures.py`. `DECOYAI_DATASET_DIR` can name another folder |

Data of the tests is not here. It is made up, and lives next to the tests that use it.

## If you used the project before 2026-12-25

The data was in other folders. Git does not move it, because it does not know about it.

**The Filter's list.** Keep it, because it remembers for 30 days domains that are no longer on the public list. Do this **before the first run**, in the repository root. It copies the database safely, leaves the old file as it is, and prints `ok` and the number of domains:

```bash
python -c "import pathlib, sqlite3; assert not pathlib.Path('data/filter.db').exists(), 'data/filter.db already exists'; old = sqlite3.connect('file:nodes/filterNode/data/filter.db?mode=ro', uri=True); old.execute('SELECT 1 FROM indicators'); new = sqlite3.connect('data/filter.db'); old.backup(new); print(new.execute('PRAGMA integrity_check').fetchone()[0], new.execute('SELECT COUNT(*) FROM indicators').fetchone()[0])"
```

**The sample emails.** Move the folder `nodes/parserNode/tests/fixtures/dataset` to `data/dataset`.

**The environment.** The old one refers to folders that no longer exist. Create a new one, as in the [project README](../README.md#install).

After that, what is left in `nodes/` is not used any more. Look at it before you delete it.
