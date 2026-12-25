"""Adapters: State -> the input of each agent.

This is the only place that decides what an agent sees.

Each _read_... function returns (value, notes). None always comes with a note
that says why. These notes are fixed text: they never quote the email, and the
messages of Parser issues are not copied because some of them do. The one exception
is a note of the Filter, which can name the sender's domain.
"""

from decoyai.email_parser import ParseResult

from decoyai_pipeline.adapters.filter_input import sender_domain_of
from decoyai_pipeline.contracts.inputs import (
    AttackerInput,
    EmailAddress,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai_pipeline.contracts.results import Level
from decoyai_pipeline.contracts.state import State

UNPARSED = "not available, the email could not be parsed"
MISSING = "missing from the email"
MISSING_CUT = "not found, but the Parser did not read all the headers"
MISSING_MALFORMED = "not found, but the email is malformed, so it may have been lost"
REPEATED = "the header appears more than once, only the first one is used"
UNSUPPORTED = "not supported by the Parser yet"
UNSUPPORTED_MULTIPART = "not supported by the Parser yet for multipart emails"
FAILED = "present, but could not be read"
PARTIAL = "read only partly"
NO_BODY = "not searched, the email has no body text"
NO_DOMAIN = "the first address of the From header has no usable domain"
NOT_ANALYZED = "present, but not analyzed yet"

_READ = ("complete", "partial", "truncated")  # Parser statuses that come with a value


def _unsupported(parsed: ParseResult, part_id: str, *steps: str) -> bool:
    """True if the Parser says it cannot do one of these steps yet for this part."""
    return any(issue.code == "not_yet_implemented" and issue.part_id == part_id
               and issue.step in steps for issue in parsed.issues)


def _missing(parsed: ParseResult) -> str:
    """A malformed email can lose a part without a trace: a line that is not a header, for
    example, ends the headers, and the ones after it become body text."""
    malformed = any(issue.code == "mime_defect" for issue in parsed.issues)
    return MISSING_MALFORMED if malformed else MISSING


# --- Reading one field of the email ---

def _missing_header(parsed: ParseResult) -> str:
    return _missing(parsed) if parsed.coverage.headers == "complete" else MISSING_CUT


def _repeated(parsed: ParseResult, header_index: int) -> list[str]:
    """[REPEATED] if the Parser found more headers with the name of this one."""
    names = {header.index: header.name.lower() for header in parsed.email.headers}
    repeated = {names[issue.header_index] for issue in parsed.issues
                if issue.code == "duplicate_header"}
    return [REPEATED] if names[header_index] in repeated else []


def _read_subject(parsed: ParseResult) -> tuple[str | None, list[str]]:
    if parsed.email is None:
        return None, [f"subject: {UNPARSED}"]
    subject = parsed.email.message.subject
    if subject is None:
        return None, [f"subject: {_missing_header(parsed)}"]
    # Example: an encoded word in an unknown charset stays as it was written.
    warned = any(issue.header_index == subject.header_index and issue.severity != "info"
                 for issue in parsed.issues)
    notes = [PARTIAL] * warned + _repeated(parsed, subject.header_index)
    return subject.value, [f"subject: {note}" for note in notes]


def _read_addresses(parsed: ParseResult, field: str,
                    name: str) -> tuple[tuple[EmailAddress, ...] | None, list[str]]:
    if parsed.email is None:
        return None, [f"{name}: {UNPARSED}"]
    header = getattr(parsed.email.message, field)
    if header is None:
        return None, [f"{name}: {_missing_header(parsed)}"]
    repeated = _repeated(parsed, header.header_index)
    if header.status not in _READ:
        return None, [f"{name}: {note}" for note in [FAILED, *repeated]]
    addresses = tuple(EmailAddress(name=item.display_name, address=item.address)
                      for item in header.addresses)
    notes = [PARTIAL] * (header.status != "complete") + repeated
    return addresses, [f"{name}: {note}" for note in notes]


def _read_sender_domain(parsed: ParseResult) -> tuple[str | None, list[str]]:
    """The same domain the Filter gets, but with the reason when there is none."""
    domain = sender_domain_of(parsed)
    addresses, notes = _read_addresses(parsed, "from_", "sender_domain")
    if domain:
        return domain, notes
    return None, notes if addresses is None else [f"sender_domain: {NO_DOMAIN}", *notes]


def _read_body(parsed: ParseResult) -> tuple[str | None, list[str]]:
    """The text of every readable body part, in order, joined by an empty line."""
    if parsed.email is None:
        return None, [f"body: {UNPARSED}"]
    if parsed.coverage.mime == "skipped":
        return None, [f"body: {UNSUPPORTED_MULTIPART}"]
    variants = parsed.email.body.variants
    if not variants:
        return None, [f"body: {_missing(parsed)}"]

    texts, complete, unsupported = [], parsed.coverage.mime == "complete", False
    for variant in variants:
        # The HTML source is not body text, so for HTML only the extracted text counts.
        source = variant.decoded if variant.kind == "plain" else variant.text_from_html
        if source is None or source.text is None:
            unsupported |= _unsupported(parsed, variant.part_id, "decode", "html")
            complete = False
        else:
            texts.append(source.text)
            complete &= source.status == "complete" and variant.decoded.status == "complete"
    if not texts:
        return None, [f"body: {UNSUPPORTED if unsupported else FAILED}"]
    return "\n\n".join(texts), [] if complete else [f"body: {PARTIAL}"]


def _read_links(parsed: ParseResult) -> tuple[tuple[str, ...] | None, list[str]]:
    """Targets of the links in the body. () only if the Parser really searched."""
    if parsed.email is None:
        return None, [f"links: {UNPARSED}"]
    if parsed.coverage.mime == "skipped":
        return None, [f"links: {UNSUPPORTED_MULTIPART}"]
    variants = parsed.email.body.variants
    if not variants:
        return None, [f"links: {NO_BODY}"]
    if not any(variant.links.status in _READ for variant in variants):
        unsupported = any(_unsupported(parsed, variant.part_id, "links") for variant in variants)
        return None, [f"links: {UNSUPPORTED if unsupported else FAILED}"]
    targets = tuple(link.target for link in parsed.email.links if link.found_in == "body")
    complete = (parsed.coverage.mime == "complete"
                and all(variant.links.status == "complete" for variant in variants))
    return targets, [] if complete else [f"links: {PARTIAL}"]


def _attachment_notes(parsed: ParseResult) -> list[str]:
    """No agent receives attachments, so each one is told if there are any."""
    if parsed.email is None:
        return []  # every field already says that the email could not be parsed
    if parsed.coverage.mime == "skipped":
        return [f"attachments: {UNSUPPORTED_MULTIPART}"]
    return [f"attachments: {NOT_ANALYZED}"] if parsed.email.attachments else []


def _filter_notes(state: State) -> list[str]:
    """What the Filter did not cover. An unavailable Filter is never a clean check."""
    if "filter_result" in state:
        return [f"filter: {note}" for note in state["filter_result"].limitations]
    reason = state.get("filter_error", "no result")
    return [f"filter: the sender domain was not checked ({reason})"]


def limitations_of(state: State) -> list[str]:
    """Everything the Parser could not read and the Filter did not cover."""
    return [*to_attacker_input(state["parsed"]).limitations, *_filter_notes(state)]


# --- One function per agent ---

def to_linguistic_input(parsed: ParseResult) -> LinguisticInput:
    subject, subject_notes = _read_subject(parsed)
    body, body_notes = _read_body(parsed)
    return LinguisticInput(subject=subject, body=body,
                           limitations=subject_notes + body_notes + _attachment_notes(parsed))


def to_attacker_input(parsed: ParseResult) -> AttackerInput:
    subject, subject_notes = _read_subject(parsed)
    body, body_notes = _read_body(parsed)
    sender, sender_notes = _read_addresses(parsed, "from_", "sender")
    reply_to, reply_to_notes = _read_addresses(parsed, "reply_to", "reply_to")
    links, link_notes = _read_links(parsed)
    return AttackerInput(
        subject=subject, body=body, sender=sender, reply_to=reply_to, links=links,
        limitations=(subject_notes + body_notes + sender_notes + reply_to_notes + link_notes
                     + _attachment_notes(parsed)),
    )


def to_verification_input(state: State, level: Level) -> VerificationInput:
    sender_domain, domain_notes = _read_sender_domain(state["parsed"])
    links, link_notes = _read_links(state["parsed"])
    return VerificationInput(
        level=level,
        sender_domain=sender_domain,
        links=links,
        linguistic_result=state["linguistic_result"],
        attacker_result=state["attacker_result"],
        l1_result=state["verification_l1"] if level == "l2" else None,
        requests=state["verification_requests"] if level == "l2" else (),
        limitations=(domain_notes + link_notes + _attachment_notes(state["parsed"])
                     + _filter_notes(state)),
    )


def to_orchestrator_input(state: State) -> OrchestratorInput:
    """From the parsed email, only the notes about what could not be read are used."""
    return OrchestratorInput(
        linguistic_result=state["linguistic_result"],
        attacker_result=state["attacker_result"],
        verification_l1=state["verification_l1"],
        verification_l2=state.get("verification_l2"),
        decisions=state["supervisor_decisions"],
        verification_round=state["verification_round"],
        limitations=limitations_of(state),
    )
