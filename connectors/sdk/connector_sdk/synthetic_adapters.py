"""Synthetic Wearable Adapters A (v1/v2) & B (v1) + 90-Day Labeled Generator (DCR-01/04, PR-02)."""

from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5

from connector_contracts.sdk import (
    CapabilityReport,
    DeviceContext,
    PinnedSyncRequest,
    SyncPage,
)
from health_contracts.observation import CanonicalObservation, OriginKind, QualityState


def generate_synthetic_history(
    *,
    subject_id: UUID,
    connection_id: UUID,
    end_day: datetime,
    days: int = 90,
    consent_version: int = 1,
    rhr_base: float = 58.0,
    sleep_base: float = 435.0,
    steps_base: float = 7800.0,
    spike_last_days: int = 0,
    device_model: str | None = "fixture-watch-A",
    firmware: str | None = "fw-1.0.0",
) -> list[CanonicalObservation]:
    """Generate deterministic labeled SYNTHETIC multi-signal history (Blueprint p. 49)."""
    records: list[CanonicalObservation] = []
    end_utc = end_day.astimezone(timezone.utc)
    anchor = end_utc.replace(hour=7, minute=0, second=0, microsecond=0)
    if anchor > end_utc:
        anchor -= timedelta(days=1)

    for offset in range(days - 1, -1, -1):
        obs_end = anchor - timedelta(days=offset)
        obs_start = obs_end - timedelta(hours=7, minutes=30)
        day_idx = days - 1 - offset
        wave = math.sin(day_idx * 0.45)
        rhr_val = round(rhr_base + 1.5 * wave + (0.4 if day_idx % 7 in (5, 6) else 0.0), 2)
        if spike_last_days > 0 and offset < spike_last_days:
            rhr_val = round(rhr_val + 9.0, 2)
        sleep_val = round(max(240.0, sleep_base - 18.0 * wave + (25.0 if day_idx % 7 == 6 else 0.0)), 1)
        steps_val = float(round(max(1200.0, steps_base + 900.0 * math.cos(day_idx * 0.6))))
        hrv_val = round(max(18.0, 52.0 - 4.0 * wave - (11.0 if spike_last_days > 0 and offset < spike_last_days else 0.0)), 2)
        resp_val = round(14.5 + 0.4 * wave, 2)

        metrics = [
            ("rhr", rhr_val, "bpm", "vendor_summary", OriginKind.VENDOR_ESTIMATE),
            ("hrv_rmssd", hrv_val, "ms", "rmssd_overnight", OriginKind.MEASURED),
            ("sleep_duration", sleep_val, "min", "sleep_total", OriginKind.VENDOR_ESTIMATE),
            ("steps", steps_val, "count", "daily_step_sum", OriginKind.MEASURED),
            ("respiratory_rate", resp_val, "breaths/min", "overnight_rr", OriginKind.VENDOR_ESTIMATE),
        ]
        for metric_code, value, unit, method, origin_kind in metrics:
            ext_id = f"syn-{obs_end.date().isoformat()}-{metric_code}"
            obs_id = uuid5(subject_id, f"{connection_id}:{ext_id}:1")
            payload_hash = hashlib.sha256(f"{ext_id}:{value}:{unit}".encode("utf-8")).hexdigest()
            records.append(
                CanonicalObservation(
                    id=obs_id,
                    subject_id=subject_id,
                    connection_id=connection_id,
                    external_id=ext_id,
                    revision=1,
                    metric_code=metric_code,
                    value_number=value,
                    unit=unit,
                    method=method,
                    origin_kind=origin_kind,
                    device_model=device_model,
                    firmware=firmware,
                    start_at=obs_start,
                    end_at=obs_end,
                    timezone_iana="Asia/Kolkata",
                    local_day=obs_end.date(),
                    observed_at=obs_end,
                    received_at=obs_end + timedelta(minutes=2),
                    available_at=obs_end + timedelta(minutes=2),
                    quality_state=QualityState.SYNTHETIC,
                    consent_version=consent_version,
                    payload_hash=payload_hash,
                )
            )
    return records


class _BaseSyntheticAdapter:
    """Base synthetic adapter honoring the Connector Protocol without real vendor credentials."""

    def __init__(self, adapter_name: str, adapter_version: str, supported_metrics: list[str]) -> None:
        self.adapter_name = adapter_name
        self.adapter_version = adapter_version
        self.supported_metrics = list(supported_metrics)
        self._authorized_epochs: dict[str, int] = {}
        self._revoked: set[str] = set()
        self._outage = False

    def set_outage(self, down: bool) -> None:
        self._outage = down

    def discover(self, ctx: DeviceContext) -> CapabilityReport:
        digest = hashlib.sha256(f"{self.adapter_name}:{self.adapter_version}".encode("utf-8")).hexdigest()
        return CapabilityReport(
            source_id=ctx.source_id,
            supported_metrics=list(self.supported_metrics),
            adapter_version=self.adapter_version,
            connector_digest=f"sha256:{digest[:16]}",
        )

    def authorize(self, subject_id: str, scopes: list[str], consent_epoch: int) -> bool:
        if not scopes or consent_epoch < 0:
            return False
        self._revoked.discard(subject_id)
        self._authorized_epochs[subject_id] = consent_epoch
        return True

    def sync(self, req: PinnedSyncRequest) -> SyncPage:
        if self._outage:
            raise RuntimeError(f"Synthetic adapter {self.adapter_name} unavailable (simulated outage)")
        if req.source_id in self._revoked or req.subject_id in self._revoked:
            raise PermissionError("Source or subject revoked")
        try:
            subj_uuid = UUID(req.subject_id)
        except ValueError:
            subj_uuid = uuid5(UUID("00000000-0000-0000-0000-000000000001"), req.subject_id)
        conn_uuid = uuid5(UUID("00000000-0000-0000-0000-000000000002"), f"{req.source_id}:{self.adapter_version}")
        obs = generate_synthetic_history(
            subject_id=subj_uuid,
            connection_id=conn_uuid,
            end_day=req.as_of,
            days=3,
            consent_version=req.consent_epoch,
            device_model=f"{self.adapter_name}-device",
            firmware=f"fw-{self.adapter_version}",
        )
        filtered = [o.model_dump(mode="json") for o in obs if o.metric_code in self.supported_metrics]
        return SyncPage(
            records=filtered,
            next_cursor=None,
            complete=True,
            source_revision=req.profile_revision,
        )

    def health(self, source_id: str) -> dict[str, str]:
        return {
            "source_id": source_id,
            "adapter": self.adapter_name,
            "version": self.adapter_version,
            "status": "DEGRADED" if self._outage else "HEALTHY_SYNTHETIC",
        }

    def revoke(self, source_id: str) -> None:
        self._revoked.add(source_id)


class SyntheticAdapterA(_BaseSyntheticAdapter):
    """Coexisting Synthetic Adapter A (supports version 1.0 and 2.0 independently, DCR-04)."""

    def __init__(self, version: str = "1.0") -> None:
        super().__init__(
            adapter_name="synthetic-adapter-A",
            adapter_version=version,
            supported_metrics=["rhr", "hrv_rmssd", "sleep_duration", "steps", "respiratory_rate"],
        )


class SyntheticAdapterB(_BaseSyntheticAdapter):
    """Independent Synthetic Adapter B."""

    def __init__(self, version: str = "1.0") -> None:
        super().__init__(
            adapter_name="synthetic-adapter-B",
            adapter_version=version,
            supported_metrics=["rhr", "sleep_duration", "steps"],
        )
