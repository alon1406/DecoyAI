# Local data

Everything in this folder except this file is created or downloaded on your computer. Git ignores it, and it must never be committed.

| Path | Content | Created by |
|---|---|---|
| `filter.db` | The Filter's list of phishing domains, in SQLite (about 70 MB) | The first run of `decoyai-pipeline` |
| `dataset/` | **Real emails** and `metadata.csv`, for the Parser's real-file tests | `python scripts/fetch_fixtures.py`. `DECOYAI_DATASET_DIR` can name another folder |

Data of the tests is not here. It is made up, and lives next to the tests that use it.
