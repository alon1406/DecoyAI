"""Tests for contracts/inputs.py and adapters/agent_inputs.py: what each agent sees."""

import json

import pytest
from decoyai.email_parser import ParseResult, parse
from phishfilter.filter import Filter
from pydantic import ValidationError

from decoyai_pipeline.adapters import agent_inputs as adapter
from decoyai_pipeline.adapters.filter_input import to_filter_input
from decoyai_pipeline.contracts.inputs import (
    AttackerInput,
    LinguisticInput,
    OrchestratorInput,
    VerificationInput,
)
from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    SupervisorDecision,
    VerificationRequest,
    VerificationResult,
)
from decoyai_pipeline.contracts.state import initial_state

LINGUISTIC = AnalysisResult(agent="linguistic", status="ok", suspicions=["Urgent tone."])
ATTACKER = AnalysisResult(agent="attacker", status="failed", error="KeyError")
L1 = VerificationResult(level="l1", status="ok", findings=["The domain is new."])
L2 = VerificationResult(level="l2", status="ok")
REQUEST = VerificationRequest(question="Who owns the domain?")
ASK = SupervisorDecision(status="ok", action="request_verification", requests=[REQUEST])


def mail(*headers: str, body: str = "hello") -> bytes:
    return "\r\n".join([*headers, "", body]).encode()


NORMAL = mail("From: Bank <info@bank.example>", "Reply-To: help@other.example", "Subject: Hi")
HTML = mail("From: a@x.example", "Content-Type: text/html", body="<p>hello</p>")
MULTIPART = mail("From: a@x.example", "Content-Type: multipart/mixed; boundary=B",
                 body="--B\r\n\r\nhello\r\n--B--")
TOO_BIG = b"x" * (25 * 1024 * 1024 + 1)


def edited(raw: bytes, change) -> ParseResult:
    """A parse result changed by hand, for cases today's Parser cannot produce yet."""
    data = json.loads(parse(raw).to_json())
    change(data)
    return ParseResult.model_validate_json(json.dumps(data))


def notes_of(result, field: str) -> list[str]:
    """The notes about one field, without the field name."""
    return [note.removeprefix(f"{field}: ") for note in result.limitations
            if note.startswith(f"{field}: ")]


def state_of(raw: bytes, the_filter: Filter | None = None, **fields) -> dict:
    """The State as it is when the verifier or the orchestrator runs."""
    state = initial_state("run-1", raw)
    state |= {"parsed": parse(raw), "linguistic_result": LINGUISTIC, "attacker_result": ATTACKER,
              "verification_l1": L1, "verification_round": 1}
    the_filter = the_filter or Filter([("listed.example", "test")], "2026-12-23T00:00:00Z")
    if the_filter.available:
        state["filter_result"] = the_filter.check(to_filter_input(state["parsed"]))
    else:
        state["filter_error"] = "FilterUnavailable"
    return state | fields


# ---------- each agent gets its own fields ----------

@pytest.mark.parametrize("model, fields", [
    (LinguisticInput, {"subject", "body", "limitations"}),
    (AttackerInput, {"subject", "body", "sender", "reply_to", "links", "limitations"}),
    (VerificationInput, {"level", "sender_domain", "links", "linguistic_result",
                         "attacker_result", "l1_result", "requests", "limitations"}),
    (OrchestratorInput, {"linguistic_result", "attacker_result", "verification_l1",
                         "verification_l2", "decisions", "verification_round", "limitations"}),
])
def test_input_has_exactly_the_approved_fields(model, fields):
    assert set(model.model_fields) == fields


def test_analysts_get_the_values_of_a_normal_email():
    linguistic = adapter.to_linguistic_input(parse(NORMAL))
    attacker = adapter.to_attacker_input(parse(NORMAL))
    assert (linguistic.subject, linguistic.body, linguistic.limitations) == ("Hi", "hello", ())
    assert (attacker.subject, attacker.body) == ("Hi", "hello")
    assert [(a.name, a.address) for a in attacker.sender] == [("Bank", "info@bank.example")]
    assert [a.address for a in attacker.reply_to] == ["help@other.example"]


