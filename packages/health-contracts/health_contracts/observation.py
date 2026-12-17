"""Canonical health observation contract (Blueprint v1.6 Ch. 05, p. 17)."""

from __future__ import annotations

import math
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OriginKind(StrEnum):
    MEASURED = "measured"
    VENDOR_ESTIMATE = "vendor_estimate"
    SELF_REPORT = "self_report"
    CLINICAL = "clinical"
    DERIVED = "derived"


class QualityState(StrEnum):
    VALID = "VALID"
    QUARANTINED = "QUARANTINED"
    SYNTHETIC = "SYNTHETIC"
    RETRACTED = "RETRACTED"


class CanonicalObservation(BaseModel):
    """Canonical observation record preserving provenance, method, epoch, and finite bounds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    subject_id: UUID
    connection_id: UUID
    external_id: str = Field(min_length=1)
    revision: int = Field(ge=0)
    metric_code: str = Field(min_length=1)
    value_number: float | None = None
    value_category: str | None = None
    unit: str = Field(min_length=1)
    method: str = Field(min_length=1)
    origin_kind: OriginKind
    device_model: str | None = None
    firmware: str | None = None
    start_at: datetime
    end_at: datetime
    timezone_iana: str = Field(min_length=1)
    local_day: date
    observed_at: datetime
    received_at: datetime
    available_at: datetime
    quality_state: QualityState
    consent_version: int = Field(ge=0)
    payload_hash: str = Field(min_length=1)
    supersedes_id: UUID | None = None

    @model_validator(mode="after")
    def validate_observation_invariants(self) -> CanonicalObservation:
        """Enforce XOR value fields, finite numerics, and non-inverted intervals."""
        has_num = self.value_number is not None
        has_cat = self.value_category is not None
        if has_num == has_cat:
            raise ValueError("Exactly one of value_number or value_category must be provided")
        if self.value_number is not None and not math.isfinite(self.value_number):
            raise ValueError("value_number must be finite (NaN/Inf prohibited)")
        if self.end_at < self.start_at:
            raise ValueError("end_at must be greater than or equal to start_at")
        for dt_field in (self.start_at, self.end_at, self.observed_at, self.received_at, self.available_at):
            if dt_field.tzinfo is None or dt_field.utcoffset() is None:
                raise ValueError("All observation timestamps must be timezone-aware")
        return self
