import pytest

from app.utils.validators import (
    COUNTRY_CODE_REQUIRED,
    normalize_phone,
    validate_columns,
    validate_phone,
)


@pytest.mark.parametrize(
    ("phone", "expected_e164"),
    [
        ("+1 415 555 2671", "+14155552671"),
        ("+1-415-555-2671", "+14155552671"),
        ("+1 (415) 555-2671", "+14155552671"),
        (" +14155552671 ", "+14155552671"),
        ("+233 24 123 4567", "+233241234567"),
        ("+44 20 8366 1177", "+442083661177"),
        ("+234 803 123 4567", "+2348031234567"),
    ],
)
def test_validate_and_normalize_international_numbers(phone, expected_e164):
    assert validate_phone(phone) == (True, None)
    assert normalize_phone(phone) == expected_e164


@pytest.mark.parametrize("phone", ["", " ", "nan", "N/A", "None"])
def test_validate_phone_rejects_empty_or_non_phone_values(phone):
    assert validate_phone(phone) == (False, "Missing phone number")


@pytest.mark.parametrize(
    ("phone", "expected_e164"),
    [
        # Excel drops the "+" from numbers typed into number cells.
        ("233241234567", "+233241234567"),
        ("14155552671", "+14155552671"),
        ("442083661177", "+442083661177"),
        ("2348031234567", "+2348031234567"),
        ("233 24 123 4567", "+233241234567"),
        ("1 (415) 555-2671", "+14155552671"),
    ],
)
def test_international_numbers_without_plus_are_accepted(phone, expected_e164):
    assert validate_phone(phone) == (True, None)
    assert normalize_phone(phone) == expected_e164


@pytest.mark.parametrize(
    "phone",
    [
        "0241234567",  # local number with trunk 0: ambiguous
        "00233241234567",  # starts with 0
        "555-123-4567",  # 10 digits: too short to be read as international
        "241234567",  # local Ghana number missing its 0; must not become Gabon (+241)
        "2332412345670000",  # 16 digits: longer than E.164 allows
        "233-24-ABC-4567",  # not digits
        "not-a-phone",
    ],
)
def test_validate_phone_requires_international_country_code(phone):
    assert validate_phone(phone) == (False, COUNTRY_CODE_REQUIRED)


@pytest.mark.parametrize(
    ("phone", "error"),
    [
        ("99912345678", "Invalid phone number format"),  # +999 is no country code
        ("23312345678", "Invalid phone number"),  # Ghana, but too few digits
    ],
)
def test_digits_that_are_not_a_real_number_are_still_rejected(phone, error):
    """International length alone isn't enough: the number must be valid."""
    assert validate_phone(phone) == (False, error)


def test_normalize_phone_rejects_invalid_number():
    with pytest.raises(ValueError, match="Invalid phone number"):
        normalize_phone("+2234954")


def test_normalize_phone_rejects_number_without_country_code():
    with pytest.raises(ValueError, match="Country code required"):
        normalize_phone("0241234567")


@pytest.mark.parametrize(
    "columns",
    [
        ["name", "number"],
        ["Name", "Number"],
        [" NAME ", "number ", "email"],
    ],
)
def test_validate_columns_accepts_required_columns_case_insensitively(columns):
    assert validate_columns(columns) is None


@pytest.mark.parametrize(
    ("columns", "expected_error"),
    [
        (["name"], "Missing required column(s): number"),
        (["number", "email"], "Missing required column(s): name"),
        (["first_name", "phone"], "Missing required column(s): name, number"),
        ([], "Missing required column(s): name, number"),
    ],
)
def test_validate_columns_reports_missing_columns(columns, expected_error):
    assert validate_columns(columns) == expected_error
