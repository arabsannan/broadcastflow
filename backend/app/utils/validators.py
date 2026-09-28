"""
Small, pure validation helpers.

Nothing here talks to pandas, Selenium, or the filesystem — that keeps
these functions trivial to unit test on their own.
"""

import re
from typing import Optional
import phonenumbers
from phonenumbers import PhoneNumberFormat

REQUIRED_COLUMNS = {"name", "number"}
_EMPTY_PHONE_VALUES = {"", "nan", "n/a", "none"}



def _clean_phone_input(raw: object) -> str:
    """Convert an uploaded phone value to trimmed text."""
    text = str(raw).strip()

    if text.lower() in _EMPTY_PHONE_VALUES:
        return ""

    return text

def normalize_phone(raw: str) -> str:
    """Convert a valid international phone number to canonical E.164 format."""
    is_valid, error = validate_phone(raw)

    if not is_valid:
        raise ValueError(error)

    number = phonenumbers.parse(_clean_phone_input(raw), None)

    return phonenumbers.format_number(
        number,
        PhoneNumberFormat.E164,
    )

def validate_phone(raw: str ) -> tuple[bool, str | None]:
    text = _clean_phone_input(raw)

    if not text:
        return False, "Missing phone number"

    if not text.startswith("+"):
        return False, "Country code required"

    try:
        number = phonenumbers.parse(text, None)
    except phonenumbers.NumberParseException:
        return False, "Invalid phone number format"

    if not phonenumbers.is_valid_number(number):
        return False, "Invalid phone number"

    return True, None


def validate_columns(columns: list[str]) -> Optional[str]:
    """Return an error message if required columns are missing, else None."""
    lower_columns = {c.strip().lower() for c in columns}
    missing = REQUIRED_COLUMNS - lower_columns
    if missing:
        return f"Missing required column(s): {', '.join(sorted(missing))}"
    return None
