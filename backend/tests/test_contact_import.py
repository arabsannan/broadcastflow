import pytest
import pandas as pd
import io
from app.core.errors import InvalidInputError
from app.services.contact_import_service import parse_contacts_file


@pytest.fixture
def sample_csv_bytes():
    csv_content = (
        "name,number\n"
        "Alice,+14155552671\n"
        "Bob,not-a-phone\n"
        "Carol,+14155552671\n"
    )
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
    assert contacts[1].error == "Country code required"

    # Duplicate valid number
    assert contacts[2].name == "Carol"
    assert contacts[2].phone == "+14155552671"
    assert contacts[2].valid is False
    assert contacts[2].error == "Duplicate phone number"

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


def test_invalid_row_does_not_claim_its_number_for_duplicate_detection():
    """Regression (A5): a nameless row used to 'reserve' its number, so a later
    valid row with the same number was wrongly rejected as a duplicate."""
    csv_content = (
        "name,number\n"
        ",+14155552671\n"
        "Alice,+14155552671\n"
    )

    contacts = parse_contacts_file("contacts.csv", csv_content.encode("utf-8"))

    assert (contacts[0].valid, contacts[0].error) == (False, "Missing name")
    assert (contacts[1].name, contacts[1].valid, contacts[1].error) == ("Alice", True, None)


def test_duplicate_is_reported_against_the_first_valid_row():
    csv_content = (
        "name,number\n"
        "Alice,+14155552671\n"
        ",+14155552671\n"
        "Bob,+14155552671\n"
    )

    contacts = parse_contacts_file("contacts.csv", csv_content.encode("utf-8"))

    assert [(c.valid, c.error) for c in contacts] == [
        (True, None),
        (False, "Duplicate phone number"),
        (False, "Duplicate phone number"),
    ]


def test_parse_contacts_file_flags_missing_name():
    csv_content = (
        "name,number\n"
        ",+14155552671\n"
    )

    contacts = parse_contacts_file(
        "contacts.csv",
        csv_content.encode("utf-8"),
    )

    assert len(contacts) == 1
    assert contacts[0].name == "(unknown)"
    assert contacts[0].phone == "+14155552671"
    assert contacts[0].valid is False
    assert contacts[0].error == "Missing name"


def test_parse_contacts_file_flags_missing_phone():
    csv_content = (
        "name,number\n"
        "Alice,\n"
    )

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
    csv_content = (
        "name,email\n"
        "Alice,alice@example.com\n"
    )

    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file(
            "contacts.csv",
            csv_content.encode("utf-8"),
        )

    assert "number" in str(exc_info.value).lower()


def test_parse_contacts_file_rejects_missing_name_column():
    csv_content = (
        "number,email\n"
        "+14155552671,alice@example.com\n"
    )

    with pytest.raises(InvalidInputError) as exc_info:
        parse_contacts_file(
            "contacts.csv",
            csv_content.encode("utf-8"),
        )

    assert "name" in str(exc_info.value).lower()


def test_parse_contacts_file_rejects_wrong_columns():
    csv_content = (
        "first_name,phone\n"
        "Alice,+14155552671\n"
    )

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