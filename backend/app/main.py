"""
App entrypoint. Wires up middleware and routers only — everything else
lives in api/, services/, models/, core/.

Run with:  uvicorn app.main:app --reload
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.security import CLIENT_HEADER, LocalAccessMiddleware

app = FastAPI(title="BroadcastFlow API", version="0.1.0")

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

app.include_router(router)


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
