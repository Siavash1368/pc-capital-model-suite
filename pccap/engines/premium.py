"""Premium risk: loss-ratio volatility by line from Schedule P.

Ultimate loss for an accident year = net incurred loss at development lag 10
(the last lag in the CAS data). Loss ratio = ultimate / net earned premium.
Volatility is measured at industry level (one loss ratio per accident year,
all kept companies summed) and at company level (median across companies of
each company's own standard deviation over accident years).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

Z995 = stats.norm.ppf(0.995)


def lognormal_excess(mean: float, sd: float, level: float = 0.995) -> float:
    """Quantile minus mean for a lognormal with the given mean and sd."""
    if mean <= 0 or sd <= 0:
        return 0.0
    s2 = np.log(1 + (sd / mean) ** 2)
    return float(np.exp(np.log(mean) - s2 / 2 + stats.norm.ppf(level) * np.sqrt(s2)) - mean)


# Source-data exceptions. In the 1998-2007 workers' compensation file, earned
# premium for accident year 2001 is about one fifth of the adjacent years for
# most companies while losses are in line, which gives loss ratios above 300%.
# The year is left out of loss-ratio statistics (see docs/data_sources.md).
EXCLUDED_ACCIDENT_YEARS = {("wkcomp", "1998-07"): [2001]}


def loss_ratios(df: pd.DataFrame, apply_exclusions: bool = True) -> pd.DataFrame:
    """One row per company and accident year with the lag-10 loss ratio."""
    last = df[df["lag"] == df["lag"].max()]
    out = last[["line", "release", "grcode", "ay", "incurred", "ep_net"]].copy()
    if apply_exclusions:
        for (line, release), years in EXCLUDED_ACCIDENT_YEARS.items():
            drop = (out["line"] == line) & (out["release"] == release) & out["ay"].isin(years)
            out = out[~drop]
    out["loss_ratio"] = out["incurred"] / out["ep_net"]
    return out


def premium_risk_params(df: pd.DataFrame, min_premium: float = 1000.0) -> pd.DataFrame:
    """Loss-ratio volatility and an implied 99.5% premium risk factor by line.

    min_premium (USD thousands) removes very small company-years from the
    company-level statistics, where loss ratios are dominated by single claims.
    """
    lr = loss_ratios(df)
    rows = []
    for line, g in lr.groupby("line"):
        ind = g.groupby("ay")[["incurred", "ep_net"]].sum()
        ind_lr = ind["incurred"] / ind["ep_net"]
        big = g[g["ep_net"] >= min_premium]
        per_co = big.groupby(["release", "grcode"])["loss_ratio"].agg(["mean", "std", "count"])
        per_co = per_co[per_co["count"] >= 8]
        mean_lr = float(g["incurred"].sum() / g["ep_net"].sum())
        sd_ind = float(ind_lr.std(ddof=1))
        sd_co = float(per_co["std"].median()) if len(per_co) else np.nan
        rows.append({
            "line": line, "accident_years": int(ind_lr.size), "companies": int(per_co.shape[0]),
            "mean_loss_ratio": mean_lr,
            "sd_industry": sd_ind, "sd_company_median": sd_co,
            "factor_995_industry": lognormal_excess(mean_lr, sd_ind),
            "factor_995_company": lognormal_excess(mean_lr, sd_co) if np.isfinite(sd_co) else np.nan,
        })
    return pd.DataFrame(rows)
