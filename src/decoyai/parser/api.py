"""``parse()``: the one place that knows the stage order (implementation plan §2).

S1 intake -> S2 read MIME -> S3 headers -> S4 message fields -> S5 parts ->
S6 decode -> S7 extract -> S8 assemble.
"""

from __future__ import annotations

import hashlib
from email import policy
from email.parser import BytesParser

from pydantic import ValidationError

from . import assemble, decoding, headers, message_fields, mime_index
from .issues import IssueLog
from .limits import Limits
from .model import Coverage, HtmlText, LinkStatus, MimePart, ParseResult, Source, TextResult


def parse(raw_bytes: bytes, limits: Limits | None = None) -> ParseResult:
    """Parse the raw bytes of one RFC 5322 message into a ``ParseResult``.

    Offline and deterministic. Every problem with the input becomes part of
    the result; the only exception raised on purpose is ``TypeError`` for
    input that is not ``bytes``.
    """
    if not isinstance(raw_bytes, bytes):
        raise TypeError(f"parse() expects bytes, not {type(raw_bytes).__name__}")
    limits = limits or Limits()

    # S1 Intake
    source = Source(sha256=hashlib.sha256(raw_bytes).hexdigest(), size_bytes=len(raw_bytes))
    log = IssueLog()
    if len(raw_bytes) > limits.max_input_bytes:
        log.add(
            "input_too_large",
            "input",
            f"Input is {len(raw_bytes)} bytes; the limit is {limits.max_input_bytes} bytes.",
        )
        return assemble.failed(source, log)

    try:
        stages = _run_stages(raw_bytes, limits, log)
    except ValidationError:
        raise  # an invalid model is a parser bug, not a property of the input
    except Exception as exc:  # the mail library could not produce a usable message tree
        failure = IssueLog()
        failure.add("parse_failed", "parse", f"The mail library could not read the message ({type(exc).__name__}).")
        return assemble.failed(source, failure)

    # S8 Assemble
    return assemble.result(source, *stages, log)


def _run_stages(raw_bytes: bytes, limits: Limits, log: IssueLog):
    # S2 Read MIME
    root = BytesParser(policy=policy.default).parsebytes(raw_bytes)
    for defect in root.defects:  # structural classification: Increment 4 (D28)
        log.add("mime_defect", "parse", f"The mail library reported {type(defect).__name__}.", part_id="1")

    # S3 Record headers
    header_fields, headers_status = headers.read(root.raw_items(), limits, log)

    # S4 Message fields
    message = message_fields.build(header_fields, log)

    # S5 Index parts
    parts, handles, mime_status = mime_index.index(root, header_fields, limits, log)

    # S6 Decode
    decoded_parts: list[MimePart] = []
    texts: dict[str, TextResult] = {}
    for part in parts:
        moved = decoding.transfer(handles[part.part_id], part, log)
        part = part.model_copy(update={"transfer_status": moved.status, "size": moved.size, "sha256": moved.sha256})
        decoded_parts.append(part)
        if part.role == "body" and moved.data is not None:
            texts[part.part_id] = decoding.text(moved.data, part, log)
        elif part.role == "attachment" and moved.data is not None:
            log.add(
                "not_yet_implemented",
                "decode",
                "Attachment content is extracted from Increment 3.",
                part_id=part.part_id,
            )
            texts[part.part_id] = decoding.skipped_text(part)
        elif part.role in ("body", "attachment", "attached_message"):
            texts[part.part_id] = decoding.skipped_text(part)

    # S7 Extract (HTML text and links: Increment 2)
    extracted: dict[str, tuple[HtmlText | None, LinkStatus]] = {}
    for part in decoded_parts:
        if part.part_id not in texts:
            continue
        html = HtmlText(status="skipped", text=None) if part.content_type == "text/html" else None
        if part.role != "attached_message":
            if html is not None:
                log.add("not_yet_implemented", "html", "HTML text extraction is implemented in Increment 2.", part_id=part.part_id)
            log.add("not_yet_implemented", "links", "Link extraction is implemented in Increment 2.", part_id=part.part_id)
        extracted[part.part_id] = (html, LinkStatus(status="skipped", count=None))

    coverage = Coverage(headers=headers_status, mime=mime_status)
    return header_fields, message, decoded_parts, texts, extracted, coverage
