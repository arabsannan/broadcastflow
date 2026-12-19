"""C5: every spreadsheet column is a merge field."""

import io
import sqlite3

import pandas as pd
import pytest

from app.core.errors import InvalidInputError
from app.db import connection
from app.db.repositories import imports, recipients
from app.models.schemas import Contact
from app.services import campaign_service, import_service, template_service
from app.services.contact_import_service import MAX_EXTRA_COLUMNS, parse_contacts_file
from app.utils.validators import normalize_field_name
from tests.helpers import connected_sender

CSV = (
    "Name,Number,Company Name,City\n"
    "Ama,+233241234567,Acme,Accra\n"
    "Kofi,+233201234567,,Kumasi\n"
    "Bad,12,Nope,Tema\n"
)


def _parse(csv: str) -> list[Contact]:
    return parse_contacts_file("c.csv", csv.encode("utf-8"))


@pytest.mark.parametrize(
    ("header", "field"),
    [
        ("Company", "company"),
        ("Company Name", "company_name"),
        ("  E-mail  ", "e_mail"),
        ("Order #", "order"),
        ("first_name", "first_name"),
        ("Due Date (2026)", "due_date_2026"),
        ("###", ""),
    ],
)
def test_headers_are_normalised(header, field):
    assert normalize_field_name(header) == field


def test_every_other_column_is_kept_per_contact():
    ama, kofi, bad = _parse(CSV)

    assert ama.fields == {"company_name": "Acme", "city": "Accra"}
    assert kofi.fields == {"company_name": "", "city": "Kumasi"}
    assert bad.fields == {"company_name": "Nope", "city": "Tema"}


def test_name_and_number_only_files_have_no_extra_fields():
    (contact,) = _parse("Name,Number\nAma,+233241234567\n")

    assert contact.fields == {}
    assert template_service.available_fields([contact]) == ["name", "phone"]


@pytest.mark.parametrize("filename", ["c.csv", "c.xlsx"])
def test_columns_without_a_header_are_not_merge_fields(filename):
    # A stray value in a column with no heading (pandas calls it "Unnamed: 2")
    # isn't something a template can name, so it must not become {{unnamed_2}}.
    frame = pd.DataFrame(
        [["Ama", "+233241234567", "Accra", "stray"]],
        columns=["Name", "Number", "City", ""],
    )
    if filename.endswith(".csv"):
        data = frame.to_csv(index=False).encode("utf-8")
    else:
        buffer = io.BytesIO()
        frame.to_excel(buffer, index=False)
        data = buffer.getvalue()

    (contact,) = parse_contacts_file(filename, data)

    assert contact.fields == {"city": "Accra"}
    assert template_service.available_fields([contact]) == ["name", "phone", "city"]


def test_a_column_named_like_pandas_placeholder_but_with_text_is_kept():
    (contact,) = _parse("Name,Number,Unnamed column\nAma,+233241234567,x\n")

    assert contact.fields == {"unnamed_column": "x"}


@pytest.mark.parametrize(
    "header",
    ["Name,Number,Phone", "Name,Number,First Name,first_name", "Name,Number,NAME "],
)
def test_columns_that_would_share_a_field_are_refused(header):
    with pytest.raises(InvalidInputError) as exc_info:
        _parse(header + "\n" + "Ama,+233241234567" + ",x" * (header.count(",") - 1) + "\n")

    assert exc_info.value.code == "duplicate_columns"


def test_too_many_columns_are_refused():
    extra = [f"Col{i}" for i in range(MAX_EXTRA_COLUMNS + 1)]
    csv = "Name,Number," + ",".join(extra) + "\nAma,+233241234567" + ",x" * len(extra) + "\n"

    with pytest.raises(InvalidInputError) as exc_info:
        _parse(csv)

    assert exc_info.value.code == "too_many_columns"


