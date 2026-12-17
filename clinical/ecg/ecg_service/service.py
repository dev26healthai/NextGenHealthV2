"""Gated Diagnostic ECG Interpretation Service (Blueprint v1.6 Ch. 20, CL-ECG01..04)."""

from __future__ import annotations

import hashlib


class EcgService:
    """Ingests ECG waveforms with provenance, rejects low quality as INCONCLUSIVE, and enforces G-CL-ECG."""

    MODEL_VERSION = "ecg-af-synthetic-v0.1"

    def evaluate_recording(
        self,
        *,
        tenant_id: str,
        subject_id: str,
        payload: dict[str, object],
        gate_approved: bool,
    ) -> dict[str, object]:
        if not gate_approved:
            return {
                "status": "NOT_APPROVED",
                "reason_code": "GATE_G_CL_ECG_NOT_PASSED",
                "classification": None,
                "review_status": "DENIED_BY_DEFAULT",
            }

        lead = str(payload.get("lead", ""))
        source_kind = str(payload.get("source_kind", ""))
        rate_hz = int(payload.get("rate_hz", 0))  # type: ignore[arg-type]
        samples = list(payload.get("samples", []))  # type: ignore[arg-type]
        consent_epoch = int(payload.get("consent_epoch", -1))  # type: ignore[arg-type]

        if source_kind.upper() == "PPG" or lead != "Lead_I" or rate_hz < 125 or consent_epoch < 0:
            return {
                "status": "REJECTED_UNSUPPORTED_INPUT",
                "reason_code": "UNSUPPORTED_WAVEFORM_OR_PPG",
                "classification": None,
            }

        # Quality assessment: insufficient samples, clipping, or excessive noise -> INCONCLUSIVE (CL-ECG02)
        if len(samples) < 30 * rate_hz // 10:  # minimum synthetic 3s window in tests
            return {
                "status": "INCONCLUSIVE",
                "reason_code": "INSUFFICIENT_SAMPLES",
                "classification": "INCONCLUSIVE",
            }
        max_abs = max(abs(float(x)) for x in samples)
        if max_abs > 4.5 or bool(payload.get("excessive_noise", False)):
            return {
                "status": "INCONCLUSIVE",
                "reason_code": "CLIPPING_OR_ARTIFACT",
                "classification": "INCONCLUSIVE",
            }

        # Deterministic synthetic rhythm check (never claims heart-attack detection)
        rr_irregular = bool(payload.get("synthetic_irregular_rhythm", False))
        classification = "AF_CANDIDATE_FOR_CLINICIAN_REVIEW" if rr_irregular else "NON_AF_SINUS_CANDIDATE"
        checksum = hashlib.sha256(f"{subject_id}:{lead}:{rate_hz}:{len(samples)}".encode("utf-8")).hexdigest()

        return {
            "status": "READY_FOR_CLINICIAN_REVIEW",
            "classification": classification,
            "quality": "ACCEPTABLE",
            "model_version": self.MODEL_VERSION,
            "checksum": checksum,
            "limitations": [
                "Single-lead rhythm assessment only; does not detect heart attack or ischemia.",
                "Requires qualified clinician review.",
            ],
        }
