# Parser

Turns the raw bytes of one email into a structured `ParseResult`. It works offline. A problem in the email becomes part of the result, not an exception.
Install commands are in the [project README](../../../README.md).

```python
from decoyai.parser import parse

result = parse(raw_bytes)   # result.status: "complete", "partial" or "failed"
```

| Topic | Document |
|---|---|
| Output contract | [normalized-email-v1.md](../../../docs/parser/normalized-email-v1.md) |
| Decisions | [decision-log.md](../../../docs/parser/decision-log.md) |
| Future increments | [implementation-plan.md](../../../docs/parser/implementation-plan.md) |
| What it cannot read yet | [limitations.md](../../../docs/limitations.md#parser) |

## Layout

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

| Outside this folder | Content |
|---|---|
| `docs/parser/parse_result.v1.schema.json` | JSON Schema exported from the model. A test keeps them equal; `python scripts/export_schema.py` rewrites it |
| `scripts/fetch_fixtures.py` | Downloads real sample emails into `data/dataset/` for the real-file tests. The Parser itself never uses the network |
| `tests/parser/` | Run with `python -m pytest tests/parser`. The emails in `tests/parser/fixtures/` are synthetic. `test_private_sample.py` checks a real email and is skipped without it; real emails are never committed or quoted |
