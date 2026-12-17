"""Conformal Numerical Forecast Engine M04 for F01/F02 (Blueprint v1.6 Ch. 09, PR-15, AI-04)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta


class TemporalLeakageError(ValueError):
    """Raised when post-cutoff observations or future features leak into training/inference (T15)."""


@dataclass(frozen=True)
class ForecastOutput:
    target_id: str  # F01 | F02
    status: str  # READY | NOT_APPROVED | INSUFFICIENT_OR_OOD | UNCERTAIN
    reason_codes: list[str]
    horizon_start: datetime
    horizon_end: datetime
    point: float | None
    lower: float | None
    upper: float | None
    nominal_coverage: float
    comparator_mae: float | None
    model_mae: float | None
    model_digest: str
    as_of: datetime


WIDTH_CAPS = {
    "F01": 12.0,   # bpm (Ch. 17)
    "F02": 120.0,  # min (Ch. 17)
}


class ConformalForecastModel:
    """Chronological ridge-residual predictor with split conformal intervals and strict abstention."""

    MODEL_DIGEST = "sha256:m04-ridge-conformal-v1"

    def forecast(
        self,
        *,
        target_id: str,
        series: list[tuple[datetime, float]],
        cutoff: datetime,
        approved: bool,
        l2_reg: float = 1.0,
        alpha: float = 0.10,
        shadow_mode: bool = False,
    ) -> ForecastOutput:
        """Predict next-day F01 (RHR) or F02 (sleep_duration); abstain with None numbers on failure/unapproved."""
        horizon_start = cutoff
        horizon_end = cutoff + timedelta(hours=24 if target_id == "F01" else 36)

        if any(ts >= cutoff for ts, _ in series):
            raise TemporalLeakageError("Observation timestamp >= cutoff detected; training/inference aborted")

        if not approved and not shadow_mode:
            return self._abstain(target_id, "NOT_APPROVED", ["GATE_G4_NOT_PASSED"], horizon_start, horizon_end, cutoff)

        ordered = sorted(series, key=lambda pair: pair[0])
        if len(ordered) < 35:
            return self._abstain(
                target_id, "INSUFFICIENT_OR_OOD", ["MIN_HISTORY_NOT_MET"], horizon_start, horizon_end, cutoff
            )

        values = [float(v) for _, v in ordered]
        # Build chronological lag features: [1.0, lag1 - ref_mean, (lag1 - lag2), trailing7_mean - ref_mean]
        ref_mean = sum(values[:-1]) / max(1, len(values) - 1)
        xs: list[list[float]] = []
        ys: list[float] = []
        for idx in range(7, len(values)):
            lag1 = values[idx - 1]
            lag2 = values[idx - 2]
            trailing7 = sum(values[idx - 7 : idx]) / 7.0
            xs.append([1.0, lag1 - ref_mean, lag1 - lag2, trailing7 - ref_mean])
            ys.append(values[idx] - ref_mean)

        # Chronological split: 70% train, embargo=1 step, remainder calibration
        split_idx = max(10, int(len(xs) * 0.7))
        embargo = 1
        if split_idx + embargo + 5 >= len(xs):
            return self._abstain(
                target_id, "INSUFFICIENT_OR_OOD", ["INSUFFICIENT_CALIBRATION_WINDOW"], horizon_start, horizon_end, cutoff
            )

        train_x, train_y = xs[:split_idx], ys[:split_idx]
        cal_x, cal_y = xs[split_idx + embargo :], ys[split_idx + embargo :]

        weights = _fit_ridge(train_x, train_y, l2_reg=l2_reg)

        # Evaluate calibration residuals and naive persistence comparator MAE
        abs_residuals: list[float] = []
        comp_errors: list[float] = []
        for j, (fx, target_res) in enumerate(zip(cal_x, cal_y)):
            pred_res = sum(w * x for w, x in zip(weights, fx))
            abs_residuals.append(abs(target_res - pred_res))
            # Naive persistence comparator uses lag1 residual
            comp_errors.append(abs(target_res - fx[1]))

        n_cal = len(abs_residuals)
        k = math.ceil((n_cal + 1) * (1.0 - alpha))
        if k > n_cal:
            return self._abstain(
                target_id, "INSUFFICIENT_OR_OOD", ["CONFORMAL_K_EXCEEDS_N"], horizon_start, horizon_end, cutoff
            )

        q = sorted(abs_residuals)[k - 1]
        latest_lag1 = values[-1]
        latest_lag2 = values[-2]
        latest_tr7 = sum(values[-7:]) / 7.0
        cur_x = [1.0, latest_lag1 - ref_mean, latest_lag1 - latest_lag2, latest_tr7 - ref_mean]
        point = round(ref_mean + sum(w * x for w, x in zip(weights, cur_x)), 3)
        lower = round(point - q, 3)
        upper = round(point + q, 3)

        cap = WIDTH_CAPS.get(target_id, 20.0)
        if not (lower <= point <= upper) or (upper - lower) > cap or point <= 0:
            return self._abstain(
                target_id, "UNCERTAIN", ["INTERVAL_TOO_WIDE_OR_INVALID"], horizon_start, horizon_end, cutoff
            )

        return ForecastOutput(
            target_id=target_id,
            status="READY" if not shadow_mode else "SHADOW_READY",
            reason_codes=["CONFORMAL_VALID"],
            horizon_start=horizon_start,
            horizon_end=horizon_end,
            point=point,
            lower=lower,
            upper=upper,
            nominal_coverage=1.0 - alpha,
            comparator_mae=round(sum(comp_errors) / n_cal, 4),
            model_mae=round(sum(abs_residuals) / n_cal, 4),
            model_digest=self.MODEL_DIGEST,
            as_of=cutoff,
        )

    def _abstain(
        self,
        target_id: str,
        status: str,
        reasons: list[str],
        horizon_start: datetime,
        horizon_end: datetime,
        cutoff: datetime,
    ) -> ForecastOutput:
        return ForecastOutput(
            target_id=target_id,
            status=status,
            reason_codes=reasons,
            horizon_start=horizon_start,
            horizon_end=horizon_end,
            point=None,
            lower=None,
            upper=None,
            nominal_coverage=0.90,
            comparator_mae=None,
            model_mae=None,
            model_digest=self.MODEL_DIGEST,
            as_of=cutoff,
        )


def _fit_ridge(xs: list[list[float]], ys: list[float], l2_reg: float) -> list[float]:
    d = len(xs[0])
    xtx = [[0.0 for _ in range(d)] for _ in range(d)]
    xty = [0.0 for _ in range(d)]
    for row, y in zip(xs, ys):
        for i in range(d):
            xty[i] += row[i] * y
            for j in range(d):
                xtx[i][j] += row[i] * row[j]
    for i in range(1, d):  # do not penalize intercept
        xtx[i][i] += l2_reg
    # Solve via Gaussian elimination
    aug = [xtx[i][:] + [xty[i]] for i in range(d)]
    for col in range(d):
        pivot = max(range(col, d), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        diag = aug[col][col] if abs(aug[col][col]) > 1e-12 else 1e-12
        aug[col] = [val / diag for val in aug[col]]
        for r in range(d):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(d + 1)]
    return [aug[i][d] for i in range(d)]
