"""
Input limits (A7): uploads, row counts and request field lengths are
bounded, and parser internals never reach the client.
"""

import io
import logging

import pandas as pd
import pytest

from app.core.config import settings
from app.models.schemas import MAX_CAMPAIGN_NAME_LENGTH, MAX_TEMPLATE_LENGTH


def _csv(rows: int) -> bytes:
    lines = ["name,number"] + [f"Person {i},+1415555{i:04d}" for i in range(rows)]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _xlsx(rows: int) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(
        {"name": [f"Person {i}" for i in range(rows)], "number": ["+14155552671"] * rows}
    ).to_excel(buffer, index=False, engine="openpyxl")
    return buffer.getvalue()


def _upload(client, filename: str, content: bytes):
    return client.post(
        "/api/upload", files={"file": (filename, content, "application/octet-stream")}
    )


# --- File size -----------------------------------------------------------------


def test_upload_over_the_size_limit_is_rejected_with_413(client, monkeypatch):
    content = _csv(5)
    monkeypatch.setattr(settings, "max_upload_bytes", len(content) - 1)

    response = _upload(client, "contacts.csv", content)

    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"
    assert "too large" in response.json()["detail"]


def test_upload_exactly_at_the_size_limit_is_accepted(client, monkeypatch):
    content = _csv(5)
    monkeypatch.setattr(settings, "max_upload_bytes", len(content))

    assert _upload(client, "contacts.csv", content).status_code == 200


def test_size_limit_message_uses_megabytes(client, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_bytes", 2 * 1024 * 1024)

    response = _upload(client, "contacts.csv", b"x" * (2 * 1024 * 1024 + 1))

    assert response.json()["detail"] == "The file is too large. The maximum size is 2 MB."


# --- Row count -----------------------------------------------------------------


@pytest.mark.parametrize(("filename", "build"), [("contacts.csv", _csv), ("contacts.xlsx", _xlsx)])
def test_too_many_contacts_is_rejected(client, monkeypatch, filename, build):
    monkeypatch.setattr(settings, "max_contacts", 3)

    response = _upload(client, filename, build(4))

    assert response.status_code == 400
    assert response.json() == {
        "detail": "The file has more than 3 contacts. Split it into files of up to 3 contacts.",
        "code": "too_many_contacts",
    }


@pytest.mark.parametrize(("filename", "build"), [("contacts.csv", _csv), ("contacts.xlsx", _xlsx)])
def test_contacts_exactly_at_the_limit_are_accepted(client, monkeypatch, filename, build):
    monkeypatch.setattr(settings, "max_contacts", 3)

    response = _upload(client, filename, build(3))

    assert response.status_code == 200
    assert response.json()["total"] == 3


# --- Parser errors are not leaked ------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("contacts.xlsx", b"this is not a zip archive"),
        ("contacts.csv", "name,number\nJos\xe9,+14155552671\n".encode("latin-1")),
    ],
)
def test_unreadable_file_returns_a_generic_message_and_logs_details(
    client, caplog, filename, content
):
    with caplog.at_level(logging.WARNING, logger="app.services.contact_import_service"):
        response = _upload(client, filename, content)

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "unreadable_file"
    assert body["detail"].startswith("Could not read the file.")
    for internal in ("zip", "codec", "byte", "Traceback"):
        assert internal not in body["detail"]
    assert "Could not parse uploaded file" in caplog.text  # details kept server-side


# --- Request field lengths --------------------------------------------------------


def test_template_over_the_length_limit_is_rejected(client):
    too_long = "x" * (MAX_TEMPLATE_LENGTH + 1)

    for path in ("/api/preview", "/api/campaigns"):
        response = client.post(path, json={"session_id": "abc", "template": too_long})
        assert response.status_code == 422, path
        assert response.json()["code"] == "validation_error"
        assert response.json()["detail"][0]["loc"] == ["body", "template"]


def test_template_at_the_length_limit_passes_validation(client):
    response = client.post(
        "/api/preview", json={"session_id": "abc", "template": "x" * MAX_TEMPLATE_LENGTH}
    )

    assert response.json()["code"] == "upload_not_found"  # got past schema validation


def test_campaign_name_over_the_length_limit_is_rejected(client):
    response = client.post(
        "/api/campaigns",
        json={"session_id": "abc", "template": "Hi", "name": "n" * (MAX_CAMPAIGN_NAME_LENGTH + 1)},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]


@pytest.mark.parametrize("session_id", ["", "s" * 65])
def test_upload_id_must_be_a_sensible_length(client, session_id):
    response = client.post("/api/preview", json={"session_id": session_id, "template": "Hi"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "session_id"]


def test_oversized_upload_is_never_read_past_the_limit(monkeypatch):
    from app.api.routes import _read_upload
    from app.core.errors import PayloadTooLargeError

    class RecordingFile(io.BytesIO):
        requested: list[int] = []

        def read(self, size: int | None = -1) -> bytes:
            self.requested.append(-1 if size is None else size)
            return super().read(size)

    class FakeUpload:
        file = RecordingFile(b"x" * 10_000)

    monkeypatch.setattr(settings, "max_upload_bytes", 100)

    with pytest.raises(PayloadTooLargeError):
        _read_upload(FakeUpload())  # type: ignore[arg-type]

    assert FakeUpload.file.requested == [101]  # one bounded read, never "read everything"
