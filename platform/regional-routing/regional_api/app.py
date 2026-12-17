"""Hexagonal FastAPI Modular Monolith Gateway (Blueprint v1.6 Ch. 32, 37, 38, 53)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from api_contracts.ports import (
    AiGatewayPort,
    ClinicalPort,
    CommercialPort,
    ConsentPort,
    DevicePlatformPort,
    EventBusPort,
    HealthDataPort,
    IdentityPort,
    IntelligencePort,
    InteroperabilityPort,
)
from api_contracts.schemas import (
    ActionFeedbackResponse,
    ActionsTodayResponse,
    AdminPlanCreateBody,
    AdminPlanPublishBody,
    ApprovalRevokeBody,
    BaselineResponse,
    BillingRestoreBody,
    BillingRestoreResponse,
    BillingVerifyBody,
    CapabilitiesManifestResponse,
    ClinicalEcgRequestBody,
    ClinicalKnowledgeResponse,
    ClinicalMedicationRequestBody,
    ClinicalMonitoringSessionBody,
    ClinicalWorkstreamResponse,
    CohortPointerResponse,
    CohortPromoteBody,
    CompanionHistoryClearResponse,
    CompanionMessageBody,
    CompanionResponse,
    CompatibilityProfilesResponse,
    ConnectionCreateBody,
    ConnectionDisconnectResponse,
    ConnectionListResponse,
    ConnectionResponse,
    ConsentRecordResponse,
    ConsentWriteBody,
    DailyInsightResponse,
    DeviceCapabilitiesResponse,
    EmergencyResourcesResponse,
    FeatureKillBody,
    FeatureKillResponse,
    FeaturePolicyDraftBody,
    FeaturePolicyResponse,
    FeedbackBody,
    FhirIpsBundleResponse,
    ForecastBundleResponse,
    ForecastEvidenceResponse,
    GlobalKillSwitchBody,
    GlobalKillSwitchResponse,
    InsightEvidenceResponse,
    InsightFeedbackBody,
    InsightFeedbackResponse,
    LocaleListResponse,
    LocalePublishBody,
    LocalePublishResponse,
    LocalizationManifestResponse,
    MarketCapabilitiesResponse,
    MarketDraftBody,
    MarketLifecycleResponse,
    MarketSuspendBody,
    ModelApprovalBody,
    ModelApprovalResponse,
    ObservationBatchBody,
    ObservationIngestResponse,
    ObservationListResponse,
    PhimStateResponse,
    PlanCatalogResponse,
    PlanPublishResponse,
    PreferencesPatchBody,
    PrivacyDeleteResponse,
    PrivacyJobResponse,
    PrivacyRequestBody,
    QuotaReserveBody,
    ReleaseRecordResponse,
    ReleaseRegisterBody,
    RelationshipsResponse,
    SubscriptionResponse,
    SyncJobCreateBody,
    SyncJobResponse,
    TravelContextBody,
    WebhookReceiptResponse,
)
from connector_contracts.sdk import DeviceContext
from entitlement_contracts.models import PolicyDecision, PolicyRequest, ProblemDetail
from event_contracts.envelope import EventEnvelope
from gate_registry.dag import GateRegistry, GateStatusResult
from global_context.context import TrustedContext, with_locale_preference, with_travel_context
from health_contracts.observation import CanonicalObservation
from policy_control.service import ReleaseControlPlaneService
from policy_engine.evaluator import PolicyEvaluator
from security_controls.controls import WebhookSignatureVerifier, verify_admin_headers


@dataclass
class RegionalServices:
    repo_root: Path
    gate_registry: GateRegistry
    policy_evaluator: PolicyEvaluator
    identity: IdentityPort
    consent: ConsentPort
    event_bus: EventBusPort
    device_platform: DevicePlatformPort
    health_data: HealthDataPort
    intelligence: IntelligencePort
    ai_gateway: AiGatewayPort
    clinical: ClinicalPort
    commercial: CommercialPort
    interoperability: InteroperabilityPort
    webhook_verifier: WebhookSignatureVerifier = field(default_factory=WebhookSignatureVerifier)
    release_control: ReleaseControlPlaneService = field(default_factory=ReleaseControlPlaneService)


def _problem(status_code: int, code: str, detail: str, request: Request, *, retryable: bool = False) -> JSONResponse:
    req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    err = ProblemDetail(code=code, detail=detail, request_id=req_id, retryable=retryable)
    return JSONResponse(status_code=status_code, content=err.model_dump(), media_type="application/problem+json")


def _auth_context(
    request: Request,
    services: RegionalServices,
    x_actor_tenant_id: str | None,
    x_actor_account_id: str | None,
    x_subject_id: str | None,
) -> tuple[str, str, str] | JSONResponse:
    if not x_actor_tenant_id or not x_actor_account_id or not x_subject_id:
        return _problem(401, "UNAUTHENTICATED", "Actor tenant, account, and subject headers are required.", request)
    if not services.identity.can_access_subject_health(x_actor_tenant_id, x_actor_account_id, x_subject_id):
        return _problem(403, "FORBIDDEN_SUBJECT_ACCESS", "Cross-tenant or non-delegated subject access denied.", request)
    return x_actor_tenant_id, x_actor_account_id, x_subject_id


def create_regional_app(services: RegionalServices) -> FastAPI:
    """Create the complete Blueprint v1.6 synthetic vertical-slice FastAPI app."""
    app = FastAPI(title="Health Intelligence Platform (Synthetic v1.6)", version="0.1.0-synthetic")

    contexts: dict[tuple[str, str], TrustedContext] = {}
    killed_features: set[str] = set()

    def _get_ctx(tenant_id: str, subject_id: str) -> TrustedContext:
        key = (tenant_id, subject_id)
        if key not in contexts:
            contexts[key] = TrustedContext(
                ui_locale="en-IN",
                conversation_locale="en-IN",
                residence_country="IN",
                current_country="IN",
                storefront_country="IN",
                currency="INR",
                jurisdiction="IN",
                data_home_cell="cell-in-synthetic",
                iana_timezone="Asia/Kolkata",
                context_revision=1,
            )
        return contexts[key]

    def _load_market(code: str) -> dict[str, Any]:
        p = services.repo_root / "markets" / code.upper() / "manifest.json"
        if not p.is_file():
            return {"market_code": code, "status": "DRAFT", "emergency_resource": {"contact_number": "TEST-ONLY-UNVERIFIED-EMERGENCY"}}
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/healthz")
    def healthz() -> dict[str, object]:
        return {
            "status": "ok",
            "synthetic_only": True,
            "all_gates_not_passed": True,
            "gate_count": len(services.gate_registry.gate_ids),
        }

    # --- Governance & Policy ---
    @app.get("/internal/gates/{gate_id}", response_model=GateStatusResult)
    def get_gate(gate_id: str, request: Request) -> GateStatusResult | JSONResponse:
        if services.gate_registry.get_gate(gate_id) is None:
            return _problem(404, "GATE_NOT_FOUND", f"Gate '{gate_id}' not found.", request)
        return services.gate_registry.evaluate(gate_id)

    @app.post("/internal/policy/evaluate", response_model=PolicyDecision)
    def evaluate_policy(
        payload: PolicyRequest,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
    ) -> PolicyDecision | JSONResponse:
        if not x_actor_tenant_id:
            return _problem(401, "UNAUTHENTICATED", "Tenant header required.", request)
        if x_actor_tenant_id != payload.tenant_id:
            return _problem(403, "TENANT_MISMATCH", "Cross-tenant policy evaluation denied.", request)
        return services.policy_evaluator.evaluate(payload)

    @app.post("/internal/quota/reserve", response_model=PolicyDecision)
    def reserve_quota(
        body: QuotaReserveBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
    ) -> PolicyDecision | JSONResponse:
        if not x_actor_tenant_id:
            return _problem(401, "UNAUTHENTICATED", "Tenant header required.", request)
        return services.commercial.reserve_quota(
            tenant_id=x_actor_tenant_id,
            subject_id=body.subject_id,
            feature_key=body.feature_key,
            request_id=body.request_id,
            units=body.units,
            quota_limit=body.quota_limit,
        )

    # --- Consent & Privacy ---
    @app.post("/v1/consents", response_model=ConsentRecordResponse)
    def record_consent(
        body: ConsentWriteBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        if body.granted:
            res = services.consent.grant_consent(t_id, s_id, body.purpose, body.scopes, body.policy_version)
            ev_type = "ConsentChanged"
        else:
            res = services.consent.revoke_consent(t_id, s_id, body.purpose)
            ev_type = "ConsentRevoked"
        now = datetime.now(timezone.utc)
        services.event_bus.publish(
            EventEnvelope(
                event_id=str(uuid.uuid4()),
                event_type=ev_type,
                schema_version=1,
                tenant_ref=t_id,
                subject_ref=s_id,
                aggregate_id=f"consent:{s_id}",
                aggregate_revision=int(res["epoch"]),
                occurred_at=now,
                available_at=now,
                trace_id=request.headers.get("x-request-id") or str(uuid.uuid4()),
                causation_id=None,
                purpose=body.purpose,
                consent_epoch=int(res["epoch"]),
                region="ap-south-1-synthetic",
                payload_ref=f"consent://{s_id}/{res['epoch']}",
            )
        )
        return res

    @app.post("/v1/privacy/export", response_model=PrivacyJobResponse)
    def privacy_export(
        body: PrivacyRequestBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.consent.request_privacy_job(t_id, s_id, "EXPORT", body.scope)

    @app.post("/v1/privacy/delete", response_model=PrivacyDeleteResponse)
    def privacy_delete(
        body: PrivacyRequestBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        job = services.consent.request_privacy_job(t_id, s_id, "DELETE", body.scope)
        purge_res = services.health_data.purge_subject(t_id, s_id)
        services.ai_gateway.clear_history(t_id, s_id)
        return {**job, **purge_res}

    @app.get("/v1/jobs/{id}", response_model=PrivacyJobResponse)
    def get_job(
        id: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        if not x_actor_tenant_id:
            return _problem(401, "UNAUTHENTICATED", "Tenant header required.", request)
        job = services.consent.get_privacy_job(x_actor_tenant_id, id)
        if job is None:
            return _problem(404, "JOB_NOT_FOUND", "Privacy job not found.", request)
        return job

    # --- Devices & Ingestion ---
    @app.post("/v1/devices/discover", response_model=DeviceCapabilitiesResponse)
    def discover_device(
        ctx: DeviceContext,
        request: Request,
        capability: str = Query(default="rhr_descriptive"),
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        tc = _get_ctx(t_id, s_id)
        return services.device_platform.discover_and_register(ctx, tc.current_country, capability)

    @app.get("/v1/devices/{id}/capabilities", response_model=DeviceCapabilitiesResponse)
    def device_capabilities(
        id: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        _t_id, _acc, s_id = auth
        return services.device_platform.get_capabilities_manifest(s_id, id)

    @app.post("/v1/observations/batch", response_model=ObservationIngestResponse)
    def ingest_observations_batch(
        body: ObservationBatchBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, epoch = services.consent.is_consented(t_id, s_id, "sync")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit sync consent is required before ingestion.", request)
        return services.health_data.ingest_observations(
            tenant_id=t_id,
            subject_id=s_id,
            consent_granted=consented,
            consent_epoch=epoch,
            observations=body.observations,
        )

    @app.get("/v1/observations", response_model=ObservationListResponse)
    def list_observations(
        request: Request,
        metric: str | None = Query(default=None),
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        obs = services.health_data.query_observations(tenant_id=t_id, subject_id=s_id, metric_code=metric)
        return {"count": len(obs), "observations": [o.model_dump(mode="json") for o in obs]}

    # --- Intelligence, PHIM, Forecasts, Actions & Companion ---
    @app.get("/v1/baselines/{metric}", response_model=BaselineResponse)
    def get_baseline(
        metric: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, _ = services.consent.is_consented(t_id, s_id, "analysis")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit analysis consent required.", request)
        return services.intelligence.compute_baseline(
            tenant_id=t_id,
            subject_id=s_id,
            metric_code=metric,
            source_epoch=1,
            cutoff=datetime.now(timezone.utc),
        )

    @app.get("/v1/state", response_model=PhimStateResponse)
    def get_phim_state(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, epoch = services.consent.is_consented(t_id, s_id, "analysis")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit analysis consent required.", request)
        tc = _get_ctx(t_id, s_id)
        return services.intelligence.build_phim_state(
            tenant_id=t_id,
            subject_id=s_id,
            consent_epoch=epoch,
            source_epochs={"rhr": 1, "sleep_duration": 1},
            cutoff=datetime.now(timezone.utc),
            travel_context={"current_country": tc.current_country, "iana_timezone": tc.iana_timezone},
        )

    @app.get("/v1/insights/today", response_model=DailyInsightResponse)
    def get_today_insight(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, _ = services.consent.is_consented(t_id, s_id, "analysis")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit analysis consent required.", request)
        return services.intelligence.get_today_insight(t_id, s_id, datetime.now(timezone.utc))

    @app.get("/v1/forecasts", response_model=ForecastBundleResponse)
    def get_forecasts(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        g4_ok = services.gate_registry.evaluate("G4").allowed
        return services.intelligence.get_forecasts(
            tenant_id=t_id,
            subject_id=s_id,
            cutoff=datetime.now(timezone.utc),
            gate_g4_passed=g4_ok,
        )

    @app.get("/v1/actions/today", response_model=ActionsTodayResponse)
    def get_actions(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        actions = services.intelligence.get_today_actions(
            t_id, s_id, datetime.now(timezone.utc)
        )
        return {"actions": actions}

    @app.post("/v1/actions/{id}/feedback", response_model=ActionFeedbackResponse)
    def post_action_feedback(
        id: str,
        body: FeedbackBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.intelligence.record_action_feedback(
            tenant_id=t_id,
            subject_id=s_id,
            action_id=id,
            useful=body.useful,
            completed=body.completed,
            cutoff=datetime.now(timezone.utc),
        )

    @app.post("/v1/companion/messages", response_model=CompanionResponse)
    def companion_message(
        body: CompanionMessageBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        tc = _get_ctx(t_id, s_id)
        _, epoch = services.consent.is_consented(t_id, s_id, "companion")
        market = _load_market(tc.current_country)
        emergency_contact = str(market.get("emergency_resource", {}).get("contact_number", "TEST-ONLY-UNVERIFIED-EMERGENCY"))
        return services.ai_gateway.ask_companion(
            tenant_id=t_id,
            subject_id=s_id,
            text=body.text,
            locale_tag=tc.conversation_locale,
            consent_epoch=epoch,
            market_code=tc.current_country,
            emergency_contact=emergency_contact,
            cutoff=datetime.now(timezone.utc),
        )

    @app.delete("/v1/companion/history", response_model=CompanionHistoryClearResponse)
    def delete_companion_history(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.ai_gateway.clear_history(t_id, s_id)

    # --- Commercial ---
    @app.get("/v1/plans", response_model=PlanCatalogResponse)
    def list_plans(market_code: str = Query(default="IN")) -> dict[str, Any]:
        return services.commercial.list_plans(market_code.upper())

    @app.get("/v1/me/subscription", response_model=SubscriptionResponse)
    def my_subscription(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        if not x_actor_tenant_id or not x_actor_account_id:
            return _problem(401, "UNAUTHENTICATED", "Tenant and account headers required.", request)
        return services.commercial.get_subscription(x_actor_tenant_id, x_actor_account_id)

    @app.get("/v1/me/capabilities", response_model=CapabilitiesManifestResponse)
    def my_capabilities(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        now = datetime.now(timezone.utc)
        tc = _get_ctx(t_id, s_id)
        market = _load_market(tc.current_country)
        consented, epoch = services.consent.is_consented(t_id, s_id, "analysis")
        grants = services.commercial.get_active_grants(t_id, s_id, now)
        known = services.commercial.get_known_features()
        decisions: dict[str, dict[str, Any]] = {}
        for fkey in sorted(known):
            dec = services.policy_evaluator.evaluate(
                PolicyRequest(
                    tenant_id=t_id,
                    subject_id=s_id,
                    feature_key=fkey,
                    purpose="analysis",
                    expected_consent_epoch=epoch,
                    actual_consent_epoch=epoch,
                    consent_granted=consented,
                    kill_switched=(fkey in killed_features),
                    clinical_module=(fkey == "ecg.interpretation"),
                    clinical_gate_approved=services.gate_registry.evaluate("G-CL-ECG").allowed,
                    market_code=tc.current_country,
                    market_status=str(market.get("status", "DRAFT")),
                    locale_tag=tc.ui_locale,
                    locale_approved=True,
                    active_grants=grants,
                    known_features=known,
                    evaluated_at=now,
                )
            )
            decisions[fkey] = dec.model_dump(mode="json")
        return {"revision": 1, "entitlement_revision": 1, "features": decisions}

    @app.post("/v1/billing/verify", response_model=SubscriptionResponse)
    def verify_billing(
        payload: BillingVerifyBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, acc_id, s_id = auth
        try:
            return services.commercial.verify_purchase(t_id, acc_id, s_id, payload.model_dump())
        except PermissionError as exc:
            return _problem(403, "BILLING_CONFLICT", str(exc), request)
        except ValueError as exc:
            return _problem(422, "INVALID_PRODUCT", str(exc), request)

    @app.post("/v1/billing/restore", response_model=BillingRestoreResponse)
    def restore_billing(
        payload: BillingRestoreBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, acc_id, s_id = auth
        try:
            return services.commercial.restore_purchases(t_id, acc_id, s_id, payload.model_dump())
        except PermissionError as exc:
            return _problem(403, "RESTORE_OWNERSHIP_CONFLICT", str(exc), request)

    # --- Global Context, Localization & Interoperability ---
    @app.get("/v1/me/global-context", response_model=TrustedContext)
    def get_global_context(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return _get_ctx(t_id, s_id).model_dump(mode="json")

    @app.patch("/v1/me/preferences", response_model=TrustedContext)
    def patch_preferences(
        body: PreferencesPatchBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        updated = with_locale_preference(
            _get_ctx(t_id, s_id),
            ui_locale=body.ui_locale,
            conversation_locale=body.conversation_locale,
        )
        contexts[(t_id, s_id)] = updated
        return updated.model_dump(mode="json")

    @app.post("/v1/me/travel-context", response_model=TrustedContext)
    def update_travel_context(
        body: TravelContextBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        try:
            updated = with_travel_context(
                _get_ctx(t_id, s_id),
                current_country=body.current_country,
                iana_timezone=body.iana_timezone,
            )
        except Exception as exc:
            return _problem(422, "INVALID_TIMEZONE", str(exc), request)
        contexts[(t_id, s_id)] = updated
        return updated.model_dump(mode="json")

    @app.get("/v1/locales", response_model=LocaleListResponse)
    def list_locales() -> dict[str, Any]:
        packs_dir = services.repo_root / "localization" / "locale-packs"
        tags = sorted(p.stem for p in packs_dir.glob("*.json"))
        return {"locales": tags}

    @app.get("/v1/localization/manifest", response_model=LocalizationManifestResponse)
    def localization_manifest(locale: str = Query(default="en-IN"), request: Request = None) -> dict[str, Any] | JSONResponse:  # type: ignore[assignment]
        pack_path = services.repo_root / "localization" / "locale-packs" / f"{locale}.json"
        if not pack_path.is_file():
            return _problem(404, "LOCALE_PACK_NOT_FOUND", f"No pack for locale {locale}.", request)
        return json.loads(pack_path.read_text(encoding="utf-8"))

    @app.get("/v1/emergency-resources", response_model=EmergencyResourcesResponse)
    def emergency_resources(market_code: str = Query(default="IN")) -> dict[str, Any]:
        m = _load_market(market_code)
        return {"market_code": market_code.upper(), "resources": [m.get("emergency_resource", {})]}

    @app.post("/v1/health-summary/export", response_model=FhirIpsBundleResponse)
    def export_health_summary(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, _ = services.consent.is_consented(t_id, s_id, "analysis")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit consent required for health summary export.", request)
        tc = _get_ctx(t_id, s_id)
        return services.interoperability.export_ips_bundle(
            tenant_id=t_id,
            subject_id=s_id,
            consent_granted=consented,
            locale_tag=tc.ui_locale,
            cutoff=datetime.now(timezone.utc),
        )

    # --- Clinical Workstreams (ALL GATED / DENIED BY DEFAULT) ---
    @app.post("/v1/clinical/ecg", response_model=ClinicalWorkstreamResponse)
    def clinical_ecg(
        payload: ClinicalEcgRequestBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        approved = services.gate_registry.evaluate("G-CL-ECG").allowed
        res = services.clinical.submit_ecg(t_id, s_id, payload.model_dump(), approved)
        if res.get("status") == "NOT_APPROVED":
            return _problem(403, "CLINICAL_GATE_NOT_PASSED", str(res.get("reason_code")), request)
        return res

    @app.post("/v1/clinical/medications", response_model=ClinicalWorkstreamResponse)
    def clinical_medications(
        payload: ClinicalMedicationRequestBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        approved = services.gate_registry.evaluate("G-CL-M").allowed
        res = services.clinical.record_medication(t_id, s_id, payload.model_dump(), approved)
        if res.get("status") == "NOT_APPROVED":
            return _problem(403, "CLINICAL_GATE_NOT_PASSED", str(res.get("reason_code")), request)
        return res

    @app.post("/v1/clinical/monitoring/sessions", response_model=ClinicalWorkstreamResponse)
    def clinical_monitoring(
        payload: ClinicalMonitoringSessionBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        approved = services.gate_registry.evaluate("G-CL-E").allowed
        res = services.clinical.manage_monitoring_session(t_id, s_id, payload.model_dump(), approved)
        if res.get("status") == "NOT_APPROVED":
            return _problem(403, "CLINICAL_GATE_NOT_PASSED", str(res.get("reason_code")), request)
        return res

    @app.get("/v1/clinical/risk/{target}", response_model=ClinicalWorkstreamResponse)
    def clinical_risk(
        target: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        approved = services.gate_registry.evaluate("G-CL-D").allowed
        res = services.clinical.get_disease_risk(t_id, s_id, target, approved)
        if res.get("status") == "NOT_APPROVED":
            return _problem(403, "CLINICAL_GATE_NOT_PASSED", str(res.get("reason_code")), request)
        return res

    # --- Connections, Sync Jobs, Relationships, Evidence & Market Capabilities ---
    @app.get("/v1/connections", response_model=ConnectionListResponse)
    def list_connections(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return {"connections": services.device_platform.list_connections(t_id, s_id)}

    @app.post("/v1/connections", response_model=ConnectionResponse)
    def create_connection(
        payload: ConnectionCreateBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, _ = services.consent.is_consented(t_id, s_id, "sync")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit sync consent required to connect a source.", request)
        return services.device_platform.create_connection(t_id, s_id, payload.provider)

    @app.delete("/v1/connections/{id}", response_model=ConnectionDisconnectResponse)
    def delete_connection(
        id: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.device_platform.disconnect_connection(t_id, s_id, id)

    @app.post("/v1/sync/jobs", response_model=SyncJobResponse)
    def run_sync_job(
        payload: SyncJobCreateBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, epoch = services.consent.is_consented(t_id, s_id, "sync")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit sync consent required.", request)
        return services.device_platform.run_sync_job(
            tenant_id=t_id,
            subject_id=s_id,
            connection_id=payload.connection_id,
            consent_granted=consented,
            consent_epoch=epoch,
            cutoff=datetime.now(timezone.utc),
        )

    @app.get("/v1/relationships", response_model=RelationshipsResponse)
    def get_relationships(
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        consented, _ = services.consent.is_consented(t_id, s_id, "analysis")
        if not consented:
            return _problem(403, "CONSENT_REQUIRED", "Explicit analysis consent required.", request)
        return services.intelligence.get_relationships(t_id, s_id, datetime.now(timezone.utc))

    @app.get("/v1/insights/{id}/evidence", response_model=InsightEvidenceResponse)
    def get_insight_evidence(
        id: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.intelligence.get_insight_evidence(t_id, s_id, id, datetime.now(timezone.utc))

    @app.get("/v1/markets/{code}/capabilities", response_model=MarketCapabilitiesResponse)
    def market_capabilities(code: str) -> dict[str, Any]:
        m = _load_market(code)
        approved = str(m.get("status", "DRAFT")) in {"APPROVED", "APPROVED_SCOPE", "STAGED", "ACTIVE"}
        return {
            "market_code": code.upper(),
            "status": m.get("status", "DRAFT"),
            "clinical_enabled": bool(m.get("clinical_enabled", False)) and approved,
            "commercial_enabled": bool(m.get("commercial_enabled", False)) and approved,
            "supported_locales": m.get("supported_locales", []),
        }

    @app.get("/v1/clinical/knowledge", response_model=ClinicalKnowledgeResponse)
    def clinical_knowledge(market_code: str = Query(default="IN")) -> dict[str, Any]:
        m = _load_market(market_code)
        return {
            "market_code": market_code.upper(),
            "revision": 1,
            "status": "DRAFT_UNAPPROVED" if m.get("status", "DRAFT") == "DRAFT" else "APPROVED",
        }

    # --- Signed Provider Webhooks ---
    @app.post(
        "/v1/webhooks/apple",
        response_model=WebhookReceiptResponse,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ProviderWebhookBody"}}},
            }
        },
    )
    async def webhook_apple(
        request: Request,
        x_provider_signature: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8")) if raw else {}
        event_id = str(payload.get("event_id", ""))
        ok, reason = services.webhook_verifier.verify(
            provider="apple", payload_bytes=raw, signature_hex=x_provider_signature, event_id=event_id
        )
        if not ok:
            return _problem(401, "INVALID_WEBHOOK_SIGNATURE", reason, request)
        if reason == "REPLAY_DUPLICATE":
            return {"status": "DUPLICATE_IGNORED", "event_id": event_id}
        return services.commercial.handle_provider_webhook("apple", payload)

    @app.post(
        "/v1/webhooks/google",
        response_model=WebhookReceiptResponse,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ProviderWebhookBody"}}},
            }
        },
    )
    async def webhook_google(
        request: Request,
        x_provider_signature: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        raw = await request.body()
        payload = json.loads(raw.decode("utf-8")) if raw else {}
        event_id = str(payload.get("event_id", ""))
        ok, reason = services.webhook_verifier.verify(
            provider="google", payload_bytes=raw, signature_hex=x_provider_signature, event_id=event_id
        )
        if not ok:
            return _problem(401, "INVALID_WEBHOOK_SIGNATURE", reason, request)
        if reason == "REPLAY_DUPLICATE":
            return {"status": "DUPLICATE_IGNORED", "event_id": event_id}
        return services.commercial.handle_provider_webhook("google", payload)

    # --- Admin Control Plane (MFA + Scoped RBAC Enforced) ---
    @app.post("/v1/admin/features/{key}/kill", response_model=FeatureKillResponse)
    def admin_kill_feature(
        key: str,
        payload: FeatureKillBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        active = payload.killed
        if active:
            killed_features.add(key)
        else:
            killed_features.discard(key)
        return {"feature_key": key, "killed": active, "killed_features": sorted(killed_features)}

    @app.get("/v1/admin/compatibility", response_model=CompatibilityProfilesResponse)
    def admin_compatibility(
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin", "release_reader"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        return {"profiles": services.device_platform.list_compatibility_profiles()}

    @app.post("/v1/admin/cohorts/{id}/promote", response_model=CohortPointerResponse)
    def admin_promote_cohort(
        id: str,
        payload: CohortPromoteBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and release_operator role required.", request)
        try:
            return services.device_platform.promote_cohort(
                id,
                payload.expected_generation,
                payload.artifact_digest,
            )
        except Exception as exc:
            return _problem(409, "STALE_GENERATION_CONFLICT", str(exc), request)

    @app.post("/v1/admin/cohorts/{id}/rollback", response_model=CohortPointerResponse)
    def admin_rollback_cohort(
        id: str,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        return services.device_platform.rollback_cohort(id)

    @app.post("/v1/admin/plans", response_model=PlanPublishResponse)
    def admin_create_plan(
        payload: AdminPlanCreateBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"product_admin", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and product_admin role required.", request)
        try:
            return services.commercial.create_or_publish_plan(payload.model_dump())
        except Exception as exc:
            return _problem(409, "STALE_PLAN_REVISION", str(exc), request)

    @app.post("/v1/admin/plans/{plan_id}/publish", response_model=PlanPublishResponse)
    def admin_publish_plan(
        plan_id: str,
        payload: AdminPlanPublishBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"product_admin", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and product_admin role required.", request)
        try:
            return services.commercial.create_or_publish_plan({**payload.model_dump(), "plan_id": plan_id})
        except Exception as exc:
            return _problem(409, "STALE_PLAN_REVISION", str(exc), request)

    # --- Remaining 14 OpenAPI Operations (65/65 Complete Coverage) ---
    @app.get("/v1/forecasts/{id}/evidence", response_model=ForecastEvidenceResponse)
    def get_forecast_evidence(
        id: str,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        g4_ok = services.gate_registry.evaluate("G4").allowed
        return services.intelligence.get_forecast_evidence(
            tenant_id=t_id,
            subject_id=s_id,
            forecast_id=id,
            cutoff=datetime.now(timezone.utc),
            gate_g4_passed=g4_ok,
        )

    @app.post("/v1/feedback", response_model=InsightFeedbackResponse)
    def post_insight_feedback(
        payload: InsightFeedbackBody,
        request: Request,
        x_actor_tenant_id: str | None = Header(default=None),
        x_actor_account_id: str | None = Header(default=None),
        x_subject_id: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        auth = _auth_context(request, services, x_actor_tenant_id, x_actor_account_id, x_subject_id)
        if isinstance(auth, JSONResponse):
            return auth
        t_id, _acc, s_id = auth
        return services.intelligence.record_insight_feedback(
            tenant_id=t_id,
            subject_id=s_id,
            insight_id=payload.insight_id,
            useful=payload.useful,
            action_status=payload.action_status,
            cutoff=datetime.now(timezone.utc),
        )

    @app.post("/internal/kill-switch", response_model=GlobalKillSwitchResponse)
    def internal_kill_switch(
        payload: GlobalKillSwitchBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"safety_lead", "sre_admin", "release_operator"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        try:
            res = services.release_control.toggle_global_kill_switch(
                target_key=payload.target_key,
                killed=payload.killed,
                reason=payload.reason,
            )
            if payload.killed:
                killed_features.add(payload.target_key)
            else:
                killed_features.discard(payload.target_key)
            return res
        except PermissionError as exc:
            return _problem(403, "SAFETY_EXEMPT_FEATURE", str(exc), request)

    @app.post("/internal/model-approvals", response_model=ModelApprovalResponse)
    def internal_model_approvals(
        payload: ModelApprovalBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"ml_lead", "clinical_safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and ML/Clinical reviewer role required.", request)
        reviewer = x_admin_actor or (payload.reviewer_id or "")
        try:
            return services.release_control.submit_model_approval(
                model_digest=payload.model_digest,
                target=payload.target,
                author_id=payload.author_id,
                reviewer_id=reviewer,
            )
        except PermissionError as exc:
            return _problem(403, "SELF_APPROVAL_PROHIBITED", str(exc), request)

    @app.post("/v1/admin/approvals/{id}/revoke", response_model=ModelApprovalResponse)
    def admin_revoke_approval(
        id: str,
        payload: ApprovalRevokeBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"safety_lead", "clinical_safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        try:
            return services.release_control.revoke_approval(
                approval_id=id,
                actor_id=x_admin_actor or "admin-actor",
                reason=payload.reason,
            )
        except KeyError as exc:
            return _problem(404, "APPROVAL_NOT_FOUND", str(exc), request)

    @app.patch("/v1/admin/features/{key}", response_model=FeaturePolicyResponse)
    def admin_draft_feature_policy(
        key: str,
        payload: FeaturePolicyDraftBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"product_admin", "release_operator", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        return services.release_control.draft_feature_policy(
            feature_key=key,
            author_id=x_admin_actor or payload.author_id,
            rollout_pct=payload.rollout_pct,
            market_scope=payload.market_scope,
        )

    @app.post("/v1/admin/policies/{id}/approve", response_model=FeaturePolicyResponse)
    def admin_approve_policy(
        id: str,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        try:
            return services.release_control.approve_policy(policy_id=id, reviewer_id=x_admin_actor or "reviewer-1")
        except KeyError as exc:
            return _problem(404, "POLICY_NOT_FOUND", str(exc), request)
        except PermissionError as exc:
            return _problem(403, "SELF_APPROVAL_PROHIBITED", str(exc), request)

    @app.post("/v1/admin/policies/{id}/rollback", response_model=FeaturePolicyResponse)
    def admin_rollback_policy(
        id: str,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        try:
            return services.release_control.rollback_policy(policy_id=id, actor_id=x_admin_actor or "operator-1")
        except KeyError as exc:
            return _problem(404, "POLICY_NOT_FOUND", str(exc), request)

    @app.post("/v1/admin/releases", response_model=ReleaseRecordResponse)
    def admin_register_release(
        payload: ReleaseRegisterBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and release_operator role required.", request)
        return services.release_control.register_release(
            component=payload.component,
            artifact_digest=payload.artifact_digest,
            author_id=x_admin_actor or payload.author_id,
        )

    @app.post("/v1/admin/releases/{id}/approve", response_model=ReleaseRecordResponse)
    def admin_approve_release(
        id: str,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"release_operator", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and authorized role required.", request)
        try:
            return services.release_control.approve_release(release_id=id, reviewer_id=x_admin_actor or "release-reviewer")
        except KeyError as exc:
            return _problem(404, "RELEASE_NOT_FOUND", str(exc), request)
        except PermissionError as exc:
            return _problem(403, "SELF_APPROVAL_PROHIBITED", str(exc), request)

    @app.post("/v1/admin/locales/{tag}/publish", response_model=LocalePublishResponse)
    def admin_publish_locale(
        tag: str,
        payload: LocalePublishBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"localization_lead", "sre_admin", "release_operator"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and localization role required.", request)
        try:
            return services.release_control.publish_locale_pack(
                locale_tag=tag,
                pack_version=payload.pack_version,
                content_sha256=payload.content_sha256,
                author_id=payload.author_id,
                reviewer_id=x_admin_actor or "linguist-reviewer",
            )
        except PermissionError as exc:
            return _problem(403, "SELF_APPROVAL_PROHIBITED", str(exc), request)

    @app.post("/v1/admin/markets", response_model=MarketLifecycleResponse)
    def admin_draft_market(
        payload: MarketDraftBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"regulatory_lead", "sre_admin", "release_operator"},
        )
        if not ok:
            return _problem(code, reason, "Admin MFA and regulatory/release role required.", request)
        return services.release_control.draft_market(
            market_code=payload.market_code,
            author_id=x_admin_actor or payload.author_id,
            default_cell=payload.default_cell,
        )

    @app.post("/v1/admin/markets/{code}/publish", response_model=MarketLifecycleResponse)
    def admin_publish_market(
        code: str,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, status_code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"regulatory_lead", "sre_admin", "release_operator"},
        )
        if not ok:
            return _problem(status_code, reason, "Admin MFA and regulatory/release role required.", request)
        try:
            return services.release_control.publish_market(
                market_code=code, reviewer_id=x_admin_actor or "regulatory-reviewer"
            )
        except KeyError as exc:
            return _problem(404, "MARKET_NOT_FOUND", str(exc), request)
        except PermissionError as exc:
            return _problem(403, "SELF_APPROVAL_PROHIBITED", str(exc), request)

    @app.post("/v1/admin/markets/{code}/suspend", response_model=MarketLifecycleResponse)
    def admin_suspend_market(
        code: str,
        payload: MarketSuspendBody,
        request: Request,
        x_admin_role: str | None = Header(default=None),
        x_admin_mfa: str | None = Header(default=None),
        x_admin_actor: str | None = Header(default=None),
    ) -> dict[str, Any] | JSONResponse:
        ok, status_code, reason = verify_admin_headers(
            admin_role=x_admin_role,
            mfa_status=x_admin_mfa,
            allowed_roles={"regulatory_lead", "safety_lead", "sre_admin"},
        )
        if not ok:
            return _problem(status_code, reason, "Admin MFA and authorized role required.", request)
        return services.release_control.suspend_market(
            market_code=code,
            actor_id=x_admin_actor or "safety-lead",
            reason=payload.reason,
        )

    ui_dir = services.repo_root / "apps" / "mobile" / "web-preview"
    if ui_dir.is_dir():
        app.mount("/ui", StaticFiles(directory=str(ui_dir), html=True), name="mobile_web_preview")

    admin_dir = services.repo_root / "apps" / "admin-portal" / "web-preview"
    if admin_dir.is_dir():
        app.mount("/admin", StaticFiles(directory=str(admin_dir), html=True), name="admin_portal_preview")

    clinician_dir = services.repo_root / "apps" / "clinician-portal" / "web-preview"
    if clinician_dir.is_dir():
        app.mount("/clinician", StaticFiles(directory=str(clinician_dir), html=True), name="clinician_portal_preview")

    return app
