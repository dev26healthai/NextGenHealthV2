"""Residency-Isolated Regional Cell & Terraform IaC Policy Verifier (ARC-16, REG-08, GOP-08)."""

from __future__ import annotations

import json
import re
from pathlib import Path


class ResidencyPolicyVerifier:
    """Validates cell isolation manifests, global control-plane zero-PHI boundaries, and Terraform HCL rules."""

    def __init__(self, repo_root: Path | None = None) -> None:
        self.repo_root = repo_root or Path(__file__).resolve().parents[3]

    def verify_cells(self, cells_dir: Path | None = None) -> list[str]:
        errors: list[str] = []
        root = cells_dir or (self.repo_root / "infrastructure" / "regional-cells")
        cell_files = sorted(root.glob("*/cell.json"))
        if not cell_files:
            return ["No regional cell manifests found."]

        seen_kms: set[str] = set()
        for cf in cell_files:
            data = json.loads(cf.read_text(encoding="utf-8"))
            cid = data.get("cell_id", cf.parent.name)
            if data.get("synthetic_only") is not True:
                errors.append(f"{cid}: synthetic_only must be true")
            if data.get("storage_isolation") is not True:
                errors.append(f"{cid}: storage_isolation must be true")
            if data.get("cross_region_failover_allowed") is not False:
                errors.append(f"{cid}: cross_region_failover_allowed must be false")
            if data.get("cross_region_replication_allowed") is not False:
                errors.append(f"{cid}: cross_region_replication_allowed must be false")
            kms = str(data.get("kms_key_alias", ""))
            if not kms:
                errors.append(f"{cid}: missing kms_key_alias")
            elif kms in seen_kms:
                errors.append(f"{cid}: duplicate kms_key_alias '{kms}' across cells")
            seen_kms.add(kms)
        return errors

    def verify_control_plane(self, manifest_path: Path | None = None) -> list[str]:
        errors: list[str] = []
        path = manifest_path or (self.repo_root / "infrastructure" / "global-control-plane" / "control_plane_manifest.json")
        if not path.is_file():
            return [f"Missing control plane manifest: {path}"]
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("synthetic_only") is not True:
            errors.append("Control plane must declare synthetic_only=true")
        if data.get("phi_allowed") is not False:
            errors.append("Global control plane must enforce phi_allowed=false (zero PHI)")
        gate_ref = self.repo_root / str(data.get("gate_registry_ref", ""))
        if not gate_ref.is_file():
            errors.append(f"Control plane gate_registry_ref not found: {data.get('gate_registry_ref')}")
        for cell_rel in data.get("cells", []):
            if not (self.repo_root / cell_rel).is_file():
                errors.append(f"Control plane referenced missing cell manifest: {cell_rel}")
        return errors

    def verify_terraform(self, tf_root: Path | None = None) -> list[str]:
        errors: list[str] = []
        root = tf_root or (self.repo_root / "infrastructure" / "terraform")
        tf_files = sorted(root.rglob("*.tf"))
        if not tf_files:
            return ["No Terraform .tf files found."]

        for tf in tf_files:
            text = tf.read_text(encoding="utf-8")
            rel = tf.as_posix()
            if text.count("{") != text.count("}"):
                errors.append(f"{rel}: unbalanced HCL braces")
            if re.search(r"\bmulti_region\s*=\s*true\b", text):
                errors.append(f"{rel}: multi_region KMS keys are prohibited in isolated cells")
            if "aws_s3_bucket_replication_configuration" in text:
                errors.append(f"{rel}: cross-region S3 replication resource prohibited")
            if "modules/global-control-plane" in rel and ("aws_rds_cluster" in text or "aws_s3_bucket" in text):
                errors.append(f"{rel}: PHI database or raw-vault storage prohibited in global-control-plane")
            if "environments/synthetic" in rel and re.search(r"cross_region_(?:failover|replication)_allowed\s*=\s*true", text):
                errors.append(f"{rel}: cross-region failover/replication cannot be enabled in synthetic environment")
            if "environments/synthetic" in rel and re.search(r"\benable_live_endpoints\s*=\s*true\b", text):
                errors.append(f"{rel}: enable_live_endpoints must be false")
        return errors

    def verify_all(self) -> list[str]:
        return [*self.verify_cells(), *self.verify_control_plane(), *self.verify_terraform()]
