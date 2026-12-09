"""Bermuda Solvency Capital Requirement (BSCR), current basis, P&C business.

Formulas follow the BMA 2024 year-end handbook (Part D) and Schedule I of the
Insurance (Prudential Standards) (Insurance Group Solvency Requirement)
Amendment Rules 2024; see docs/bscr_formula_notes.md for page references. All
factors and matrices are read from config/frameworks/bscr.yaml.

    Basic BSCR = sqrt(c' R c),  c = (market, credit, P&C)
    BSCR       = Basic BSCR + operational - LAC DT
    ECR        = max(MSM, BSCR);  ratio = available capital / ECR

Simplifications (each listed in docs/limitations.md): no geographic
diversification, no multi-year premium, interest rate option 1, currency
charge from the proxy-BSCR term only, reinsurance credit charge on current
exposure only, concentration and man-made catastrophe charges not modelled.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from ..engines import cat as cat_engine
from ..engines.aggregation import aggregate
from ..inputs import CompanyInputs
from .base import CapitalResult, Params

BOND_CLASS = {"corporate_and_sovereign": "corporate_and_sovereign_bonds",
              "rmbs": "residential_mortgage_backed_securities",
              "cmbs_abs": "cmbs_and_asset_backed_securities"}


def _line_charge(exposure: dict[str, float], factors: dict, corr: dict) -> tuple[float, dict]:
    labels = corr["labels"]
    charges = {k: exposure.get(k, 0.0) * float(factors[k]) for k in labels}
    unknown = set(exposure) - set(labels)
    if unknown:
        raise KeyError(f"lines not in the BSCR line list: {sorted(unknown)}")
    return aggregate([charges[k] for k in labels], corr["matrix"]), charges


@lru_cache(maxsize=64)
def _cat_metrics(anchors: tuple, rate: float, n_years: int, seed: int) -> dict:
    zones = [cat_engine.calibrate_zone(name, p100, p250, rate) for name, p100, p250 in anchors]
    return cat_engine.summary(zones, cat_engine.simulate(zones, n_years, seed))


def cat_metrics(inp: CompanyInputs, gross: bool = False, n_years: int = 200_000,
                seed: int = 2026) -> dict:
    """Aggregate cat metrics from the synthetic event set, including the load
    for zones that are not disclosed."""
    src = inp.pml_gross if gross else inp.pml_net
    anchors = tuple((z, float(a), float(b)) for z, (a, b) in sorted(src.items()))
    m = _cat_metrics(anchors, float(inp.cat["event_rate_per_zone"]), n_years, seed)
    load = 1.0 + float(inp.cat["other_zones_load"])
    return {k: (v * load if isinstance(v, float) else v) for k, v in m.items()}


def premium_risk(inp: CompanyInputs, p: Params, aal_non_propcat: float) -> dict:
    agg, by_line = _line_charge(inp.premium_by_line,
                                p.get("premium_risk", "capital_factor_base_exposure_by_line"),
                                p.get("correlation_matrices", "premium_risk_lines_of_business"))
    cat_lr = p.get("premium_risk", "industry_catastrophe_loss_ratio")
    base = sum(v for k, v in inp.premium_by_line.items() if k != "property_catastrophe")
    avgpremcap = agg / base if base > 0 else 0.0
    adj = min(avgpremcap * aal_non_propcat / cat_lr, agg)
    return {"charge": agg - adj, "before_cat_adjustment": agg, "cat_adjustment": -adj,
            "by_line": by_line}


def reserve_risk(inp: CompanyInputs, p: Params) -> dict:
    agg, by_line = _line_charge(inp.reserve_by_line, p.get("reserve_risk", "capital_factor_by_line"),
                                p.get("correlation_matrices", "reserve_risk_lines_of_business"))
    return {"charge": agg, "by_line": by_line}


def catastrophe_risk(inp: CompanyInputs, p: Params) -> dict:
    net, gross = cat_metrics(inp), cat_metrics(inp, gross=True)
    cat_lr = p.get("premium_risk", "industry_catastrophe_loss_ratio")
    aal_non = net["aal"] * float(inp.cat["non_propcat_share_of_aal"])
    propcat_premium = inp.premium_by_line.get("property_catastrophe", 0.0)
    net_cat_prem = propcat_premium + aal_non / cat_lr
    net_pml, gross_pml = net["tvar_99_aggregate"], gross["tvar_99_aggregate"]
    collateral = float(inp.cat["collateral_for_cat_recoverables"])
    cr_pml = max(gross_pml - net_pml - 0.98 * collateral, 0.0) * 0.10
    natcat = max(net_pml - net_cat_prem + cr_pml, 0.0)
    total = float(np.hypot(natcat, inp.man_made_cat))
    return {"charge": total, "natural": natcat, "man_made": inp.man_made_cat, "net_pml_tvar99": net_pml,
            "gross_pml_tvar99": gross_pml, "net_cat_premium": net_cat_prem, "credit_on_pml": cr_pml,
            "aal": net["aal"], "aal_non_propcat": aal_non, "metrics_net": net}


def market_risk(inp: CompanyInputs, p: Params) -> dict:
    fi_factors = p.get("fixed_income_risk", "capital_factors_by_class_and_rating")
    fixed = 0.0
    for cls, buckets in inp.bonds.items():
        table = fi_factors[BOND_CLASS[cls]]
        fixed += sum(mv * float(table[str(r)] if str(r) in table else table[r]) for r, mv in buckets.items())
    cash_table = fi_factors["cash_and_cash_equivalents"]
    cash_f = float(cash_table[str(inp.cash_rating)] if str(inp.cash_rating) in cash_table
                   else cash_table[inp.cash_rating])
    cash_div = 1 - p.get("fixed_income_risk", "cash_diversification_adjustment_max") * (1 - inp.cash_largest_share)
    fixed += inp.cash * cash_f * cash_div

    shocks = p.get("equity_risk", "shocks_by_class")
    types = {t: 0.0 for t in ("type1", "type2", "type3", "type4")}
    for cls, mv in inp.equities.items():
        t = next(t for t in types if cls in shocks[t])
        types[t] += mv * float(shocks[t][cls])
    eq_corr = p.get("correlation_matrices", "equity_risk")
    equity = aggregate([types[k] for k in eq_corr["labels"]], eq_corr["matrix"])

    gap = max(1.0, abs(inp.asset_duration - inp.liability_duration))
    interest = inp.total_bonds * gap * p.get("interest_rate_liquidity_risk", "option_1_shock")
    currency = p.get("currency_risk", "default_shock") * inp.non_usd_liabilities * inp.prior_ecr_over_liabilities

    charges = {"fixed_income": fixed, "equity": equity, "interest": interest, "currency": currency,
               "concentration": inp.concentration}
    corr = p.get("correlation_matrices", "market_risk")
    a = p.get("correlation_matrices", "market_risk_parameter_a")["otherwise"]
    matrix = [[a if x == "A" else x for x in row] for row in corr["matrix"]]
    total = aggregate([charges[k] for k in corr["labels"]], matrix)
    return {"charge": total, **charges}


def credit_risk(inp: CompanyInputs, p: Params) -> dict:
    f = p.get("credit_risk", "capital_factors_receivables")
    receivables = (inp.receivables_due * f["in_course_of_collection"]
                   + inp.receivables_deferred * f["deferred_not_yet_due"])
    rf = p.get("credit_risk", "capital_factors_reinsurance_by_bscr_rating")
    reins = sum(mv * float(rf[str(r)] if str(r) in rf else rf[r]) for r, mv in inp.reinsurance_net.items())
    div = 1 - p.get("credit_risk", "reinsurance_diversification_adjustment_max") * (1 - inp.largest_reinsurer_share)
    return {"charge": receivables + reins * div, "receivables": receivables,
            "reinsurance": reins * div, "reinsurance_before_diversification": reins}


def compute(inp: CompanyInputs, params: Params | None = None) -> CapitalResult:
    p = params or Params("bscr")
    cat = catastrophe_risk(inp, p)
    prem = premium_risk(inp, p, cat["aal_non_propcat"])
    res = reserve_risk(inp, p)
    mkt = market_risk(inp, p)
    crd = credit_risk(inp, p)

    pc_corr = p.get("correlation_matrices", "p_and_c_risk")
    pc = aggregate([{"premium": prem["charge"], "reserve": res["charge"],
                     "catastrophe": cat["charge"]}[k] for k in pc_corr["labels"]], pc_corr["matrix"])
    top = p.get("correlation_matrices", "basic_bscr")
    basic = aggregate([{"market": mkt["charge"], "credit": crd["charge"], "p_and_c": pc}[k]
                       for k in top["labels"]], top["matrix"])
    operational = inp.operational_pct * basic
    bscr = basic + operational            # LAC DT taken as zero, see assumptions.yaml
    ecr = max(inp.disclosed_msm, bscr)
    tcl = p.get("capital_requirements", "target_capital_level_multiple_of_ecr") * ecr

    by_module = {"fixed_income": mkt["fixed_income"], "equity": mkt["equity"], "interest_rate": mkt["interest"],
                 "currency": mkt["currency"], "concentration": mkt["concentration"],
                 "credit": crd["charge"], "premium": prem["charge"], "reserve": res["charge"],
                 "catastrophe": cat["charge"], "operational": operational}
    return CapitalResult(
        framework="BSCR", required=ecr, available=inp.available_capital, by_module=by_module,
        detail={"market": mkt, "credit": crd, "premium": prem, "reserve": res, "catastrophe": cat,
                "p_and_c": pc, "basic_bscr": basic, "bscr": bscr, "msm": inp.disclosed_msm,
                "target_capital_level": tcl, "diversification": bscr - sum(by_module.values())},
        notes=["Approximation of the published standard formula on public inputs; not the company's filing."],
        params_used=dict(p.used))
