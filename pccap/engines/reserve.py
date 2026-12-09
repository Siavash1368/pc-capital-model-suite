"""Reserve risk: chain-ladder, Mack (1993), ODP bootstrap, one-year view, back-test.

Triangle convention: square numpy array of cumulative amounts, rows = accident
years (oldest first), columns = development lags; cells below the latest
diagonal are NaN. No tail factor is applied: "ultimate" means the last lag in
the triangle (lag 10 for the CAS data).

References
- Mack, T. (1993), "Distribution-free calculation of the standard error of
  chain ladder reserve estimates", ASTIN Bulletin 23(2).
- England, P. and Verrall, R. (2002), "Stochastic claims reserving in general
  insurance", British Actuarial Journal 8(3).
- Merz, M. and Wuthrich, M. (2008), "Modelling the claims development result
  for solvency purposes", CAS E-Forum, Fall 2008.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats


# --------------------------------------------------------------------------
# Chain-ladder and Mack
# --------------------------------------------------------------------------
@dataclass
class MackResult:
    factors: np.ndarray        # f_j, j = 0..n-2 (volume weighted)
    sigma2: np.ndarray         # Mack variance parameters, j = 0..n-2
    latest: np.ndarray         # latest diagonal by accident year
    ultimate: np.ndarray       # projected ultimate by accident year
    reserve: np.ndarray        # ultimate - latest by accident year
    se_by_ay: np.ndarray       # Mack standard error of each accident-year reserve
    total_reserve: float
    total_se: float            # Mack standard error of the total reserve
    full: np.ndarray           # completed square

    @property
    def cov(self) -> float:
        return self.total_se / self.total_reserve if self.total_reserve > 0 else np.nan


def _check(tri: np.ndarray) -> int:
    tri = np.asarray(tri, dtype=float)
    n = tri.shape[0]
    if tri.shape != (n, n) or n < 4:
        raise ValueError("triangle must be square with at least 4 accident years")
    i, j = np.indices(tri.shape)
    if np.isnan(tri[i + j <= n - 1]).any():
        raise ValueError("upper triangle contains missing values")
    return n


def development_factors(tri: np.ndarray) -> np.ndarray:
    """Volume-weighted age-to-age factors."""
    n = _check(tri)
    f = np.empty(n - 1)
    for j in range(n - 1):
        rows = slice(0, n - j - 1)
        den = tri[rows, j].sum()
        f[j] = tri[rows, j + 1].sum() / den if den > 0 else 1.0
    return f


def complete(tri: np.ndarray, f: np.ndarray | None = None) -> np.ndarray:
    n = _check(tri)
    f = development_factors(tri) if f is None else f
    full = np.array(tri, dtype=float)
    for i in range(1, n):
        for j in range(n - i, n):
            full[i, j] = full[i, j - 1] * f[j - 1]
    return full


def mack_sigma2(tri: np.ndarray, f: np.ndarray) -> np.ndarray:
    n = tri.shape[0]
    s2 = np.zeros(n - 1)
    for j in range(n - 2):
        rows = slice(0, n - j - 1)
        c0, c1 = tri[rows, j], tri[rows, j + 1]
        ok = c0 > 0                       # rows with no paid loss yet carry no weight
        if ok.sum() > 1:
            s2[j] = np.sum(c0[ok] * (c1[ok] / c0[ok] - f[j]) ** 2) / (ok.sum() - 1)
    # Mack's extrapolation for the last development period
    a, b = s2[n - 3], s2[n - 4]
    s2[n - 2] = min(a * a / b, min(a, b)) if b > 0 else 0.0
    return s2


def mack(tri: np.ndarray) -> MackResult:
    """Mack (1993) chain-ladder reserves and standard errors."""
    n = _check(tri)
    tri = np.asarray(tri, dtype=float)
    f = development_factors(tri)
    s2 = mack_sigma2(tri, f)
    full = complete(tri, f)
    ult = full[:, -1]
    latest = np.array([tri[i, n - 1 - i] for i in range(n)])
    S = np.array([tri[: n - j - 1, j].sum() for j in range(n - 1)])
    ratio = np.divide(s2, f ** 2, out=np.zeros_like(s2), where=f > 0)

    mse = np.zeros(n)
    for i in range(1, n):
        js = np.arange(n - 1 - i, n - 1)
        mse[i] = ult[i] ** 2 * np.sum(ratio[js] * (1.0 / full[i, js] + 1.0 / S[js]))
    total = mse.sum()
    for i in range(1, n - 1):
        js = np.arange(n - 1 - i, n - 1)
        total += ult[i] * ult[i + 1:].sum() * np.sum(2.0 * ratio[js] / S[js])
    res = ult - latest
    return MackResult(f, s2, latest, ult, res, np.sqrt(mse), float(res.sum()),
                      float(np.sqrt(total)), full)


# --------------------------------------------------------------------------
# One-year view (Merz-Wuthrich 2008)
# --------------------------------------------------------------------------
def merz_wuthrich(tri: np.ndarray) -> dict:
    """Prediction error of the one-year claims development result (CDR).

    Returns the total one-year standard error and its process / parameter split
    (aggregate formula for the observable CDR, Merz & Wuthrich 2008).
    """
    n = _check(tri)
    tri = np.asarray(tri, dtype=float)
    m = mack(tri)
    f, s2, ult = m.factors, m.sigma2, m.ultimate
    I = n - 1
    q = np.divide(s2, f ** 2, out=np.zeros_like(s2), where=f > 0)   # sigma_j^2 / f_j^2
    S_I = np.array([tri[: I - j, j].sum() for j in range(I)])       # sum over rows 0..I-j-1
    diag = np.array([tri[I - j, j] for j in range(I)])              # C_{I-j, j}
    S_I1 = S_I + diag

    gamma, delta, ups, lam = (np.zeros(n) for _ in range(4))
    for i in range(1, n):
        d = I - i
        js = np.arange(d + 1, I)
        w = (diag[js] / S_I1[js]) ** 2 * q[js]
        phi = np.sum(w / diag[js])
        gamma[i] = (1 + q[d] / tri[i, d]) * np.prod(1 + q[js] * diag[js] / S_I1[js] ** 2) - 1
        delta[i] = q[d] / S_I[d] + np.sum(w / S_I[js])
        ups[i] = phi + q[d] / S_I1[d]
        lam[i] = tri[i, d] / S_I1[d] * q[d] / S_I[d] + np.sum(w / S_I[js])

    proc = np.sum(ult ** 2 * gamma)
    par = np.sum(ult ** 2 * delta)
    for i in range(1, n - 1):
        tail = ult[i] * ult[i + 1:].sum()
        proc += 2 * tail * ups[i]
        par += 2 * tail * lam[i]
    return {"one_year_se": float(np.sqrt(proc + par)), "process_se": float(np.sqrt(proc)),
            "parameter_se": float(np.sqrt(par)), "mack_ultimate_se": m.total_se,
            "reserve": m.total_reserve,
            "se_by_ay": np.sqrt(ult ** 2 * (gamma + delta))}


def simulate_one_year_cdr(tri: np.ndarray, n_sims: int = 20000, seed: int = 0) -> np.ndarray:
    """Simulate next year's diagonal under Mack's model with the fitted factors
    and re-reserve by chain-ladder. Returns the simulated total CDR.

    Used to check the process term of the Merz-Wuthrich formula.
    """
    n = _check(tri)
    tri = np.asarray(tri, dtype=float)
    m = mack(tri)
    rng = np.random.default_rng(seed)
    I = n - 1
    out = np.empty(n_sims)
    base_ult = m.ultimate[1:].sum()
    for s in range(n_sims):
        t = tri.copy()
        for i in range(1, n):
            j = I - i
            c = tri[i, j]
            t[i, j + 1] = c * m.factors[j] + np.sqrt(max(m.sigma2[j] * c, 0.0)) * rng.standard_normal()
        f_new = np.empty(n - 1)
        for j in range(n - 1):
            rows = slice(0, n - j)          # one more accident year than before
            f_new[j] = t[rows, j + 1].sum() / t[rows, j].sum()
        new_ult = 0.0
        for i in range(1, n):
            j = I - i + 1
            new_ult += t[i, j] * np.prod(f_new[j:])
        out[s] = base_ult - new_ult
    return out


# --------------------------------------------------------------------------
# ODP bootstrap (England & Verrall)
# --------------------------------------------------------------------------
def bootstrap_odp(tri: np.ndarray, n_sims: int = 10000, seed: int = 2026,
                  process: str = "gamma") -> dict:
    """Over-dispersed Poisson bootstrap of the chain-ladder reserve.

    Residual resampling gives estimation error; gamma noise with mean m and
    variance phi*m on each future incremental gives process error.
    Returns the simulated total reserve distribution and summary statistics.
    """
    n = _check(tri)
    tri = np.asarray(tri, dtype=float)
    rng = np.random.default_rng(seed)
    obs = ~np.isnan(tri)
    f = development_factors(tri)

    # fitted cumulative values: back-cast from the latest diagonal
    fit = np.full((n, n), np.nan)
    for i in range(n):
        d = n - 1 - i
        fit[i, d] = tri[i, d]
        for j in range(d - 1, -1, -1):
            fit[i, j] = fit[i, j + 1] / f[j]
    inc = np.diff(np.where(obs, tri, np.nan), axis=1, prepend=0.0)
    fit_inc = np.diff(fit, axis=1, prepend=0.0)
    mask = obs & (np.abs(fit_inc) > 0)
    resid = np.zeros((n, n))
    resid[mask] = (inc[mask] - fit_inc[mask]) / np.sqrt(np.abs(fit_inc[mask]))
    n_obs, n_par = int(obs.sum()), 2 * n - 1
    dof = n_obs - n_par
    phi = float(np.sum(resid[mask] ** 2) / dof)
    adj = resid[mask] * np.sqrt(n_obs / dof)
    adj = adj[np.abs(adj) > 1e-12]          # corner residuals are zero by construction
    adj = adj - adj.mean()

    # pseudo triangles
    draws = rng.choice(adj, size=(n_sims, n, n), replace=True)
    pseudo_inc = fit_inc + draws * np.sqrt(np.abs(fit_inc))
    pseudo_inc = np.where(obs, pseudo_inc, 0.0)
    pseudo = np.cumsum(pseudo_inc, axis=2)

    # refit factors per simulation
    fs = np.empty((n_sims, n - 1))
    for j in range(n - 1):
        rows = slice(0, n - j - 1)
        den = pseudo[:, rows, j].sum(axis=1)
        num = pseudo[:, rows, j + 1].sum(axis=1)
        fs[:, j] = np.where(den > 0, num / np.where(den > 0, den, 1.0), f[j])

    # forecast future incrementals from the ACTUAL latest diagonal, add process noise
    total = np.zeros(n_sims)
    for i in range(1, n):
        prev = np.full(n_sims, tri[i, n - 1 - i])
        for j in range(n - i, n):
            nxt = prev * fs[:, j - 1]
            mean_inc = nxt - prev
            if process == "gamma":
                a = np.abs(mean_inc) / phi
                noise = np.where(a > 0, rng.gamma(np.maximum(a, 1e-12), phi), 0.0)
                sim_inc = np.sign(mean_inc) * noise
            else:
                sim_inc = mean_inc
            total += sim_inc
            prev = nxt
    mean = float(total.mean())
    q995 = float(np.quantile(total, 0.995))
    tail = total[total >= q995]
    return {"reserve_cl": float(mack(tri).total_reserve), "mean": mean, "sd": float(total.std(ddof=1)),
            "cov": float(total.std(ddof=1) / mean) if mean > 0 else np.nan, "phi": phi,
            "var_995": q995, "tvar_995": float(tail.mean()),
            "q95": float(np.quantile(total, 0.95)), "q99": float(np.quantile(total, 0.99)),
            "sims": total}


# --------------------------------------------------------------------------
# Back-test on the lower triangle
# --------------------------------------------------------------------------
def lognormal_interval(mean: float, se: float, level: float = 0.95) -> tuple[float, float]:
    """Interval for the reserve outcome using Mack's lognormal approximation."""
    if mean <= 0 or se <= 0:
        return (mean, mean)
    s2 = np.log(1 + (se / mean) ** 2)
    mu = np.log(mean) - s2 / 2
    z = stats.norm.ppf(0.5 + level / 2)
    return float(np.exp(mu - z * np.sqrt(s2))), float(np.exp(mu + z * np.sqrt(s2)))


