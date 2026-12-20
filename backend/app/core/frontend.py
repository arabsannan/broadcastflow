"""
Serves the built frontend (roadmap F1), so one process runs the whole app.

The React app does its own routing, so a page URL such as `/campaigns/42`
has no file behind it: any path that isn't a file and doesn't look like one
gets `index.html`. The frontend never claims an `/api` path, so the API
answers those exactly as it would without a frontend (an unknown path is
a JSON 404, a wrong method a 405). In development the Vite dev server serves
the frontend instead, and this does nothing until `npm run build` has run.
"""

import logging
from pathlib import Path, PurePath

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.routing import Match, Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from app.core.config import BACKEND_DIR

logger = logging.getLogger(__name__)

# Where `npm run build` puts the frontend. The Docker image uses the same layout.
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"


class SinglePageApp(StaticFiles):
    """Static files with a fallback to `index.html` for the app's own routes."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or PurePath(path).suffix:
                raise  # e.g. a missing script must stay a 404, not become HTML
            return await super().get_response("index.html", scope)


class _FrontendMount(Mount):
    """A mount at `/` that leaves every `/api` path to the API router."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        path = scope.get("path", "")
        if path == "/api" or path.startswith("/api/"):
            return Match.NONE, {}
        return super().matches(scope)


def mount_frontend(app: FastAPI, dist: Path = FRONTEND_DIST) -> bool:
    """Serve `dist` at `/` if it holds a build. Mount after the API router.

    Returns whether the frontend is served.
    """
    if not (dist / "index.html").is_file():
        logger.info("No frontend build at %s; serving the API only", dist)
        return False
    app.router.routes.append(
        _FrontendMount("/", app=SinglePageApp(directory=dist), name="frontend")
    )
    return True
