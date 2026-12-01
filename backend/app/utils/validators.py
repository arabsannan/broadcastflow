"""
Small, pure validation helpers.

Nothing here talks to pandas, Selenium, or the filesystem — that keeps
these functions trivial to unit test on their own.
"""

import re

import phonenumbers
from phonenumbers import PhoneNumberFormat

REQUIRED_COLUMNS = {"name", "number"}
_NON_WORD = re.compile(r"\W+")
_EMPTY_PHONE_VALUES = {"", "nan", "n/a", "none"}
_FORMATTING_CHARACTERS = re.compile(r"[\s\-.()]")

# A number without "+" is read as international only if it has this many
# digits. Shorter strings are usually local numbers missing their trunk "0",
# which could otherwise match a real number in another country.
MIN_DIGITS_WITHOUT_PLUS = 11
MAX_E164_DIGITS = 15

COUNTRY_CODE_REQUIRED = "Country code required: start the number with + and the country code"


def _clean_phone_input(raw: object) -> str:
    """Convert an uploaded phone value to trimmed text."""
    text = str(raw).strip()

    if text.lower() in _EMPTY_PHONE_VALUES:
        return ""

    return text


def _with_international_prefix(text: str) -> str:
    """Add the "+" that spreadsheets often drop from international numbers.

    Excel stores `+233241234567` typed into a number cell as `233241234567`.
    Digits-only input of international length that doesn't start with a
    trunk "0" gets a "+"; everything else is returned unchanged, so local
    numbers like `0241234567` are still rejected as ambiguous.
    """
    if text.startswith("+"):
        return text
    digits = _FORMATTING_CHARACTERS.sub("", text)
    if (
        digits.isdigit()
        and not digits.startswith("0")
        and MIN_DIGITS_WITHOUT_PLUS <= len(digits) <= MAX_E164_DIGITS
    ):
        return "+" + digits
    return text


def normalize_phone(raw: str) -> str:
    """Convert a valid international phone number to canonical E.164 format."""
    is_valid, error = validate_phone(raw)

    if not is_valid:
        raise ValueError(error)

    number = phonenumbers.parse(_with_international_prefix(_clean_phone_input(raw)), None)

    return phonenumbers.format_number(
        number,
        PhoneNumberFormat.E164,
    )


def validate_phone(raw: str) -> tuple[bool, str | None]:
    text = _clean_phone_input(raw)

    if not text:
        return False, "Missing phone number"

    text = _with_international_prefix(text)
    if not text.startswith("+"):
        return False, COUNTRY_CODE_REQUIRED

    try:
        number = phonenumbers.parse(text, None)
    except phonenumbers.NumberParseException:
        return False, "Invalid phone number format"

    if not phonenumbers.is_valid_number(number):
        return False, "Invalid phone number"

    return True, None


def normalize_field_name(header: str) -> str:
    """A column header as a template field: "Company Name" -> "company_name".

    Lowercase, runs of anything other than letters, digits and "_" become
    "_", and leading/trailing "_" are dropped, so every field works as a
    `{{placeholder}}`.
    """
    return _NON_WORD.sub("_", str(header).strip().lower()).strip("_")


def validate_columns(columns: list[str]) -> str | None:
    """Return an error message if required columns are missing, else None."""
    lower_columns = {c.strip().lower() for c in columns}
    missing = REQUIRED_COLUMNS - lower_columns
    if missing:
        return f"Missing required column(s): {', '.join(sorted(missing))}"
    return None
