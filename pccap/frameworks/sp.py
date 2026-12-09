"""S&P Global Ratings insurer risk-based capital adequacy (2023 criteria): public-data proxy.

S&P's criteria article could not be read, so no S&P charge is used. Every charge is a
proxy built from data already in this repository (see docs/sp_formula_notes.md):

    reserve      lognormal, Schedule P coefficient of variation by line group
    premium      lognormal loss ratio, Schedule P mean and standard deviation by line group
    catastrophe  annual aggregate loss of the synthetic event set at 1/(1 - level), less the mean
    bond credit, equity, reinsurer credit
                 BMA BSCR factors x z(level) / (normal 99% TVaR multiple), capped at 100%

    market       = sqrt over (bond credit, equity)
    P&C          = sqrt over (premium, reserve, catastrophe)
    requirement  = sqrt over (market, reinsurer credit, P&C)       BMA correlations as a stand-in
    TAC          = GAAP shareholders' equity - intangible assets + change in available capital

Conventions: CapitalResult.required is the requirement at the highest confidence level
(99.99%), available is total adjusted capital (TAC), by_module holds the stand-alone
charges at that level. detail["requirement"], ["surplus"] and ["by_module_by_level"] are
keyed by confidence level in percent. All amounts are before tax. A change in
`inp.available_capital` relative to the disclosed base (stress loss, dividend, ...) moves
TAC by the same amount. Parameters: config/frameworks/sp_capital.yaml; assumptions:
config/assumptions_sp.yaml.
"""
from __future__ import annotations

import math

import pandas as pd
from scipy.stats import norm

from ..engines.aggregation import aggregate
from ..inputs import CompanyInputs, load_yaml
from .base import CapitalResult, Params
from .bscr import BOND_CLASS, cat_metrics

MODULES = ["reserve", "premium", "catastrophe", "bond_credit", "equity", "reinsurer_credit"]


def load_assumptions() -> dict:
    return {k: v["value"] for k, v in load_yaml("assumptions_sp.yaml").items()}


def lognormal_excess(cov: float, level: float) -> float:
    """Quantile at `level` (percent) of a unit-mean lognormal with the given CoV, less 1."""
    if cov <= 0:
        return 0.0
    sigma = math.sqrt(math.log1p(cov * cov))
    return math.exp(sigma * norm.ppf(level / 100.0) - 0.5 * sigma * sigma) - 1.0


def scale_factor(level: float, reference_tvar_level: float) -> float:
    """Normal quantile at `level` over the normal TVaR multiple at the reference level."""
    z_ref = norm.ppf(reference_tvar_level)
    return float(norm.ppf(level / 100.0) / (norm.pdf(z_ref) / (1.0 - reference_tvar_level)))


def _by_group(by_book: dict[str, float], mapping: dict, skip=()) -> dict[str, float]:
    out: dict[str, float] = {}
    for book, amount in by_book.items():
        if book in skip:
            continue
        for group, w in mapping[book].items():      # KeyError for a book with no mapping
            out[group] = out.get(group, 0.0) + max(float(amount), 0.0) * float(w)
    return out


def _line_aggregate(charges: dict[str, float], rho: float) -> float:
    keys = sorted(charges)
    if not keys:
        return 0.0
    matrix = [[1.0 if a == b else rho for b in keys] for a in keys]
    return aggregate([charges[k] for k in keys], matrix)


def _rating(table: dict, r):
    return float(table[str(r)] if str(r) in table else table[r])


def reserve_cov(p: Params, a: dict) -> dict[str, float]:
    basis, view = a["volatility_basis"], a["reserve_view"]
    if basis not in ("industry", "company_median") or view not in ("ultimate", "one_year"):
        raise ValueError(f"unknown volatility basis or reserve view: {basis}, {view}")
    if basis == "industry":
        return dict(p.get("reserve_risk", f"cov_{view}_industry"))
    cov = dict(p.get("reserve_risk", "cov_ultimate_company_median"))
    if view == "one_year":
        share = p.get("reserve_risk", "one_year_share_of_ultimate")
        cov = {k: v * share[k] for k, v in cov.items()}
    return cov