def backtest_square(sq: np.ndarray) -> dict:
    """Fit Mack on the upper triangle of a full square and compare with the
    actual run-off to the last lag."""
    n = sq.shape[0]
    tri = np.array(sq, dtype=float)
    i, j = np.indices(tri.shape)
    tri[i + j > n - 1] = np.nan
    m = mack(tri)
    actual = float(np.sum(sq[:, -1] - m.latest))
    lo, hi = lognormal_interval(m.total_reserve, m.total_se)
    return {"predicted_reserve": m.total_reserve, "mack_se": m.total_se, "cov": m.cov,
            "actual_runoff": actual, "lo95": lo, "hi95": hi,
            "inside95": bool(lo <= actual <= hi),
            "error_ratio": actual / m.total_reserve - 1 if m.total_reserve > 0 else np.nan,
            "latest_paid": float(m.latest.sum())}


def backtest_companies(squares: dict[int, np.ndarray]) -> pd.DataFrame:
    rows = []
    for code, sq in squares.items():
        try:
            r = backtest_square(sq)
        except (ValueError, ZeroDivisionError, FloatingPointError):
            continue
        if not np.isfinite(r["mack_se"]) or r["predicted_reserve"] <= 0:
            continue
        rows.append({"grcode": code, **r})
    return pd.DataFrame(rows)
