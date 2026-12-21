"""DecoyAI Email Parser: raw RFC 5322 bytes -> NormalizedEmail v1 (``ParseResult``).

    from decoyai.email_parser import parse, Limits
    result = parse(raw_bytes, Limits())
    result.to_json()

Contract: docs/parser/normalized-email-v1.md (repo root)
"""

from .api import parse
from .limits import Limits
from .model import ParseResult, json_schema

__all__ = ["Limits", "ParseResult", "json_schema", "parse"]
