
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr


class EventRequest(BaseModel):
    model_config = ConfigDict(
        extra="allow",
        strict=True
    )

    session_id: StrictStr = Field(min_length=1)
    seq: StrictInt = Field(ge=1)
    ts: StrictInt
    type: StrictStr = Field(min_length=1)
