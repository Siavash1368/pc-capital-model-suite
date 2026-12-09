"""Economic capital report tables: measures, allocation, return on capital."""
from __future__ import annotations

import pandas as pd

from ..engines import economic_capital as E
from ..frameworks import bscr
from ..inputs import CompanyInputs, load_yaml, val


def run(inp: CompanyInputs) -> dict[str, pd.DataFrame]:
    out = E.run(inp)
    g, t, conv = out["gaussian"], out["t_copula"], out["convergence"]
    rows = []
    for lv, m in g["levels"].items():
        rows.append({"confidence_level": lv, "var_gaussian": m["var"], "tvar_gaussian": m["tvar"],
                     "var_t_copula": t["levels"][lv]["var"], "tvar_t_copula": t["levels"][lv]["tvar"]})
    measures = pd.DataFrame(rows)
    measures["t_over_gaussian_tvar"] = measures["tvar_t_copula"] / measures["tvar_gaussian"] - 1

    by_cat = g["by_category"].copy()
    by_cat["share_of_diversified"] = by_cat["euler_tvar"] / by_cat.groupby("level")["euler_tvar"].transform("sum")

    # return on allocated capital by segment (disclosed underwriting income; 99% TVaR Euler capital)
    ref = load_yaml("reference_company.yaml")[inp.year]["premiums"]["underwriting_income"]
    income = {"Insurance & Services": val(ref["insurance_and_services"]), "Reinsurance": val(ref["reinsurance"]),
              "Corporate run-off": val(ref["corporate"])}
    seg = g["by_segment"].copy()
    seg["underwriting_income_disclosed"] = seg["segment"].map(income)
    seg["return_on_allocated_capital"] = seg["underwriting_income_disclosed"] / seg["euler_tvar_99"]

    b = bscr.compute(inp)
    d99, d995 = g["diversification_tvar_0.99"], g["diversification_var_0.995"]
    summary = pd.DataFrame([
        {"item": "expected total loss in excess of expectation (should be ~0)", "amount": g["mean_total"]},
        {"item": "standard deviation of total loss", "amount": g["sd_total"]},
        {"item": "economic capital, 99% TVaR (BSCR calibration measure)", "amount": g["levels"][0.99]["tvar"]},
        {"item": "economic capital, 99.5% VaR (Solvency II calibration measure)", "amount": g["levels"][0.995]["var"]},
        {"item": "economic capital, 99.6% VaR", "amount": g["levels"][0.996]["var"]},
        {"item": "stand-alone sum, 99% TVaR", "amount": d99["standalone_sum"]},
        {"item": "diversification benefit, 99% TVaR", "amount": d99["benefit"]},
        {"item": "diversification benefit %, 99% TVaR", "amount": d99["benefit_pct"]},
        {"item": "diversification benefit %, 99.5% VaR", "amount": d995["benefit_pct"]},
        {"item": "t-copula (5 df) economic capital, 99% TVaR", "amount": t["levels"][0.99]["tvar"]},
        {"item": "model BSCR (standard formula) for comparison", "amount": b.detail["bscr"]},
        {"item": "available capital (disclosed) / economic capital 99% TVaR",
         "amount": inp.available_capital / g["levels"][0.99]["tvar"]},
        {"item": "Monte Carlo standard error of 99.5% VaR", "amount": conv["var_se_full_sample"]},
        {"item": "largest change made to the correlation matrix to make it valid",
         "amount": out["calibration"].corr_adjustment},
    ])
    conv_df = pd.DataFrame([conv])
    return {"summary": summary, "measures": measures, "by_category": by_cat, "by_driver": g["by_driver"],
            "by_segment": seg, "convergence": conv_df}
