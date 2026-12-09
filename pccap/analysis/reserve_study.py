"""Reserve and premium risk study on the CAS Schedule P data.

Writes to data/processed/:
  reserve_backtest_companies.csv   one row per company, line and release
  reserve_backtest_summary.csv     coverage and bias by line and release
  reserve_risk_params.parquet/csv  volatility parameters by line
  premium_risk_params.csv          loss-ratio volatility by line
and the chart reports/reserve_backtest.png.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..engines import premium as P
from ..engines import reserve as R
from ..io import cas_lrdb as C
from ..io.manifest import ROOT

PROC = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"


def _lognormal_factor(cov: float, level: float = 0.995) -> float:
    """(quantile - mean) / mean for a lognormal with the given CoV."""
    return P.lognormal_excess(1.0, cov, level)


def run(n_boot: int = 10000, seed: int = 2026) -> dict[str, pd.DataFrame]:
    df = C.load_processed()
    bt_frames, summary, params = [], [], []
    for (line, release), g in df.groupby(["line", "release"]):
        squares = C.company_squares(g)
        bt = R.backtest_companies(squares)
        bt.insert(0, "release", release)
        bt.insert(0, "line", line)
        bt_frames.append(bt)

        ind_sq = C.industry_square(g)
        ind_bt = R.backtest_square(ind_sq)
        tri = C.upper(ind_sq)
        mw = R.merz_wuthrich(tri)
        boot = R.bootstrap_odp(tri, n_boot, seed)
        w = bt["predicted_reserve"]
        summary.append({
            "line": line, "release": release, "companies": len(bt),
            "share_inside_mack_95": bt["inside95"].mean(),
            "aggregate_error": bt["actual_runoff"].sum() / w.sum() - 1,
            "median_company_cov": bt["cov"].median(),
            "industry_predicted": ind_bt["predicted_reserve"],
            "industry_actual": ind_bt["actual_runoff"],
            "industry_error": ind_bt["error_ratio"],
            "industry_inside_mack_95": ind_bt["inside95"],
        })
        params.append({
            "line": line, "release": release, "companies": len(bt),
            "industry_reserve": mw["reserve"],
            "cov_ultimate_mack": mw["mack_ultimate_se"] / mw["reserve"],
            "cov_one_year_mw": mw["one_year_se"] / mw["reserve"],
            "one_year_share_of_ultimate": mw["one_year_se"] / mw["mack_ultimate_se"],
            "cov_bootstrap": boot["cov"],
            "bootstrap_var995_over_mean": boot["var_995"] / boot["mean"] - 1,
            "bootstrap_tvar995_over_mean": boot["tvar_995"] / boot["mean"] - 1,
            "median_company_cov_ultimate": bt["cov"].median(),
        })
    bt_all = pd.concat(bt_frames, ignore_index=True)
    summary = pd.DataFrame(summary)
    by_rel = pd.DataFrame(params)

    # one row per line: reserve-weighted average over the two releases
    rows = []
    for line, g in by_rel.groupby("line"):
        w = g["industry_reserve"] / g["industry_reserve"].sum()
        row = {"line": line, "line_name": C.LINE_NAMES[line], "companies": int(g["companies"].sum())}
        for col in ["cov_ultimate_mack", "cov_one_year_mw", "one_year_share_of_ultimate", "cov_bootstrap",
                    "bootstrap_var995_over_mean", "median_company_cov_ultimate"]:
            row[col] = float((g[col] * w).sum())
        row["factor_995_one_year_industry"] = _lognormal_factor(row["cov_one_year_mw"])
        row["factor_995_one_year_company"] = _lognormal_factor(
            row["median_company_cov_ultimate"] * row["one_year_share_of_ultimate"])
        sub = bt_all[bt_all["line"] == line]
        row["share_inside_mack_95"] = float(sub["inside95"].mean())
        row["aggregate_error"] = float(sub["actual_runoff"].sum() / sub["predicted_reserve"].sum() - 1)
        rows.append(row)
    res_params = pd.DataFrame(rows)
    prem_params = P.premium_risk_params(df)

    PROC.mkdir(parents=True, exist_ok=True)
    bt_all.to_csv(PROC / "reserve_backtest_companies.csv", index=False)
    summary.to_csv(PROC / "reserve_backtest_summary.csv", index=False)
    by_rel.to_csv(PROC / "reserve_risk_params_by_release.csv", index=False)
    res_params.to_parquet(PROC / "reserve_risk_params.parquet", index=False)
    res_params.to_csv(PROC / "reserve_risk_params.csv", index=False)
    prem_params.to_csv(PROC / "premium_risk_params.csv", index=False)
    chart(bt_all, summary)
    return {"backtest": bt_all, "summary": summary, "reserve_params": res_params,
            "premium_params": prem_params}


def chart(bt: pd.DataFrame, summary: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    REPORTS.mkdir(exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    ax = axes[0]
    for inside, color, label in [(True, "#2a6f97", "inside Mack 95% interval"),
                                 (False, "#c1121f", "outside")]:
        s = bt[bt["inside95"] == inside]
        ax.scatter(s["predicted_reserve"], s["actual_runoff"].clip(lower=1), s=12, alpha=0.6,
                   color=color, label=label)
    lim = [max(bt["predicted_reserve"].min(), 1), bt["predicted_reserve"].max()]
    ax.plot(lim, lim, color="black", lw=0.8)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Predicted reserve at valuation date (USD thousands)")
    ax.set_ylabel("Actual paid run-off to lag 10 (USD thousands)")
    ax.set_title("Chain-ladder reserve vs actual run-off, by company")
    ax.legend(frameon=False, fontsize=8)

    ax = axes[1]
    piv = summary.pivot(index="line", columns="release", values="share_inside_mack_95")
    piv = piv.reindex([l for l in C.LINE_NAMES if l in piv.index])
    x = np.arange(len(piv))
    for k, rel in enumerate(piv.columns):
        ax.bar(x + (k - 0.5) * 0.38, piv[rel].to_numpy(), width=0.38, label=f"AY {rel}",
               color=["#8ecae6", "#2a6f97"][k])
    ax.axhline(0.95, color="black", lw=0.8, ls="--")
    ax.text(len(piv) - 0.5, 0.96, "nominal 95%", ha="right", fontsize=8)
    ax.set_xticks(x); ax.set_xticklabels(piv.index, rotation=20)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Share of companies inside the interval")
    ax.set_title("Coverage of the Mack 95% interval")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(REPORTS / "reserve_backtest.png", dpi=150)
    plt.close(fig)
