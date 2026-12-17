"""Entitlement, policy evaluation, and RFC 9457 error contracts (Blueprint Ch. 30, 31, 37)."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class FeatureGrant(BaseModel):
    """Explicit feature grant record (never inferred from ordinal tier rank)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    feature_key: str = Field(min_length=1)
    quota: int | None = Field(default=None, ge=0)
    valid_from: datetime
    valid_to: datetime
    revoked: bool = False


class PlanVersion(BaseModel):
    """Immutable versioned commercial plan definition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan_id: str = Field(min_length=1)
    revision: int = Field(ge=1)
    status: str = Field(pattern="^(DRAFT|APPROVED|ACTIVE|RETIRED)$")
    grants: list[FeatureGrant] = Field(default_factory=list)


class PolicyRequest(BaseModel):
    """Deterministic Policy Decision Point (PDP) evaluation request."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_id: str = Field(min_length=1)
    subject_id: str = Field(min_length=1)
    feature_key: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    expected_consent_epoch: int = Field(ge=0)
    actual_consent_epoch: int = Field(ge=0)
    consent_granted: bool = True
    kill_switched: bool = False
    manifest_expired: bool = False
    clinical_module: bool = False
    clinical_gate_approved: bool = False
    device_compatible: bool = True
    market_code: str = Field(min_length=2, max_length=2)
    market_status: str = "DRAFT"
    locale_tag: str = Field(min_length=2)
    locale_approved: bool = False
    entitlement_revision: int = Field(default=1, ge=0)
    policy_revision: int = Field(default=1, ge=1)
    active_grants: list[FeatureGrant] = Field(default_factory=list)
    known_features: set[str] = Field(default_factory=set)
    evaluated_at: datetime


class PolicyDecision(BaseModel):
    """Authoritative PDP decision with monotonic revision metadata."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed: bool
    reason_code: str = Field(min_length=1)
    policy_revision: int = Field(ge=1)
    entitlement_revision: int = Field(ge=0)
    consent_epoch: int = Field(ge=0)
    expires_at: datetime | None = None


class ProblemDetail(BaseModel):
    """RFC 9457-style error envelope with zero raw health data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    request_id: str = Field(min_length=1)
    retryable: bool = False
