"""Observability Redaction, SLO Budget Halts, No-PHI Notifications & psycopg3 RLS Repository Tests."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import ensure_paths

ensure_paths()

from notification_service.service import NotificationService
from observability.telemetry import SloTracker, TelemetryRedactor
from pg_repo.repository import PostgresRlsRepository


class _FakeCursor:
    def __init__(self, log: list[tuple[str, tuple[object, ...] | None]]) -> None:
        self._log = log

    def execute(self, sql: str, params: tuple[object, ...] | None = None) -> None:
        self._log.append((" ".join(sql.split()), params))

    def fetchall(self) -> list[tuple[object, ...]]:
        return [("obs-1", "rhr", 58.0, "bpm", "vendor_summary", "2026-12-18T00:00:00Z", "SYNTHETIC")]

    def __enter__(self) -> _FakeCursor:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class _FakeConnection:
    def __init__(self, log: list[tuple[str, tuple[object, ...] | None]]) -> None:
        self._log = log

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self._log)

    def __enter__(self) -> _FakeConnection:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestObservabilityNotificationsAndPgRls(unittest.TestCase):
    def test_telemetry_redactor_and_slo_error_budget_halt(self) -> None:
        redactor = TelemetryRedactor()
        clean = redactor.sanitize_event(
            correlation_id="corr-123",
            service="ingest",
            cell_id="cell-in-synthetic",
            cohort_id="cohort-A",
            attributes={"rhr": 68, "oauth_token": "secret", "latency_ms": 42},
        )
        self.assertEqual(clean["attributes"]["rhr"], "[REDACTED]")  # type: ignore[index]
        self.assertEqual(clean["attributes"]["oauth_token"], "[REDACTED]")  # type: ignore[index]
        self.assertEqual(clean["attributes"]["latency_ms"], 42)  # type: ignore[index]

        slo = SloTracker()
        self.assertEqual(slo.evaluate("core_api")["release_action"], "ALLOW")
        slo.record("core_api", success=True, count=990)
        slo.record("core_api", success=False, count=10)
        res = slo.evaluate("core_api")
        self.assertTrue(res["budget_exhausted"])
        self.assertEqual(res["release_action"], "RELEASE_HALT_BUDGET_EXHAUSTED")

    def test_no_phi_push_notifications_and_localized_support_routing(self) -> None:
        now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
        ns = NotificationService()
        self.assertEqual(
            ns.dispatch_routine_push(
                tenant_id="t1", subject_id="s1", pattern_key="rhr_shift", locale_tag="en-IN", local_hour=10, now=now
            )["reason"],
            "OPT_OUT",
        )
        ns.set_opt_in("t1", "s1", True)
        self.assertEqual(
            ns.dispatch_routine_push(
                tenant_id="t1", subject_id="s1", pattern_key="rhr_shift", locale_tag="en-IN", local_hour=23, now=now
            )["reason"],
            "QUIET_HOURS",
        )
        sent = ns.dispatch_routine_push(
            tenant_id="t1", subject_id="s1", pattern_key="rhr_shift", locale_tag="hi-IN", local_hour=10, now=now
        )
        self.assertTrue(sent["sent"])
        self.assertFalse(sent["contains_phi"])
        self.assertIn("स्वास्थ्य", str(sent["lock_screen_text"]))

        cooldown = ns.dispatch_routine_push(
            tenant_id="t1",
            subject_id="s1",
            pattern_key="rhr_shift",
            locale_tag="hi-IN",
            local_hour=10,
            now=now + timedelta(hours=12),
        )
        self.assertEqual(cooldown["reason"], "COOLDOWN_48H")

        ticket = ns.file_support_ticket(
            tenant_id="t1", market_code="JP", locale_tag="ja-JP", category="billing", summary="Receipt restore issue"
        )
        self.assertEqual(ticket["queue"], "support-jp-ja-jp")

    def test_psycopg3_rls_repository_sets_transaction_local_settings_and_uses_params(self) -> None:
        executed: list[tuple[str, tuple[object, ...] | None]] = []
        repo = PostgresRlsRepository(
            "postgresql://app_runtime@localhost/synthetic",
            connection_factory=lambda _dsn: _FakeConnection(executed),
        )
        repo.upsert_subject(
            tenant_id="t-1", subject_id="s-1", locale="en-IN", timezone_iana="Asia/Kolkata", consent_epoch=1
        )
        repo.insert_consent_event(
            event_id="ev-1",
            tenant_id="t-1",
            subject_id="s-1",
            purpose="sync",
            scopes_json='["rhr"]',
            policy_version="v1.6",
            granted=True,
            epoch=1,
        )
        rows = repo.fetch_observations(tenant_id="t-1", subject_id="s-1", metric_code="rhr")
        self.assertEqual(len(rows), 1)

        # Verify transaction-local RLS set_config was executed before every query with bound params (no SQLi)
        rls_calls = [item for item in executed if "set_config('app.tenant_id'" in item[0]]
        self.assertEqual(len(rls_calls), 3)
        self.assertTrue(all(params == ("t-1",) for _, params in rls_calls))


if __name__ == "__main__":
    unittest.main()
