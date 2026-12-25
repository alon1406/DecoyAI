"""S8: assemble the ``ParseResult`` and compute the overall status (contract §4.6)."""

from __future__ import annotations

from .issues import IssueLog
from .model import (
    SCHEMA_VERSION,
    Attachment,
    Body,
    BodyVariant,
    Coverage,
    Email,
    HeaderField,
    HtmlText,
    Issue,
    LinkStatus,
    MessageFields,
    MimePart,
    ParseResult,
    Source,
    TextResult,
)

_REDUCING = {"partial", "truncated", "failed"}


def result(
    source: Source,
    headers: list[HeaderField],
    message: MessageFields,
    parts: list[MimePart],
    texts: dict[str, TextResult],
    extracted: dict[str, tuple[HtmlText | None, LinkStatus]],
    coverage: Coverage,
    log: IssueLog,
) -> ParseResult:
    variants = [
        BodyVariant(
            part_id=part.part_id,
            kind="html" if part.content_type == "text/html" else "plain",
            alternative_group=None,  # nearest multipart/alternative ancestor: Increment 2
            decoded=texts[part.part_id],
            text_from_html=extracted[part.part_id][0],
            links=extracted[part.part_id][1],
        )
        for part in parts
        if part.role == "body"
    ]
    attachments = [
        Attachment(
            part_id=part.part_id,
            role=part.role,
            filename=part.filename,
            content_type=part.content_type,
            disposition=part.disposition,
            size_bytes=part.size.decoded if part.size is not None else None,
            sha256=part.sha256,
            decoded=texts[part.part_id],
            text_from_html=extracted[part.part_id][0],
            links=extracted[part.part_id][1],
        )
        for part in parts
        if part.role in ("attachment", "attached_message")
    ]
    email = Email(
        message=message,
        headers=headers,
        parts=parts,
        body=Body(variants=variants),
        links=[],  # link extraction: Increment 2
        attachments=attachments,
    )
    return ParseResult(
        schema_version=SCHEMA_VERSION,
        status=_overall_status(email, coverage),
        source=source,
        coverage=coverage,
        email=email,
        issues=issues(log),
    )


def failed(source: Source, log: IssueLog) -> ParseResult:
    return ParseResult(
        schema_version=SCHEMA_VERSION,
        status="failed",
        source=source,
        coverage=Coverage(headers="skipped", mime="skipped"),
        email=None,
        issues=issues(log),
    )


def issues(log: IssueLog) -> list[Issue]:
    return [
        Issue(
            code=entry.code,
            severity=entry.severity,
            step=entry.step,
            part_id=entry.part_id,
            header_index=entry.header_index,
            message=entry.message,
        )
        for entry in log.entries
    ]


def _overall_status(email: Email, coverage: Coverage) -> str:
    """``partial`` if any operation, message field or coverage entry is partial, truncated or failed.

    ``skipped`` does not reduce the status: it marks scope skips (and, until
    Increment 3, the temporary ``not_yet_implemented`` placeholders).
    """
    statuses = [coverage.headers, coverage.mime]
    statuses += [field.status for _, field in email.message if field is not None]
    statuses += [part.transfer_status for part in email.parts if part.transfer_status is not None]
    for item in [*email.body.variants, *email.attachments]:
        statuses.append(item.decoded.status)
        statuses.append(item.links.status)
        if item.text_from_html is not None:
            statuses.append(item.text_from_html.status)
    return "partial" if any(status in _REDUCING for status in statuses) else "complete"
