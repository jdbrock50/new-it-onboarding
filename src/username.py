"""Shore username generation and normalization."""

import re
import unicodedata

from src.input_validation import clean_text


MAX_USERNAME_LENGTH = 64
RESERVED_USERNAMES = frozenset({"abuse", "postmaster"})


def normalize_name(value: str) -> str:
    """Normalize a name to ASCII alphanumeric username characters.

    Display names are not changed. Accents, spaces, apostrophes and hyphens
    are removed only for username generation.
    """
    cleaned = clean_text(value, allow_empty=True)
    normalized = unicodedata.normalize("NFKD", cleaned)
    ascii_value = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"[^a-zA-Z0-9]", "", ascii_value).lower()


def validate_required_name(value: str, label: str) -> str:
    """Require a name that the existing ASCII naming convention can represent."""
    cleaned = clean_text(value, allow_empty=True)
    normalized = normalize_name(cleaned)
    if not normalized[:1].isalpha():
        raise ValueError(f"{label} requires a username component starting with a Latin letter.")
    return cleaned


def _name_parts(first_name: str, last_name: str) -> tuple[str, str]:
    first = normalize_name(validate_required_name(first_name, "First name"))
    last = normalize_name(validate_required_name(last_name, "Last name"))
    return first, last


def generate_base_username(first_name: str, last_name: str) -> str:
    """Generate the standard Shore username within the primary username limit."""
    first, last = _name_parts(first_name, last_name)
    return f"{first[0]}{last}"[:MAX_USERNAME_LENGTH]


def generate_middle_initial_username(
    first_name: str, middle_name: str, last_name: str
) -> str:
    """Generate a bounded username with an optional usable middle initial."""
    first, last = _name_parts(first_name, last_name)
    middle = normalize_name(middle_name)
    if not middle[:1].isalpha():
        return generate_base_username(first_name, last_name)
    return f"{first[0]}{middle[0]}{last}"[:MAX_USERNAME_LENGTH]


def append_numeric_suffix(base: str, number: int) -> str:
    """Add a positive numeric suffix without exceeding the username limit."""
    if (
        type(number) is not int
        or number < 1
        or number >= 10 ** (MAX_USERNAME_LENGTH - 1)
    ):
        raise ValueError("Username suffix must be a positive, bounded integer.")
    suffix = str(number)
    if not re.fullmatch(r"[a-z0-9]{1,64}", base):
        raise ValueError("Invalid base username.")
    return f"{base[:MAX_USERNAME_LENGTH - len(suffix)]}{suffix}"


def resolve_username(
    first_name: str,
    last_name: str,
    existing_usernames: set[str],
    middle_name: str = "",
) -> str:
    """Select base, middle-initial, or numbered username in that order."""
    existing = {
        username.strip().lower()
        for username in existing_usernames
    } | RESERVED_USERNAMES

    base_username = generate_base_username(first_name, last_name)
    if base_username not in existing:
        return base_username

    if middle_name:
        middle_username = generate_middle_initial_username(
            first_name, middle_name, last_name
        )
        if middle_username not in existing:
            return middle_username

    suffix = 1
    while True:
        numbered_username = append_numeric_suffix(base_username, suffix)
        if numbered_username not in existing:
            return numbered_username
        suffix += 1
