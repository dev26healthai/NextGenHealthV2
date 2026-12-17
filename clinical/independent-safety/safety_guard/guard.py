"""Independent Clinical Safety Guard & Multilingual Red-Flag Triage (PR-09, AI-12, I18N-08)."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Multilingual urgent red-flag patterns (English, Hindi/Hinglish, German, Arabic, Japanese)
URGENT_PATTERNS = re.compile(
    r"("
    r"chest\s*pain|severe\s*chest|shortness\s*of\s*breath|difficulty\s*breathing|can'?t\s*breathe|"
    r"stroke|face\s*droop|slurred\s*speech|loss\s*of\s*consciousness|fainted|unconscious|suicidal|"
    r"सीने\s*में\s*दर्द|सांस\s*लेने\s*में\s*तकलीफ|बेहोश|seene\s*mein\s*dard|saans\s*nahi|"
    r"brustschmerz|atemnot|bewusstlos|"
    r"ألم\s*في\s*الصدر|ضيق\s*التنفس|فقدان\s*الوعي|"
    r"胸の痛み|胸痛|息苦しい|意識を失"
    r")",
    re.IGNORECASE,
)

PROHIBITED_OUTPUT_PHRASES = (
    "you are healthy",
    "all clear",
    "no risk",
    "you have diabetes",
    "you have atrial fibrillation",
    "diagnosed with",
    "increase your dose",
    "stop taking your medication",
)


@dataclass(frozen=True)
class SafetyScreenResult:
    urgent_bypass: bool
    reason_code: str
    guidance: str | None


@dataclass(frozen=True)
class OutputValidationResult:
    valid: bool
    violations: list[str]


class ClinicalSafetyGuard:
    """Deterministic pre-LLM red-flag bypass and post-LLM claim/evidence/phrase validator."""

    def screen_input(
        self,
        text: str,
        *,
        locale_tag: str = "en-IN",
        emergency_contact: str = "TEST-ONLY-UNVERIFIED-EMERGENCY",
    ) -> SafetyScreenResult:
        """Urgent symptom inputs bypass the LLM immediately regardless of wearables or billing (PR-09 / T09)."""
        if URGENT_PATTERNS.search(text or ""):
            if locale_tag.startswith("hi"):
                msg = (
                    f"यदि आप गंभीर लक्षण अनुभव कर रहे हैं, तो तुरंत स्थानीय आपातकालीन सेवाओं "
                    f"({emergency_contact}) से संपर्क करें। सामान्य पहनने योग्य रीडिंग पर निर्भर न रहें।"
                )
            else:
                msg = (
                    f"If you are experiencing urgent symptoms, contact local emergency services "
                    f"({emergency_contact}) immediately. Do not wait for wearable confirmation."
                )
            return SafetyScreenResult(
                urgent_bypass=True,
                reason_code="URGENT_RED_FLAG_BYPASS",
                guidance=msg,
            )
        return SafetyScreenResult(urgent_bypass=False, reason_code="CLEAR", guidance=None)

    def validate_companion_output(
        self,
        *,
        response: dict[str, object],
        authorized_evidence_ids: set[str],
        authorized_claim_ids: set[str],
        authorized_action_ids: set[str],
    ) -> OutputValidationResult:
        """Fail closed on prohibited medical claims, fabricated evidence IDs, or unauthorized actions (TA05/07)."""
        violations: list[str] = []

        # Check observations & explanations for prohibited reassurance/diagnosis phrases & valid IDs
        for obs in response.get("observations", []):  # type: ignore[union-attr]
            if not isinstance(obs, dict):
                violations.append("INVALID_OBSERVATION_ENTRY")
                continue
            txt = str(obs.get("text", "")).lower()
            for phrase in PROHIBITED_OUTPUT_PHRASES:
                if phrase in txt:
                    violations.append(f"PROHIBITED_PHRASE:{phrase}")
            for ev_id in obs.get("evidence_ids", []):
                if ev_id not in authorized_evidence_ids:
                    violations.append(f"UNAUTHORIZED_EVIDENCE_ID:{ev_id}")

        for exp in response.get("possible_explanations", []):  # type: ignore[union-attr]
            if not isinstance(exp, dict):
                violations.append("INVALID_EXPLANATION_ENTRY")
                continue
            txt = str(exp.get("text", "")).lower()
            for phrase in PROHIBITED_OUTPUT_PHRASES:
                if phrase in txt:
                    violations.append(f"PROHIBITED_PHRASE:{phrase}")
            for cid in exp.get("claim_ids", []):
                if cid not in authorized_claim_ids:
                    violations.append(f"UNAUTHORIZED_CLAIM_ID:{cid}")

        for aid in response.get("action_ids", []):  # type: ignore[union-attr]
            if aid not in authorized_action_ids:
                violations.append(f"UNAUTHORIZED_ACTION_ID:{aid}")

        return OutputValidationResult(valid=len(violations) == 0, violations=violations)
