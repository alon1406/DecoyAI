"""Resource limits for one parse (implementation plan §5).

All values are provisional until experiment E7 (timing) has run.
"""

from __future__ import annotations

from dataclasses import dataclass

MIB = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    """Limits applied by :func:`decoyai.email_parser.parse`.

    Increment 1 enforces only ``max_input_bytes``. The other limits are
    defined here so the API does not change later; they are enforced from
    Increment 4 (implementation plan §5).
    """

    max_input_bytes: int = 25 * MIB
    max_mime_depth: int = 50
    max_parts: int = 500
    max_headers: int = 1_000
    max_body_text_bytes: int = 1 * MIB
    max_attachment_text_bytes: int = 1 * MIB
    max_links: int = 10_000
