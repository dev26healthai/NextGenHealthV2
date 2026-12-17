"""Opt-In Multilingual Voice Foundation with Confirmation & Opt-Out Purge (GHP-08, TGHP08)."""

from __future__ import annotations

import re
from uuid import uuid4

DRUG_OR_DOSE_AMBIGUITY = re.compile(r"\b(mg|ml|tablet|dose|warfarin|metformin|insulin)\b", re.IGNORECASE)


class VoiceFoundationService:
    """Handles opt-in voice transcripts safely with regional processor pinning and confirmation checks."""

    APPROVED_VOICE_PROCESSORS = {
        "ap-south-1-synthetic": frozenset({"en-IN", "hi-IN", "ar-AE", "ja-JP"}),
        "eu-central-1-synthetic": frozenset({"de-DE", "en-IN"}),
    }

    def __init__(self) -> None:
        self._voice_consent: dict[tuple[str, str], bool] = {}
        self._transcript_buffers: dict[tuple[str, str], list[dict[str, str]]] = {}

    def set_voice_consent(self, tenant_id: str, subject_id: str, opted_in: bool) -> dict[str, object]:
        key = (tenant_id, subject_id)
        self._voice_consent[key] = opted_in
        purged = 0
        if not opted_in:
            purged = len(self._transcript_buffers.pop(key, []))
        return {"opted_in": opted_in, "buffers_purged": purged}

    def process_transcript(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        region_cell: str,
        locale_tag: str,
        transcript: str,
        user_confirmed: bool = False,
    ) -> dict[str, object]:
        if not self._voice_consent.get((tenant_id, subject_id), False):
            return {"accepted": False, "reason_code": "VOICE_CONSENT_REQUIRED", "fallback": "TEXT_ALTERNATIVE"}

        allowed_locales = self.APPROVED_VOICE_PROCESSORS.get(region_cell, frozenset())
        if locale_tag not in allowed_locales:
            return {"accepted": False, "reason_code": "UNSUPPORTED_SPEECH_LOCALE_OR_CELL", "fallback": "TEXT_ALTERNATIVE"}

        # Never act autonomously on unconfirmed drug/dose/clinical transcripts (TGHP08)
        if DRUG_OR_DOSE_AMBIGUITY.search(transcript) and not user_confirmed:
            return {
                "accepted": False,
                "requires_confirmation": True,
                "reason_code": "CONFIRM_AMBIGUOUS_MEDICATION_TRANSCRIPT",
                "proposed_action_executed": False,
            }

        tid = str(uuid4())
        self._transcript_buffers.setdefault((tenant_id, subject_id), []).append({"id": tid, "locale": locale_tag})
        return {"accepted": True, "transcript_id": tid, "requires_confirmation": False, "proposed_action_executed": False}
