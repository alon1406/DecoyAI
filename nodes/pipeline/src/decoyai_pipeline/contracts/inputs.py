"""What each agent receives. An agent sees these fields and nothing else.

A field taken from the email keeps three situations apart:
- present, maybe empty: the value itself, such as "" or ();
- missing from the email: None, with a note in limitations;
- not supported by the Parser yet, or not readable: None, with a note that says so.
"""

from typing import Self

from pydantic import Field, model_validator

from decoyai_pipeline.contracts.results import (
    AnalysisResult,
    Contract,
    Level,
    SupervisorDecision,
    Text,
    VerificationRequest,
    VerificationResult,
)


class EmailAddress(Contract):
    name: str  # the display name, "" if there is none
    address: str


class LinguisticInput(Contract):
    subject: str | None
    body: str | None
    limitations: tuple[Text, ...]


class AttackerInput(Contract):
    subject: str | None
    body: str | None
    sender: tuple[EmailAddress, ...] | None  # the From header
    reply_to: tuple[EmailAddress, ...] | None
    links: tuple[str, ...] | None  # link targets, as written in the email
    limitations: tuple[Text, ...]


class VerificationInput(Contract):
    level: Level
    sender_domain: str | None
    links: tuple[str, ...] | None
    linguistic_result: AnalysisResult
    attacker_result: AnalysisResult
    l1_result: VerificationResult | None = None  # for l2 only
    requests: tuple[VerificationRequest, ...] = ()  # for l2 only
    limitations: tuple[Text, ...]

    @model_validator(mode="after")
    def _matches_level(self) -> Self:
        if self.level == "l1" and (self.l1_result or self.requests):
            raise ValueError("l1 has no earlier result and no requests")
        if self.level == "l2" and not (self.l1_result and self.requests):
            raise ValueError("l2 needs the l1 result and at least one request")
        return self


class OrchestratorInput(Contract):
    """Structured results only. Never the raw email or the parsed email."""

    linguistic_result: AnalysisResult
    attacker_result: AnalysisResult
    verification_l1: VerificationResult
    verification_l2: VerificationResult | None = None
    decisions: tuple[SupervisorDecision, ...] = ()  # earlier decisions, oldest first
    verification_round: int = Field(ge=1, le=2)  # verification attempts so far
    limitations: tuple[Text, ...]