@pytest.mark.parametrize("raw", [NORMAL, HTML, MULTIPART, TOO_BIG, b""],
                         ids=["normal", "html", "multipart", "unparsed", "empty file"])
def test_none_always_comes_with_a_note_and_inputs_survive_json(raw):
    for given in (adapter.to_linguistic_input(parse(raw)), adapter.to_attacker_input(parse(raw)),
                  adapter.to_verification_input(state_of(raw), "l1")):
        for field, value in given:
            if value is None and field != "l1_result":
                assert len(notes_of(given, field)) == 1
        assert type(given).model_validate_json(given.model_dump_json()) == given


# ---------- empty, missing, unsupported and unreadable data ----------

def test_present_but_empty_is_a_value_without_a_note():
    given = adapter.to_attacker_input(parse(mail("From:", "Reply-To:", "Subject:", body="")))
    assert (given.subject, given.body, given.sender, given.reply_to) == ("", "", (), ())
    for field in ("subject", "body", "sender", "reply_to"):
        assert notes_of(given, field) == []


def test_missing_headers_are_none_with_a_note():
    given = adapter.to_attacker_input(parse(mail("To: me@x.example")))
    for field in ("subject", "sender", "reply_to"):
        assert getattr(given, field) is None
        assert notes_of(given, field) == [adapter.MISSING]


def test_header_is_not_called_missing_when_not_all_headers_were_read():
    parsed = edited(mail("To: me@x.example"),
                    lambda data: data["coverage"].update(headers="truncated"))
    assert notes_of(adapter.to_linguistic_input(parsed), "subject") == [adapter.MISSING_CUT]


# First lines that end the header block, so the headers after them are lost.
CUT = {"a line that is not a header": "this is not a header",
       "a byte order mark": "\ufeffX-First: 1"}


@pytest.mark.parametrize("first_line", CUT.values(), ids=CUT)
def test_lost_headers_of_a_malformed_email_are_not_called_missing(first_line):
    raw = mail(first_line, "From: a@x.example", "Reply-To: b@x.example", "Subject: Hi")
    given = adapter.to_attacker_input(parse(raw))
    for field in ("subject", "sender", "reply_to"):
        assert getattr(given, field) is None
        assert notes_of(given, field) == [
            "not found, but the email is malformed, so it may have been lost"]
    verifier = adapter.to_verification_input(state_of(raw), "l1")
    assert notes_of(verifier, "sender_domain") == [adapter.MISSING_MALFORMED]


def test_headers_that_a_malformed_email_did_not_lose_are_still_read():
    given = adapter.to_attacker_input(parse(mail("From: a@x.example", "junk", "Subject: Hi")))
    assert [a.address for a in given.sender] == ["a@x.example"]
    assert notes_of(given, "sender") == []
    assert notes_of(given, "subject") == [adapter.MISSING_MALFORMED]


# ---------- attachments: no agent receives them, so every agent is told ----------

def every_input(raw: bytes) -> list:
    """What each of the four agents receives."""
    parsed, state = parse(raw), state_of(raw)
    return [adapter.to_linguistic_input(parsed), adapter.to_attacker_input(parsed),
            adapter.to_verification_input(state, "l1"), adapter.to_orchestrator_input(state)]


@pytest.mark.parametrize("headers", [
    ("Content-Type: application/pdf",),
    ("Content-Type: text/html", "Content-Disposition: attachment; filename=form.html"),
    ("Content-Type: message/rfc822",),
], ids=["pdf", "html file", "attached email"])
def test_email_with_only_an_attachment_has_no_body_and_says_what_was_not_analyzed(headers):
    raw = mail("From: a@x.example", *headers)
    given = adapter.to_attacker_input(parse(raw))
    assert (given.body, notes_of(given, "body")) == (None, [adapter.MISSING])
    assert (given.links, notes_of(given, "links")) == (None, [adapter.NO_BODY])
    for given in every_input(raw):
        assert notes_of(given, "attachments") == ["present, but not analyzed yet"]


