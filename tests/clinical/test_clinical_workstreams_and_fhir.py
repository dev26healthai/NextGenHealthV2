"""Tests for all 4 Gated Clinical Workstreams (CL-ECG, CL-E, CL-M, CL-D) and FHIR R4/IPS Export."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from ecg_service.service import EcgService
from fhir_service.exporter import FhirIpsExporter
from health_contracts.observation import CanonicalObservation, OriginKind, QualityState
from medication_service.service import MedicationService
from risk_service.service import DiseaseRiskService
from safety_guard.guard import ClinicalSafetyGuard
from surveillance.state_machine import EmergencySurveillanceService, SurveillanceState


class TestClinicalWorkstreamsAndFhir(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)

    def test_all_four_clinical_workstreams_denied_by_default(self) -> None:
        ecg = EcgService().evaluate_recording(tenant_id="t1", subject_id="s1", payload={}, gate_approved=False)
        surv = EmergencySurveillanceService().manage_session(tenant_id="t1", subject_id="s1", payload={}, gate_approved=False)
        med = MedicationService().record_medication(tenant_id="t1", subject_id="s1", payload={}, gate_approved=False)
        risk = DiseaseRiskService().estimate_risk(tenant_id="t1", subject_id="s1", target="incident_af", gate_approved=False)

        for res in (ecg, surv, med, risk):
            self.assertEqual(res["status"], "NOT_APPROVED")

    def test_ecg_quality_rejection_and_ppg_distinction(self) -> None:
        svc = EcgService()
        ppg = svc.evaluate_recording(
            tenant_id="t1",
            subject_id="s1",
            payload={"source_kind": "PPG", "lead": "Lead_I", "rate_hz": 250, "samples": [0.1] * 800, "consent_epoch": 1},
            gate_approved=True,
        )
        self.assertEqual(ppg["status"], "REJECTED_UNSUPPORTED_INPUT")

        clipped = svc.evaluate_recording(
            tenant_id="t1",
            subject_id="s1",
            payload={"source_kind": "ECG", "lead": "Lead_I", "rate_hz": 250, "samples": [5.5] * 800, "consent_epoch": 1},
            gate_approved=True,
        )
        self.assertEqual(clipped["status"], "INCONCLUSIVE")

        ok = svc.evaluate_recording(
            tenant_id="t1",
            subject_id="s1",
            payload={"source_kind": "ECG", "lead": "Lead_I", "rate_hz": 250, "samples": [0.4] * 800, "consent_epoch": 1, "synthetic_irregular_rhythm": True},
            gate_approved=True,
        )
        self.assertEqual(ok["classification"], "AF_CANDIDATE_FOR_CLINICIAN_REVIEW")

    def test_emergency_surveillance_lease_expiry_and_idempotency(self) -> None:
        svc = EmergencySurveillanceService()
        armed = svc.manage_session(
            tenant_id="t1",
            subject_id="s1",
            payload={"action": "arm", "contracted_live_source": True, "recipients": ["caregiver-1"], "lease_seconds": 60},
            gate_approved=True,
            now=self.now,
        )
        self.assertEqual(armed["state"], SurveillanceState.ACTIVE)
        sid = str(armed["session_id"])

        # Trigger idempotent alert + acknowledge
        esc = svc.manage_session(
            tenant_id="t1",
            subject_id="s1",
            payload={"action": "trigger_event", "session_id": sid, "event_id": "ev-1"},
            gate_approved=True,
            now=self.now + timedelta(seconds=10),
        )
        self.assertEqual(esc["status"], "ESCALATED")
        dup = svc.manage_session(
            tenant_id="t1",
            subject_id="s1",
            payload={"action": "trigger_event", "session_id": sid, "event_id": "ev-1"},
            gate_approved=True,
            now=self.now + timedelta(seconds=12),
        )
        self.assertEqual(dup["status"], "DUPLICATE_IGNORED")

        # Lease expiry on a fresh session transitions ACTIVE -> DEGRADED_OFFLINE
        armed2 = svc.manage_session(
            tenant_id="t1",
            subject_id="s1",
            payload={"action": "arm", "contracted_live_source": True, "recipients": ["caregiver-1"], "lease_seconds": 30},
            gate_approved=True,
            now=self.now,
        )
        degraded = svc.manage_session(
            tenant_id="t1",
            subject_id="s1",
            payload={"action": "status", "session_id": armed2["session_id"]},
            gate_approved=True,
            now=self.now + timedelta(seconds=31),
        )
        self.assertEqual(degraded["state"], SurveillanceState.DEGRADED_OFFLINE)

    def test_medication_ocr_quarantine_dst_and_interactions_plus_disease_risk_and_fhir(self) -> None:
        med = MedicationService()
        ocr = med.record_medication(
            tenant_id="t1",
            subject_id="s1",
            payload={"source": "ocr", "confirmed": False, "ingredient_code": "warfarin", "dose_as_recorded": "5 mg"},
            gate_approved=True,
        )
        self.assertEqual(ocr["status"], "UNVERIFIED_PENDING_CONFIRMATION")

        # DST nonexistent spring-forward wall time (2026-03-08 02:30 America/New_York)
        dst_reject = med.record_medication(
            tenant_id="t1",
            subject_id="s1",
            payload={
                "source": "manual",
                "confirmed": True,
                "ingredient_code": "warfarin",
                "dose_as_recorded": "5 mg",
                "schedule_wall_iso": "2026-03-08T02:30:00",
                "timezone_iana": "America/New_York",
            },
            gate_approved=True,
        )
        self.assertEqual(dst_reject["status"], "AMBIGUOUS_OR_NONEXISTENT_DST_TIME")

        # Confirmed warfarin + ibuprofen triggers deterministic interaction flag
        med.record_medication(
            tenant_id="t1",
            subject_id="s1",
            payload={"source": "manual", "confirmed": True, "ingredient_code": "warfarin", "dose_as_recorded": "5 mg"},
            gate_approved=True,
        )
        inter = med.record_medication(
            tenant_id="t1",
            subject_id="s1",
            payload={"source": "manual", "confirmed": True, "ingredient_code": "ibuprofen", "dose_as_recorded": "200 mg"},
            gate_approved=True,
        )
        self.assertIn("MAJOR_BLEEDING_RISK_CLINICIAN_REVIEW", inter["interactions"])  # type: ignore[operator]

        # Disease risk OOD abstention & approved estimate
        dr = DiseaseRiskService()
        self.assertEqual(dr.estimate_risk(tenant_id="t1", subject_id="s1", target="incident_af", gate_approved=True, eligible_days=10)["status"], "ABSTAINED")
        self.assertEqual(dr.estimate_risk(tenant_id="t1", subject_id="s1", target="incident_af", gate_approved=True, eligible_days=45)["status"], "RESEARCH_ESTIMATE_ONLY")

        # Safety guard multilingual urgent check
        sg = ClinicalSafetyGuard()
        self.assertTrue(sg.screen_input("मुझे सीने में दर्द हो रहा है", locale_tag="hi-IN", emergency_contact="112").urgent_bypass)

        # FHIR R4 IPS Bundle export
        obs = CanonicalObservation(
            id=uuid4(),
            subject_id=uuid4(),
            connection_id=uuid4(),
            external_id="rhr-1",
            revision=1,
            metric_code="rhr",
            value_number=60.0,
            unit="bpm",
            method="vendor_summary",
            origin_kind=OriginKind.VENDOR_ESTIMATE,
            start_at=self.now - timedelta(hours=8),
            end_at=self.now - timedelta(hours=1),
            timezone_iana="Asia/Kolkata",
            local_day=self.now.date(),
            observed_at=self.now - timedelta(hours=1),
            received_at=self.now,
            available_at=self.now,
            quality_state=QualityState.SYNTHETIC,
            consent_version=1,
            payload_hash="h1",
        )
        bundle = FhirIpsExporter().export_ips_bundle(
            subject_id="s1", consent_granted=True, locale_tag="en-IN", observations=[obs], cutoff=self.now
        )
        self.assertEqual(bundle["resourceType"], "Bundle")
        self.assertEqual(len(bundle["entry"]), 2)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
