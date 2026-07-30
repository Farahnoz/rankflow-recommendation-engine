from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class BehavioralEvent(BaseModel):
    event_id: str = Field(
        ..., pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    schema_version: str = Field(default="1.0", pattern=r"^\d+\.\d+$")
    event_type: str = Field(..., max_length=64)
    occurred_at: datetime
    received_at: datetime
    user_id: Optional[str] = Field(None, max_length=64)
    anonymous_id: Optional[str] = Field(None, max_length=64)
    session_id: Optional[str] = Field(None, max_length=64)
    item_id: Optional[str] = Field(None, max_length=64)
    source: str = Field(..., max_length=64)
    metadata: dict = Field(default_factory=dict)
    correlation_id: Optional[str] = Field(
        None, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "event_id": "e9b1c8f0-3a5c-4b7d-9e2f-1a2b3c4d5e6f",
                "schema_version": "1.0",
                "event_type": "item_view",
                "occurred_at": "2026-07-29T12:00:00.000Z",
                "received_at": "2026-07-29T12:00:01.000Z",
                "user_id": "usr_2a3b4c5d",
                "session_id": "sess_b4a3c2d1",
                "item_id": "veh_9f8e7d6c",
                "source": "mobile-app",
                "metadata": {"category": "SUV"},
                "correlation_id": "corr_f1e2d3c4",
            }
        }


VALID_EVENT_TYPES = frozenset(
    {
        "item_view",
        "search",
        "favorite",
        "unfavorite",
        "seller_contact",
        "purchase",
        "session_start",
        "session_end",
    }
)
