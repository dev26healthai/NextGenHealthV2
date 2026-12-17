"""Learned Multivariate Pattern Engine M03 (Blueprint v1.6 Ch. 07, AI-03, TA03)."""

from __future__ import annotations

import math
from dataclasses import dataclass

# Non-independent vendor score pairs explicitly prohibited together (Blueprint p. 21)
NON_INDEPENDENT_METRICS = frozenset({"vendor_recovery_score", "readiness_score"})


@dataclass(frozen=True)
class MultivariateResult:
    status: str  # SCORED | INSUFFICIENT_DIMENSIONS | NON_INDEPENDENT_REJECTED
    mahalanobis_distance: float | None
    univariate_max_abs_z: float | None
    dimensions_used: list[str]
    dominant_signals: list[str]
    model_digest: str


class MultivariatePatternModel:
    """Shrinkage-covariance Mahalanobis scorer across >=3 independent residual dimensions."""

    MODEL_DIGEST = "sha256:m03-shrinkage-v1"

    def score(
        self,
        reference_rows: list[dict[str, float]],
        current_z_vector: dict[str, float],
        *,
        shrinkage: float = 0.25,
    ) -> MultivariateResult:
        """Compute regularized Mahalanobis distance on observed independent subspace vs univariate max-|z|."""
        dims = sorted(current_z_vector.keys())
        if any(d in NON_INDEPENDENT_METRICS for d in dims):
            return MultivariateResult(
                status="NON_INDEPENDENT_REJECTED",
                mahalanobis_distance=None,
                univariate_max_abs_z=None,
                dimensions_used=dims,
                dominant_signals=[],
                model_digest=self.MODEL_DIGEST,
            )

        usable_dims = [
            d for d in dims if sum(1 for row in reference_rows if d in row) >= 20
        ]
        if len(usable_dims) < 3:
            return MultivariateResult(
                status="INSUFFICIENT_DIMENSIONS",
                mahalanobis_distance=None,
                univariate_max_abs_z=None,
                dimensions_used=usable_dims,
                dominant_signals=[],
                model_digest=self.MODEL_DIGEST,
            )

        # Build complete-case reference rows for observed subspace
        complete_rows = [
            [row[d] for d in usable_dims]
            for row in reference_rows
            if all(d in row for d in usable_dims)
        ]
        if len(complete_rows) < 20:
            return MultivariateResult(
                status="INSUFFICIENT_DIMENSIONS",
                mahalanobis_distance=None,
                univariate_max_abs_z=None,
                dimensions_used=usable_dims,
                dominant_signals=[],
                model_digest=self.MODEL_DIGEST,
            )

        k = len(usable_dims)
        n = len(complete_rows)
        means = [sum(r[i] for r in complete_rows) / n for i in range(k)]

        # Ledoit-Wolf style diagonal shrinkage covariance: (1 - alpha) * S + alpha * I
        cov = [[0.0 for _ in range(k)] for _ in range(k)]
        for i in range(k):
            for j in range(k):
                s_ij = sum((r[i] - means[i]) * (r[j] - means[j]) for r in complete_rows) / max(1, n - 1)
                cov[i][j] = (1.0 - shrinkage) * s_ij + (shrinkage if i == j else 0.0)

        inv_cov = _invert_matrix(cov)
        vec = [current_z_vector[d] - means[idx] for idx, d in enumerate(usable_dims)]
        dist_sq = 0.0
        for i in range(k):
            for j in range(k):
                dist_sq += vec[i] * inv_cov[i][j] * vec[j]
        dist = math.sqrt(max(0.0, dist_sq))
        uni_max = max(abs(current_z_vector[d]) for d in usable_dims)
        dominant = sorted(usable_dims, key=lambda d: abs(current_z_vector[d]), reverse=True)

        return MultivariateResult(
            status="SCORED",
            mahalanobis_distance=round(dist, 4),
            univariate_max_abs_z=round(uni_max, 4),
            dimensions_used=usable_dims,
            dominant_signals=dominant,
            model_digest=self.MODEL_DIGEST,
        )


def _invert_matrix(matrix: list[list[float]]) -> list[list[float]]:
    """Gauss-Jordan inversion for small k x k covariance matrices."""
    n = len(matrix)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot] = aug[pivot], aug[col]
        diag = aug[col][col]
        if abs(diag) < 1e-12:
            diag = 1e-12
        aug[col] = [x / diag for x in aug[col]]
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(2 * n)]
    return [row[n:] for row in aug]
