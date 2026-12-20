"""Dependencies shared by the route modules."""

from typing import Annotated

from fastapi import Depends, Request

from app.core.config import settings
from app.core.rate_limit import SlidingWindowLimiter
from app.senders import MessageSender, get_sender

# The process-wide sender; tests override `get_sender` via app.dependency_overrides.
Sender = Annotated[MessageSender, Depends(get_sender)]

# Public demo only: per visitor, at most this many uploads, and this many
# campaign starts (new, resumed or retried), in any 10 minutes.
RATE_WINDOW_SECONDS = 10 * 60
upload_limiter = SlidingWindowLimiter(limit=20, window_seconds=RATE_WINDOW_SECONDS)
campaign_limiter = SlidingWindowLimiter(limit=10, window_seconds=RATE_WINDOW_SECONDS)


def client_address(request: Request) -> str:
    """The visitor's IP address, used only to key the demo's rate limits.

    On the demo host every connection comes from its proxy, which appends the
    visitor's address as the last `X-Forwarded-For` entry. A visitor can only
    add entries before it, so the last one can't be forged. Never use this for
    access decisions: `LocalAccessMiddleware` deliberately ignores it.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.rsplit(",", 1)[-1].strip()
    return request.client.host if request.client else "unknown"


def limit_uploads(request: Request) -> None:
    if settings.app_mode == "demo":
        upload_limiter.hit(client_address(request))


def limit_campaign_starts(request: Request) -> None:
    if settings.app_mode == "demo":
        campaign_limiter.hit(client_address(request))
