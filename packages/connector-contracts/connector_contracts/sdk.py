"""Wearable connector SDK contract (Blueprint v1.6 Ch. 22, p. 58)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator


class VersionOrigin(StrEnum):
    REPORTED = "reported"
    VERIFIED = "verified"
    UNKNOWN = "unknown"


class ObservedVersion(BaseModel):
    """Observed hardware/OS/firmware metadata; missing fields remain explicitly UNKNOWN."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    value: str | None = None
    origin: VersionOrigin = VersionOrigin.UNKNOWN
    observed_at: datetime

    @model_validator(mode="after")
    def enforce_unknown_invariant(self) -> ObservedVersion:
        """Never allow a fabricated value when origin is UNKNOWN, or missing value when verified."""
        if self.origin == VersionOrigin.UNKNOWN and self.value is not None:
            raise ValueError("UNKNOWN version metadata must keep value=None")
        if self.origin in (VersionOrigin.REPORTED, VersionOrigin.VERIFIED) and not self.value:
            raise ValueError("REPORTED or VERIFIED version metadata requires a non-empty value")
        return self


class DeviceContext(BaseModel):
    """Device acquisition metadata captured at sync time (DCR-02)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1)
    vendor: str = Field(min_length=1)
    model: ObservedVersion
    hardware_revision: ObservedVersion
    wearable_os: ObservedVersion
    firmware: ObservedVersion
    phone_os: ObservedVersion
    app_build: str = Field(min_length=1)
    provider_api: str | None = None


class PinnedSyncRequest(BaseModel):
    """Server-derived pinned sync parameters (never trusts raw vendor tokens)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    consent_epoch: int = Field(ge=0)
    release_digest: str = Field(min_length=1)
    profile_revision: int = Field(ge=1)
    cursor: str | None = None
    as_of: datetime
    request_id: str = Field(min_length=1)
    deadline_ms: int = Field(gt=0, le=30000)


class SyncPage(BaseModel):
    """Canonical connector page emitted by adapters."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    records: list[dict[str, object]]
    next_cursor: str | None = None
    complete: bool
    source_revision: int = Field(ge=0)
    retry_after_seconds: int | None = Field(default=None, ge=0)


class CapabilityReport(BaseModel):
    """Discovered connector capabilities scoped by device context."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1)
    supported_metrics: list[str]
    adapter_version: str = Field(min_length=1)
    connector_digest: str = Field(min_length=1)


@runtime_checkable
class Connector(Protocol):
    """Authoritative connector interface (DCR-01)."""

    def discover(self, ctx: DeviceContext) -> CapabilityReport: ...
    def authorize(self, subject_id: str, scopes: list[str], consent_epoch: int) -> bool: ...
    def sync(self, req: PinnedSyncRequest) -> SyncPage: ...
    def health(self, source_id: str) -> dict[str, str]: ...
    def revoke(self, source_id: str) -> None: ...
