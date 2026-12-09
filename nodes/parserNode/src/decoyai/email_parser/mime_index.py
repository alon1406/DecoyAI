"""S5: the MIME part map (contract §3.4 and §4.1).

Increment 1 indexes the root part only (single-part messages). A multipart
root is recorded as a container without children, with a temporary
``not_yet_implemented`` issue; descending into the tree is Increment 2.
"""

from __future__ import annotations

import re
from email.message import EmailMessage

from .issues import IssueLog
from .limits import Limits
from .model import HeaderField, MimePart

_BODY_TYPES = {"text/plain", "text/html"}
_MESSAGE_TYPES = {"message/rfc822", "message/global"}
_COMMENT = re.compile(r"\([^()]*\)")


def index(
    root: EmailMessage, headers: list[HeaderField], limits: Limits, log: IssueLog
) -> tuple[list[MimePart], dict[str, EmailMessage], str]:
    """Return the parts, the part handles (``part_id`` -> library part) and the coverage status.

    ``limits.max_mime_depth`` and ``limits.max_parts`` are enforced from Increment 4.
    """
    part = _root_part(root, headers, log)
    coverage = "complete"
    if part.role == "container":
        log.add(
            "not_yet_implemented",
            "parts",
            "Child parts of a multipart message are indexed from Increment 2.",
            part_id=part.part_id,
        )
        coverage = "skipped"
    return [part], {part.part_id: root}, coverage


def _root_part(root: EmailMessage, headers: list[HeaderField], log: IssueLog) -> MimePart:
    content_type, content_type_source = _content_type(root, headers)
    disposition = _guarded(root.get_content_disposition)
    role, role_reason = _root_role(content_type, disposition)
    if role == "attached_message":
        log.add(
            "attached_message_not_normalized",
            "parts",
            "The attached message is recorded as a part; its own content is not normalized in v1.",
            part_id="1",
        )
    is_multipart = role == "container"
    transfer_encoding = _first_value(headers, "content-transfer-encoding")
    return MimePart(
        part_id="1",
        parent_id=None,
        content_type=content_type,
        content_type_source=content_type_source,
        params=_params(root, headers),
        transfer_encoding=transfer_encoding.lower() if transfer_encoding is not None else None,
        disposition=disposition,
        filename=_clean(_guarded(root.get_filename)),  # RFC 2231/2047 decoding: Increment 3
        content_id=_first_value(headers, "content-id"),
        role=role,
        role_reason=role_reason,
        transfer_status=None,  # set by S6 for leaf parts
        size=None,
        sha256=None,
        headers=[],  # the root's header fields are email.headers
        preamble=root.preamble if is_multipart else None,
        epilogue=root.epilogue if is_multipart else None,
    )


def _content_type(root: EmailMessage, headers: list[HeaderField]) -> tuple[str, str]:
    """Lowercase type/subtype, and whether it came from the header or the RFC 2045 default.

    Uses the library's structured header parser, which removes comments. The
    string-based ``get_content_type()`` is not used: for ``text/plain (note)``
    it returns ``"text/plain (note)"``.
    """
    declared = _first_value(headers, "content-type")
    if declared is not None:
        parsed = _guarded(lambda: root["content-type"].content_type)
        if parsed is not None and _declared_type(declared) == parsed:
            return parsed, "header"
    return root.get_default_type(), "default"


def _declared_type(declared: str) -> str:
    """The type/subtype token as written, without comments or whitespace, lowercased."""
    token = _COMMENT.sub(" ", declared).split(";", 1)[0]
    return "".join(token.split()).lower()


def _root_role(content_type: str, disposition: str | None) -> tuple[str, str]:
    """Contract §4.1, the rules that can apply to a root part."""
    if content_type in _MESSAGE_TYPES:
        return "attached_message", "message_rfc822"
    if content_type.startswith("multipart/"):
        return "container", "multipart"
    if disposition == "attachment":
        return "attachment", "disposition_attachment"
    if content_type in _BODY_TYPES:
        return "body", "inline_text"
    return "attachment", "other_type"


def _params(root: EmailMessage, headers: list[HeaderField]) -> dict[str, str]:
    if _first_value(headers, "content-type") is None:
        return {}
    try:
        params = root["content-type"].params
        return {str(key): _clean(str(value)) for key, value in params.items()}
    except Exception:  # a malformed header must not stop the parse
        return {}


def _first_value(headers: list[HeaderField], name: str) -> str | None:
    return next((header.value for header in headers if header.name.lower() == name), None)


def _guarded(read):
    try:
        return read()
    except Exception:
        return None


def _clean(text: str | None) -> str | None:
    """Replace lone surrogates (undecodable bytes in the library's output) with U+FFFD."""
    if text is None:
        return None
    return "".join("�" if "\ud800" <= char <= "\udfff" else char for char in text)
