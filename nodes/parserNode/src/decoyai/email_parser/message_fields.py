"""S4: common message fields, each traced to its header (contract §3.2).

A field expected once takes the first occurrence of its header; each further
occurrence gets a ``duplicate_header`` warning. Every parse is guarded: a
failure gives that field a non-complete ``status`` and an issue, and never
stops the rest of the parse. Parsers run on the unfolded source text.
"""

from __future__ import annotations

import re
from datetime import datetime
from email import errors, policy
from email.utils import parsedate_to_datetime

from .headers import encoded_words_all_decodable, unfold
from .issues import IssueLog
from .model import Address, AddressField, DateField, HeaderField, IdsField, MessageFields, TextField

# model field -> header name (lowercase)
_FIELDS: dict[str, str] = {
    "subject": "subject",
    "date": "date",
    "message_id": "message-id",
    "in_reply_to": "in-reply-to",
    "references": "references",
    "from_": "from",
    "sender": "sender",
    "reply_to": "reply-to",
    "to": "to",
    "cc": "cc",
    "bcc": "bcc",
    "return_path": "return-path",
}
_ADDRESS_FIELDS = {"from_", "sender", "reply_to", "to", "cc", "bcc", "return_path"}
_MESSAGE_ID = re.compile(r"<[^<>]+>")


def build(headers: list[HeaderField], log: IssueLog) -> MessageFields:
    first: dict[str, HeaderField] = {}
    wanted = set(_FIELDS.values())
    for header in headers:
        key = header.name.lower()
        if key not in wanted:
            continue
        if key in first:
            log.add(
                "duplicate_header",
                "message",
                f"Repeated {header.name} header; the first occurrence (index {first[key].index}) is used.",
                header_index=header.index,
            )
        else:
            first[key] = header

    values: dict[str, object] = {}
    for field_name, header_name in _FIELDS.items():
        header = first.get(header_name)
        if header is None:
            values[field_name] = None
        elif field_name == "date":
            values[field_name] = _date(header, log)
        elif field_name in ("in_reply_to", "references"):
            values[field_name] = _ids(header, log)
        elif field_name in _ADDRESS_FIELDS:
            values[field_name] = _addresses(header, log)
        else:
            values[field_name] = TextField(value=header.value, header_index=header.index, status="complete")
    return MessageFields(**values)


def _date(header: HeaderField, log: IssueLog) -> DateField:
    try:
        parsed: datetime | None = parsedate_to_datetime(unfold(header.source_value))
    except Exception:  # the library raises ValueError, TypeError or IndexError on bad input
        parsed = None
    if parsed is None:
        log.add(
            "header_unparseable",
            "message",
            f"{header.name} header could not be parsed as a date.",
            header_index=header.index,
            severity="error",
        )
        return DateField(value=None, utc_offset=None, header_index=header.index, status="failed")
    return DateField(
        value=parsed.replace(tzinfo=None).isoformat(timespec="seconds"),
        utc_offset=_format_offset(parsed),
        header_index=header.index,
        status="complete",
    )


def _format_offset(moment: datetime) -> str | None:
    offset = moment.utcoffset()
    if offset is None:  # "-0000" or an unrecognized zone name: zone unknown (D24)
        return None
    minutes = int(offset.total_seconds()) // 60
    sign = "-" if minutes < 0 else "+"
    hours, minutes = divmod(abs(minutes), 60)
    return f"{sign}{hours:02d}:{minutes:02d}"


def _ids(header: HeaderField, log: IssueLog) -> IdsField:
    """Every ``<…>`` token in order (D39). Text around the tokens stays in ``headers[]``."""
    text = unfold(header.source_value)
    ids = _MESSAGE_ID.findall(text)
    if ids or text.strip(" \t") == "":
        return IdsField(ids=ids, header_index=header.index, status="complete")
    log.add(
        "header_unparseable",
        "message",
        f"{header.name} header contains no <message-id> token.",
        header_index=header.index,
        severity="error",
    )
    return IdsField(ids=[], header_index=header.index, status="failed")


def _addresses(header: HeaderField, log: IssueLog) -> AddressField:
    """Address list via the library's address parser, inside a guard (D40)."""
    text = unfold(header.source_value).strip(" \t")
    if text == "<>":
        return AddressField(addresses=[], header_index=header.index, status="complete")
    try:
        parsed = policy.default.header_factory("to", text)
        found = [(item.display_name, item.addr_spec) for item in parsed.addresses]
        defects = [d for d in parsed.defects if not isinstance(d, errors.ObsoleteHeaderDefect)]
    except Exception as exc:  # the library can raise on malformed lists (e.g. IndexError)
        log.add(
            "header_unparseable",
            "message",
            f"{header.name} header could not be parsed as an address list ({type(exc).__name__}).",
            header_index=header.index,
            severity="error",
        )
        return AddressField(addresses=[], header_index=header.index, status="failed")

    addresses = [Address(display_name=_clean(name), address=_clean(spec)) for name, spec in found]
    reasons = []
    if defects:
        reasons.append("the address parser reported a defect")
    if not encoded_words_all_decodable(text):
        reasons.append("a display name uses an encoded-word outside the charset allowlist, which the library decoded anyway")
    if not reasons:
        return AddressField(addresses=addresses, header_index=header.index, status="complete")
    log.add(
        "header_unparseable",
        "message",
        f"{header.name} header parsed only partly: {'; '.join(reasons)}.",
        header_index=header.index,
    )
    return AddressField(addresses=addresses, header_index=header.index, status="partial")


def _clean(text: str) -> str:
    """Replace lone surrogates (undecodable bytes in the library's output) with U+FFFD."""
    return "".join("�" if "\ud800" <= char <= "\udfff" else char for char in text)
