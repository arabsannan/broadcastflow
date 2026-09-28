import pytest

from app.utils.validators import (
    normalize_phone,
    validate_columns,
    validate_phone,
)
from app.services.contact_import_service import parse_contacts_file

@pytest.mark.parametrize(
    ("phone", "expected_e164"),
    [
        (
            "+1 415 555 2671",
            "+14155552671",
        ),
        (
            "+1-415-555-2671",
            "+14155552671",
        ),
        (
            "+1 (415) 555-2671",
            "+14155552671",
        ),
        (
            " +14155552671 ",
            "+14155552671",
        ),
        (
            "+233 24 123 4567",
            "+233241234567",
        ),
        (
            "+44 20 8366 1177",
            "+442083661177",
        ),
        (
            "+234 803 123 4567",
            "+2348031234567",
        ),
    ],
)
def test_validate_and_normalize_international_numbers(
    phone,
    expected_e164,
):
    assert validate_phone(phone) == (True, None)

    assert normalize_phone(phone) == expected_e164


import pytest

from app.utils.validators import (
    normalize_phone,
    validate_columns,
    validate_phone,
)


@pytest.mark.parametrize(
    ("phone", "expected_e164"),
    [
        (
            "+1 415 555 2671",
            "+14155552671",
        ),
        (
            "+1-415-555-2671",
            "+14155552671",
        ),
        (
            "+1 (415) 555-2671",
            "+14155552671",
        ),
        (
            " +14155552671 ",
            "+14155552671",
        ),
        (
            "+233 24 123 4567",
            "+233241234567",
        ),
        (
            "+44 20 8366 1177",
            "+442083661177",
        ),
        (
            "+234 803 123 4567",
            "+2348031234567",
        ),
    ],
)
def test_validate_and_normalize_international_numbers(
    phone,
    expected_e164,
):
    assert validate_phone(phone) == (True, None)

    assert normalize_phone(phone) == expected_e164


@pytest.mark.parametrize(
    "phone",
    [
        "",
        " ",
        "nan",
        "N/A",
        "None",
    ],
)
def test_validate_phone_rejects_empty_or_non_phone_values(phone):
    assert validate_phone(phone) == (
        False,
        "Missing phone number",
    )

@pytest.mark.parametrize(
    "phone",
    [
        "14155552671",
        "0241234567",
        "555-123-4567",
    ],
)
def test_validate_phone_requires_international_country_code(phone):
    assert validate_phone(phone) == (
        False,
        "Country code required",
    )

@pytest.mark.parametrize(
    "phone",
    [
        "14155552671",
        "0241234567",
        "555-123-4567",
    ],
)

def test_validate_phone_requires_international_country_code(phone):
    assert validate_phone(phone) == (
        False,
        "Country code required",
    )


def test_normalize_phone_rejects_invalid_number():
    with pytest.raises(
        ValueError,
        match="Invalid phone number",
    ):
        normalize_phone("+2234954")

def test_normalize_phone_rejects_number_without_country_code():
    with pytest.raises(
        ValueError,
        match="Country code required",
    ):
        normalize_phone("14155552671")

def test_parse_contacts_file_detects_duplicates_after_e164_normalization():
    csv_content = (
        "name,number\n"
        'Alice,"+1 (415) 555-2671"\n'
        "Bob,+14155552671\n"
    )

    contacts = parse_contacts_file(
        "contacts.csv",
        csv_content.encode("utf-8"),
    )

    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is True

    assert contacts[1].phone == "+14155552671"
    assert contacts[1].valid is False
    assert contacts[1].error == "Duplicate phone number"