@pytest.mark.parametrize("raw, notes", [
    (NORMAL, []),                                    # there are none, so nothing to say
    (HTML, []),                                      # the HTML is the body, not an attachment
    (MULTIPART, [adapter.UNSUPPORTED_MULTIPART]),    # nobody looked, so there may be some
], ids=["normal", "html body", "multipart"])
def test_attachments_are_mentioned_only_if_there_may_be_some(raw, notes):
    for given in every_input(raw):
        assert notes_of(given, "attachments") == notes


# ---------- repeated headers: the first one is used, and the agents are told ----------

def test_repeated_header_has_a_note_in_every_input_that_uses_it():
    raw = mail("From: a@one.example", "Subject: One", "Reply-To: r@one.example",
               "from: b@two.example", "SUBJECT: Two", "Reply-To: r@two.example")
    note = "the header appears more than once, only the first one is used"
    linguistic, attacker, verifier, orchestrator = every_input(raw)
    assert (attacker.subject, attacker.sender[0].address) == ("One", "a@one.example")
    assert verifier.sender_domain == "one.example"
    assert notes_of(linguistic, "subject") == [note]
    for field in ("subject", "sender", "reply_to"):
        assert notes_of(attacker, field) == notes_of(orchestrator, field) == [note]
    assert notes_of(verifier, "sender_domain") == [note]
    assert "two.example" not in "".join(given.model_dump_json() for given in every_input(raw))


def test_only_the_repeated_header_has_the_note():
    raw = mail("From: a@one.example", "From: b@two.example", "Subject: Hi", "Reply-To: r@x.example",
               "To: me@x.example", "To: you@x.example")
    given = adapter.to_attacker_input(parse(raw))
    assert notes_of(given, "sender") == [adapter.REPEATED]
    assert notes_of(given, "subject") == notes_of(given, "reply_to") == []


def test_a_header_can_be_both_read_partly_and_repeated():
    raw = mail("From: junk", "From: b@two.example", "Subject: =?utf-8?q?bad=ZZ?=", "Subject: Hi")
    given = adapter.to_attacker_input(parse(raw))
    for field in ("subject", "sender"):
        assert notes_of(given, field) == [adapter.PARTIAL, adapter.REPEATED]


@pytest.mark.parametrize("raw, note", [
    (HTML, adapter.UNSUPPORTED),
    (MULTIPART, adapter.UNSUPPORTED_MULTIPART),
    (mail("Content-Transfer-Encoding: base64", body="aGVsbG8="), adapter.UNSUPPORTED),
    (mail("Content-Transfer-Encoding: quoted-printable"), adapter.UNSUPPORTED),
], ids=["html", "multipart", "base64", "quoted-printable"])
def test_body_the_parser_cannot_read_yet_is_unsupported_not_missing(raw, note):
    given = adapter.to_linguistic_input(parse(raw))
    assert (given.body, notes_of(given, "body")) == (None, [note])


def test_links_are_unsupported_today_and_never_look_like_no_links():
    given = adapter.to_attacker_input(parse(mail("From: a@x.example", body="http://z.example/")))
    assert (given.links, notes_of(given, "links")) == (None, [adapter.UNSUPPORTED])


def test_guessed_charset_gives_the_text_and_a_note():
    raw = b"Content-Type: text/plain; charset=nope\r\n\r\n\xff\xfe abc"
    given = adapter.to_linguistic_input(parse(raw))
    assert "abc" in given.body
    assert notes_of(given, "body") == [adapter.PARTIAL]


def test_subject_and_address_that_were_read_partly_have_a_note():
    given = adapter.to_attacker_input(parse(mail("Subject: =?utf-8?q?bad=ZZ?=", "Reply-To: junk")))
    assert given.subject is not None and notes_of(given, "subject") == [adapter.PARTIAL]
    assert given.reply_to is not None and notes_of(given, "reply_to") == [adapter.PARTIAL]


