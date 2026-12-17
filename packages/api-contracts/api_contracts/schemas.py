"""Typed OpenAPI 3.1.0 Request & Response Schemas for all 65 Blueprint v1.6 operations (ARC-19)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from entitlement_contracts.models import FeatureGrant, PolicyDecision
from health_contracts.observation import CanonicalObservation


# ---------------------------------------------------------------------------
# Request Body Contracts
# ---------------------------------------------------------------------------


class ConsentWriteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: str = Field(min_length=1)
    scopes: list[str] = Field(default_factory=list)
    policy_version: str = Field(default="v1.6-synthetic", min_length=1)
    granted: bool = True


class PrivacyRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: str = Field(default="all", min_length=1)


class ObservationBatchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: list[CanonicalObservation]


class FeedbackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    useful: bool
    completed: bool = False


class InsightFeedbackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insight_id: str = ""
    useful: bool = True
    action_status: str = Field(default="acknowledged", min_length=1)


class CompanionMessageBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)


class PreferencesPatchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ui_locale: str | None = Field(default=None, min_length=2)
    conversation_locale: str | None = Field(default=None, min_length=2)


class TravelContextBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_country: str = Field(min_length=2, max_length=2)
    iana_timezone: str = Field(min_length=1)


class QuotaReserveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: str = Field(min_length=1)
    feature_key: str = Field(min_length=1)
    request_id: str = Field(min_length=1)
    units: int = Field(default=1, ge=1)
    quota_limit: int = Field(default=10, ge=0)


class BillingVerifyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="apple", min_length=1)
    environment: str = Field(default="sandbox", min_length=1)
    market_code: str = Field(default="IN", min_length=2, max_length=2)
    storefront_product_id: str = Field(min_length=1)
    transaction_token: str = Field(min_length=1)


class BillingRestoreBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="apple", min_length=1)
    environment: str = Field(default="sandbox", min_length=1)
    transaction_token: str = Field(min_length=1)


class PlanFeatureGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_key: str = Field(min_length=1)
    quota: int | None = Field(default=None, ge=0)


class AdminPlanCreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str = Field(min_length=1)
    expected_latest_revision: int = Field(default=0, ge=0)
    grants: list[PlanFeatureGrantInput] = Field(default_factory=list)
    market_code: str = Field(default="IN", min_length=2, max_length=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    minor_unit_exponent: int = Field(default=2, ge=0, le=4)
    price_minor_units: int = Field(default=0, ge=0)


class AdminPlanPublishBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str | None = None
    expected_latest_revision: int = Field(default=0, ge=0)
    grants: list[PlanFeatureGrantInput] = Field(default_factory=list)
    market_code: str = Field(default="IN", min_length=2, max_length=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    minor_unit_exponent: int = Field(default=2, ge=0, le=4)
    price_minor_units: int = Field(default=0, ge=0)


class ProviderWebhookBody(BaseModel):
    model_config = ConfigDict(extra="allow")

    event_id: str = Field(min_length=1)
    lineage_hash: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    environment: str = Field(default="sandbox", min_length=1)
    next_plan_id: str | None = None


class ClinicalEcgRequestBody(BaseModel):
    """Typed ECG submission payload (fields optional so denied-by-default gate runs first)."""

    model_config = ConfigDict(extra="allow")

    lead: str | None = None
    source_kind: str | None = None
    rate_hz: int | None = Field(default=None, ge=0)
    samples: list[float] = Field(default_factory=list)
    consent_epoch: int | None = None
    excessive_noise: bool = False
    synthetic_irregular_rhythm: bool = False


class ClinicalMedicationRequestBody(BaseModel):
    """Typed medication logging payload (fields optional so denied-by-default gate runs first)."""

    model_config = ConfigDict(extra="allow")

    source: str = "manual"
    confirmed: bool = False
    ingredient_code: str = ""
    dose_as_recorded: str = ""
    schedule_wall_iso: str | None = None
    timezone_iana: str = "Asia/Kolkata"


class ClinicalMonitoringSessionBody(BaseModel):
    """Typed emergency surveillance control payload (fields optional so gate runs first)."""

    model_config = ConfigDict(extra="allow")

    action: str = "arm"
    session_id: str | None = None
    contracted_live_source: bool = False
    recipients: list[str] = Field(default_factory=list)
    lease_seconds: int = Field(default=300, ge=1)
    event_id: str | None = None
    actor: str | None = None


class ConnectionCreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str = Field(default="synthetic-adapter-A", min_length=1)


class SyncJobCreateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: str = Field(default="default-conn", min_length=1)


class FeatureKillBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    killed: bool = True


class CohortPromoteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_generation: int = Field(ge=0)
    artifact_digest: str = Field(min_length=1)


class GlobalKillSwitchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_key: str = Field(min_length=1)
    killed: bool = True
    reason: str = Field(default="operational_safety", min_length=1)


class ModelApprovalBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_digest: str = Field(min_length=1)
    target: str = Field(min_length=1)
    author_id: str = Field(min_length=1)
    reviewer_id: str | None = None


class ApprovalRevokeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="safety_revocation", min_length=1)


class FeaturePolicyDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rollout_pct: int = Field(default=10, ge=0, le=100)
    market_scope: list[str] = Field(default_factory=lambda: ["IN"])
    author_id: str = Field(default="author-1", min_length=1)


class ReleaseRegisterBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: str = Field(min_length=1)
    artifact_digest: str = Field(min_length=1)
    author_id: str = Field(default="release-author", min_length=1)


class LocalePublishBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pack_version: str = Field(default="0.1.0-synthetic", min_length=1)
    content_sha256: str = ""
    author_id: str = Field(default="translator-1", min_length=1)


class MarketDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str = Field(min_length=2, max_length=2)
    default_cell: str = Field(default="cell-in-synthetic", min_length=1)
    author_id: str = Field(default="market-author", min_length=1)


class MarketSuspendBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="regulatory_suspension", min_length=1)


# ---------------------------------------------------------------------------
# Response Contracts
# ---------------------------------------------------------------------------


class ConsentRecordResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str | None = None
    purpose: str | None = None
    scopes: list[str] = Field(default_factory=list)
    revoked: str | None = None
    granted: bool
    epoch: int = Field(ge=0)
    policy_version: str | None = None


class PrivacyJobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    tenant_id: str
    subject_id: str
    job_type: str
    scope: str
    epoch: int = Field(ge=0)
    state: str
    tombstone_recorded: bool
    created_at: str


class PrivacyDeleteResponse(PrivacyJobResponse):
    model_config = ConfigDict(extra="forbid")

    raw_removed: int = Field(ge=0)
    observations_removed: int = Field(ge=0)


class DeviceCapabilitiesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    compatible: bool
    profile_id: str | None = None
    profile_revision: int | None = None
    reason_code: str
    supported_metrics: list[str] = Field(default_factory=list)


class ObservationIngestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted: int = Field(ge=0)
    quarantined: int = Field(ge=0)
    duplicate: int = Field(ge=0)
    retracted: int = Field(ge=0)


class ObservationListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    count: int = Field(ge=0)
    observations: list[CanonicalObservation]


class BaselineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    metric_code: str
    source_epoch: int
    as_of: datetime
    center: float | None = None
    scale: float | None = None
    q10: float | None = None
    q90: float | None = None
    n: int = Field(ge=0)
    recent_n: int = Field(ge=0)
    coverage: float = Field(ge=0.0)
    latest_value: float | None = None
    latest_z: float | None = None
    persistent_deviation: bool
    evidence_ids: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)


class PhimStateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state_version: int = Field(ge=1)
    cutoff: str
    consent_epoch: int = Field(ge=0)
    status: str
    physiological: dict[str, Any]
    contextual: dict[str, Any]
    uncertainty: dict[str, Any]


class DailyInsightResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insight_id: str
    status: str
    title: str
    observations: list[dict[str, Any]]
    possible_explanations: list[dict[str, Any]]
    evidence_ids: list[str]
    claim_ids: list[str]
    limitations: list[str]
    policy_version: str
    model_digest: str


class ForecastTargetResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: str
    status: str
    reason_codes: list[str]
    horizon_start: datetime
    horizon_end: datetime
    point: float | None = None
    lower: float | None = None
    upper: float | None = None
    nominal_coverage: float
    comparator_mae: float | None = None
    model_mae: float | None = None
    model_digest: str
    as_of: datetime


class ForecastBundleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    F01: ForecastTargetResult
    F02: ForecastTargetResult


class ForecastEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    forecast_id: str
    gate_g4_passed: bool
    forecasts: ForecastBundleResponse
    limitations: list[str]


class RankedActionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    title: str
    description: str
    score: float
    reason: str
    version: str


class ActionsTodayResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actions: list[RankedActionItem]


class ActionFeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action_id: str
    updated_personal_weight: float
    recorded_at: str


class InsightFeedbackResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feedback_id: str
    insight_id: str
    useful: bool
    action_status: str
    recorded_at: str


class CompanionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    llm_called: bool
    observations: list[dict[str, Any]] = Field(default_factory=list)
    possible_explanations: list[dict[str, Any]] = Field(default_factory=list)
    action_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    intent: str | None = None
    message: str | None = None
    fallback_reason: str | None = None


class CompanionHistoryClearResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages_purged: int = Field(ge=0)
    cache_entries_invalidated: int = Field(ge=0)


class PlanCatalogItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    revision: int = Field(ge=1)
    status: str
    currency: str
    minor_unit_exponent: int = Field(ge=0)
    price_minor_units: int = Field(ge=0)
    storefront_product_id: str
    grants: list[FeatureGrant]


class PlanCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str
    revision: int = Field(ge=1)
    plans: list[PlanCatalogItem]


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    contract_id: str
    plan_id: str
    revision: int = Field(ge=1)
    status: str
    provider: str | None = None
    paid_through: str | None = None
    lineage_hash: str | None = None
    pending_transition: dict[str, Any] | None = None
    cross_provider_overlap_warning: bool | None = None


class CapabilitiesManifestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1)
    entitlement_revision: int = Field(ge=0)
    features: dict[str, PolicyDecision]


class BillingRestoreResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restored: bool
    reason_code: str | None = None
    contract: SubscriptionResponse | None = None


class LocaleListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locales: list[str]


class LocalizationManifestResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    bcp47_tag: str
    script: str
    direction: str
    pack_version: str
    status: str
    content_sha256: str
    messages: dict[str, str] = Field(default_factory=dict)


class EmergencyResourcesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str
    resources: list[dict[str, Any]]


class FhirIpsBundleResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    resourceType: str
    id: str
    meta: dict[str, Any]
    type: str
    timestamp: str
    entry: list[dict[str, Any]]


class ClinicalWorkstreamResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    reason_code: str | None = None


class ConnectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: str
    provider: str
    status: str
    source_epoch: int = Field(ge=1)


class ConnectionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connections: list[ConnectionResponse]


class ConnectionDisconnectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: str
    status: str


class SyncJobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: str
    status: str
    ingest: ObservationIngestResponse


class RelationshipEdgeItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_a: str
    feature_b: str
    lag_days: int
    n_pairs: int
    effect_slope: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    raw_p_value: float | None = None
    bh_adjusted_p: float | None = None
    status: str
    causal_claim_allowed: bool


class RelationshipsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observational_only: bool
    edges: list[RelationshipEdgeItem]


class InsightEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    insight_id: str
    evidence_ids: list[str]
    claim_ids: list[str]
    observations: list[dict[str, Any]]
    limitations: list[str]
    policy_version: str
    model_digest: str


class MarketCapabilitiesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str
    status: str
    clinical_enabled: bool
    commercial_enabled: bool
    supported_locales: list[str]


class ClinicalKnowledgeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str
    revision: int = Field(ge=1)
    status: str


class WebhookReceiptResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    event_id: str | None = None
    contract: SubscriptionResponse | None = None


class FeatureKillResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    feature_key: str
    killed: bool
    killed_features: list[str]


class CompatibilityProfileItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: str
    revision: int = Field(ge=1)
    vendor: str
    model: str | None = None
    wearable_os: str | None = None
    firmware: str | None = None
    region: str
    capability: str
    status: str


class CompatibilityProfilesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profiles: list[CompatibilityProfileItem]


class CohortPointerResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cohort_id: str
    generation: int = Field(ge=1)
    artifact_digest: str
    previous_digest: str | None = None
    profile_id: str
    profile_revision: int = Field(ge=1)
    state: str


class PlanPublishResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plan_id: str
    revision: int = Field(ge=1)
    status: str


class GlobalKillSwitchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_key: str
    killed: bool
    reason: str
    active_kill_switches: list[str]


class ModelApprovalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str
    model_digest: str
    target: str
    author_id: str
    reviewer_id: str
    status: str
    revoked_by: str | None = None
    revoke_reason: str | None = None


class FeaturePolicyResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_id: str
    feature_key: str
    author_id: str
    reviewer_id: str | None = None
    rollout_pct: int = Field(ge=0, le=100)
    market_scope: list[str]
    previous_policy_id: str | None = None
    status: str
    approved_at: str | None = None
    rolled_back_by: str | None = None


class ReleaseRecordResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release_id: str
    component: str
    artifact_digest: str
    author_id: str
    reviewer_id: str | None = None
    status: str
    approved_at: str | None = None


class LocalePublishResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale_tag: str
    pack_version: str
    content_sha256: str
    author_id: str
    reviewer_id: str
    status: str


class MarketLifecycleResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_code: str
    status: str
    author_id: str | None = None
    reviewer_id: str | None = None
    default_cell: str | None = None
    suspended_by: str | None = None
    suspend_reason: str | None = None
