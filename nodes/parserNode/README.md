# decoyai (Email Parser)

Turns the raw bytes of one email into a structured `ParseResult`. It works offline. A problem in the email becomes part of the result, not an exception.
Install commands are in the [project README](../../README.md).

```python
from decoyai.email_parser import parse

result = parse(raw_bytes)   # result.status: "complete", "partial" or "failed"
```

| Topic | Document |
|---|---|
| Output contract | [normalized-email-v1.md](../../docs/parser/normalized-email-v1.md) |
| Decisions | [decision-log.md](../../docs/parser/decision-log.md) |
| Future increments | [implementation-plan.md](../../docs/parser/implementation-plan.md) |
| What it cannot read yet | [limitations.md](../../docs/limitations.md#parser) |

## Layout

All code is under `src/decoyai/email_parser/`.

| File | Responsibility |
|---|---|
| `api.py` | `parse()`: runs the steps in order |
| `model.py` | The Pydantic models of the output |
| `limits.py` | `Limits`. Only the input size (25 MiB) is enforced today |
| `issues.py` | Issue codes |
| `headers.py`, `message_fields.py` | All headers, and the common fields such as subject and sender |
| `mime_index.py` | The parts of the email |
| `decoding.py`, `charsets.py` | From bytes to text |
| `assemble.py` | Builds the final result |

| Folder | Content |
|---|---|
| `schema/` | JSON Schema exported from the model. A test keeps them equal; `tools/export_schema.py` rewrites it |
| `tools/fetch_fixtures.py` | Downloads private sample emails for the real-file tests, and is the only code here that uses the network |
| `tests/` | Run with `python -m pytest -q`. The emails in `tests/fixtures/` are synthetic. `test_private_sample.py` checks a real email and is skipped without it; real emails are never committed or quoted |
