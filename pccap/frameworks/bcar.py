"""AM Best BCAR (Best's Capital Adequacy Ratio): an approximation on public inputs.

    BCAR = (available capital - net required capital) / available capital x 100
    NRC  = sqrt(B1^2 + B2^2 + B3^2 + (0.5 B4)^2 + (0.5 B4 + B5)^2 + B6^2 + B8^2) + B7

calculated at the 95, 99, 99.5 and 99.6 VaR levels and read against AM Best's
published assessment guide. The formula, levels, guide and the industry
baseline factor tables are read from AM Best's criteria procedures
(config/frameworks/am_best_bcar.yaml, page references in
docs/bcar_formula_notes.md). Everything that makes a baseline factor specific
to a rating unit is not public and is set to a neutral value or a stated
stand-in (config/assumptions_bcar.yaml). The output indicates level and
direction; it does not replicate AM Best's model or its published score.

Not modelled: growth charges, reserve deficiency, stability / profitability /
underwriting-cycle factors, the size adjustment to line correlations, country
investment class relativities, asset concentration, reinsurance dependence,
B7 business risk, equity credit for debt, analyst adjustments.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .. import inputs as I
from ..engines import cat as cat_engine
from ..inputs import CompanyInputs
from .base import CapitalResult, Params

NAME = "am_best_bcar"
LEVELS = (95.0, 99.0, 99.5, 99.6)
COMPONENTS = {"B1": "fixed_income", "B2": "equity", "B3": "interest_rate", "B4": "credit",
              "B5": "reserve", "B6": "premium", "B7": "business", "B8": "catastrophe"}


def _k(level: float) -> str:
    return f"{float(level):g}"


def _pick(table: dict, key):
    """Row of a table keyed by int or str (YAML may give either)."""
    if key in table:
        return table[key]
    if str(key) in table:
        return table[str(key)]
    raise KeyError(f"{key!r} not in {sorted(map(str, table))}")


def _at_year(row, year: float) -> float:
    """Linear interpolation in a factor row for years 1..10, clipped at the ends."""
    return float(np.interp(year, np.arange(1, len(row) + 1), row))


def load_assumptions() -> dict:
    return I.load_yaml("assumptions_bcar.yaml")


def _a(a: dict, *path):
    node = a
    for p in path:
        node = node[p]
    return node["value"]


# ---- formula ------------------------------------------------------------------
def net_required_capital(b: dict[str, float], credit_share: float = 0.5) -> float:
    """Covariance formula on a dict with keys B1..B8; B7 sits outside the root."""
    added = credit_share * b["B4"]          # share of credit risk added to reserves before squaring
    inside = (b["B1"] ** 2 + b["B2"] ** 2 + b["B3"] ** 2 + (b["B4"] - added) ** 2 + (added + b["B5"]) ** 2
              + b["B6"] ** 2 + b["B8"] ** 2)
    return float(np.sqrt(inside) + b["B7"])


def bcar_ratio(available: float, required: float) -> float:
    return (available - required) / available * 100.0 if available > 0 else float("nan")


def assessment(bcar_by_level: dict, thresholds: list[dict] | None = None) -> str:
    """Assessment category from BCAR at the four levels, per the published guide.

    thresholds: rows {assessment, level, above}, read top down; a row applies
    when BCAR at `level` is strictly above `above`. The last row (above = None)
    is the floor.
    """
    guide = thresholds if thresholds is not None else Params(NAME).get("assessment", "guide")
    scores = {float(k): float(v) for k, v in bcar_by_level.items()}
    for row in guide:
        if row["above"] is None or scores[float(row["level"])] > row["above"]:
            return row["assessment"]
    return guide[-1]["assessment"]


def stressed_assessment(standard: str, stressed_bcar: dict, tolerance: dict) -> dict:
    """Baseline reading of the stressed BCAR (catastrophe criteria, Exhibit C.2)."""
    rule = tolerance.get(standard)
    if rule is None:                       # Very Weak: nothing lower
        return {"standard": standard, "within_tolerance": True, "revised": standard}
    ok = float({float(k): v for k, v in stressed_bcar.items()}[float(rule["level"])]) > rule["above"]
    revised = standard if ok else rule.get("otherwise", f"lower than {standard} (not specified in the baseline table)")
    return {"standard": standard, "within_tolerance": bool(ok), "revised": revised}


# ---- catastrophe PML ----------------------------------------------------------
@lru_cache(maxsize=64)
def _oep(anchors: tuple, rate: float, n_years: int, seed: int, return_periods: tuple) -> tuple:
    zones = [cat_engine.calibrate_zone(name, p100, p250, rate) for name, p100, p250 in anchors]
    mx = cat_engine.simulate(zones, n_years, seed)["max:total"]
    return tuple(cat_engine.var(mx, 1 - 1 / rp) for rp in return_periods)


def cat_pml(inp: CompanyInputs, return_periods, gross: bool = False, n_years: int = 200_000,
            seed: int = 2026) -> dict[float, float]:
    """All-zones occurrence PML by return period from the synthetic event set
    (same zones, seed and other-zones load as the BSCR cat metrics)."""
    src = inp.pml_gross if gross else inp.pml_net
    rps = tuple(float(r) for r in return_periods)
    if not src:
        return {r: 0.0 for r in rps}
    anchors = tuple((z, float(a), float(b)) for z, (a, b) in sorted(src.items()))
    q = _oep(anchors, float(inp.cat["event_rate_per_zone"]), n_years, seed, rps)
    load = 1.0 + float(inp.cat.get("other_zones_load", 0.0))
    return {r: v * load for r, v in zip(rps, q)}


# ---- required capital components ----------------------------------------------
def fixed_income_risk(inp: CompanyInputs, p: Params, a: dict, level: float) -> dict:
    table = p.get("fixed_income", "bond_factors_by_rating_and_maturity")[_k(level)]
    gov = float(p.get("fixed_income", "government_bucket_factor")[_k(level)])
    rmap = _a(a, "investments", "bond_rating_map")
    maturity = float(np.clip(inp.asset_duration + _a(a, "investments", "bond_maturity_minus_duration_years"), 1, 10))
    bonds = 0.0
    for buckets in inp.bonds.values():
        for rating, mv in buckets.items():
            f = gov if int(rating) == 0 else _at_year(table[_pick(rmap, int(rating))], maturity)
            bonds += mv * f
    cash = inp.cash * p.get("fixed_income", "cash_factor")
    sor = p.get("fixed_income", "spread_of_risk_factor")
    return {"charge": (bonds + cash) * sor, "bonds": bonds * sor, "cash": cash * sor, "maturity_years": maturity}


def equity_risk(inp: CompanyInputs, p: Params, a: dict, level: float) -> dict:
    common = float(p.get("equity", "common_stock_baseline")[_k(level)])
    other = min(common * p.get("equity", "other_investments_multiplier"), 1.0)
    affiliate = p.get("equity", "affiliate_baseline_charge")
    treat = _a(a, "investments", "equity_class_treatment")
    by_class = {}
    for cls, mv in inp.equities.items():
        kind = treat.get(cls) or ("common_stock" if "listed" in cls and "unlisted" not in cls else "other_investments")
        f = {"common_stock": common, "other_investments": other, "affiliate": affiliate}[kind]
        by_class[cls] = mv * f
    return {"charge": float(sum(by_class.values())), "by_class": by_class}


def interest_rate_risk(inp: CompanyInputs, p: Params, a: dict, level: float, gross_pml: float) -> dict:
    rise = float(p.get("interest_rate", "rate_rise")[_k(level)])
    liquid = inp.total_bonds + inp.cash
    exposure = gross_pml / liquid if liquid > 0 else 1.0
    exposure = float(np.clip(exposure, p.get("interest_rate", "minimum_exposure_percentage"), 1.0))
    decline = inp.total_bonds * inp.asset_duration * rise
    return {"charge": decline * exposure, "market_value_decline": decline, "exposure_percentage": exposure}


def credit_risk(inp: CompanyInputs, p: Params, a: dict, level: float, extra_recoverable: dict | None = None) -> dict:
    table = p.get("credit", "reinsurance_factors_by_icr_and_year")[_k(level)]
    icr = _a(a, "credit", "reinsurer_icr_map")
    year = float(np.clip(inp.liability_duration, 1, 10))
    rec = dict(inp.reinsurance_net)
    for r, mv in (extra_recoverable or {}).items():
        rec[r] = rec.get(r, 0.0) + mv
    reins = sum(mv * _at_year(table[_pick(icr, int(r))], year) for r, mv in rec.items())
    receivables = (inp.receivables_due + inp.receivables_deferred) * p.get("credit", "receivables_factor")
    return {"charge": reins + receivables, "reinsurance": reins, "receivables": receivables, "collection_year": year}


def _by_line(by_book: dict[str, float], mapping: dict) -> dict[str, float]:
    out: dict[str, float] = {}
    for book, amount in by_book.items():
        if book not in mapping:
            raise KeyError(f"book {book!r} has no Schedule P line mapping in assumptions_bcar.yaml")
        for line, w in mapping[book].items():
            out[line] = out.get(line, 0.0) + max(amount, 0.0) * w
    return out


def _aggregate(charges: dict[str, float], corr: dict) -> float:
    """sqrt(c' R c) with the published line matrix. The matrix is used as printed
    (it is not positive semidefinite); charges are non-negative, so the form is positive."""
    unknown = set(charges) - set(corr["labels"])
    if unknown:
        raise KeyError(f"lines not in the BCAR line list: {sorted(unknown)}")
    c = np.array([charges.get(k, 0.0) for k in corr["labels"]], dtype=float)
    return float(np.sqrt(max(c @ np.asarray(corr["matrix"], dtype=float) @ c, 0.0)))


def carried_reserves_by_line(inp: CompanyInputs, a: dict) -> dict[str, float]:
    """Carried (US GAAP) net reserves by Schedule P line from the BSCR reserve inputs."""
    ebs, gaap = inp.gaap.get("ebs_best_estimate_net_loss"), inp.gaap.get("net_reserves")
    ratio = gaap / ebs if ebs and gaap else 1.0
    return {k: v * ratio for k, v in _by_line(inp.reserve_by_book, _a(a, "schedule_p_line_mapping")).items()}


def adjusted_reserves_by_line(inp: CompanyInputs, p: Params, a: dict, extra: dict | None = None) -> tuple[dict, dict]:
    """(carried, adjusted) reserves by line; adjusted = carried x deficiency x discount factor."""
    carried = carried_reserves_by_line(inp, a)
    for line, x in (extra or {}).items():
        carried[line] = carried.get(line, 0.0) + x
    disc = p.get("reserve", "discount_factor_by_line")
    deficiency = _a(a, "reserves", "deficiency_factor")
    return carried, {k: v * deficiency * float(disc[k]) for k, v in carried.items()}


def _underwriting(exposure: dict, sized_by: dict, p: Params, a: dict, section: str, level: float, scale: float) -> dict:
    size = _a(a, "size_category")
    factors = p.get(section, "baseline_factors_by_size_and_line")[size]
    corr = p.get(section, "line_correlation")
    by_line = {k: v * float(_pick(factors, k)[_k(level)]) * scale for k, v in exposure.items()}
    agg = _aggregate(by_line, corr)
    large = p.get(section, "large_size_threshold_usd_m")
    below = sorted(k for k, v in sized_by.items() if 0 < v < float(large[k])) if size == "large" else []
    return {"charge": agg, "by_line": by_line, "undiversified": float(sum(by_line.values())),
            "lines_below_large_threshold": below}


def reserve_risk(inp: CompanyInputs, p: Params, a: dict, level: float, extra: dict | None = None) -> dict:
    carried, adjusted = adjusted_reserves_by_line(inp, p, a, extra)
    scale = _a(a, "reserves", "stability_factor") * _a(a, "reserves", "growth_factor")
    out = _underwriting(adjusted, carried, p, a, "reserve", level, scale)
    return {**out, "carried": float(sum(carried.values())), "adjusted": float(sum(adjusted.values()))}


def premium_risk(inp: CompanyInputs, p: Params, a: dict, level: float) -> dict:
    nwp = _by_line(inp.premium_by_book, _a(a, "schedule_p_line_mapping"))
    scale = _a(a, "premiums", "profitability_factor") * _a(a, "premiums", "growth_factor")
    return _underwriting(nwp, nwp, p, a, "premium", level, scale)


def business_risk(p: Params, a: dict) -> float:
    return _a(a, "business_risk", "off_balance_sheet_exposure") * p.get("business_risk", "off_balance_sheet_factor")


# ---- available capital --------------------------------------------------------
def _reported_capital(inp: CompanyInputs) -> dict:
    """Reported capital, intangibles and the change in inp.available_capital since the base case."""
    ref = I.load_yaml("reference_company.yaml")
    if inp.year in ref and "total_shareholders_equity" in inp.gaap:
        y = ref[inp.year]
        base = I.val(y["regulatory_capital"]["group"]["available_statutory_economic_capital_and_surplus"])
        intangibles = inp.gaap.get("intangible_assets", I.val(y["balance_sheet"]["intangible_assets"]))
        return {"reported_capital": float(inp.gaap["total_shareholders_equity"]), "intangibles": float(intangibles),
                "change_in_available_capital": float(inp.available_capital - base),
                "basis": "US GAAP total shareholders' equity"}
    return {"reported_capital": float(inp.available_capital), "intangibles": float(inp.gaap.get("intangible_assets", 0.0)),
            "change_in_available_capital": 0.0, "basis": "inp.available_capital (year not in reference_company.yaml)"}


def available_capital(inp: CompanyInputs, p: Params, a: dict) -> dict:
    """AM Best-style available capital from disclosed US GAAP equity. Adjustments
    taken: change in inp.available_capital (stress / action), intangibles, loss
    reserve equity after tax. Zero by assumption: unearned premium equity, fixed
    income equity, equity credit for debt, deferred tax asset deduction."""
    base = _reported_capital(inp)
    carried, adjusted = adjusted_reserves_by_line(inp, p, a)
    pre_tax = float(sum(carried.values()) - sum(adjusted.values()))
    reserve_equity = pre_tax * (1.0 - inp.tax_rate)
    deduct = p.get("available_capital", "goodwill_and_intangibles_deduction") * base["intangibles"]
    upr = p.get("available_capital", "unearned_premium_equity_under_us_gaap")
    total = base["reported_capital"] + base["change_in_available_capital"] - deduct + reserve_equity + upr
    return {"reported_capital": base["reported_capital"], "reported_capital_basis": base["basis"],
            "change_in_available_capital": base["change_in_available_capital"],
            "goodwill_and_intangibles": -deduct, "loss_reserve_equity_pre_tax": pre_tax,
            "loss_reserve_equity_after_tax": reserve_equity, "unearned_premium_equity": upr, "fixed_income_equity": 0.0,
            "equity_credit_for_debt": 0.0, "tax_rate": inp.tax_rate, "available_capital": total}


# ---- calculator ---------------------------------------------------------------
def _components(inp, p, a, level, rp, pml_net, gross_100, extra_reserve=None, extra_recoverable=None) -> dict:
    fi = fixed_income_risk(inp, p, a, level)
    eq = equity_risk(inp, p, a, level)
    ir = interest_rate_risk(inp, p, a, level, gross_100)
    cr = credit_risk(inp, p, a, level, extra_recoverable)
    rs = reserve_risk(inp, p, a, level, extra_reserve)
    pr = premium_risk(inp, p, a, level)
    b = {"B1": fi["charge"], "B2": eq["charge"], "B3": ir["charge"], "B4": cr["charge"], "B5": rs["charge"],
         "B6": pr["charge"], "B7": business_risk(p, a), "B8": pml_net[float(rp[_k(level)])]}
    return {"b": b, "fixed_income": fi, "equity": eq, "interest_rate": ir, "credit": cr, "reserve": rs, "premium": pr}


def compute(inp: CompanyInputs, params: Params | None = None, assumptions: dict | None = None) -> CapitalResult:
    """BCAR approximation. required = net required capital at VaR 99.6; available
    = AM Best-style available capital; `ratio` (available / required) is kept for
    interface consistency and is not an AM Best measure. detail["bcar"] holds the
    scores at the four levels and detail["assessment"] the category."""
    p = params or Params(NAME)
    a = assumptions if assumptions is not None else load_assumptions()
    levels = [float(x) for x in p.get("formula", "confidence_levels")]
    share = p.get("formula", "credit_share_added_to_reserves")
    rp = p.get("catastrophe", "return_period_by_level")
    rps = sorted({float(v) for v in rp.values()} | {float(p.get("interest_rate", "exposure_return_period_years"))})
    pml_net, pml_gross = cat_pml(inp, rps), cat_pml(inp, rps, gross=True)
    rp_exp = float(p.get("interest_rate", "exposure_return_period_years"))

    ac = available_capital(inp, p, a)
    avail = ac["available_capital"]
    parts = {lv: _components(inp, p, a, lv, rp, pml_net, pml_gross[rp_exp]) for lv in levels}
    nrc = {lv: net_required_capital(parts[lv]["b"], share) for lv in levels}
    score = {lv: bcar_ratio(avail, nrc[lv]) for lv in levels}
    guide = p.get("assessment", "guide")
    category = assessment(score, guide)

    # natural catastrophe stress test: post-tax 1-in-100 net PML off capital, 40% of the
    # ceded loss added to recoverables, 40% of the net loss added to reserves; B8 unchanged
    st = p.get("catastrophe", "stress_test")
    r100 = float(st["surplus_reduction_return_period"])
    net100, gross100 = pml_net[r100], pml_gross[r100]
    extra_rec = {int(_a(a, "credit", "stress_recoverable_bscr_rating")):
                 st["recoverables_increase_share_of_gross_less_net"] * max(gross100 - net100, 0.0)}
    extra_res = {_a(a, "catastrophe", "stress_reserve_line"): st["reserves_increase_share_of_net"] * net100}
    avail_s = avail - net100 * (1.0 - inp.tax_rate)
    nrc_s = {lv: net_required_capital(_components(inp, p, a, lv, rp, pml_net, pml_gross[rp_exp], extra_res, extra_rec)["b"],
                                      share) for lv in levels}
    score_s = {lv: bcar_ratio(avail_s, nrc_s[lv]) for lv in levels}
    stressed = {"available_capital": avail_s, "nrc": nrc_s, "bcar": score_s, "net_pml_1_in_100": net100,
                "gross_pml_1_in_100": gross100,
                **stressed_assessment(category, score_s, p.get("assessment", "stressed_tolerance"))}

    top = levels[-1]
    by_module = {COMPONENTS[k]: v for k, v in parts[top]["b"].items()}
    below = sorted(set(parts[top]["reserve"]["lines_below_large_threshold"])
                   | set(parts[top]["premium"]["lines_below_large_threshold"]))
    notes = ["Approximation of AM Best's BCAR on public inputs with published baseline factors; not AM Best's model, "
             "not its published score. Company-specific factors are neutral; see docs/bcar_formula_notes.md.",
             "Reserve and premium factors are AM Best's US Schedule P baselines applied to books mapped by judgement; "
             "the non-life line factors of the Global BCAR are not published.",
             "ratio = available / net required capital at VaR 99.6 is an interface convention, not an AM Best measure."]
    if below:
        notes.append(f"Lines below the published Large size threshold, charged with large-size factors: {below}.")
    return CapitalResult(
        framework="AM Best BCAR (approximation)", required=nrc[top], available=avail, by_module=by_module,
        detail={"bcar": score, "nrc": nrc, "assessment": category, "available_capital_build": ac,
                "components": {lv: dict(parts[lv]["b"]) for lv in levels},
                "gross_required_capital": {lv: float(sum(parts[lv]["b"].values())) for lv in levels},
                "covariance_adjustment": {lv: float(sum(parts[lv]["b"].values()) - nrc[lv]) for lv in levels},
                "by_level": {lv: {k: v for k, v in parts[lv].items() if k != "b"} for lv in levels},
                "cat_pml_net": pml_net, "cat_pml_gross": pml_gross, "cat_stress": stressed,
                "diversification": nrc[top] - sum(by_module.values())},
        notes=notes, params_used=dict(p.used))


def summary_table(inp: CompanyInputs, params: Params | None = None, assumptions: dict | None = None) -> pd.DataFrame:
    """Components, net required capital, available capital and BCAR by VaR level.
    The assessment categories are in DataFrame.attrs."""
    r = compute(inp, params, assumptions)
    d = r.detail
    levels = list(d["bcar"])
    rows = {f"{k} {name.replace('_', ' ')}": [d["components"][lv][k] for lv in levels] for k, name in COMPONENTS.items()}
    rows["Gross required capital"] = [d["gross_required_capital"][lv] for lv in levels]
    rows["Covariance adjustment"] = [-d["covariance_adjustment"][lv] for lv in levels]
    rows["Net required capital"] = [d["nrc"][lv] for lv in levels]
    rows["Available capital"] = [r.available] * len(levels)
    rows["BCAR"] = [d["bcar"][lv] for lv in levels]
    rows["BCAR after catastrophe stress"] = [d["cat_stress"]["bcar"][lv] for lv in levels]
    df = pd.DataFrame.from_dict(rows, orient="index", columns=[f"VaR {_k(lv)}" for lv in levels])
    df.index.name = "item"
    df.attrs.update({"assessment": d["assessment"], "stressed_assessment": d["cat_stress"]["revised"],
                     "year": inp.year, "framework": r.framework})
    return df
