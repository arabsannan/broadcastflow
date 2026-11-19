"""
The error contract (C7): every error response is {"detail": ..., "code": ...}.
"""

import logging

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    register_error_handlers,
)
from app.services import campaign_service
from tests.helpers import connected_sender

CSV = "name,number\nAlice,+14155552671\n"


def _upload(client) -> str:
    return client.post("/api/upload", files={"file": ("contacts.csv", CSV, "text/csv")}).json()[
        "session_id"
    ]


@pytest.mark.parametrize(
    ("method", "path", "kwargs", "status", "code", "detail"),
    [
        (
            "post",
            "/api/preview",
            {"json": {"session_id": "missing", "template": "Hi"}},
            404,
            "upload_not_found",
            "Unknown upload. Please upload your contacts again.",
        ),
        (
            "post",
            "/api/campaigns",
            {"json": {"session_id": "missing", "template": "Hi"}},
            404,
            "upload_not_found",
            "Unknown upload. Please upload your contacts again.",
        ),
        (
            "get",
            "/api/campaigns/missing",
            {},
            404,
            "campaign_not_found",
            "Campaign not found.",
        ),
        (
            "post",
            "/api/upload",
            {"files": {"file": ("notes.txt", b"hello", "text/plain")}},
            400,
            "unsupported_file_type",
            "Unsupported file type. Please upload a .csv or .xlsx file.",
        ),
        (
            "post",
            "/api/upload",
            {"files": {"file": ("c.csv", b"name,email\nA,a@b.c\n", "text/csv")}},
            400,
            "missing_columns",
            "Missing required column(s): number",
        ),
        (
            "get",
            "/api/does-not-exist",
            {},
            404,
            "not_found",
            "Not Found",
        ),
    ],
)
def test_error_responses_have_detail_and_code(client, method, path, kwargs, status, code, detail):
    response = getattr(client, method)(path, **kwargs)

    assert response.status_code == status
    assert response.json() == {"detail": detail, "code": code}


def test_schema_validation_errors_keep_field_details_and_add_a_code(client):
    response = client.post("/api/preview", json={})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert {tuple(e["loc"]) for e in body["detail"]} == {
        ("body", "session_id"),
        ("body", "template"),
    }


def test_conflicts_report_campaign_in_progress(client):
    client.post("/api/whatsapp/connect")
    session_id = _upload(client)
    campaign_service.create_campaign(session_id, "Hi {{name}}", connected_sender(), name="Active")

    for path in ("/api/whatsapp/disconnect", "/api/campaigns"):
        payload = (
            {"session_id": session_id, "template": "Hi"} if path.endswith("campaigns") else None
        )
        response = client.post(path, json=payload)
        assert response.status_code == 409, path
        assert response.json()["code"] == "campaign_in_progress", path


def test_unexpected_exceptions_become_a_generic_500(caplog):
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("database password is hunter2")

    client = TestClient(app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="app.core.errors"):
        response = client.get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "detail": "Something went wrong on the server.",
        "code": "internal_error",
    }
    assert "hunter2" not in response.text
    assert "hunter2" in caplog.text  # full details stay in the server log


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (InvalidInputError("x"), 400, "invalid_input"),
        (NotFoundError("x"), 404, "not_found"),
        (ConflictError("x"), 409, "conflict"),
        (NotFoundError("x", code="thing_not_found"), 404, "thing_not_found"),
    ],
)
def test_app_error_defaults(error, status, code):
    assert (error.status_code, error.code, error.message) == (status, code, "x")