def premium_cov(p: Params, a: dict) -> tuple[dict[str, float], dict[str, float]]:
    if a["volatility_basis"] not in ("industry", "company_median"):
        raise ValueError(f"unknown volatility basis: {a['volatility_basis']}")
    mean = p.get("premium_risk", "mean_loss_ratio")
    sd = p.get("premium_risk", f"sd_loss_ratio_{a['volatility_basis']}")
    return dict(mean), {k: sd[k] / mean[k] for k in mean}


def tac_build(inp: CompanyInputs, a: dict) -> dict:
    """Total adjusted capital from disclosed figures. Items come from `inp.gaap` when
    present there, otherwise from config/reference_company.yaml for `inp.year`."""
    ref = load_yaml("reference_company.yaml").get(inp.year, {})
    bs = ref.get("balance_sheet", {})
    equity = float(inp.gaap["total_shareholders_equity"])
    if "intangible_assets" in inp.gaap:
        intangibles = float(inp.gaap["intangible_assets"])
    else:
        intangibles = float(bs["intangible_assets"]["value"]) if "intangible_assets" in bs else 0.0
    if "base_available_capital" in inp.gaap:
        base = float(inp.gaap["base_available_capital"])
    elif ref:
        base = float(ref["regulatory_capital"]["group"]["available_statutory_economic_capital_and_surplus"]["value"])
    else:
        base = float(inp.available_capital)
    deduct = intangibles if a["tac_deduct_intangible_assets"] else 0.0
    change = float(inp.available_capital) - base if a["tac_follows_available_capital"] else 0.0
    return {"gaap_total_shareholders_equity": equity, "less_intangible_assets": -deduct,
            "change_in_available_capital_vs_disclosed": change, "tac": equity - deduct + change,
            "disclosed_available_capital_base": base}


def charges_at(inp: CompanyInputs, p: Params, a: dict, level: float, cat: dict | None = None) -> dict:
    """Stand-alone charges and the diversified requirement at one confidence level (percent)."""
    mapping, rho = a["line_group_mapping"], float(a["cross_line_correlation"])

    cov = reserve_cov(p, a)
    res_lines = {g: x * lognormal_excess(cov[g], level) for g, x in _by_group(inp.reserve_by_book, mapping).items()}
    reserve = _line_aggregate(res_lines, rho)

    mean_lr, lr_cov = premium_cov(p, a)
    prem_exp = _by_group(inp.premium_by_book, mapping, skip=set(a["premium_risk_excluded_books"]))
    prem_lines = {g: x * mean_lr[g] * lognormal_excess(lr_cov[g], level) for g, x in prem_exp.items()}
    premium = _line_aggregate(prem_lines, rho)

    if cat is None:
        cat = cat_metrics(inp) if inp.pml_net else {}
    key = p.get("catastrophe_metric_by_level")[f"{level:g}"]
    catastrophe = max(float(cat.get(key, 0.0)) - float(cat.get("aal", 0.0)), 0.0)

    s = scale_factor(level, p.get("proxy_scaling", "reference_tvar_level"))
    cap = float(p.get("proxy_scaling", "factor_cap"))

    def f(base: float) -> float:
        return min(base * s, cap)

    bond_table = p.get("bond_credit_risk", "base_factors_by_class_and_rating")
    bond = sum(mv * f(_rating(bond_table[BOND_CLASS[cls]], r)) for cls, b in inp.bonds.items() for r, mv in b.items())
    if a["cash_in_bond_credit"]:
        bond += inp.cash * f(_rating(bond_table["cash_and_cash_equivalents"], inp.cash_rating))
    shocks = p.get("equity_risk", "base_shocks_by_class")
    equity = sum(mv * f(float(shocks[cls])) for cls, mv in inp.equities.items())
    rf = p.get("reinsurer_credit_risk", "base_factors_by_rating")
    reins = sum(mv * f(_rating(rf, r)) for r, mv in inp.reinsurance_net.items())

    by_module = {"reserve": reserve, "premium": premium, "catastrophe": catastrophe,
                 "bond_credit": bond, "equity": equity, "reinsurer_credit": reins}
    cm = p.get("correlation_matrices", "market")
    market = aggregate([by_module[k] for k in cm["labels"]], cm["matrix"])
    cp = p.get("correlation_matrices", "p_and_c")
    pc = aggregate([by_module[k] for k in cp["labels"]], cp["matrix"])
    top = p.get("correlation_matrices", "top_level")
    requirement = aggregate([{"market": market, "credit": reins, "p_and_c": pc}[k] for k in top["labels"]],
                            top["matrix"])
    return {"by_module": by_module, "market": market, "p_and_c": pc, "requirement": requirement,
            "reserve_by_group": res_lines, "premium_by_group": prem_lines, "scale": s}


