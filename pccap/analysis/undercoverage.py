"""Why the Mack interval under-covers in the Schedule P back-test.

For each company the back-test gives a predicted reserve, a Mack standard
error and the actual run-off. Under Mack's lognormal approximation the
standardised error

    z = (ln(actual) - mu) / s,   s^2 = ln(1 + cv^2),  mu = ln(predicted) - s^2/2

should be standard normal. Its mean measures bias, its standard deviation
measures how much wider the true error is than the model's, and its root mean
square is the factor by which the standard error would need to be scaled for
the intervals to be calibrated on this sample.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from ..io.manifest import ROOT

PROC = ROOT / "data" / "processed"


def standardised_errors(bt: pd.DataFrame) -> pd.DataFrame:
    d = bt[(bt["actual_runoff"] > 0) & (bt["predicted_reserve"] > 0) & (bt["cov"] > 0)].copy()
    s2 = np.log1p(d["cov"] ** 2)
    d["z"] = (np.log(d["actual_runoff"]) - (np.log(d["predicted_reserve"]) - s2 / 2)) / np.sqrt(s2)
    return d


def _row(label: dict, d: pd.DataFrame, n_all: int) -> dict:
    z = d["z"]
    rms = float(np.sqrt(np.mean(z ** 2)))
    centred = float(z.std(ddof=1)) if len(z) > 1 else np.nan
    return {**label, "companies": n_all, "used": len(d),
            "coverage_95": float((z.abs() <= stats.norm.ppf(0.975)).mean()),
            "mean_z": float(z.mean()), "sd_z": centred, "rms_z": rms,
            "share_over_predicted": float((z < 0).mean()),
            # coverage if the interval were re-centred (bias removed) but not widened
            "coverage_95_bias_removed": float(((z - z.mean()).abs() <= stats.norm.ppf(0.975)).mean()),
            # coverage if the standard error were scaled by rms_z
            "coverage_95_after_scaling": float((z.abs() <= stats.norm.ppf(0.975) * rms).mean())}


def analyse(bt: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    if bt is None:
        bt = pd.read_csv(PROC / "reserve_backtest_companies.csv")
    d = standardised_errors(bt)
    by_line = pd.DataFrame([_row({"line": line}, g, int((bt["line"] == line).sum()))
                            for line, g in d.groupby("line")])
    by_release = pd.DataFrame([_row({"release": r}, g, int((bt["release"] == r).sum()))
                               for r, g in d.groupby("release")])
    d["size_tercile"] = pd.qcut(d["predicted_reserve"], 3, labels=["small", "medium", "large"])
    by_size = pd.DataFrame([_row({"size_tercile": str(t)}, g, len(g))
                            for t, g in d.groupby("size_tercile", observed=True)])
    overall = pd.DataFrame([_row({"scope": "all lines"}, d, len(bt))])
    PROC.mkdir(parents=True, exist_ok=True)
    by_line.to_csv(PROC / "reserve_undercoverage_by_line.csv", index=False)
    by_release.to_csv(PROC / "reserve_undercoverage_by_release.csv", index=False)
    by_size.to_csv(PROC / "reserve_undercoverage_by_size.csv", index=False)
    overall.to_csv(PROC / "reserve_undercoverage_overall.csv", index=False)
    return {"by_line": by_line, "by_release": by_release, "by_size": by_size, "overall": overall}


def scaling_by_line() -> dict[str, float]:
    """Back-test scaling factor (rms of z) by Schedule P line, at least 1."""
    p = PROC / "reserve_undercoverage_by_line.csv"
    df = pd.read_csv(p) if p.exists() else analyse()["by_line"]
    return {r.line: max(float(r.rms_z), 1.0) for r in df.itertuples()}