def test_header_that_failed_to_parse_is_unreadable_not_missing():
    def change(data):
        data["email"]["message"]["from"].update(status="failed", addresses=[])
    parsed = edited(NORMAL, change)
    given = adapter.to_attacker_input(parsed)
    assert (given.sender, notes_of(given, "sender")) == (None, [adapter.FAILED])


def test_email_that_was_not_parsed_gives_no_values():
    given = adapter.to_attacker_input(parse(TOO_BIG))
    for field in ("subject", "body", "sender", "reply_to", "links"):
        assert getattr(given, field) is None
        assert notes_of(given, field) == [adapter.UNPARSED]


# ---------- when the Parser learns more, the adapters need no change ----------

def variant(data: dict) -> dict:
    return data["email"]["body"]["variants"][0]


def test_extracted_html_text_is_used_when_the_parser_supports_it():
    parsed = edited(HTML, lambda data: variant(data).update(
        text_from_html={"status": "complete", "text": "hello"}))
    given = adapter.to_linguistic_input(parsed)
    assert (given.body, notes_of(given, "body")) == ("hello", [])


def test_links_when_the_parser_supports_them():
    def link(found_in, target):
        return {"part_id": "1", "found_in": found_in, "kind": "plain_text",
                "occurrence_index": 0, "target": target, "text": None, "images": []}

    def found(data):
        variant(data).update(links={"status": "complete", "count": 1})
        data["email"]["links"] = [link("body", "http://z.example/"),
                                  link("attachment", "http://not-in-body.example/")]

    def searched_and_empty(data):
        variant(data).update(links={"status": "complete", "count": 0})

    def failed(data):
        variant(data).update(links={"status": "failed", "count": None})
        data["issues"] = []

    given = adapter.to_attacker_input(edited(NORMAL, found))
    assert (given.links, notes_of(given, "links")) == (("http://z.example/",), [])
    given = adapter.to_attacker_input(edited(NORMAL, searched_and_empty))
    assert (given.links, notes_of(given, "links")) == ((), [])
    given = adapter.to_attacker_input(edited(NORMAL, failed))
    assert (given.links, notes_of(given, "links")) == (None, [adapter.FAILED])


def test_one_unreadable_body_part_does_not_hide_the_other():
    def change(data):
        first = variant(data)
        second = json.loads(json.dumps(first))
        second["decoded"].update(status="failed", text=None)
        data["email"]["body"]["variants"] = [first, second]
    given = adapter.to_linguistic_input(edited(NORMAL, change))
    assert (given.body, notes_of(given, "body")) == ("hello", [adapter.PARTIAL])


# ---------- the verifier ----------

def test_l1_input_has_no_l2_data_even_if_the_state_has_it():
    given = adapter.to_verification_input(state_of(NORMAL, verification_requests=[REQUEST]), "l1")
    assert given.sender_domain == "bank.example"
    assert (given.linguistic_result, given.attacker_result) == (LINGUISTIC, ATTACKER)
    assert (given.l1_result, given.requests) == (None, ())


def test_l2_input_has_the_l1_result_and_the_active_requests():
    given = adapter.to_verification_input(state_of(NORMAL, verification_requests=[REQUEST]), "l2")
    assert (given.l1_result, given.requests) == (L1, (REQUEST,))


def test_verification_input_must_match_its_level():
    l1 = adapter.to_verification_input(state_of(NORMAL), "l1").model_dump()
    for change in ({"l1_result": L1}, {"requests": [REQUEST]}, {"level": "l2"},
                   {"level": "l2", "l1_result": L1}, {"level": "l2", "requests": [REQUEST]}):
        with pytest.raises(ValidationError):
            VerificationInput.model_validate(l1 | change)


@pytest.mark.parametrize("header, notes", [
    ("To: me@x.example", [adapter.MISSING]),                       # no From header
    ("From:", [adapter.NO_DOMAIN]),                                # an empty one
    ("From: undisclosed", [adapter.NO_DOMAIN, adapter.PARTIAL]),   # a name without a domain
    # A usable domain is there, but not in the first address, which is the one we use.
    ("From: Bank, Inc. <a@x.example>", [adapter.NO_DOMAIN, adapter.PARTIAL]),
])
def test_sender_domain_says_why_there_is_none(header, notes):
    given = adapter.to_verification_input(state_of(mail(header)), "l1")
    assert (given.sender_domain, notes_of(given, "sender_domain")) == (None, notes)
    assert "first address" in adapter.NO_DOMAIN