def highest_level_met(tac: float, requirement: dict[float, float]) -> float | None:
    """Highest confidence level whose requirement does not exceed TAC (equality counts as met)."""
    met = [lvl for lvl, req in requirement.items() if tac >= req]
    return max(met) if met else None


def compute(inp: CompanyInputs, params: Params | None = None, assumptions: dict | None = None) -> CapitalResult:
    p = params or Params("sp_capital")
    a = assumptions if assumptions is not None else load_assumptions()
    levels = [float(x) for x in p.get("confidence_levels")]
    top_level = float(a["required_level"])
    if top_level not in levels:
        raise ValueError(f"required_level {top_level} is not one of the confidence levels {levels}")
    cat = cat_metrics(inp) if inp.pml_net else {}
    per = {lvl: charges_at(inp, p, a, lvl, cat) for lvl in levels}
    build = tac_build(inp, a)
    tac = build["tac"]
    requirement = {lvl: per[lvl]["requirement"] for lvl in levels}
    by_module = dict(per[top_level]["by_module"])
    return CapitalResult(
        framework="S&P capital adequacy (public-data proxy)", required=requirement[top_level], available=tac,
        by_module=by_module,
        detail={"requirement": requirement,
                "surplus": {lvl: tac - requirement[lvl] for lvl in levels},
                "highest_level_met": highest_level_met(tac, requirement),
                "tac_build": build,
                "by_module_by_level": {lvl: dict(per[lvl]["by_module"]) for lvl in levels},
                "diversification": {lvl: requirement[lvl] - sum(per[lvl]["by_module"].values()) for lvl in levels},
                "reserve_by_group": {lvl: per[lvl]["reserve_by_group"] for lvl in levels},
                "premium_by_group": {lvl: per[lvl]["premium_by_group"] for lvl in levels},
                "scale": {lvl: per[lvl]["scale"] for lvl in levels},
                "required_level": top_level,
                "volatility_basis": a["volatility_basis"], "reserve_view": a["reserve_view"]},
        notes=["Public-data proxy. No charge is taken from S&P's criteria; this is not S&P's model or S&P's view.",
               "required = requirement at the highest confidence level; all amounts before tax."],
        params_used=dict(p.used))


def summary_table(inp: CompanyInputs, params: Params | None = None, assumptions: dict | None = None) -> pd.DataFrame:
    """One row per confidence level: stand-alone charges, requirement, TAC and surplus."""
    r = compute(inp, params, assumptions)
    rows = []
    for lvl, req in r.detail["requirement"].items():
        mods = r.detail["by_module_by_level"][lvl]
        rows.append({"confidence_level": lvl, **{k: mods[k] for k in MODULES},
                     "undiversified": sum(mods.values()), "diversification": r.detail["diversification"][lvl],
                     "requirement": req, "tac": r.available, "surplus": r.detail["surplus"][lvl],
                     "met": r.available >= req})
    return pd.DataFrame(rows)
