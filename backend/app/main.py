"""
App entrypoint. Wires up middleware and routers only — everything else
lives in api/, services/, models/, core/.

Run with:  uvicorn app.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.frontend import mount_frontend
from app.core.headers import SecurityHeadersMiddleware
from app.core.logging import configure_logging, log_startup_configuration
from app.core.security import CLIENT_HEADER, LocalAccessMiddleware
from app.db.connection import close_all_connections, get_connection
from app.services.campaign_service import recover_interrupted_campaigns
from app.services.demo_service import PurgeLoop
from app.services.import_service import delete_expired_imports


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Open and migrate the database now, so a bad DB_PATH or a failed
    # migration stops startup instead of the first request.
    log_startup_configuration(settings)
    get_connection()
    recover_interrupted_campaigns()
    delete_expired_imports()
    purge = PurgeLoop() if settings.app_mode == "demo" else None
    if purge:
        purge.start()
    yield
    if purge:
        purge.stop()
    close_all_connections()


configure_logging(settings.log_level)

app = FastAPI(title="BroadcastFlow API", version="0.1.0", lifespan=lifespan)

register_error_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=False,  # the API uses no cookies or other credentials
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", CLIENT_HEADER],
)
# Added last so it runs first: refuse remote connections, unknown hosts and
# cross-site writes before anything else sees the request.
app.add_middleware(LocalAccessMiddleware)
# Outermost, so every response gets the headers, including rejections.
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(router)
# Last, so API routes always win over the frontend's catch-all.
mount_frontend(app)
