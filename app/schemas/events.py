
from typing import Any
from pydantic import BaseModel, ConfigDict


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    session_id: str
    seq: int
    ts: int
    type: str

    # Preserve additional event-specific fields.
    # Different event types contain different data.
