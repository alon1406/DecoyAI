"""What agents and the pipeline return. The rules are in architecture.md, sections 4 and 7.

An invalid object cannot be created: Pydantic raises ValidationError.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


class Contract(BaseModel):
    """Base of every contract: unknown fields are rejected, objects cannot be changed.

    Lists are declared as tuples, so their content cannot be changed either.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        revalidate_instances="always",  # also re-check objects built without validation
        hide_input_in_errors=True,  # an error message must never quote email text
    )


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# An exception class name such as "KeyError". Free text does not fit the pattern,
# so an exception message (which may quote the email) cannot be stored here.
ErrorName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$", max_length=100)]

RunStatus = Literal["ok", "not_implemented", "failed", "timeout"]
Level = Literal["l1", "l2"]
Verdict = Literal["phishing", "legitimate", "suspicious"]
Uncertainty = Literal["insufficient_evidence", "conflicting_evidence"]


# --- Results of the agents ---

class AgentResult(Contract):
    """What the results of all agents have in common."""

    status: RunStatus
    error: ErrorName | None = None  # why the call failed

    @model_validator(mode="after")
    def _error_matches_status(self) -> Self:
        if (self.error is not None) != (self.status in ("failed", "timeout")):
            raise ValueError("error is required for failed and timeout, and only for them")
        return self


class AnalysisResult(AgentResult):
    """Output of one analyst. It raises suspicions and never classifies."""

    agent: Literal["linguistic", "attacker"]
    suspicions: tuple[Text, ...] = ()
    limitations: tuple[Text, ...] = ()


class VerificationRequest(Contract):
    """One focused question the Orchestrator asks the verifier."""

    question: Text


class VerificationResult(AgentResult):
    """Output of one verification. "skipped" means the verifier was not called."""

    level: Level
    status: RunStatus | Literal["skipped"]
    findings: tuple[Text, ...] = ()
    limitations: tuple[Text, ...] = ()


class SupervisorDecision(AgentResult):
    """One decision of the Orchestrator: finish, or ask for more verification."""

    action: Literal["finish", "request_verification"]
    requests: tuple[VerificationRequest, ...] = ()
    verdict: Verdict | None = None
    uncertainty: Uncertainty | None = None
    explanation: str = ""

    @model_validator(mode="after")
    def _is_consistent(self) -> Self:
        if self.status != "ok":
            if self.action != "finish" or self.verdict or self.requests or self.uncertainty:
                raise ValueError("without status ok, a decision can only finish with no verdict")
        elif self.action == "request_verification":
            if not self.requests or self.verdict or self.uncertainty:
                raise ValueError("a verification request needs a question and has no verdict")
        else:
            if self.verdict is None or self.requests:
                raise ValueError("a finished decision needs a verdict and has no requests")
            if (self.verdict == "suspicious") != (self.uncertainty is not None):
                raise ValueError("uncertainty is required for suspicious, and only for it")
        return self


# --- The final result ---

class Failure(Contract):
    """A technical failure: where it happened and the exception class name."""

    component: Literal["parser", "filter", "linguistic", "attacker", "verification_l1",
                       "orchestrator", "verification_l2", "finalize", "pipeline"]
    error: ErrorName


Reason = Literal["parse_failed", "filter_match", "analysis_unavailable", "agents_not_implemented",
                 "orchestrator_failed", "orchestrator_decision", "insufficient_evidence",
                 "conflicting_evidence", "no_valid_decision", "pipeline_error"]

# Every reason not listed here means "suspicious", so a failure that prevents a
# decision can never be reported as "legitimate". A partial failure is different: if
# the Orchestrator still decided, the reason is "orchestrator_decision", its verdict
# stands, and the failure is only listed in `failures`.
_VERDICTS_OF_REASON = {
    "filter_match": ("phishing",),
    "agents_not_implemented": ("pending",),
    "orchestrator_decision": ("phishing", "legitimate"),
}


class FinalResult(Contract):
    """The internal result of one email. The user sees only UserOutput."""

    email_id: Text
    verdict: Verdict | Literal["pending"]  # "pending" is for development only
    explanation: Text
    decided_by: Literal["parser", "filter", "orchestrator", "pipeline"]
    reason: Reason
    limitations: tuple[Text, ...] = ()
    failures: tuple[Failure, ...] = ()

    @model_validator(mode="after")
    def _verdict_matches_reason(self) -> Self:
        if self.verdict not in _VERDICTS_OF_REASON.get(self.reason, ("suspicious",)):
            raise ValueError("this reason does not allow this verdict")
        return self


class EmailRun(Contract):
    """One finished run: the internal result and how long it took."""

    final: FinalResult
    duration_seconds: float = Field(ge=0)


class UserOutput(Contract):
    """Everything the user sees, and nothing more."""

    verdict: Verdict | Literal["pending"]
    explanation: Text


def to_user_output(final: FinalResult) -> UserOutput:
    return UserOutput(verdict=final.verdict, explanation=final.explanation)
