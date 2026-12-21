import io

import pandas as pd
import pytest

from app.core.errors import InvalidInputError
from app.services.contact_import_service import parse_contacts_file
from app.utils.validators import COUNTRY_CODE_REQUIRED


@pytest.fixture
def sample_csv_bytes():
    csv_content = "name,number\nAlice,+14155552671\nBob,not-a-phone\nCarol,+14155552671\n"
    return "contacts.csv", csv_content.encode("utf-8")


def test_parse_contacts_file_validates_and_flags_duplicates(sample_csv_bytes):
    filename, file_bytes = sample_csv_bytes

    contacts = parse_contacts_file(filename, file_bytes)

    assert len(contacts) == 3

    # Valid contact
    assert contacts[0].name == "Alice"
    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is True
    assert contacts[0].error is None

    # Invalid phone
    assert contacts[1].name == "Bob"
    assert contacts[1].phone == "not-a-phone"
    assert contacts[1].valid is False
    assert contacts[1].error == COUNTRY_CODE_REQUIRED

    # Duplicate valid number
    assert contacts[2].name == "Carol"
    assert contacts[2].phone == "+14155552671"
    assert contacts[2].valid is False
    assert contacts[2].error == "Duplicate phone number"


def test_parse_contacts_file_detects_duplicates_after_e164_normalization():
    csv_content = 'name,number\nAlice,"+1 (415) 555-2671"\nBob,+14155552671\n'

    contacts = parse_contacts_file(
        "contacts.csv",
        csv_content.encode("utf-8"),
    )

    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is True

    assert contacts[1].phone == "+14155552671"
    assert contacts[1].valid is False
    assert contacts[1].error == "Duplicate phone number"


def test_invalid_row_does_not_claim_its_number_for_duplicate_detection():
    """Regression (A5): a nameless row used to 'reserve' its number, so a later
    valid row with the same number was wrongly rejected as a duplicate."""
    csv_content = "name,number\n,+14155552671\nAlice,+14155552671\n"

    contacts = parse_contacts_file("contacts.csv", csv_content.encode("utf-8"))

    assert (contacts[0].valid, contacts[0].error) == (False, "Missing name")
    assert (contacts[1].name, contacts[1].valid, contacts[1].error) == ("Alice", True, None)


def test_duplicate_is_reported_against_the_first_valid_row():
    csv_content = "name,number\nAlice,+14155552671\n,+14155552671\nBob,+14155552671\n"

    contacts = parse_contacts_file("contacts.csv", csv_content.encode("utf-8"))

    assert [(c.valid, c.error) for c in contacts] == [
        (True, None),
        (False, "Duplicate phone number"),
        (False, "Duplicate phone number"),
    ]


def test_parse_contacts_file_flags_missing_name():
    csv_content = "name,number\n,+14155552671\n"

    contacts = parse_contacts_file(
        "contacts.csv",
        csv_content.encode("utf-8"),
    )

    assert len(contacts) == 1
    assert contacts[0].name == "(unknown)"
    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is False
    assert contacts[0].error == "Missing name"


def test_row_with_neither_name_nor_number_says_so():
    # e.g. a row that only has a stray value in another column
    csv_content = "name,number,notes\nAlice,+14155552671,\n,,stray\n"

    contacts = parse_contacts_file("contacts.csv", csv_content.encode("utf-8"))

    assert [c.valid for c in contacts] == [True, False]
    assert contacts[1].error == "No name or number"


def test_parse_contacts_file_flags_missing_phone():
    csv_content = "name,number\nAlice,\n"

    contacts = parse_contacts_file(
        "contacts.csv",
        csv_content.encode("utf-8"),
    )

    assert len(contacts) == 1
    assert contacts[0].name == "Alice"
    assert contacts[0].phone == ""
    assert contacts[0].valid is False

    # Adjust this string if your validator uses different wording
    assert contacts[0].error == "Missing phone number"


def test_parse_contacts_file_rejects_missing_number_column():
    csv_content = "name,email\nAlice,alice@example.com\n"

    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file(
            "contacts.csv",
            csv_content.encode("utf-8"),
        )

    assert "number" in str(exc_info.value).lower()


def test_parse_contacts_file_rejects_missing_name_column():
    csv_content = "number,email\n+14155552671,alice@example.com\n"

    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file(
            "contacts.csv",
            csv_content.encode("utf-8"),
        )

    assert "name" in str(exc_info.value).lower()


def test_parse_contacts_file_rejects_wrong_columns():
    csv_content = "first_name,phone\nAlice,+14155552671\n"

    with pytest.raises(InvalidInputError):
        parse_contacts_file(
            "contacts.csv",
            csv_content.encode("utf-8"),
        )


def test_parse_contacts_file_rejects_unsupported_file_type():
    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file(
            "contacts.txt",
            b"name,number\nAlice,+14155552671\n",
        )

    assert "unsupported file type" in str(exc_info.value).lower()


def test_parse_contacts_file_reads_excel():
    df = pd.DataFrame(
        {
            "name": ["Alice"],
            "number": ["+14155552671"],
        }
    )

    buffer = io.BytesIO()

    df.to_excel(
        buffer,
        index=False,
        engine="openpyxl",
    )

    contacts = parse_contacts_file(
        "contacts.xlsx",
        buffer.getvalue(),
    )

    assert len(contacts) == 1
    assert contacts[0].name == "Alice"
    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is True
    assert contacts[0].error is None


def _xlsx(rows: dict[str, list[object]]) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(rows).to_excel(buffer, index=False)
    return buffer.getvalue()


def test_excel_number_cells_without_plus_are_read_as_international():
    """Excel turns a typed `+233...` in a number cell into the integer 233..."""
    file_bytes = _xlsx({"Name": ["Ama", "Kofi"], "Number": [233241234567, 14155552671]})

    contacts = parse_contacts_file("contacts.xlsx", file_bytes)

    assert [(c.phone, c.valid) for c in contacts] == [
        ("+233241234567", True),
        ("+14155552671", True),
    ]


def test_excel_local_numbers_are_still_rejected():
    """Excel also drops the leading 0 of local numbers; those stay invalid."""
    file_bytes = _xlsx({"Name": ["Ama"], "Number": [241234567]})

    contact = parse_contacts_file("contacts.xlsx", file_bytes)[0]

    assert contact.valid is False
    assert contact.error == COUNTRY_CODE_REQUIRED


def test_number_with_and_without_plus_are_duplicates():
    csv = "Name,Number\nAma,+233241234567\nAma again,233241234567\n"

    contacts = parse_contacts_file("contacts.csv", csv.encode("utf-8"))

    assert contacts[0].valid is True
    assert contacts[1].valid is False
    assert contacts[1].error == "Duplicate phone number"
