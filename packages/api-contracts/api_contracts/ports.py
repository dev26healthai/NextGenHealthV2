"""Shared hexagonal Protocol ports separating the seven logical planes (Blueprint v1.6 Ch. 32)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol, runtime_checkable

from connector_contracts.sdk import CapabilityReport, DeviceContext, PinnedSyncRequest, SyncPage
from entitlement_contracts.models import FeatureGrant, PolicyDecision
from event_contracts.envelope import EventEnvelope
from health_contracts.observation import CanonicalObservation


@runtime_checkable
class IdentityPort(Protocol):
    def register_adult_account(
        self,
        *,
        tenant_id: str,
        account_id: str,
        subject_id: str,
        age_years: int,
        billing_customer_id: str | None = None,
    ) -> dict[str, Any]: ...
    def can_access_subject_health(self, tenant_id: str, actor_account_id: str, subject_id: str) -> bool: ...
    def grant_delegated_access(self, tenant_id: str, owner_subject_id: str, delegate_account_id: str) -> None: ...
    def revoke_delegated_access(self, tenant_id: str, owner_subject_id: str, delegate_account_id: str) -> None: ...


@runtime_checkable
class ConsentPort(Protocol):
    def grant_consent(self, tenant_id: str, subject_id: str, purpose: str, scopes: list[str], policy_version: str) -> dict[str, Any]: ...
    def revoke_consent(self, tenant_id: str, subject_id: str, purpose: str | None = None) -> dict[str, Any]: ...
    def is_consented(self, tenant_id: str, subject_id: str, purpose: str) -> tuple[bool, int]: ...
    def current_epoch(self, tenant_id: str, subject_id: str) -> int: ...
    def request_privacy_job(self, tenant_id: str, subject_id: str, job_type: str, scope: str) -> dict[str, Any]: ...
    def get_privacy_job(self, tenant_id: str, job_id: str) -> dict[str, Any] | None: ...


@runtime_checkable
class EventBusPort(Protocol):
    def publish(self, envelope: EventEnvelope, payload: dict[str, Any] | None = None) -> bool: ...
    def consume_next(self, consumer: str) -> tuple[EventEnvelope, dict[str, Any]] | None: ...
    def ack(self, consumer: str, event_id: str) -> None: ...


@runtime_checkable
class DevicePlatformPort(Protocol):
    def discover_and_register(self, ctx: DeviceContext, market_code: str, capability: str) -> dict[str, Any]: ...
    def get_capabilities_manifest(self, subject_id: str, device_id: str) -> dict[str, Any]: ...
    def sync_synthetic_source(self, source_id: str, req: PinnedSyncRequest) -> SyncPage: ...
    def list_connections(self, tenant_id: str, subject_id: str) -> list[dict[str, Any]]: ...
    def create_connection(self, tenant_id: str, subject_id: str, provider: str) -> dict[str, Any]: ...
    def disconnect_connection(self, tenant_id: str, subject_id: str, connection_id: str) -> dict[str, Any]: ...
    def run_sync_job(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        connection_id: str,
        consent_granted: bool,
        consent_epoch: int,
        cutoff: datetime,
    ) -> dict[str, Any]: ...
    def list_compatibility_profiles(self) -> list[dict[str, Any]]: ...
    def promote_cohort(self, cohort_id: str, expected_generation: int, artifact_digest: str) -> dict[str, Any]: ...
    def rollback_cohort(self, cohort_id: str) -> dict[str, Any]: ...


@runtime_checkable
class HealthDataPort(Protocol):
    def ingest_observations(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_granted: bool,
        consent_epoch: int,
        observations: list[CanonicalObservation],
    ) -> dict[str, Any]: ...
    def query_observations(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        metric_code: str | None = None,
        cutoff: datetime | None = None,
    ) -> list[CanonicalObservation]: ...
    def purge_subject(self, tenant_id: str, subject_id: str) -> dict[str, Any]: ...


@runtime_checkable
class IntelligencePort(Protocol):
    def compute_baseline(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        metric_code: str,
        source_epoch: int,
        cutoff: datetime,
    ) -> dict[str, Any]: ...
    def build_phim_state(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_epoch: int,
        source_epochs: dict[str, int],
        cutoff: datetime,
        travel_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]: ...
    def get_latest_state(self, tenant_id: str, subject_id: str) -> dict[str, Any] | None: ...
    def get_today_insight(self, tenant_id: str, subject_id: str, cutoff: datetime) -> dict[str, Any]: ...
    def get_insight_evidence(self, tenant_id: str, subject_id: str, insight_id: str, cutoff: datetime) -> dict[str, Any]: ...
    def get_relationships(self, tenant_id: str, subject_id: str, cutoff: datetime) -> dict[str, Any]: ...
    def get_forecasts(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        cutoff: datetime,
        gate_g4_passed: bool,
    ) -> dict[str, Any]: ...
    def get_forecast_evidence(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        forecast_id: str,
        cutoff: datetime,
        gate_g4_passed: bool,
    ) -> dict[str, Any]: ...
    def record_insight_feedback(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        insight_id: str,
        useful: bool,
        action_status: str,
        cutoff: datetime,
    ) -> dict[str, Any]: ...
    def get_today_actions(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        cutoff: datetime,
        contraindications: set[str] | None = None,
    ) -> list[dict[str, Any]]: ...
    def record_action_feedback(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        action_id: str,
        useful: bool,
        completed: bool,
        cutoff: datetime,
    ) -> dict[str, Any]: ...


@runtime_checkable
class AiGatewayPort(Protocol):
    def ask_companion(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        text: str,
        locale_tag: str,
        consent_epoch: int,
        market_code: str,
        emergency_contact: str,
        cutoff: datetime,
    ) -> dict[str, Any]: ...
    def clear_history(self, tenant_id: str, subject_id: str) -> dict[str, Any]: ...


@runtime_checkable
class ClinicalPort(Protocol):
    def submit_ecg(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]: ...
    def record_medication(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]: ...
    def manage_monitoring_session(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]: ...
    def get_disease_risk(self, tenant_id: str, subject_id: str, target: str, gate_approved: bool) -> dict[str, Any]: ...


@runtime_checkable
class CommercialPort(Protocol):
    def list_plans(self, market_code: str) -> dict[str, Any]: ...
    def get_subscription(self, tenant_id: str, account_id: str) -> dict[str, Any]: ...
    def get_active_grants(self, tenant_id: str, subject_id: str, at_time: datetime) -> list[FeatureGrant]: ...
    def get_known_features(self) -> set[str]: ...
    def verify_purchase(self, tenant_id: str, account_id: str, subject_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    def restore_purchases(self, tenant_id: str, account_id: str, subject_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    def reserve_quota(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        feature_key: str,
        request_id: str,
        units: int,
        quota_limit: int,
    ) -> PolicyDecision: ...
    def create_or_publish_plan(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    def handle_provider_webhook(self, provider: str, payload: dict[str, Any]) -> dict[str, Any]: ...


@runtime_checkable
class InteroperabilityPort(Protocol):
    def export_ips_bundle(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_granted: bool,
        locale_tag: str,
        cutoff: datetime,
    ) -> dict[str, Any]: ...


@runtime_checkable
class TemporalPort(Protocol):
    def resolve_local_day(self, utc_dt: datetime, iana_timezone: str) -> dict[str, Any]: ...
