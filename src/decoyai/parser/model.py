"""The v1 output model (contract §1–§3), as Pydantic v2 models.

Field order follows the contract, so the JSON keys appear in the documented
order. The whole v1 shape is defined from Increment 1 on, so the JSON shape
does not change as later increments fill in more fields.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .issues import ISSUE_CODES

SCHEMA_VERSION = "1.0"

Status = Literal["complete", "partial", "truncated", "failed", "skipped"]
OverallStatus = Literal["complete", "partial", "failed"]
Severity = Literal["info", "warning", "error"]
Step = Literal["input", "parse", "headers", "message", "parts", "decode", "html", "links"]
IssueCode = Literal[tuple(ISSUE_CODES)]  # type: ignore[valid-type]
Role = Literal["body", "attachment", "inline_resource", "container", "attached_message"]
RoleReason = Literal[
    "message_rfc822",
    "multipart",
    "inside_attachment",
    "disposition_attachment",
    "related_resource",
    "inline_text",
    "other_type",
]
CharsetSource = Literal["declared", "html_meta", "default", "fallback_utf8", "fallback_windows_1252"]
LinkKind = Literal["html_a_href", "html_area_href", "html_form_action", "plain_text"]


class _Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        strict=True,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
        revalidate_instances="always",  # S8 re-checks parts updated with model_copy
    )


class Source(_Model):
    sha256: str
    size_bytes: int


class Coverage(_Model):
    headers: Status
    mime: Status


class HeaderField(_Model):
    index: int
    name: str
    source_value: str
    value: str


class Address(_Model):
    display_name: str
    address: str


class TextField(_Model):
    value: str
    header_index: int
    status: Status


class DateField(_Model):
    value: str | None
    utc_offset: str | None
    header_index: int
    status: Status


class IdsField(_Model):
    ids: list[str]
    header_index: int
    status: Status


class AddressField(_Model):
    addresses: list[Address]
    header_index: int
    status: Status


class MessageFields(_Model):
    subject: TextField | None
    date: DateField | None
    message_id: TextField | None
    in_reply_to: IdsField | None
    references: IdsField | None
    from_: AddressField | None = Field(alias="from")
    sender: AddressField | None
    reply_to: AddressField | None
    to: AddressField | None
    cc: AddressField | None
    bcc: AddressField | None
    return_path: AddressField | None


class Size(_Model):
    encoded: int
    decoded: int | None


class MimePart(_Model):
    part_id: str
    parent_id: str | None
    content_type: str
    content_type_source: Literal["header", "default"]
    params: dict[str, str]
    transfer_encoding: str | None
    disposition: str | None
    filename: str | None
    content_id: str | None
    role: Role
    role_reason: RoleReason
    transfer_status: Status | None
    size: Size | None
    sha256: str | None
    headers: list[HeaderField]
    preamble: str | None
    epilogue: str | None


class TextResult(_Model):
    status: Status
    charset_declared: str | None
    charset_used: str | None
    charset_source: CharsetSource | None
    text: str | None


class HtmlText(_Model):
    status: Status
    text: str | None


class LinkStatus(_Model):
    status: Status
    count: int | None


class BodyVariant(_Model):
    part_id: str
    kind: Literal["plain", "html"]
    alternative_group: str | None
    decoded: TextResult
    text_from_html: HtmlText | None
    links: LinkStatus


class Body(_Model):
    variants: list[BodyVariant]


class LinkImage(_Model):
    alt: str | None


class LinkOccurrence(_Model):
    part_id: str
    found_in: Literal["body", "attachment"]
    kind: LinkKind
    occurrence_index: int
    target: str
    text: str | None
    images: list[LinkImage]


class Attachment(_Model):
    part_id: str
    role: Literal["attachment", "attached_message"]
    filename: str | None
    content_type: str
    disposition: str | None
    size_bytes: int | None
    sha256: str | None
    decoded: TextResult
    text_from_html: HtmlText | None
    links: LinkStatus


class Issue(_Model):
    code: IssueCode
    severity: Severity
    step: Step
    part_id: str | None
    header_index: int | None
    message: str


class Email(_Model):
    message: MessageFields
    headers: list[HeaderField]
    parts: list[MimePart]
    body: Body
    links: list[LinkOccurrence]
    attachments: list[Attachment]

    # Read helpers: they only filter the data, they never compute anything new.

    def headers_named(self, name: str) -> list[HeaderField]:
        """All header fields with this name (case-insensitive), in file order."""
        wanted = name.lower()
        return [header for header in self.headers if header.name.lower() == wanted]

    def part(self, part_id: str) -> MimePart | None:
        return next((part for part in self.parts if part.part_id == part_id), None)

    def variants(self, kind: str) -> list[BodyVariant]:
        return [variant for variant in self.body.variants if variant.kind == kind]

    def links_in(self, part_id: str) -> list[LinkOccurrence]:
        return [link for link in self.links if link.part_id == part_id]

    def attachment(self, part_id: str) -> Attachment | None:
        return next((item for item in self.attachments if item.part_id == part_id), None)


class ParseResult(_Model):
    schema_version: Literal["1.0"]
    status: OverallStatus
    source: Source
    coverage: Coverage
    email: Email | None
    issues: list[Issue]

    def to_json(self) -> str:
        """Deterministic JSON: contract key order, non-ASCII characters as-is."""
        return json.dumps(self.model_dump(mode="json", by_alias=True), ensure_ascii=False, indent=2)


def json_schema() -> dict[str, Any]:
    """JSON Schema of the serialized ``ParseResult``."""
    return ParseResult.model_json_schema(by_alias=True, mode="serialization")


def json_schema_text() -> str:
    """The schema as committed in ``docs/parser/parse_result.v1.schema.json``."""
    return json.dumps(json_schema(), ensure_ascii=False, indent=2) + "\n"

