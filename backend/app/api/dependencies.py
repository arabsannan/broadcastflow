"""Dependencies shared by the route modules."""

from typing import Annotated

from fastapi import Depends

from app.senders import MessageSender, get_sender

# The process-wide sender; tests override `get_sender` via app.dependency_overrides.
Sender = Annotated[MessageSender, Depends(get_sender)]