def test_rendering_uses_extra_fields_and_keeps_name_and_phone_the_same():
    ama = _parse(CSV)[0]

    assert template_service.render_for("Hi {{name}} from {{ Company_Name }}", ama) == (
        "Hi Ama from Acme"
    )
    # A template that only uses name/phone renders exactly as before C5.
    old = "Hi {{name}} ({{phone}})"
    assert template_service.render_for(old, ama) == template_service.render(
        old, {"name": ama.name, "phone": ama.phone}
    )


def test_missing_value_counts_cover_used_fields_only():
    contacts = [c for c in _parse(CSV) if c.valid]

    assert template_service.missing_value_counts("{{company_name}} {{city}}", contacts) == {
        "company_name": 1
    }
    assert template_service.missing_value_counts("{{name}}", contacts) == {}


def test_fields_are_stored_with_the_import():
    import_id = import_service.save_import("c.csv", _parse(CSV))

    assert import_service.get_import_contacts(import_id)[0].fields == {
        "company_name": "Acme",
        "city": "Accra",
    }


def test_migration_002_upgrades_a_version_1_database_with_data(tmp_path, monkeypatch):
    path = tmp_path / "v1.db"
    db = sqlite3.connect(path, isolation_level=None)
    sql = (connection.MIGRATIONS_DIR / "001_initial.sql").read_text(encoding="utf-8")
    db.executescript(f"BEGIN; {sql} PRAGMA user_version = 1; COMMIT;")
    db.execute("INSERT INTO imports VALUES ('old', 'c.csv', '2026-01-01')")
    db.execute(
        "INSERT INTO import_contacts (import_id, position, name, phone, valid)"
        " VALUES ('old', 0, 'Ama', '+233241234567', 1)"
    )
    db.close()
    monkeypatch.setattr("app.core.config.settings.db_path", path)

    assert imports.get_contacts("old") == [Contact(name="Ama", phone="+233241234567", valid=True)]
    assert connection.schema_version(connection.get_connection()) >= 2


# --- API ---------------------------------------------------------------------------


def _upload(client) -> dict:
    return client.post("/api/upload", files={"file": ("c.csv", CSV, "text/csv")}).json()


def test_upload_lists_every_field_in_column_order(client):
    body = _upload(client)

    assert body["fields"] == ["name", "phone", "company_name", "city"]
    assert body["contacts"][0]["fields"] == {"company_name": "Acme", "city": "Accra"}


def test_preview_fills_extra_fields_and_reports_missing_values(client):
    import_id = _upload(client)["import_id"]

    preview = client.post(
        "/api/preview",
        json={"import_id": import_id, "template": "Hi {{name}} at {{company_name}} {{shoe}}"},
    ).json()

    assert [i["rendered_message"] for i in preview["items"]] == [
        "Hi Ama at Acme {{shoe}}",
        "Hi Kofi at  {{shoe}}",
    ]
    assert preview["unknown_placeholders"] == ["shoe"]
    assert preview["missing_values"] == {"company_name": 1}


def test_campaign_messages_use_extra_fields(client):
    client.post("/api/whatsapp/connect")
    import_id = _upload(client)["import_id"]

    created = client.post(
        "/api/campaigns", json={"import_id": import_id, "template": "{{name}} in {{city}}"}
    ).json()

    messages = [r.message for r in recipients.list_for_campaign(created["id"])]
    assert messages == ["Ama in Accra", "Kofi in Kumasi"]


def test_unknown_field_error_lists_the_files_fields(client):
    client.post("/api/whatsapp/connect")
    import_id = _upload(client)["import_id"]

    response = client.post(
        "/api/campaigns", json={"import_id": import_id, "template": "Hi {{shoe}}"}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Your template uses fields your contacts don't have: {{shoe}}. "
        "Available fields: {{name}}, {{phone}}, {{company_name}}, {{city}}."
    )


def test_create_campaign_service_accepts_extra_fields():
    import_id = import_service.save_import("c.csv", _parse(CSV))

    campaign = campaign_service.create_campaign(import_id, "{{company_name}}", connected_sender())

    assert campaign.total == 2
