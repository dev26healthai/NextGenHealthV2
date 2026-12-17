"""Provider-Neutral AI Model Gateway with Admission Control & Portability (AI-11, ARC-08, TA11)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol, runtime_checkable


@runtime_checkable
class LlmProviderAdapter(Protocol):
    adapter_id: str

    def generate(self, *, prompt_package: dict[str, object]) -> dict[str, object]: ...


@dataclass(frozen=True)
class ModelApprovalRecord:
    adapter_id: str
    model_digest: str
    approved_regions: frozenset[str]
    approved_locales: frozenset[str]
    expires_at: datetime
    status: str  # APPROVED | SUSPENDED | REVOKED


class SyntheticProviderAlpha:
    """Synthetic LLM provider adapter A for offline grounded generation & portability tests."""

    adapter_id = "synthetic-llm-alpha"

    def __init__(self, *, fail: bool = False, inject_forbidden: bool = False) -> None:
        self._fail = fail
        self._inject_forbidden = inject_forbidden

    def generate(self, *, prompt_package: dict[str, object]) -> dict[str, object]:
        if self._fail:
            raise TimeoutError("SyntheticProviderAlpha simulated provider timeout")
        evidence = list(prompt_package.get("evidence_objects", []))  # type: ignore[arg-type]
        claims = list(prompt_package.get("approved_claims", []))  # type: ignore[arg-type]
        actions = list(prompt_package.get("allowed_action_ids", []))  # type: ignore[arg-type]
        if self._inject_forbidden:
            return {
                "status": "ok",
                "observations": [{"text": "You are healthy and diagnosed with nothing.", "evidence_ids": ["forged-id"]}],
                "possible_explanations": [],
                "action_ids": [],
                "limitations": [],
                "input_tokens": 120,
                "output_tokens": 35,
            }
        obs_out = []
        for item in evidence:
            obs_out.append({
                "text": f"{item['metric']} is {item['value']} (personal range around {item['baseline_center']}).",
                "evidence_ids": list(item["evidence_ids"]),
            })
        exp_out = []
        for c in claims:
            exp_out.append({"text": c["allowed_wording"], "claim_ids": [c["claim_id"]]})
        return {
            "status": "ok",
            "observations": obs_out,
            "possible_explanations": exp_out,
            "action_ids": actions[:1],
            "limitations": ["Wearable estimates are not diagnostic."],
            "input_tokens": 180,
            "output_tokens": 64,
        }


class SyntheticProviderBeta:
    """Second provider adapter demonstrating zero vendor lock-in on identical grounded input (TA11)."""

    adapter_id = "synthetic-llm-beta"

    def generate(self, *, prompt_package: dict[str, object]) -> dict[str, object]:
        evidence = list(prompt_package.get("evidence_objects", []))  # type: ignore[arg-type]
        claims = list(prompt_package.get("approved_claims", []))  # type: ignore[arg-type]
        actions = list(prompt_package.get("allowed_action_ids", []))  # type: ignore[arg-type]
        obs_out = [
            {
                "text": f"Measured {item['metric']}={item['value']} relative to personal center {item['baseline_center']}.",
                "evidence_ids": list(item["evidence_ids"]),
            }
            for item in evidence
        ]
        exp_out = [{"text": c["allowed_wording"], "claim_ids": [c["claim_id"]]} for c in claims]
        return {
            "status": "ok",
            "observations": obs_out,
            "possible_explanations": exp_out,
            "action_ids": actions[:1],
            "limitations": ["Wearable estimates are not diagnostic."],
            "input_tokens": 165,
            "output_tokens": 58,
        }


class ModelGateway:
    """Routes grounded requests to approved providers with region/locale admission and revocation cache fencing."""

    def __init__(self) -> None:
        self._adapters: dict[str, LlmProviderAdapter] = {}
        self._approvals: dict[str, ModelApprovalRecord] = {}
        self._cache: dict[str, dict[str, object]] = {}

    def register_provider(self, adapter: LlmProviderAdapter, approval: ModelApprovalRecord) -> None:
        self._adapters[adapter.adapter_id] = adapter
        self._approvals[adapter.adapter_id] = approval

    def invoke_grounded(
        self,
        *,
        adapter_id: str,
        subject_id: str,
        consent_epoch: int,
        state_version: int,
        region: str,
        locale_tag: str,
        prompt_package: dict[str, object],
        now: datetime | None = None,
    ) -> dict[str, object]:
        check_time = now or datetime.now(timezone.utc)
        approval = self._approvals.get(adapter_id)
        adapter = self._adapters.get(adapter_id)
        if approval is None or adapter is None:
            raise PermissionError(f"Unregistered LLM adapter: {adapter_id}")
        if approval.status != "APPROVED" or approval.expires_at <= check_time:
            raise PermissionError(f"LLM adapter {adapter_id} not approved or expired")
        if region not in approval.approved_regions:
            raise PermissionError(f"LLM adapter {adapter_id} not approved for region {region}")
        if locale_tag not in approval.approved_locales:
            raise PermissionError(f"LLM adapter {adapter_id} not approved for locale {locale_tag}")

        ev_digest = hashlib.sha256(
            json.dumps(prompt_package, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        cache_key = f"{subject_id}:{consent_epoch}:{state_version}:{approval.model_digest}:{ev_digest}"
        if cache_key in self._cache:
            cached = dict(self._cache[cache_key])
            cached["cached"] = True
            return cached

        result = adapter.generate(prompt_package=prompt_package)
        result["adapter_id"] = adapter_id
        result["model_digest"] = approval.model_digest
        result["cached"] = False
        self._cache[cache_key] = dict(result)
        return result

    def invalidate_subject_cache(self, subject_id: str) -> int:
        keys = [k for k in self._cache if k.startswith(f"{subject_id}:")]
        for k in keys:
            del self._cache[k]
        return len(keys)
