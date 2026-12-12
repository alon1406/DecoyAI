"""Issue codes (the single list) and the append-only issue log (contract §3.8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Severity = Literal["info", "warning", "error"]
Step = Literal["input", "parse", "headers", "message", "parts", "decode", "html", "links"]

_TEXT_STEPS = frozenset({"decode", "html", "links"})

# code -> (steps where it may be recorded, default severity)
ISSUE_CODES: dict[str, tuple[frozenset[str], Severity]] = {
    "input_too_large": (frozenset({"input"}), "error"),
    "parse_failed": (frozenset({"parse"}), "error"),
    "mime_defect": (frozenset({"parse"}), "info"),
    "headers_truncated": (frozenset({"headers"}), "warning"),
    "header_bytes_not_utf8": (frozenset({"headers"}), "warning"),
    "header_encoded_word_unknown_charset": (frozenset({"headers"}), "warning"),
    "header_encoded_word_undecodable": (frozenset({"headers"}), "warning"),  # D42 (Increment 1)
    "duplicate_header": (frozenset({"message"}), "warning"),
    "header_unparseable": (frozenset({"message"}), "warning"),  # "error" when the field failed
    "mime_depth_exceeded": (frozenset({"parts"}), "warning"),
    "parts_truncated": (frozenset({"parts"}), "warning"),
    "attached_message_not_normalized": (frozenset({"parts"}), "info"),
    "transfer_decoding_failed": (frozenset({"decode"}), "error"),
    "transfer_decoding_incomplete": (frozenset({"decode"}), "warning"),
    "transfer_decoding_irregular": (frozenset({"decode"}), "warning"),
    "transfer_encoding_unknown": (frozenset({"decode"}), "warning"),
    "charset_unrecognized": (frozenset({"decode"}), "warning"),
    "charset_mismatch": (frozenset({"decode"}), "warning"),
    "charset_guessed": (frozenset({"decode"}), "warning"),
    "charset_conflict_html_meta": (frozenset({"decode"}), "info"),
    "text_truncated": (frozenset({"decode"}), "warning"),
    "attachment_text_truncated": (frozenset({"decode"}), "warning"),
    "content_not_extracted": (frozenset({"decode"}), "info"),
    "links_truncated": (frozenset({"links"}), "warning"),
    "skipped_after_failure": (_TEXT_STEPS, "info"),
    # TEMPORARY, development only (implementation plan §4): marks an operation
    # that a later increment implements. Not part of the v1 contract; it must
    # be gone after Increment 3.
    "not_yet_implemented": (frozenset({"parts", "decode", "html", "links"}), "info"),
}


@dataclass(frozen=True)
class IssueEntry:
    code: str
    severity: Severity
    step: Step
    part_id: str | None
    header_index: int | None
    message: str


@dataclass
class IssueLog:
    """Append-only issue log shared by all stages, so issues keep stage order."""

    entries: list[IssueEntry] = field(default_factory=list)

    def add(
        self,
        code: str,
        step: Step,
        message: str,
        *,
        part_id: str | None = None,
        header_index: int | None = None,
        severity: Severity | None = None,
    ) -> None:
        steps, default_severity = ISSUE_CODES[code]
        if step not in steps:
            raise ValueError(f"issue {code!r} cannot be recorded at step {step!r}")
        self.entries.append(
            IssueEntry(code, severity or default_severity, step, part_id, header_index, message)
        )
