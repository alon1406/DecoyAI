"""S6: transfer decoding, then charset decoding (contract §4.2 and §4.3).

Increment 1 decodes the identity transfer encodings (none, 7bit, 8bit,
binary). Quoted-printable (Increment 2), base64 and unknown values
(Increment 3) are skipped with a temporary ``not_yet_implemented`` issue.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from email.message import EmailMessage

from . import charsets
from .issues import IssueLog
from .model import MimePart, Size, TextResult

_IDENTITY_ENCODINGS = {None, "", "7bit", "8bit", "binary"}


@dataclass(frozen=True)
class TransferResult:
    status: str | None  # None for containers and attached messages
    data: bytes | None  # decoded bytes; None if not decoded
    size: Size | None
    sha256: str | None


def transfer(lib_part: EmailMessage, part: MimePart, log: IssueLog) -> TransferResult:
    """Transfer-decode a leaf part and describe the result."""
    if part.role in ("container", "attached_message"):
        return TransferResult(status=None, data=None, size=None, sha256=None)
    if lib_part.is_multipart():
        # Other message/* types (delivery-status, partial, external-body): the
        # library parses the body as nested headers, so its bytes are not kept.
        log.add(
            "not_yet_implemented",
            "decode",
            "The library read this part's body as a nested message; how to record it is decided in Increment 3.",
            part_id=part.part_id,
        )
        return TransferResult(status="skipped", data=None, size=None, sha256=None)
    raw = _body_bytes(lib_part)
    if part.transfer_encoding in _IDENTITY_ENCODINGS:
        return TransferResult(
            status="complete",
            data=raw,
            size=Size(encoded=len(raw), decoded=len(raw)),
            sha256=hashlib.sha256(raw).hexdigest(),
        )
    log.add(
        "not_yet_implemented",
        "decode",
        f"Transfer encoding {part.transfer_encoding[:40]!r} is decoded from a later increment.",
        part_id=part.part_id,
    )
    return TransferResult(status="skipped", data=None, size=Size(encoded=len(raw), decoded=None), sha256=None)


def text(data: bytes, part: MimePart, log: IssueLog) -> TextResult:
    """Charset-decode a text part with the allowlist and candidate order of contract §4.2.

    ``max_body_text_bytes`` and ``max_attachment_text_bytes`` are enforced from Increment 4.
    """
    declared = part.params.get("charset")
    resolved = charsets.resolve(declared)
    if declared is not None and resolved is None:
        log.add(
            "charset_unrecognized",
            "decode",
            f"Declared charset {declared[:40]!r} is not in the charset allowlist.",
            part_id=part.part_id,
        )

    candidates: list[tuple[str, str]] = []
    if resolved is not None:
        candidates.append((resolved, "declared"))
    if declared is None:
        candidates.append(("us-ascii", "default"))
    if resolved != "utf-8":
        candidates.append(("utf-8", "fallback_utf8"))

    for canonical, source in candidates:
        try:
            decoded = charsets.decode_strict(data, canonical)
        except UnicodeError:
            if source == "declared":
                log.add(
                    "charset_mismatch",
                    "decode",
                    f"The text is not valid in its declared charset {declared[:40]!r}.",
                    part_id=part.part_id,
                )
            elif source == "default":
                log.add(
                    "charset_mismatch",
                    "decode",
                    "No charset is declared and the text is not valid in the us-ascii default.",
                    part_id=part.part_id,
                )
            continue
        return TextResult(
            status="complete", charset_declared=declared, charset_used=canonical, charset_source=source, text=decoded
        )

    log.add(
        "charset_guessed",
        "decode",
        "No candidate charset decoded the text; it was decoded as windows-1252 as a last resort, "
        "so some characters may be wrong.",
        part_id=part.part_id,
    )
    return TextResult(
        status="partial",
        charset_declared=declared,
        charset_used="windows-1252",
        charset_source="fallback_windows_1252",
        text=charsets.decode_windows_1252_last_resort(data),
    )


def skipped_text(part: MimePart) -> TextResult:
    return TextResult(
        status="skipped",
        charset_declared=part.params.get("charset"),
        charset_used=None,
        charset_source=None,
        text=None,
    )


def _body_bytes(lib_part: EmailMessage) -> bytes:
    """The part's body exactly as in the file.

    Reads the library's stored payload (a private attribute). The public
    ``get_payload(decode=False)`` is not used: for 8-bit content it decodes
    the bytes with the declared charset label, which would bypass the
    charset allowlist.
    """
    payload = lib_part._payload  # noqa: SLF001
    if payload is None:
        return b""
    return payload.encode("ascii", "surrogateescape")
