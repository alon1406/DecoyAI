"""Adapter: Parser output (ParseResult) -> Filter input (ParsedEmail).
The Filter needs only the sender domain; the Parser gives the full
From address. Missing data -> "" (the Filter reports it as a limitation).
No normalizing here: the Filter runs normalize_domain itself.
"""

from decoyai.email_parser import ParseResult
from phishfilter.schemas import ParsedEmail


def sender_domain_of(result: ParseResult) -> str:
    """'security@mail.evil.com' -> 'mail.evil.com'. Anything missing -> ''."""
    if result.email is None:  # parser could not read the mail
        return ""
    from_field = result.email.message.from_
    if from_field is None or not from_field.addresses:  # no From header
        return ""
    address = from_field.addresses[0].address
    _, at, domain = address.rpartition("@")  # split on the LAST '@'
    return domain if at else ""


def to_filter_input(result: ParseResult) -> ParsedEmail:
    return ParsedEmail(sender_domain=sender_domain_of(result))
