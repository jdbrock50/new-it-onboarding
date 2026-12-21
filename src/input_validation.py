"""Local input policy for new onboarding records (not identity verification)."""

from datetime import date
import re
import unicodedata


TEXT_LIMIT = 256
PROGRAM_LIST_LIMIT = 2048
MAX_ADDITIONAL_PROGRAMS = 32
EMAIL_LIMIT = 254

# Conventional unquoted, dot-atom mailbox syntax. IDN domain names are
# supported separately; SMTPUTF8 local parts and quoted addresses are not.
_LOCAL_ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
_LOCAL_PART = re.compile(rf"{_LOCAL_ATOM}(?:\.{_LOCAL_ATOM})*")
_DOMAIN_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_UNSAFE_TEXT_CATEGORIES = {"Cc", "Cf", "Cs", "Zl", "Zp"}


def clean_text(
    value: str, *, allow_empty: bool = False, max_length: int = TEXT_LIMIT
) -> str:
    """Trim a single-line field; reject controls and overly long text."""
    if not isinstance(value, str):
        raise ValueError("Enter text.")
    if any(unicodedata.category(char) in _UNSAFE_TEXT_CATEGORIES for char in value):
        raise ValueError("Control, formatting, and multiline characters are not allowed.")
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ValueError("This field is required.")
    if len(cleaned) > max_length:
        raise ValueError(f"Enter no more than {max_length} characters.")
    return cleaned


def validate_email(value: str) -> str:
    """Validate a conventional personal email address without contacting its domain."""
    address = clean_text(value, max_length=EMAIL_LIMIT)
    if address.count("@") != 1:
        raise ValueError("Enter one email address (name@example.org).")
    local, domain = address.split("@")
    if len(local) > 64 or not _LOCAL_PART.fullmatch(local):
        raise ValueError("Enter an email address with a valid unquoted local part.")
    try:
        ascii_domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        raise ValueError("Enter an email address with a valid domain.") from None
    labels = ascii_domain.split(".")
    if (
        len(labels) < 2
        or len(local) + 1 + len(ascii_domain) > EMAIL_LIMIT
        or not all(_DOMAIN_LABEL.fullmatch(label) for label in labels)
    ):
        raise ValueError("Enter an email address with a valid domain.")
    return address


def parse_start_date(value: str) -> date:
    """Require the displayed YYYY-MM-DD calendar date format."""
    cleaned = clean_text(value, max_length=10)
    parsed = date.fromisoformat(cleaned)
    if parsed.isoformat() != cleaned:
        raise ValueError("Use YYYY-MM-DD.")
    return parsed


def validate_programs(programs: list[str]) -> None:
    """Validate the bounded list without changing existing program labels."""
    if not isinstance(programs, list) or len(programs) > MAX_ADDITIONAL_PROGRAMS:
        raise ValueError(
            f"Enter no more than {MAX_ADDITIONAL_PROGRAMS} additional programs."
        )
    for program in programs:
        clean_text(program)


def parse_additional_programs(value: str) -> list[str]:
    """Parse comma-separated optional program labels."""
    cleaned = clean_text(value, allow_empty=True, max_length=PROGRAM_LIST_LIMIT)
    programs = [item.strip() for item in cleaned.split(",") if item.strip()]
    validate_programs(programs)
    return programs
