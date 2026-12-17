"""Canonical event envelope contract (Blueprint v1.6 Ch. 34 & 37)."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventEnvelope(BaseModel):
    """Strict 15-field event envelope matching contracts/event.schema.json."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    schema_version: int = Field(ge=0)
    tenant_ref: str = Field(min_length=1)
    subject_ref: str | None
    aggregate_id: str = Field(min_length=1)
    aggregate_revision: int = Field(ge=0)
    occurred_at: datetime
    available_at: datetime
    trace_id: str = Field(min_length=1)
    causation_id: str | None
    purpose: str = Field(min_length=1)
    consent_epoch: int | None = Field(default=None, ge=0)
    region: str = Field(min_length=1)
    payload_ref: str = Field(min_length=1)

    @field_validator("occurred_at", "available_at")
    @classmethod
    def require_timezone_aware(cls, value: datetime) -> datetime:
        """Ensure timestamps carry explicit timezone offsets."""
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware UTC/ISO-8601")
        return value
