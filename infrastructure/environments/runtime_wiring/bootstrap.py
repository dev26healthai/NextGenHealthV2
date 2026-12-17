"""Composition Root wiring all seven logical planes into the FastAPI Modular Monolith."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from uuid import UUID, uuid4

from action_ranker.ranker import ActionRanker
from baseline_engine.model import BiologicalBaselineModel
from billing_service.lifecycle import BillingLifecycleService
from cohort_controller.controller import CohortReleaseController
from compatibility_engine.registry import CompatibilityProfile, CompatibilityRegistry
from connector_contracts.sdk import DeviceContext, PinnedSyncRequest, SyncPage
from connector_sdk.synthetic_adapters import SyntheticAdapterA, generate_synthetic_history
from consent_service.service import ConsentService
from ecg_service.service import EcgService
from entitlement_contracts.models import FeatureGrant
from event_bus.bus import EventBus
from evidence_engine.graph import ClaimRecord, ClaimRegistry, EvidenceGraph
from fhir_service.exporter import FhirIpsExporter
from finops_meter.meter import FinOpsMeter
from forecast_engine.model import ConformalForecastModel
from gate_registry.dag import GateRegistry
from health_contracts.observation import CanonicalObservation
from ingest_service.pipeline import HealthDataPipeline
from identity_service.service import IdentityService
from medication_service.service import MedicationService
from model_gateway.gateway import ModelApprovalRecord, ModelGateway, SyntheticProviderAlpha, SyntheticProviderBeta
from multivariate_engine.model import MultivariatePatternModel
from companion.orchestrator import GroundedCompanion
from phim_engine.state import PhimStateStore
from plan_service.catalog import CommercialCatalogService
from policy_control.service import ReleaseControlPlaneService
from policy_engine.evaluator import PolicyEvaluator
from quota_service.limiter import QuotaService
from regional_api.app import RegionalServices, create_regional_app
from relationship_engine.model import RelationshipDiscoveryModel
from risk_service.service import DiseaseRiskService
from safety_guard.guard import ClinicalSafetyGuard
from security_controls.controls import WebhookSignatureVerifier
from surveillance.state_machine import EmergencySurveillanceService


class _DevicePlatformAdapter:
    def __init__(
        self,
        compat: CompatibilityRegistry,
        adapter_a: SyntheticAdapterA,
        cohorts: CohortReleaseController,
        health_data: HealthDataPipeline,
    ) -> None:
        self._compat = compat
        self._adapter = adapter_a
        self._cohorts = cohorts
        self._hd = health_data
        self._last_device: dict[str, dict[str, Any]] = {}
        self._connections: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def discover_and_register(self, ctx: DeviceContext, market_code: str, capability: str) -> dict[str, Any]:
        cap = self._adapter.discover(ctx)
        dec = self._compat.evaluate(ctx, region=market_code, capability=capability)
        manifest = {
            "source_id": ctx.source_id,
            "compatible": dec.compatible,
            "profile_id": dec.profile_id,
            "profile_revision": dec.profile_revision,
            "reason_code": dec.reason_code,
            "supported_metrics": cap.supported_metrics,
        }
        self._last_device[ctx.source_id] = manifest
        return manifest

    def get_capabilities_manifest(self, subject_id: str, device_id: str) -> dict[str, Any]:
        return self._last_device.get(
            device_id,
            {"source_id": device_id, "compatible": False, "reason_code": "UNKNOWN_DEVICE"},
        )

    def sync_synthetic_source(self, source_id: str, req: PinnedSyncRequest) -> SyncPage:
        return self._adapter.sync(req)

    def list_connections(self, tenant_id: str, subject_id: str) -> list[dict[str, Any]]:
        return list(self._connections.get((tenant_id, subject_id), []))

    def create_connection(self, tenant_id: str, subject_id: str, provider: str) -> dict[str, Any]:
        conn = {
            "connection_id": str(uuid4()),
            "provider": provider,
            "status": "ACTIVE",
            "source_epoch": 1,
        }
        self._connections.setdefault((tenant_id, subject_id), []).append(conn)
        return conn

    def disconnect_connection(self, tenant_id: str, subject_id: str, connection_id: str) -> dict[str, Any]:
        conns = self._connections.get((tenant_id, subject_id), [])
        for c in conns:
            if c["connection_id"] == connection_id:
                c["status"] = "REVOKED"
                self._adapter.revoke(connection_id)
                return {"connection_id": connection_id, "status": "REVOKED"}
        return {"connection_id": connection_id, "status": "NOT_FOUND"}

    def run_sync_job(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        connection_id: str,
        consent_granted: bool,
        consent_epoch: int,
        cutoff: datetime,
    ) -> dict[str, Any]:
        req = PinnedSyncRequest(
            subject_id=subject_id,
            source_id=connection_id,
            consent_epoch=consent_epoch,
            release_digest="sha256:syn-release",
            profile_revision=1,
            as_of=cutoff,
            request_id=str(uuid4()),
            deadline_ms=5000,
        )
        page = self._adapter.sync(req)
        obs_objs = [CanonicalObservation(**r) for r in page.records]
        ingest_res = self._hd.ingest_observations(
            tenant_id=tenant_id,
            subject_id=subject_id,
            consent_granted=consent_granted,
            consent_epoch=consent_epoch,
            observations=obs_objs,
            now=cutoff,
        )
        return {"job_id": str(uuid4()), "status": "SUCCEEDED", "ingest": ingest_res}

    def list_compatibility_profiles(self) -> list[dict[str, Any]]:
        return [
            {
                "profile_id": p.profile_id,
                "revision": p.revision,
                "vendor": p.vendor,
                "model": p.model,
                "region": p.region,
                "capability": p.capability,
                "status": p.status,
            }
            for p in self._compat.list_profiles()
        ]

    def promote_cohort(self, cohort_id: str, expected_generation: int, artifact_digest: str) -> dict[str, Any]:
        ptr = self._cohorts.promote(
            cohort_id=cohort_id,
            expected_generation=expected_generation,
            new_artifact_digest=artifact_digest,
        )
        return ptr.__dict__

    def rollback_cohort(self, cohort_id: str) -> dict[str, Any]:
        ptr = self._cohorts.rollback(cohort_id)
        return ptr.__dict__


class _IntelligenceAdapter:
    def __init__(
        self,
        health_data: HealthDataPipeline,
        baseline: BiologicalBaselineModel,
        multivariate: MultivariatePatternModel,
        forecast: ConformalForecastModel,
        phim: PhimStateStore,
        evidence: EvidenceGraph,
        claims: ClaimRegistry,
        actions: ActionRanker,
        relationships: RelationshipDiscoveryModel,
    ) -> None:
        self._hd = health_data
        self._baseline = baseline
        self._mv = multivariate
        self._forecast = forecast
        self._phim = phim
        self._evidence = evidence
        self._claims = claims
        self._actions = actions
        self._relationships = relationships

    def compute_baseline(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        metric_code: str,
        source_epoch: int,
        cutoff: datetime,
    ) -> dict[str, Any]:
        obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code=metric_code, cutoff=cutoff)
        res = self._baseline.compute(obs, metric_code=metric_code, source_epoch=source_epoch, cutoff=cutoff)
        return res.__dict__

    def build_phim_state(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_epoch: int,
        source_epochs: dict[str, int],
        cutoff: datetime,
        travel_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rhr = self.compute_baseline(tenant_id=tenant_id, subject_id=subject_id, metric_code="rhr", source_epoch=1, cutoff=cutoff)
        slp = self.compute_baseline(tenant_id=tenant_id, subject_id=subject_id, metric_code="sleep_duration", source_epoch=1, cutoff=cutoff)
        state = self._phim.build_and_commit(
            tenant_id=tenant_id,
            subject_id=subject_id,
            cutoff=cutoff,
            consent_epoch=consent_epoch,
            source_epochs=source_epochs,
            physiological={"rhr": rhr, "sleep_duration": slp},
            temporal={"as_of": cutoff.isoformat()},
            predictive={"f01_status": "NOT_APPROVED"},
            contextual=travel_context or {"current_country": "IN"},
            uncertainty={"coverage": rhr.get("coverage", 0.0)},
        )
        return {
            "state_version": state.state_version,
            "cutoff": state.cutoff.isoformat(),
            "consent_epoch": state.consent_epoch,
            "status": state.status,
            "physiological": state.physiological,
            "contextual": state.contextual,
            "uncertainty": state.uncertainty,
        }

    def get_latest_state(self, tenant_id: str, subject_id: str) -> dict[str, Any] | None:
        s = self._phim.latest(tenant_id, subject_id)
        if s is None:
            return None
        return {"state_version": s.state_version, "status": s.status, "consent_epoch": s.consent_epoch}

    def get_today_insight(self, tenant_id: str, subject_id: str, cutoff: datetime) -> dict[str, Any]:
        obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, cutoff=cutoff)
        rhr_b = self._baseline.compute(obs, metric_code="rhr", source_epoch=1, cutoff=cutoff)
        slp_b = self._baseline.compute(obs, metric_code="sleep_duration", source_epoch=1, cutoff=cutoff)
        mv = self._mv.score([], {"rhr": rhr_b.latest_z or 0.0, "sleep_duration": slp_b.latest_z or 0.0, "steps": 0.0})
        ins = self._evidence.build_daily_insight(
            subject_id=subject_id,
            rhr_baseline=rhr_b,
            sleep_baseline=slp_b,
            multivariate=mv,
            claim_registry=self._claims,
            cutoff=cutoff,
        )
        return ins.__dict__

    def get_insight_evidence(self, tenant_id: str, subject_id: str, insight_id: str, cutoff: datetime) -> dict[str, Any]:
        ins = self.get_today_insight(tenant_id, subject_id, cutoff)
        return {
            "insight_id": insight_id,
            "evidence_ids": ins.get("evidence_ids", []),
            "claim_ids": ins.get("claim_ids", []),
            "observations": ins.get("observations", []),
            "limitations": ins.get("limitations", []),
            "policy_version": ins.get("policy_version"),
            "model_digest": ins.get("model_digest"),
        }

    def get_relationships(self, tenant_id: str, subject_id: str, cutoff: datetime) -> dict[str, Any]:
        rhr = {
            o.local_day: float(o.value_number)
            for o in self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code="rhr", cutoff=cutoff)
            if o.value_number is not None
        }
        slp = {
            o.local_day: float(o.value_number)
            for o in self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code="sleep_duration", cutoff=cutoff)
            if o.value_number is not None
        }
        stp = {
            o.local_day: float(o.value_number)
            for o in self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code="steps", cutoff=cutoff)
            if o.value_number is not None
        }
        slp_rhr_pairs = [(slp[d], rhr[d + timedelta(days=1)]) for d in sorted(slp) if (d + timedelta(days=1)) in rhr]
        stp_slp_pairs = [(stp[d], slp[d]) for d in sorted(stp) if d in slp]
        edges = self._relationships.discover(
            candidate_pairs=[
                ("sleep_duration", "next_day_rhr", 1, slp_rhr_pairs),
                ("steps", "sleep_duration", 0, stp_slp_pairs),
            ]
        )
        return {"observational_only": True, "edges": [e.__dict__ for e in edges]}

    def get_forecasts(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        cutoff: datetime,
        gate_g4_passed: bool,
    ) -> dict[str, Any]:
        rhr_obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code="rhr", cutoff=cutoff)
        slp_obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, metric_code="sleep_duration", cutoff=cutoff)
        f01 = self._forecast.forecast(
            target_id="F01",
            series=[(o.end_at, float(o.value_number)) for o in rhr_obs if o.value_number is not None],
            cutoff=cutoff,
            approved=gate_g4_passed,
        )
        f02 = self._forecast.forecast(
            target_id="F02",
            series=[(o.end_at, float(o.value_number)) for o in slp_obs if o.value_number is not None],
            cutoff=cutoff,
            approved=gate_g4_passed,
        )
        return {"F01": f01.__dict__, "F02": f02.__dict__}

    def get_forecast_evidence(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        forecast_id: str,
        cutoff: datetime,
        gate_g4_passed: bool,
    ) -> dict[str, Any]:
        fc = self.get_forecasts(tenant_id=tenant_id, subject_id=subject_id, cutoff=cutoff, gate_g4_passed=gate_g4_passed)
        return {
            "forecast_id": forecast_id,
            "gate_g4_passed": gate_g4_passed,
            "forecasts": fc,
            "limitations": ["Conformal forecast evidence is observational and gated by G4."],
        }

    def record_insight_feedback(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        insight_id: str,
        useful: bool,
        action_status: str,
        cutoff: datetime,
    ) -> dict[str, Any]:
        return {
            "feedback_id": str(uuid4()),
            "insight_id": insight_id,
            "useful": useful,
            "action_status": action_status,
            "recorded_at": cutoff.isoformat(),
        }

    def get_today_actions(
        self,
        tenant_id: str,
        subject_id: str,
        cutoff: datetime,
        contraindications: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, cutoff=cutoff)
        rhr_b = self._baseline.compute(obs, metric_code="rhr", source_epoch=1, cutoff=cutoff)
        slp_b = self._baseline.compute(obs, metric_code="sleep_duration", source_epoch=1, cutoff=cutoff)
        ranked = self._actions.rank(
            tenant_id=tenant_id,
            subject_id=subject_id,
            now=cutoff,
            contraindications=contraindications,
            rhr_elevated=(rhr_b.latest_z or 0.0) >= 1.5,
            sleep_low=(slp_b.latest_z or 0.0) <= -1.5,
        )
        return [r.__dict__ for r in ranked]

    def record_action_feedback(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        action_id: str,
        useful: bool,
        completed: bool,
        cutoff: datetime,
    ) -> dict[str, Any]:
        new_weight = self._actions.record_feedback(
            tenant_id=tenant_id, subject_id=subject_id, action_id=action_id, useful=useful, completed=completed
        )
        return {"action_id": action_id, "updated_personal_weight": new_weight, "recorded_at": cutoff.isoformat()}


class _AiGatewayAdapter:
    def __init__(
        self,
        companion: GroundedCompanion,
        intel: _IntelligenceAdapter,
        claims: ClaimRegistry,
        finops: FinOpsMeter,
    ) -> None:
        self._companion = companion
        self._intel = intel
        self._claims = claims
        self._finops = finops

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
    ) -> dict[str, Any]:
        ins = self._intel.get_today_insight(tenant_id, subject_id, cutoff)
        claim_obj = self._claims.get_active("claim_rhr_sleep_context", cutoff)
        claims_list = [{"claim_id": claim_obj.claim_id, "allowed_wording": claim_obj.allowed_wording}] if claim_obj else []
        actions = self._intel.get_today_actions(tenant_id, subject_id, cutoff)
        state = self._intel.get_latest_state(tenant_id, subject_id) or {"state_version": 0}
        res = self._companion.ask(
            tenant_id=tenant_id,
            subject_id=subject_id,
            text=text,
            locale_tag=locale_tag,
            region="ap-south-1-synthetic",
            consent_granted=consent_epoch > 0,
            consent_epoch=consent_epoch,
            state_version=int(state["state_version"]),
            emergency_contact=emergency_contact,
            evidence_objects=ins.get("observations", []),
            approved_claims=claims_list,
            allowed_action_ids=[str(a["action_id"]) for a in actions],
            cutoff=cutoff,
        )
        self._finops.record_usage(
            tenant_id=tenant_id,
            feature_key="companion.ask",
            locale_tag=locale_tag,
            plan_id="free",
            input_tokens=int(res.get("input_tokens", 0)),
            output_tokens=int(res.get("output_tokens", 0)),
        )
        return res

    def clear_history(self, tenant_id: str, subject_id: str) -> dict[str, Any]:
        return self._companion.clear_history(tenant_id, subject_id)


class _ClinicalAdapter:
    def __init__(
        self,
        ecg: EcgService,
        meds: MedicationService,
        surv: EmergencySurveillanceService,
        risk: DiseaseRiskService,
    ) -> None:
        self._ecg = ecg
        self._meds = meds
        self._surv = surv
        self._risk = risk

    def submit_ecg(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]:
        return self._ecg.evaluate_recording(tenant_id=tenant_id, subject_id=subject_id, payload=payload, gate_approved=gate_approved)

    def record_medication(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]:
        return self._meds.record_medication(tenant_id=tenant_id, subject_id=subject_id, payload=payload, gate_approved=gate_approved)

    def manage_monitoring_session(self, tenant_id: str, subject_id: str, payload: dict[str, Any], gate_approved: bool) -> dict[str, Any]:
        return self._surv.manage_session(tenant_id=tenant_id, subject_id=subject_id, payload=payload, gate_approved=gate_approved)

    def get_disease_risk(self, tenant_id: str, subject_id: str, target: str, gate_approved: bool) -> dict[str, Any]:
        return self._risk.estimate_risk(tenant_id=tenant_id, subject_id=subject_id, target=target, gate_approved=gate_approved)


class _CommercialAdapter:
    def __init__(self, catalog: CommercialCatalogService, billing: BillingLifecycleService, quota: QuotaService) -> None:
        self._catalog = catalog
        self._billing = billing
        self._quota = quota

    def list_plans(self, market_code: str) -> dict[str, Any]:
        return self._catalog.list_catalog(market_code)

    def get_subscription(self, tenant_id: str, account_id: str) -> dict[str, Any]:
        return self._billing.get_subscription(tenant_id, account_id)

    def get_active_grants(self, tenant_id: str, subject_id: str, at_time: datetime) -> list[FeatureGrant]:
        return self._billing.get_active_grants(tenant_id, subject_id, at_time)

    def get_known_features(self) -> set[str]:
        return self._catalog.get_known_features()

    def verify_purchase(self, tenant_id: str, account_id: str, subject_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._billing.verify_purchase(
            tenant_id=tenant_id,
            account_id=account_id,
            subject_id=subject_id,
            provider=str(payload.get("provider", "apple")),
            environment=str(payload.get("environment", "sandbox")),
            market_code=str(payload.get("market_code", "IN")),
            storefront_product_id=str(payload.get("storefront_product_id", "")),
            transaction_token=str(payload.get("transaction_token", "")),
        )

    def restore_purchases(self, tenant_id: str, account_id: str, subject_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._billing.restore_purchases(
            tenant_id=tenant_id,
            account_id=account_id,
            provider=str(payload.get("provider", "apple")),
            environment=str(payload.get("environment", "sandbox")),
            transaction_token=str(payload.get("transaction_token", "")),
        )

    def reserve_quota(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        feature_key: str,
        request_id: str,
        units: int,
        quota_limit: int,
    ) -> Any:
        return self._quota.reserve(
            tenant_id=tenant_id,
            subject_id=subject_id,
            feature_key=feature_key,
            request_id=request_id,
            units=units,
            quota_limit=quota_limit,
        )

    def create_or_publish_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        grants = [
            FeatureGrant(
                feature_key=str(g["feature_key"]),
                quota=g.get("quota"),
                valid_from=now - timedelta(days=1),
                valid_to=now + timedelta(days=365),
            )
            for g in payload.get("grants", [])
        ]
        pv = self._catalog.create_or_publish_plan(
            plan_id=str(payload["plan_id"]),
            expected_latest_revision=int(payload.get("expected_latest_revision", 0)),
            feature_grants=grants,
            market_code=str(payload.get("market_code", "IN")),
            currency=str(payload.get("currency", "INR")),
            minor_unit_exponent=int(payload.get("minor_unit_exponent", 2)),
            price_minor_units=int(payload.get("price_minor_units", 0)),
        )
        return {"plan_id": pv.plan_id, "revision": pv.revision, "status": pv.status}

    def handle_provider_webhook(self, provider: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._billing.process_provider_event(
            provider=provider,
            environment=str(payload.get("environment", "sandbox")),
            event_id=str(payload["event_id"]),
            lineage_hash=str(payload["lineage_hash"]),
            event_type=str(payload["event_type"]),
            effective_at=datetime.now(timezone.utc),
            next_plan_id=payload.get("next_plan_id"),
        )


class _InteroperabilityAdapter:
    def __init__(self, exporter: FhirIpsExporter, health_data: HealthDataPipeline) -> None:
        self._exporter = exporter
        self._hd = health_data

    def export_ips_bundle(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        consent_granted: bool,
        locale_tag: str,
        cutoff: datetime,
    ) -> dict[str, Any]:
        obs = self._hd.query_observations(tenant_id=tenant_id, subject_id=subject_id, cutoff=cutoff)
        return self._exporter.export_ips_bundle(
            subject_id=subject_id,
            consent_granted=consent_granted,
            locale_tag=locale_tag,
            observations=obs,
            cutoff=cutoff,
        )


@dataclass
class RuntimeBundle:
    app: Any
    services: RegionalServices
    catalog: CommercialCatalogService
    billing: BillingLifecycleService
    quota: QuotaService
    claims: ClaimRegistry
    compatibility: CompatibilityRegistry
    model_gateway: ModelGateway
    finops: FinOpsMeter


def build_synthetic_runtime(repo_root: Path | None = None) -> RuntimeBundle:
    """Wire the full Blueprint v1.6 synthetic vertical slice across all seven planes."""
    root = repo_root or Path(__file__).resolve().parents[3]
    now = datetime.now(timezone.utc)

    gate_registry = GateRegistry.from_file(root / "contracts" / "gates.json")
    policy_evaluator = PolicyEvaluator()
    identity = IdentityService()
    consent = ConsentService()
    event_bus = EventBus()

    compat = CompatibilityRegistry()
    compat.register(
        CompatibilityProfile(
            profile_id="fixture-A-v1",
            revision=1,
            vendor="synthetic-vendor-A",
            model="fixture-watch-A",
            wearable_os="watchOS-syn",
            firmware="fw-1.0.0",
            region="IN",
            capability="rhr_descriptive",
            status="approved",
        )
    )
    cohorts = CohortReleaseController()
    cohorts.register_cohort(cohort_id="cohort-A", artifact_digest="sha256:a1", profile_id="fixture-A-v1", profile_revision=1)
    cohorts.register_cohort(cohort_id="cohort-B", artifact_digest="sha256:b1", profile_id="fixture-A-v1", profile_revision=1)

    adapter_a = SyntheticAdapterA("1.0")
    health_data = HealthDataPipeline()
    device_adapter = _DevicePlatformAdapter(compat, adapter_a, cohorts, health_data)

    baseline = BiologicalBaselineModel()
    multivariate = MultivariatePatternModel()
    forecast = ConformalForecastModel()
    phim = PhimStateStore()
    evidence = EvidenceGraph()
    claims = ClaimRegistry()
    claims.register(
        ClaimRecord(
            claim_id="claim_rhr_sleep_context",
            version="1.0",
            source_url="https://pubmed.ncbi.nlm.nih.gov/30706234/",
            allowed_wording="Resting heart rate and sleep duration can vary together with routine, recovery, and travel.",
            evidence_grade="E2",
            reviewer="clinical-safety-lead",
            expires_at=now + timedelta(days=180),
            status="APPROVED",
        )
    )
    actions = ActionRanker()
    relationships = RelationshipDiscoveryModel()
    intel_adapter = _IntelligenceAdapter(
        health_data, baseline, multivariate, forecast, phim, evidence, claims, actions, relationships
    )

    gateway = ModelGateway()
    approval_alpha = ModelApprovalRecord(
        adapter_id="synthetic-llm-alpha",
        model_digest="sha256:syn-alpha-v1",
        approved_regions=frozenset({"ap-south-1-synthetic"}),
        approved_locales=frozenset({"en-IN", "hi-IN", "ar-AE", "ja-JP", "de-DE"}),
        expires_at=now + timedelta(days=180),
        status="APPROVED",
    )
    approval_beta = ModelApprovalRecord(
        adapter_id="synthetic-llm-beta",
        model_digest="sha256:syn-beta-v1",
        approved_regions=frozenset({"ap-south-1-synthetic"}),
        approved_locales=frozenset({"en-IN", "hi-IN", "ar-AE", "ja-JP", "de-DE"}),
        expires_at=now + timedelta(days=180),
        status="APPROVED",
    )
    gateway.register_provider(SyntheticProviderAlpha(), approval_alpha)
    gateway.register_provider(SyntheticProviderBeta(), approval_beta)

    safety_guard = ClinicalSafetyGuard()
    companion = GroundedCompanion(gateway=gateway, safety_guard=safety_guard)
    finops = FinOpsMeter()
    ai_adapter = _AiGatewayAdapter(companion, intel_adapter, claims, finops)

    clinical_adapter = _ClinicalAdapter(
        EcgService(), MedicationService(), EmergencySurveillanceService(), DiseaseRiskService()
    )

    catalog = CommercialCatalogService()
    catalog.seed_default_catalog(now=now)
    billing = BillingLifecycleService(catalog)
    quota = QuotaService()
    commercial_adapter = _CommercialAdapter(catalog, billing, quota)

    interop_adapter = _InteroperabilityAdapter(FhirIpsExporter(), health_data)

    webhook_verifier = WebhookSignatureVerifier()
    release_control = ReleaseControlPlaneService()
    services = RegionalServices(
        repo_root=root,
        gate_registry=gate_registry,
        policy_evaluator=policy_evaluator,
        identity=identity,
        consent=consent,
        event_bus=event_bus,
        device_platform=device_adapter,
        health_data=health_data,
        intelligence=intel_adapter,
        ai_gateway=ai_adapter,
        clinical=clinical_adapter,
        commercial=commercial_adapter,
        interoperability=interop_adapter,
        webhook_verifier=webhook_verifier,
        release_control=release_control,
    )
    app = create_regional_app(services)
    return RuntimeBundle(
        app=app,
        services=services,
        catalog=catalog,
        billing=billing,
        quota=quota,
        claims=claims,
        compatibility=compat,
        model_gateway=gateway,
        finops=finops,
    )


DEMO_TENANT_ID = "tenant-demo"
DEMO_ACCOUNT_ID = "acc-demo"
DEMO_SUBJECT_ID = "11111111-1111-4111-8111-111111111111"


def seed_demo_subject(bundle: RuntimeBundle) -> None:
    """Seed one synthetic adult demo user with 90 days of labeled multi-signal data for interactive /ui preview."""
    svc = bundle.services
    svc.identity.register_adult_account(
        tenant_id=DEMO_TENANT_ID,
        account_id=DEMO_ACCOUNT_ID,
        subject_id=DEMO_SUBJECT_ID,
        age_years=31,
        billing_customer_id="cust-demo",
    )
    for purpose in ("sync", "analysis", "companion"):
        svc.consent.grant_consent(DEMO_TENANT_ID, DEMO_SUBJECT_ID, purpose, ["rhr", "sleep_duration", "steps"], "v1.6")
    _, epoch = svc.consent.is_consented(DEMO_TENANT_ID, DEMO_SUBJECT_ID, "sync")
    now = datetime.now(timezone.utc)
    hist = generate_synthetic_history(
        subject_id=UUID(DEMO_SUBJECT_ID),
        connection_id=UUID("22222222-2222-4222-8222-222222222222"),
        end_day=now - timedelta(hours=1),
        days=90,
        consent_version=epoch,
        spike_last_days=3,
    )
    svc.health_data.ingest_observations(
        tenant_id=DEMO_TENANT_ID,
        subject_id=DEMO_SUBJECT_ID,
        consent_granted=True,
        consent_epoch=epoch,
        observations=hist,
    )
    svc.device_platform.create_connection(DEMO_TENANT_ID, DEMO_SUBJECT_ID, "synthetic-adapter-A")


def create_asgi_app() -> Any:
    """Factory returning a ready-to-serve synthetic FastAPI ASGI app with seeded demo data."""
    bundle = build_synthetic_runtime()
    seed_demo_subject(bundle)
    return bundle.app
