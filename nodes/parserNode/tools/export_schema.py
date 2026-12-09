"""Write the ParseResult JSON Schema to schema/parse_result.v1.schema.json.

Usage: python3 tools/export_schema.py
A test (tests/test_model.py) fails when the committed file is out of date.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from decoyai.email_parser.model import json_schema_text  # noqa: E402

(ROOT / "schema" / "parse_result.v1.schema.json").write_text(json_schema_text(), encoding="utf-8")
