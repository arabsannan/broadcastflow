"""F1: the backend serves the built frontend, with a fallback for app routes."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import router
from app.core.errors import register_error_handlers
from app.core.frontend import mount_frontend

INDEX = "<!doctype html><title>BroadcastFlow</title>"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    return tmp_path


def _client(dist: Path) -> TestClient:
    """The real API router and error handlers, plus the frontend from `dist`."""
    app = FastAPI()
    register_error_handlers(app)
    app.include_router(router)
    assert mount_frontend(app, dist)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/campaign", "/history", "/campaigns/abc-123"])
def test_app_routes_get_the_index_page(dist, path):
    response = _client(dist).get(path)

    assert response.status_code == 200
    assert response.text == INDEX
    assert response.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize(
    ("path", "body"), [("/assets/app.js", "console.log(1)"), ("/favicon.svg", "<svg/>")]
)
def test_files_are_served_as_themselves(dist, path, body):
    response = _client(dist).get(path)

    assert response.status_code == 200
    assert response.text == body


def test_a_missing_file_is_a_404_not_the_index_page(dist):
    response = _client(dist).get("/assets/missing.js")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_unknown_api_paths_keep_the_json_404(dist, method):
    response = _client(dist).request(method, "/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found", "code": "not_found"}


def test_a_wrong_method_on_an_api_route_is_still_a_405(dist):
    response = _client(dist).post("/api/health")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


def test_api_routes_still_win(dist):
    response = _client(dist).get("/api/health")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")


def test_files_outside_the_build_are_not_served(dist, tmp_path_factory):
    secret = dist.parent / "secret.txt"
    secret.write_text("nope", encoding="utf-8")

    response = _client(dist).get("/../secret.txt")

    assert "nope" not in response.text


def test_without_a_build_only_the_api_is_served(tmp_path):
    app = FastAPI()

    assert mount_frontend(app, tmp_path) is False
    assert TestClient(app).get("/").status_code == 404
