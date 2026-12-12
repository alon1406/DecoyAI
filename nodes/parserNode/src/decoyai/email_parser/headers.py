"""S3: record every header field in file order (contract §3.3).

``source_value`` is the library's source representation of the field
(``Message.raw_items()``); ``value`` is computed by the parser's own rule:
unfold, decode RFC 2047 encoded-words through the charset allowlist, trim.
The library's string form is not used: it re-formats address headers and
decodes encoded-words in any charset Python knows (decision log D20, E1).
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Callable, Iterable

from . import charsets
from .issues import IssueLog
from .limits import Limits
from .model import HeaderField

_FOLD = re.compile(r"\r?\n(?=[ \t])")
_ENCODED_WORD = re.compile(r"=\?([^?\s]+)\?([QqBb])\?([^?\s]*)\?=")
_Q_ESCAPE = re.compile(rb"=([0-9A-Fa-f]{2})")

# Called with (issue code, charset label) when an encoded-word is left as written.
ProblemHandler = Callable[[str, str], None]


def read(raw_pairs: Iterable[tuple[str, str]], limits: Limits, log: IssueLog) -> tuple[list[HeaderField], str]:
    """Return the header fields in file order and the status of the operation.

    ``limits.max_headers`` is enforced from Increment 4; until then the
    status is always ``complete``.
    """
    fields: list[HeaderField] = []
    for index, (name, raw_value) in enumerate(raw_pairs):
        source_value = _source_text(raw_value, index, log)
        value = header_value(source_value, _issue_once_per_header(index, log))
        fields.append(HeaderField(index=index, name=name, source_value=source_value, value=value))
    return fields, "complete"


def unfold(text: str) -> str:
    """Remove each line break that is followed by a space or tab, keeping that space or tab."""
    return _FOLD.sub("", text)


def header_value(source_value: str, on_problem: ProblemHandler | None = None) -> str:
    """The ``value`` rule: unfold, decode encoded-words, trim spaces and tabs."""
    text = unfold(source_value)
    if "=?" in text:
        text = _decode_encoded_words(text, on_problem or (lambda code, label: None))
    return text.strip(" \t")


def encoded_words_all_decodable(text: str) -> bool:
    """True if every encoded-word in ``text`` decodes under the allowlist rule."""
    problems: list[str] = []
    _decode_encoded_words(unfold(text), lambda code, label: problems.append(code))
    return not problems


def _source_text(raw_value: str, index: int, log: IssueLog) -> str:
    """Turn the library's surrogate-escaped value into text (D19)."""
    raw = raw_value.encode("ascii", "surrogateescape")
    if raw.isascii():
        return raw_value
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        log.add(
            "header_bytes_not_utf8",
            "headers",
            "Header contains bytes that are not valid UTF-8; they were mapped byte for byte (Latin-1).",
            header_index=index,
        )
        return raw.decode("latin-1")


def _issue_once_per_header(index: int, log: IssueLog) -> ProblemHandler:
    seen: set[str] = set()

    def handle(code: str, label: str) -> None:
        if code in seen:
            return
        seen.add(code)
        shown = label[:40]
        if code == "header_encoded_word_unknown_charset":
            message = f"Encoded-word charset {shown!r} is not recognized; the word is kept as written."
        else:
            message = f"Encoded-word in charset {shown!r} could not be decoded; the word is kept as written."
        log.add(code, "headers", message, header_index=index)

    return handle


def _decode_encoded_words(text: str, on_problem: ProblemHandler) -> str:
    """Decode RFC 2047 encoded-words; whitespace between two decoded words is dropped."""
    out: list[str] = []
    position = 0
    previous_decoded = False
    for match in _ENCODED_WORD.finditer(text):
        between = text[position : match.start()]
        decoded = _decode_one(match, on_problem)
        if not (previous_decoded and decoded is not None and between.strip(" \t") == ""):
            out.append(between)
        out.append(decoded if decoded is not None else match.group(0))
        previous_decoded = decoded is not None
        position = match.end()
    out.append(text[position:])
    return "".join(out)


def _decode_one(match: re.Match[str], on_problem: ProblemHandler) -> str | None:
    label, encoding, payload = match.groups()
    label = label.split("*", 1)[0]  # RFC 2231 language suffix
    canonical = charsets.resolve(label)
    if canonical is None:
        on_problem("header_encoded_word_unknown_charset", label)
        return None
    try:
        data = _q_decode(payload) if encoding in "Qq" else _b_decode(payload)
        return charsets.decode_strict(data, canonical)
    except (ValueError, UnicodeError, binascii.Error):
        on_problem("header_encoded_word_undecodable", label)
        return None


def _q_decode(payload: str) -> bytes:
    data = payload.replace("_", " ").encode("ascii")
    decoded = _Q_ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), data)
    if b"=" in _Q_ESCAPE.sub(b"", data):
        raise ValueError("malformed Q escape")
    return decoded


def _b_decode(payload: str) -> bytes:
    if "=" not in payload:
        payload += "=" * (-len(payload) % 4)
    return base64.b64decode(payload.encode("ascii"), validate=True)
