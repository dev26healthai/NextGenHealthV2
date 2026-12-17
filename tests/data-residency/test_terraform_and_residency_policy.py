"""Residency-Isolated Regional Cell & Terraform IaC Policy Tests (ARC-16, REG-08, GOP-08)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "checks"))
from _paths import REPO_ROOT, ensure_paths

ensure_paths()

from residency_verifier.policy import ResidencyPolicyVerifier


class TestTerraformAndResidencyPolicy(unittest.TestCase):
    def test_repository_terraform_cells_and_control_plane_pass_residency_policy(self) -> None:
        verifier = ResidencyPolicyVerifier(REPO_ROOT)
        errors = verifier.verify_all()
        self.assertEqual(errors, [], msg=f"Residency violations found: {errors}")

    def test_verifier_rejects_cross_region_failover_duplicate_kms_and_phi_in_control_plane(self) -> None:
        verifier = ResidencyPolicyVerifier(REPO_ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Bad cell with failover=true & duplicate KMS
            cells_dir = tmp_path / "cells"
            for name, failover in (("c1", True), ("c2", False)):
                d = cells_dir / name
                d.mkdir(parents=True)
                (d / "cell.json").write_text(
                    json.dumps(
                        {
                            "cell_id": name,
                            "synthetic_only": False,
                            "storage_isolation": True,
                            "cross_region_failover_allowed": failover,
                            "cross_region_replication_allowed": True,
                            "kms_key_alias": "alias/shared-kms",
                        }
                    ),
                    encoding="utf-8",
                )
            cell_errs = verifier.verify_cells(cells_dir)
            self.assertTrue(any("synthetic_only" in e for e in cell_errs))
            self.assertTrue(any("cross_region_failover_allowed" in e for e in cell_errs))
            self.assertTrue(any("cross_region_replication_allowed" in e for e in cell_errs))
            self.assertTrue(any("duplicate kms_key_alias" in e for e in cell_errs))

            # 2. Bad control plane allowing PHI
            cp_manifest = tmp_path / "cp.json"
            cp_manifest.write_text(
                json.dumps({"synthetic_only": True, "phi_allowed": True, "gate_registry_ref": "missing.json", "cells": []}),
                encoding="utf-8",
            )
            cp_errs = verifier.verify_control_plane(cp_manifest)
            self.assertTrue(any("phi_allowed=false" in e for e in cp_errs))

            # 3. Bad Terraform enabling multi_region KMS & live endpoints + PHI RDS in global control plane
            tf_dir = tmp_path / "tf"
            gcp_dir = tf_dir / "modules" / "global-control-plane"
            env_dir = tf_dir / "environments" / "synthetic"
            gcp_dir.mkdir(parents=True)
            env_dir.mkdir(parents=True)
            (gcp_dir / "bad.tf").write_text('resource "aws_rds_cluster" "bad" { multi_region = true }\n', encoding="utf-8")
            (env_dir / "bad.tf").write_text("enable_live_endpoints = true\ncross_region_failover_allowed = true\n", encoding="utf-8")
            tf_errs = verifier.verify_terraform(tf_dir)
            self.assertTrue(any("multi_region" in e for e in tf_errs))
            self.assertTrue(any("global-control-plane" in e for e in tf_errs))
            self.assertTrue(any("enable_live_endpoints" in e for e in tf_errs))
            self.assertTrue(any("cross-region failover/replication" in e for e in tf_errs))


if __name__ == "__main__":
    unittest.main()
