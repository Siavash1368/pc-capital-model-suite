"""Risk aggregation: correlation-matrix square-root formula and helpers."""
from __future__ import annotations

import numpy as np


def check_correlation(matrix, tol: float = 1e-9) -> np.ndarray:
    """Return the matrix as an array after checking it is a valid correlation
    matrix: square, symmetric, unit diagonal, positive semidefinite."""
    m = np.asarray(matrix, dtype=float)
    if m.ndim != 2 or m.shape[0] != m.shape[1]:
        raise ValueError("correlation matrix must be square")
    if not np.allclose(m, m.T, atol=tol):
        raise ValueError("correlation matrix must be symmetric")
    if not np.allclose(np.diag(m), 1.0, atol=tol):
        raise ValueError("correlation matrix must have a unit diagonal")
    if np.linalg.eigvalsh(m).min() < -1e-8:
        raise ValueError("correlation matrix must be positive semidefinite")
    return m


def aggregate(charges, matrix) -> float:
    """sqrt(c' R c) for a vector of stand-alone charges c and correlation R."""
    c = np.asarray(charges, dtype=float)
    m = check_correlation(matrix)
    if c.shape != (m.shape[0],):
        raise ValueError("charges and matrix sizes differ")
    return float(np.sqrt(max(c @ m @ c, 0.0)))


def aggregate_labelled(charges: dict[str, float], labels: list[str], matrix) -> float:
    """Aggregate a dict of charges using the label order of the matrix."""
    missing = set(charges) - set(labels)
    if missing:
        raise KeyError(f"charges not in correlation labels: {sorted(missing)}")
    return aggregate([charges.get(k, 0.0) for k in labels], matrix)


def euler_allocation(charges, matrix) -> np.ndarray:
    """Contribution of each risk to the diversified total (sums to the total)."""
    c = np.asarray(charges, dtype=float)
    m = check_correlation(matrix)
    total = np.sqrt(max(c @ m @ c, 0.0))
    return c * (m @ c) / total if total > 0 else np.zeros_like(c)


def diversification(charges, total: float) -> float:
    """Diversification benefit as a (negative) amount: total - sum of charges."""
    return float(total - np.sum(np.asarray(charges, dtype=float)))
