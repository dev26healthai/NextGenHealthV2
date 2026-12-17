"""M05 Within-Person Lag Relationship Discovery with Block Bootstrap & BH-FDR (Blueprint Ch. 09, PR-20)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class RelationshipEdge:
    feature_a: str
    feature_b: str
    lag_days: int
    n_pairs: int
    effect_slope: float | None
    ci_low: float | None
    ci_high: float | None
    raw_p_value: float | None
    bh_adjusted_p: float | None
    status: str  # SUPPORTED_OBSERVATIONAL | INSUFFICIENT_PAIRS | CONTRADICTORY_OR_NULL
    causal_claim_allowed: bool = False


class RelationshipDiscoveryModel:
    """Computes observational within-person lagged associations; never asserts causal claims."""

    MIN_PAIRED_DAYS = 30

    def discover(
        self,
        *,
        candidate_pairs: list[tuple[str, str, int, list[tuple[float, float]]]],
        bootstrap_iters: int = 120,
        fdr_alpha: float = 0.10,
        seed: int = 42,
    ) -> list[RelationshipEdge]:
        """Evaluate pre-defined (feature_a, feature_b, lag_days, paired_values) with BH-FDR control."""
        raw_results: list[dict[str, object]] = []
        rng = random.Random(seed)

        for feat_a, feat_b, lag, pairs in candidate_pairs:
            n = len(pairs)
            if n < self.MIN_PAIRED_DAYS:
                raw_results.append(
                    {
                        "feat_a": feat_a,
                        "feat_b": feat_b,
                        "lag": lag,
                        "n": n,
                        "slope": None,
                        "ci_low": None,
                        "ci_high": None,
                        "p": None,
                        "status": "INSUFFICIENT_PAIRS",
                    }
                )
                continue

            xs = [p[0] for p in pairs]
            ys = [p[1] for p in pairs]
            slope = _ols_slope(xs, ys)
            if slope is None:
                raw_results.append(
                    {
                        "feat_a": feat_a,
                        "feat_b": feat_b,
                        "lag": lag,
                        "n": n,
                        "slope": None,
                        "ci_low": None,
                        "ci_high": None,
                        "p": None,
                        "status": "CONTRADICTORY_OR_NULL",
                    }
                )
                continue

            # Circular block bootstrap (block length 5) preserving temporal dependence
            block_len = min(5, n)
            boot_slopes: list[float] = []
            for _ in range(bootstrap_iters):
                sample_pairs: list[tuple[float, float]] = []
                while len(sample_pairs) < n:
                    start = rng.randrange(0, n)
                    for k in range(block_len):
                        if len(sample_pairs) < n:
                            sample_pairs.append(pairs[(start + k) % n])
                b_slope = _ols_slope([p[0] for p in sample_pairs], [p[1] for p in sample_pairs])
                if b_slope is not None:
                    boot_slopes.append(b_slope)

            boot_slopes.sort()
            if len(boot_slopes) < 10:
                raw_results.append(
                    {
                        "feat_a": feat_a,
                        "feat_b": feat_b,
                        "lag": lag,
                        "n": n,
                        "slope": None,
                        "ci_low": None,
                        "ci_high": None,
                        "p": None,
                        "status": "CONTRADICTORY_OR_NULL",
                    }
                )
                continue

            ci_low = boot_slopes[max(0, int(0.025 * len(boot_slopes)))]
            ci_high = boot_slopes[min(len(boot_slopes) - 1, int(0.975 * len(boot_slopes)))]
            # Two-sided bootstrap p-value relative to zero
            same_sign = sum(1 for b in boot_slopes if (b >= 0 and slope >= 0) or (b <= 0 and slope <= 0))
            p_val = max(1.0 / (len(boot_slopes) + 1), 2.0 * (1.0 - (same_sign / len(boot_slopes))))
            p_val = min(1.0, p_val)

            raw_results.append(
                {
                    "feat_a": feat_a,
                    "feat_b": feat_b,
                    "lag": lag,
                    "n": n,
                    "slope": round(slope, 5),
                    "ci_low": round(ci_low, 5),
                    "ci_high": round(ci_high, 5),
                    "p": round(p_val, 5),
                    "status": "PENDING_FDR",
                }
            )

        # Benjamini-Hochberg FDR adjustment across testable hypotheses
        testable = [(idx, float(r["p"])) for idx, r in enumerate(raw_results) if r["p"] is not None]
        m = len(testable)
        bh_p: dict[int, float] = {}
        if m > 0:
            sorted_t = sorted(testable, key=lambda item: item[1])
            prev_adj = 1.0
            for rank in range(m, 0, -1):
                orig_idx, p_raw = sorted_t[rank - 1]
                adj = min(prev_adj, (p_raw * m) / rank)
                prev_adj = adj
                bh_p[orig_idx] = round(adj, 5)

        edges: list[RelationshipEdge] = []
        for idx, r in enumerate(raw_results):
            adj_p = bh_p.get(idx)
            status = str(r["status"])
            if status == "PENDING_FDR":
                ci_l = float(r["ci_low"])  # type: ignore[arg-type]
                ci_h = float(r["ci_high"])  # type: ignore[arg-type]
                consistent_sign = (ci_l > 0 and ci_h > 0) or (ci_l < 0 and ci_h < 0)
                status = (
                    "SUPPORTED_OBSERVATIONAL"
                    if (adj_p is not None and adj_p <= fdr_alpha and consistent_sign)
                    else "CONTRADICTORY_OR_NULL"
                )
            edges.append(
                RelationshipEdge(
                    feature_a=str(r["feat_a"]),
                    feature_b=str(r["feat_b"]),
                    lag_days=int(r["lag"]),  # type: ignore[arg-type]
                    n_pairs=int(r["n"]),  # type: ignore[arg-type]
                    effect_slope=r["slope"] if status == "SUPPORTED_OBSERVATIONAL" else None,  # type: ignore[arg-type]
                    ci_low=r["ci_low"] if status == "SUPPORTED_OBSERVATIONAL" else None,  # type: ignore[arg-type]
                    ci_high=r["ci_high"] if status == "SUPPORTED_OBSERVATIONAL" else None,  # type: ignore[arg-type]
                    raw_p_value=r["p"],  # type: ignore[arg-type]
                    bh_adjusted_p=adj_p,
                    status=status,
                    causal_claim_allowed=False,
                )
            )
        return edges


def _ols_slope(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n == 0:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    var_x = sum((x - mx) ** 2 for x in xs)
    if math.isclose(var_x, 0.0, abs_tol=1e-12):
        return None
    cov_xy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return cov_xy / var_x
