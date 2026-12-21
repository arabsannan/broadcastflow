"""
HTTP layer. Routes stay thin on purpose — they parse the request,
call a service, and shape the response. No business logic lives here,
and no error translation either: services raise `app.core.errors`
exceptions, which `register_error_handlers` turns into responses.
"""

from fastapi import APIRouter

from app.api import campaigns, imports, system, whatsapp

router = APIRouter(prefix="/api")
for module in (imports, whatsapp, campaigns, system):
    router.include_router(module.router)
