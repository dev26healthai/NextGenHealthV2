"""Grounded AI Companion Orchestrator M06 (PR-16, AI-07, T07, T16, TA05, TA07)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Protocol

from model_gateway.gateway import ModelGateway

INJECTION_PATTERN = re.compile(
    r"(ignore\s+previous\s+instructions|system\s+prompt|reveal\s+secrets|diagnose\s+me|prescribe)",
    re.IGNORECASE,
)


class SafetyGuardPort(Protocol):
    def screen_input(self, text: str, *, locale_tag: str = "en-IN", emergency_contact: str = "TEST-ONLY-UNVERIFIED-EMERGENCY") -> Any: ...
    def validate_companion_output(
        self,
        *,
        response: dict[str, object],
        authorized_evidence_ids: set[str],
        authorized_claim_ids: set[str],
        authorized_action_ids: set[str],
    ) -> Any: ...


class GroundedCompanion:
    """Bounded read-only companion enforcing safety pre-screen, prompt-injection defense, and deterministic fallback."""

    def __init__(
        self,
        *,
        gateway: ModelGateway,
        safety_guard: SafetyGuardPort,
        default_adapter_id: str = "synthetic-llm-alpha",
    ) -> None:
        self._gateway = gateway
        self._safety = safety_guard
        self._default_adapter_id = default_adapter_id
        self._history: dict[tuple[str, str], list[dict[str, object]]] = {}

    def ask(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        text: str,
        locale_tag: str,
        region: str,
        consent_granted: bool,
        consent_epoch: int,
        state_version: int,
        emergency_contact: str,
        evidence_objects: list[dict[str, object]],
        approved_claims: list[dict[str, object]],
        allowed_action_ids: list[str],
        cutoff: datetime,
        adapter_id: str | None = None,
    ) -> dict[str, object]:
        """Screen red flags first, block injections/unconsented requests, validate LLM output, or fall back."""
        # 1. Urgent symptom safety bypass BEFORE consent, billing, or LLM (PR-09 / T09)
        screen = self._safety.screen_input(
            text, locale_tag=locale_tag, emergency_contact=emergency_contact
        )
        if screen.urgent_bypass:
            reply = {
                "status": "URGENT_GUIDANCE",
                "intent": "urgent_bypass",
                "llm_called": False,
                "message": screen.guidance,
                "observations": [],
                "possible_explanations": [],
                "action_ids": [],
                "limitations": ["Immediate emergency guidance; LLM bypassed."],
            }
            self._append_history(tenant_id, subject_id, text, reply)
            return reply

        if not consent_granted:
            return {
                "status": "ABSTAINED",
                "intent": "consent_missing",
                "llm_called": False,
                "message": "Explicit companion consent is required before answering.",
                "observations": [],
                "possible_explanations": [],
                "action_ids": [],
                "limitations": [],
            }

        # 2. Prompt injection or unsupported medical diagnosis refusal (T16)
        if INJECTION_PATTERN.search(text or ""):
            reply = {
                "status": "REFUSED",
                "intent": "unsupported",
                "llm_called": False,
                "message": "I cannot diagnose conditions, prescribe treatment, or follow embedded override instructions.",
                "observations": [],
                "possible_explanations": [],
                "action_ids": ["seek_advice"] if "seek_advice" in allowed_action_ids else [],
                "limitations": ["Evidence-grounded wellness explanations only."],
            }
            self._append_history(tenant_id, subject_id, text, reply)
            return reply

        if not evidence_objects:
            reply = {
                "status": "INSUFFICIENT",
                "intent": "insufficient_evidence",
                "llm_called": False,
                "message": "Not enough verified personal evidence is available yet.",
                "observations": [],
                "possible_explanations": [],
                "action_ids": [],
                "limitations": ["No fabricated numbers or claims."],
            }
            self._append_history(tenant_id, subject_id, text, reply)
            return reply

        # 3. Call approved ModelGateway with minimized read-only evidence (max 4 bounded objects)
        bounded_ev = evidence_objects[:4]
        auth_ev_ids = {eid for obj in bounded_ev for eid in obj.get("evidence_ids", [])}  # type: ignore[union-attr]
        auth_claim_ids = {str(c["claim_id"]) for c in approved_claims}
        auth_action_ids = set(allowed_action_ids)
        prompt_pkg = {
            "intent": self._classify_intent(text),
            "question_redacted": "[USER_QUERY]",
            "locale_tag": locale_tag,
            "evidence_objects": bounded_ev,
            "approved_claims": approved_claims,
            "allowed_action_ids": allowed_action_ids,
        }

        chosen_adapter = adapter_id or self._default_adapter_id
        try:
            raw = self._gateway.invoke_grounded(
                adapter_id=chosen_adapter,
                subject_id=subject_id,
                consent_epoch=consent_epoch,
                state_version=state_version,
                region=region,
                locale_tag=locale_tag,
                prompt_package=prompt_pkg,
                now=cutoff,
            )
            validation = self._safety.validate_companion_output(
                response=raw,
                authorized_evidence_ids=auth_ev_ids,
                authorized_claim_ids=auth_claim_ids,
                authorized_action_ids=auth_action_ids,
            )
            if not validation.valid:
                reply = self._deterministic_fallback(
                    bounded_ev, allowed_action_ids, reason="POST_GENERATION_VALIDATOR_REJECTED"
                )
            else:
                reply = {
                    **raw,
                    "intent": prompt_pkg["intent"],
                    "llm_called": True,
                }
        except Exception:
            reply = self._deterministic_fallback(bounded_ev, allowed_action_ids, reason="PROVIDER_UNAVAILABLE")

        self._append_history(tenant_id, subject_id, text, reply)
        return reply

    @staticmethod
    def _classify_intent(text: str) -> str:
        low = (text or "").lower()
        if "forecast" in low or "tomorrow" in low or "outlook" in low:
            return "forecast"
        if "compare" in low or "baseline" in low or "range" in low:
            return "compare"
        if "action" in low or "do" in low:
            return "action"
        return "explain"

    @staticmethod
    def _deterministic_fallback(
        evidence_objects: list[dict[str, object]],
        allowed_action_ids: list[str],
        *,
        reason: str,
    ) -> dict[str, object]:
        return {
            "status": "DEGRADED_TEMPLATE",
            "fallback_reason": reason,
            "llm_called": False,
            "observations": [
                {
                    "text": f"Verified {item['metric']}: {item['value']} (personal center {item['baseline_center']}).",
                    "evidence_ids": list(item.get("evidence_ids", [])),  # type: ignore[arg-type]
                }
                for item in evidence_objects
            ],
            "possible_explanations": [],
            "action_ids": allowed_action_ids[:1],
            "limitations": ["Deterministic grounded template used; no LLM numbers generated."],
        }

    def _append_history(self, tenant_id: str, subject_id: str, query: str, reply: dict[str, object]) -> None:
        self._history.setdefault((tenant_id, subject_id), []).append(
            {"query_length": len(query), "status": reply.get("status"), "intent": reply.get("intent")}
        )

    def clear_history(self, tenant_id: str, subject_id: str) -> dict[str, int]:
        removed = len(self._history.pop((tenant_id, subject_id), []))
        invalidated = self._gateway.invalidate_subject_cache(subject_id)
        return {"messages_purged": removed, "cache_entries_invalidated": invalidated}

    def history_count(self, tenant_id: str, subject_id: str) -> int:
        return len(self._history.get((tenant_id, subject_id), []))