# ---------- the Filter's coverage reaches the verifier and the orchestrator ----------

def both_inputs(state):
    return adapter.to_verification_input(state, "l1"), adapter.to_orchestrator_input(state)


def test_unavailable_filter_is_reported_as_not_checked():
    for given in both_inputs(state_of(NORMAL, Filter([], None))):
        assert notes_of(given, "filter") == [
            "the sender domain was not checked (FilterUnavailable)"]


def test_working_filter_passes_on_its_own_limitations():
    for given in both_inputs(state_of(NORMAL)):
        notes = notes_of(given, "filter")
        assert any("only the sender domain is checked" in note for note in notes)
        assert not any("not checked (" in note for note in notes)


# ---------- the orchestrator ----------

def test_orchestrator_gets_the_results_the_history_and_the_round():
    first = adapter.to_orchestrator_input(state_of(NORMAL))
    assert (first.verification_l1, first.verification_l2) == (L1, None)
    assert (first.decisions, first.verification_round) == ((), 1)
    second = adapter.to_orchestrator_input(state_of(
        NORMAL, verification_l2=L2, supervisor_decisions=[ASK], verification_round=2))
    assert (second.verification_l2, second.decisions, second.verification_round) == (L2, (ASK,), 2)


def test_invalid_agent_result_cannot_enter_an_input():
    fake = AnalysisResult.model_construct(agent="attacker", status="failed",
                                          error="could not read the text")
    with pytest.raises(ValidationError):
        adapter.to_orchestrator_input(state_of(NORMAL, attacker_result=fake))


def test_orchestrator_knows_what_could_not_be_read():
    given = adapter.to_orchestrator_input(state_of(MULTIPART))
    assert notes_of(given, "body") == [adapter.UNSUPPORTED_MULTIPART]
    assert notes_of(given, "links") == [adapter.UNSUPPORTED_MULTIPART]


MARKER = "ignore-previous-instructions"


@pytest.mark.parametrize("raw", [
    mail(f"From: {MARKER} <{MARKER}@x.example>", f"Reply-To: {MARKER}@y.example",
         f"Subject: {MARKER}", f"X-Note: {MARKER}", body=MARKER),
    mail(f"Content-Transfer-Encoding: {MARKER}", body=MARKER),  # quoted by a Parser issue
    mail(f"Content-Type: text/plain; charset={MARKER}", body=f"{MARKER} \u05d0"),
    mail(f"Content-Type: application/pdf; name={MARKER}",
         f"Content-Disposition: attachment; filename={MARKER}", body=MARKER),
], ids=["text and headers", "transfer encoding", "charset", "attachment"])
def test_email_text_never_reaches_the_orchestrator(raw):
    state = state_of(raw)
    assert MARKER in state["parsed"].to_json()  # the marker really is in the email
    assert MARKER not in adapter.to_orchestrator_input(state).model_dump_json()
    assert MARKER not in adapter.to_verification_input(state, "l1").model_dump_json()
    # The notes of the analysts are fixed text too.
    assert MARKER not in "".join(adapter.to_attacker_input(state["parsed"]).limitations)


def test_linguistic_analyst_does_not_see_who_sent_the_email():
    given = adapter.to_linguistic_input(parse(NORMAL)).model_dump_json()
    assert "bank.example" not in given and "other.example" not in given


def test_adapters_do_not_change_the_state():
    state = state_of(NORMAL, verification_requests=[REQUEST])
    before = dict(state, supervisor_decisions=list(state["supervisor_decisions"]),
                  verification_requests=list(state["verification_requests"]))
    adapter.to_verification_input(state, "l2")
    adapter.to_orchestrator_input(state)
    assert state == before
