"""Contract & Gate DAG tests (Blueprint v1.6 Sprint 0)."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from pydantic import ValidationError
from connector_contracts.sdk import ObservedVersion, VersionOrigin
from event_contracts.envelope import EventEnvelope
from gate_registry.dag import GateApproval, GateRecord, GateRegistry
from health_contracts.observation import CanonicalObservation, OriginKind, QualityState


class TestContractsAndGates(unittest.TestCase):
    def test_gate_registry_loads_and_fails_closed(self) -> None:
        registry = GateRegistry.from_file(REPO_ROOT / "contracts" / "gates.json")
        self.assertEqual(len(registry.gate_ids), 21)
        for gid in registry.gate_ids:
            res = registry.evaluate(gid)
            self.assertFalse(res.allowed, f"Gate {gid} must fail closed in Sprint 0")
            self.assertIn(res.reason_code, {"NOT_PASSED", "MISSING_PREREQUISITE"})

    def test_gate_dag_rejects_cycles_and_expired_or_revoked_approvals(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        g0 = GateRecord(
            gate_id="G0",
            name="G0",
            prerequisites=[],
            required_signers=["eng"],
            status="PASSED",
            scope="synthetic",
            approval=GateApproval(
                signers=["eng"],
                evidence_digest="sha256:abc",
                scope="synthetic",
                expires_at=now + timedelta(days=30),
                revocation_epoch=1,
            ),
        )
        g1 = GateRecord(
            gate_id="G1",
            name="G1",
            prerequisites=["G0"],
            required_signers=["data", "privacy"],
            status="PASSED",
            scope="synthetic",
            approval=GateApproval(
                signers=["data", "privacy"],
                evidence_digest="sha256:def",
                scope="synthetic",
                expires_at=now - timedelta(minutes=1),
                revocation_epoch=1,
            ),
        )
        reg = GateRegistry({"G0": g0, "G1": g1})
        self.assertTrue(reg.evaluate("G0", now=now, current_revocation_epoch=1).allowed)
        # Revocation epoch bump immediately denies G0
        revoked = reg.evaluate("G0", now=now, current_revocation_epoch=2)
        self.assertFalse(revoked.allowed)
        self.assertEqual(revoked.reason_code, "REVOKED")
        # Expired G1 is denied
        expired = reg.evaluate("G1", now=now, current_revocation_epoch=1)
        self.assertFalse(expired.allowed)
        self.assertEqual(expired.reason_code, "EXPIRED")

        # Cycle rejected at construction
        cyclic_a = GateRecord(gate_id="A", name="A", prerequisites=["B"], required_signers=["x"], status="NOT_PASSED")
        cyclic_b = GateRecord(gate_id="B", name="B", prerequisites=["A"], required_signers=["x"], status="NOT_PASSED")
        with self.assertRaises(ValueError):
            GateRegistry({"A": cyclic_a, "B": cyclic_b})

    def test_event_envelope_matches_15_required_fields_and_forbids_extras(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        env = EventEnvelope(
            event_id="evt-001",
            event_type="ObservationUpserted",
            schema_version=1,
            tenant_ref="tenant-syn-1",
            subject_ref="subj-syn-1",
            aggregate_id="agg-1",
            aggregate_revision=1,
            occurred_at=now,
            available_at=now,
            trace_id="trace-001",
            causation_id=None,
            purpose="wellness_baseline",
            consent_epoch=1,
            region="ap-south-1-synthetic",
            payload_ref="vault://synthetic/obs/evt-001",
        )
        self.assertEqual(env.event_id, "evt-001")
        with self.assertRaises(ValidationError):
            EventEnvelope(**env.model_dump(), raw_health_payload={"rhr": 62})  # type: ignore[call-arg]

    def test_canonical_observation_invariants(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        obs = CanonicalObservation(
            id=uuid4(),
            subject_id=uuid4(),
            connection_id=uuid4(),
            external_id="ext-1",
            revision=1,
            metric_code="rhr",
            value_number=58.0,
            unit="bpm",
            method="vendor_summary",
            origin_kind=OriginKind.VENDOR_ESTIMATE,
            start_at=now - timedelta(hours=8),
            end_at=now,
            timezone_iana="Asia/Kolkata",
            local_day=now.date(),
            observed_at=now,
            received_at=now,
            available_at=now,
            quality_state=QualityState.SYNTHETIC,
            consent_version=1,
            payload_hash="sha256:synthetic",
        )
        self.assertEqual(obs.value_number, 58.0)

        # Reject NaN, inverted interval, and dual value_number + value_category
        with self.assertRaises(ValidationError):
            CanonicalObservation(**{**obs.model_dump(), "value_number": float("nan")})
        with self.assertRaises(ValidationError):
            CanonicalObservation(**{**obs.model_dump(), "end_at": obs.start_at - timedelta(minutes=1)})
        with self.assertRaises(ValidationError):
            CanonicalObservation(**{**obs.model_dump(), "value_category": "awake"})

    def test_connector_unknown_metadata_cannot_be_fabricated(self) -> None:
        now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
        unk = ObservedVersion(value=None, origin=VersionOrigin.UNKNOWN, observed_at=now)
        self.assertIsNone(unk.value)
        with self.assertRaises(ValidationError):
            ObservedVersion(value="guessed-fw-1.0", origin=VersionOrigin.UNKNOWN, observed_at=now)

    def test_openapi_has_65_operations_and_typed_contracts(self) -> None:
        openapi = json.loads((REPO_ROOT / "contracts" / "openapi.json").read_text(encoding="utf-8"))
        statuses: list[str] = []
        origins: list[str] = []
        for path_item in openapi["paths"].values():
            for op in path_item.values():
                statuses.append(op["x-contract-status"])
                origins.append(op["x-blueprint-origin-status"])
        self.assertEqual(len(statuses), 65)
        self.assertEqual(statuses.count("IMPLEMENTED_TYPED_SYNTHETIC"), 65)
        self.assertEqual(origins.count("INHERITED_TYPED_DRAFT"), 11)
        self.assertEqual(origins.count("TYPED_DRAFT_NOT_IMPLEMENTED"), 13)
        self.assertEqual(origins.count("INVENTORY_ONLY_FIELD_MAPPING_PENDING"), 41)


if __name__ == "__main__":
    unittest.main()
