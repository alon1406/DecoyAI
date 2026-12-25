"""Write the ParseResult JSON Schema to docs/parser/parse_result.v1.schema.json.

Usage: python scripts/export_schema.py
A test (tests/parser/test_model.py) fails when the committed file is out of date.
"""

from pathlib import Path

from decoyai.parser.model import json_schema_text

ROOT = Path(__file__).resolve().parent.parent

(ROOT / "docs" / "parser" / "parse_result.v1.schema.json").write_text(json_schema_text(), encoding="utf-8")
