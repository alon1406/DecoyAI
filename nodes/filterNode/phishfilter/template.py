"""Final decision for an email the Filter stopped (Stage 5).

Fixed Hebrew text, no LLM. At most 3 sentences and 60 words.
"""
from dataclasses import dataclass

from phishfilter.schemas import FilterResult

# Readable names of the list sources, shown to the user.
SOURCE_NAMES = {
    "phishing_database": "Phishing.Database",
}


@dataclass
class FinalDecision:
    classification: str   # "Phishing" or "Legitimate"
    explanation: str      # at most 3 sentences / 60 words


def decision_from_template(result: FilterResult) -> FinalDecision:
    """Build the final decision. Only for a "phishing" result."""
    if result.decision != "phishing" or not result.matched_domain:
        raise ValueError("a template decision is built only for a phishing result")
    sources = ", ".join(SOURCE_NAMES.get(s, s) for s in result.sources)
    explanation = (
        f"דומיין השולח שייך לדומיין {result.matched_domain}, "
        f"שמופיע ברשימה של דומיינים ידועים של פישינג (מקור: {sources}). "
        "לכן המייל סווג כפישינג מיד, בלי ניתוח נוסף."
    )
    return FinalDecision(classification="Phishing", explanation=explanation)
