"""Final decision for an email the Filter stopped (Stage 5).

Fixed English text, no LLM. At most 3 sentences and 60 words.
"""
from dataclasses import dataclass

from decoyai.filter.schemas import FilterResult

# Readable names of the list sources, shown to the user.
SOURCE_NAMES = {
    "phishing_database": "Phishing.Database",
}


@dataclass
class FinalDecision:
    classification: str   # always "Phishing": the Filter never decides "legitimate"
    explanation: str      # at most 3 sentences / 60 words


def decision_from_template(result: FilterResult) -> FinalDecision:
    """Build the final decision. Only for a "phishing" result."""
    if result.decision != "phishing" or not result.matched_domain:
        raise ValueError("a template decision is built only for a phishing result")
    sources = ", ".join(SOURCE_NAMES.get(s, s) for s in result.sources)
    explanation = (
        f"The sender's domain belongs to {result.matched_domain}, "
        f"which is on a list of known phishing domains (source: {sources}). "
        "The email was therefore classified as phishing immediately, without further analysis."
    )
    return FinalDecision(classification="Phishing", explanation=explanation)
