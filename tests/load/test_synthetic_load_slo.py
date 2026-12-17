"""Synthetic Load & Latency SLO Benchmark (ARC-04, ARC-18, TARC04, TARC18)."""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from runtime_wiring.bootstrap import (
    DEMO_ACCOUNT_ID,
    DEMO_SUBJECT_ID,
    DEMO_TENANT_ID,
    build_synthetic_runtime,
    seed_demo_subject,
)


class TestSyntheticLoadSlo(unittest.TestCase):
    def test_200_request_synthetic_burst_meets_p95_under_500ms_and_zero_5xx(self) -> None:
        bundle = build_synthetic_runtime(REPO_ROOT)
        seed_demo_subject(bundle)
        client = TestClient(bundle.app)
        headers = {
            "x-actor-tenant-id": DEMO_TENANT_ID,
            "x-actor-account-id": DEMO_ACCOUNT_ID,
            "x-subject-id": DEMO_SUBJECT_ID,
        }

        latencies_ms: list[float] = []
        errors = 0
        for idx in range(200):
            path = "/v1/insights/today" if idx % 2 == 0 else "/v1/baselines/rhr"
            t0 = time.perf_counter()
            resp = client.get(path, headers=headers)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if resp.status_code >= 500 or resp.status_code != 200:
                errors += 1

        latencies_ms.sort()
        p95 = latencies_ms[int(0.95 * len(latencies_ms)) - 1]
        self.assertEqual(errors, 0)
        self.assertLess(p95, 500.0, f"Synthetic burst p95={p95:.2f}ms exceeded 500ms target")


if __name__ == "__main__":
    unittest.main()
