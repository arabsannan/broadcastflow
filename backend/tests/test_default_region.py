"""C6: an optional default country for numbers written without "+"."""

import io

import pandas as pd
import pytest

from app.core.errors import InvalidInputError
from app.services.contact_import_service import parse_contacts_file
from app.utils.validators import COUNTRY_CODE_REQUIRED, is_supported_region, parse_phone


@pytest.mark.parametrize(
    ("raw", "region", "expected"),
    [
        ("241234567", "GH", "+233241234567"),  # Excel dropped the leading 0
        ("0241234567", "GH", "+233241234567"),  # written locally
        ("024 123 4567", "gh", "+233241234567"),  # region is case-insensitive
        ("233241234567", "GH", "+233241234567"),  # international without +
        ("442083661177", "GH", "+442083661177"),  # another country, without +
        ("+14155552671", "GH", "+14155552671"),  # explicit + always wins
        ("08031234567", "NG", "+2348031234567"),
        ("02083661177", "GB", "+442083661177"),
    ],
)
def test_numbers_are_read_with_the_default_region(raw, region, expected):
    assert parse_phone(raw, region) == (expected, None)


@pytest.mark.parametrize(
    ("raw", "region", "error"),
    [
        ("12", "GH", "Invalid phone number"),
        ("", "GH", "Missing phone number"),
        ("0241234567", None, COUNTRY_CODE_REQUIRED),
        ("241234567", None, COUNTRY_CODE_REQUIRED),
    ],
)
def test_invalid_numbers_still_get_a_helpful_error(raw, region, error):
    assert parse_phone(raw, region) == (None, error)


def test_country_code_hint_mentions_the_default_country():
    assert "default country" in COUNTRY_CODE_REQUIRED


@pytest.mark.parametrize(("code", "ok"), [("GH", True), ("gb", True), ("XX", False), ("", False)])
def test_supported_regions(code, ok):
    assert is_supported_region(code) is ok


def test_excel_number_without_leading_zero_is_accepted_with_region():
    buffer = io.BytesIO()
    pd.DataFrame({"Name": ["Ama"], "Number": [241234567]}).to_excel(buffer, index=False)

    with_region = parse_contacts_file("c.xlsx", buffer.getvalue(), "GH")[0]
    without = parse_contacts_file("c.xlsx", buffer.getvalue())[0]

    assert (with_region.phone, with_region.valid) == ("+233241234567", True)
    assert (without.valid, without.error) == (False, COUNTRY_CODE_REQUIRED)


def test_unknown_region_is_refused():
    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file("c.csv", b"Name,Number\nAma,0241234567\n", "XX")

    assert exc_info.value.code == "invalid_region"


def test_xls_files_get_save_as_instructions():
    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file("old.xls", b"x")

    assert exc_info.value.code == "unsupported_file_type"
    assert ".xlsx" in str(exc_info.value) and "Save As" in str(exc_info.value)


# --- API --------------------------------------------------------------------------


def test_upload_accepts_a_default_region(client):
    response = client.post(
        "/api/upload",
        files={"file": ("c.csv", b"Name,Number\nAma,0241234567\n", "text/csv")},
        data={"default_region": "GH"},
    )

    assert response.status_code == 200
    assert response.json()["contacts"][0]["phone"] == "+233241234567"


@pytest.mark.parametrize(("region", "status"), [("XX", 400), ("GHA", 422), ("G", 422)])
def test_upload_rejects_bad_regions(client, region, status):
    response = client.post(
        "/api/upload",
        files={"file": ("c.csv", b"Name,Number\nAma,0241234567\n", "text/csv")},
        data={"default_region": region},
    )

    assert response.status_code == status
