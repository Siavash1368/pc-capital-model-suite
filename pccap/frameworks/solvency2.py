"""Solvency II standard formula (SCR) for a non-life / NSLT-health (re)insurer.

Formulas follow Commission Delegated Regulation (EU) 2015/35 (consolidated version of
14 November 2024, "DR") and Annex IV of Directive 2009/138/EC; article references are in
docs/solvency2_formula_notes.md. All factors and matrices are read from
config/frameworks/solvency2.yaml; inputs that are not disclosed come from
config/assumptions_solvency2.yaml.

    BSCR = sqrt(c' R c),  c = (market, counterparty default, life, health, non-life)
    SCR  = BSCR + operational + adjustment for deferred taxes (<= 0)
    ratio = own funds / SCR

Simplifications (each listed in the formula notes): interest rate risk by a first-order
duration approximation on a flat rate; catastrophe risk from the premium-based formulas of the
regulation plus amounts taken as given; lapse risk from negative premium provisions; no
look-through, no market risk concentration unless single names are supplied; the life module,
SLT health and health catastrophe are inputs; the adjustment for deferred taxes is the average
tax rate times the loss, limited by a cap supplied as an input.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import pandas as pd

from ..engines.aggregation import aggregate
from ..inputs import CompanyInputs, load_yaml, val
from . import bscr as bscr_framework
from .base import CapitalResult, Params

ASSUMPTIONS = "assumptions_solvency2.yaml"
MODULES = ["market", "counterparty_default", "life", "health", "non_life"]
EQUITY_CLASSES = {  # input class -> (shock key, 1 = type 1 bucket / 2 = other bucket of Art. 168(4))
    "type1": ("type1", 1), "type2": ("type2", 2),
    "strategic_type1": ("strategic", 1), "strategic_type2": ("strategic", 2),
    "long_term_type1": ("long_term", 1), "long_term_type2": ("long_term", 2),
    "qualifying_infrastructure": ("qualifying_infrastructure", 2),
    "qualifying_infrastructure_corporate": ("qualifying_infrastructure_corporate", 2),
}
BOND_KINDS = ("corporate", "government_eea", "government_other", "covered", "securitisation_senior_sts",
              "securitisation_non_senior_sts", "securitisation_other")


def assumption(*path):
    node = load_yaml(ASSUMPTIONS)
    for k in path:
        node = node[k]
    return node["value"]


# ---- inputs -----------------------------------------------------------------
@dataclass
class Bond:
    value: float
    duration: float
    cqs: int | None = None           # credit quality step 0-6; None = no ECAI assessment
    kind: str = "corporate"          # one of BOND_KINDS


@dataclass
class Exposure:
    """Type 1 single-name exposure: loss-given-default and either a credit quality step or a PD."""
    lgd: float
    cqs: int | None = None
    pd: float | None = None
    name: str = ""


@dataclass
class CatInputs:
    """Non-life catastrophe inputs. Premiums are gross premiums of the next 12 months; each
    premium-based gross loss is multiplied by the matching net_to_gross factor."""
    natural_given: float = 0.0                                   # net charge taken as given
    natural_other_regions_premium: dict[str, float] = field(default_factory=dict)   # peril -> premium
    np_property_premium: float = 0.0
    liability_premium: dict[str, float] = field(default_factory=dict)               # Annex XI group -> premium
    credit_premium: float = 0.0
    credit_large_default: float = 0.0                            # net loss of the two largest exposures
    other_premium: dict[str, float] = field(default_factory=dict)                   # Annex XII group -> premium
    man_made_given: dict[str, float] = field(default_factory=dict)                  # e.g. fire, marine: net charge
    div: float = 1.0
    net_to_gross: dict[str, float] = field(default_factory=dict)  # natural, np_property, liability, credit, other


@dataclass
class EntityInputs:
    name: str
    own_funds: float
    nl_premium: dict[str, float] = field(default_factory=dict)   # Annex II segment -> V_prem (net)
    nl_reserve: dict[str, float] = field(default_factory=dict)   # Annex II segment -> V_res (net best estimate)
    nl_premium_provision: dict[str, float] = field(default_factory=dict)   # net BE premium provision (lapse proxy)
    health_premium: dict[str, float] = field(default_factory=dict)         # Annex XIV segment
    health_reserve: dict[str, float] = field(default_factory=dict)
    health_premium_provision: dict[str, float] = field(default_factory=dict)
    health_slt_given: float = 0.0
    health_cat_given: float = 0.0
    life_given: float = 0.0
    cat: CatInputs = field(default_factory=CatInputs)
    bonds: list[Bond] = field(default_factory=list)
    equities: dict[str, float] = field(default_factory=dict)     # EQUITY_CLASSES key -> market value
    symmetric_adjustment: float = 0.0
    property_value: float = 0.0
    interest_assets: list[tuple[float, float]] = field(default_factory=list)       # (value, modified duration)
    interest_liabilities: list[tuple[float, float]] = field(default_factory=list)
    risk_free_rate: float = 0.0
    fx_positions: dict[str, float] = field(default_factory=dict)  # currency -> net asset position
    concentration_exposures: list[tuple[float, int]] = field(default_factory=list)   # (exposure, CQS)
    concentration_assets: float = 0.0
    type1: list[Exposure] = field(default_factory=list)
    type2_other: float = 0.0
    type2_overdue: float = 0.0       # receivables from intermediaries due for more than three months
    earned_premium_gross_nl: float = 0.0
    earned_premium_gross_life: float = 0.0
    prior_earned_premium_gross_nl: float | None = None
    prior_earned_premium_gross_life: float | None = None
    tp_gross_nl: float = 0.0         # best estimate, gross of reinsurance, without risk margin
    tp_gross_life: float = 0.0
    tax_rate: float = 0.0
    lac_dt_cap: float | None = None  # None = no cap; 0 = no adjustment
    unit: str = ""


# ---- underwriting risk ------------------------------------------------------
def segment_sigma(v_prem: float, v_res: float, sigma_prem: float, sigma_res: float) -> float:
    """DR Art. 117(2) / 148(2): combined standard deviation of one segment."""
    v = v_prem + v_res
    if v <= 0:
        return 0.0
    a, b = sigma_prem * v_prem, sigma_res * v_res
    return math.sqrt(a * a + a * b + b * b) / v


def premium_reserve_risk(premium: dict[str, float], reserve: dict[str, float], p: Params,
                         module: str = "non_life", div: dict[str, float] | None = None) -> dict:
    """DR Art. 115-117 (module="non_life") or Art. 146-148 (module="health"): 3 x sigma x V."""
    corr = p.get(module, "segment_correlation")
    labels = corr["labels"]
    unknown = (set(premium) | set(reserve)) - set(labels)
    if unknown:
        raise KeyError(f"segments not in the {module} segment list: {sorted(unknown)}")
    s_prem, s_res = p.get(module, "sigma_premium_gross"), p.get(module, "sigma_reserve")
    adj = p.get(module, "np_adjustment_factor")
    geo = p.get("non_life", "geographical_diversification")
    by_segment, sv = {}, []
    for s in labels:
        vp, vr = max(float(premium.get(s, 0.0)), 0.0), max(float(reserve.get(s, 0.0)), 0.0)
        d = (div or {}).get(s, geo["default_div"])
        v = (vp + vr) * (geo["constant"] + geo["div_weight"] * d)
        sigma = segment_sigma(vp, vr, float(s_prem[s]) * float(adj[s]), float(s_res[s]))
        by_segment[s] = {"v_prem": vp, "v_res": vr, "volume": v, "sigma": sigma}
        sv.append(sigma * v)
    volume = sum(x["volume"] for x in by_segment.values())
    sigma_v = aggregate(sv, corr["matrix"])
    charge = p.get(module, "premium_reserve_multiplier") * sigma_v
    return {"charge": charge, "volume": volume, "sigma": sigma_v / volume if volume > 0 else 0.0,
            "by_segment": by_segment}


def lapse_risk(premium_provisions: dict[str, float], shock: float) -> float:
    """Proxy for DR Art. 118 / 150: shock x expected profit in negative net premium provisions."""
    return shock * sum(max(-float(v), 0.0) for v in premium_provisions.values())


def catastrophe_risk(cat: CatInputs, p: Params) -> dict:
    """DR Art. 119(2) with the premium-based sub-modules and amounts taken as given."""
    ntg = cat.net_to_gross
    pd_ = p.get("non_life", "catastrophe", "premium_based_diversification")
    div = pd_["div_weight"] * cat.div + pd_["constant"]

    f_nat = p.get("non_life", "catastrophe", "natural_catastrophe_other_regions_premium_factor")
    perils = {k: float(f_nat[k]) * div * max(v, 0.0) * ntg.get("natural", 1.0)
              for k, v in cat.natural_other_regions_premium.items()}
    natural = math.sqrt(cat.natural_given ** 2 + sum(v * v for v in perils.values()))

    np_property = (p.get("non_life", "catastrophe", "np_property_premium_factor") * div
                   * max(cat.np_property_premium, 0.0) * ntg.get("np_property", 1.0))

    f_liab = p.get("non_life", "catastrophe", "liability_risk_factor")
    c_liab = p.get("non_life", "catastrophe", "liability_correlation")
    unknown = set(cat.liability_premium) - set(c_liab["labels"])
    if unknown:
        raise KeyError(f"liability risk groups not in Annex XI: {sorted(unknown)}")
    liab = {g: float(f_liab[g]) * max(cat.liability_premium.get(g, 0.0), 0.0) * ntg.get("liability", 1.0)
            for g in c_liab["labels"]}
    liability = aggregate([liab[g] for g in c_liab["labels"]], c_liab["matrix"])

    recession = (p.get("non_life", "catastrophe", "credit_recession_premium_factor")
                 * max(cat.credit_premium, 0.0) * ntg.get("credit", 1.0))
    credit = math.hypot(cat.credit_large_default, recession)
    man_made = math.sqrt(liability ** 2 + credit ** 2 + sum(v * v for v in cat.man_made_given.values()))

    c = p.get("non_life", "catastrophe", "other_cat_risk_factor")
    unknown = set(cat.other_premium) - set(c)
    if unknown:
        raise KeyError(f"other catastrophe groups not in Annex XII: {sorted(unknown)}")
    op = {g: float(c[g]) * max(cat.other_premium.get(g, 0.0), 0.0) for g in c}
    other = math.sqrt((op["mat_other_than_marine_aviation"] + op["np_mat_other_than_marine_aviation"]) ** 2
                      + op["miscellaneous_financial_loss"] ** 2 + op["np_casualty_other_than_general_liability"] ** 2
                      + op["np_credit_and_suretyship"] ** 2) * ntg.get("other", 1.0)

    charge = math.sqrt((natural + np_property) ** 2 + man_made ** 2 + other ** 2)
    return {"charge": charge, "natural": natural, "natural_by_peril": perils, "natural_given": cat.natural_given,
            "np_property": np_property, "man_made": man_made, "liability": liability, "liability_by_group": liab,
            "credit": credit, "credit_recession": recession, "other": other}


def non_life_risk(e: EntityInputs, p: Params) -> dict:
    pr = premium_reserve_risk(e.nl_premium, e.nl_reserve, p, "non_life")
    cat = catastrophe_risk(e.cat, p)
    lapse = lapse_risk(e.nl_premium_provision, p.get("non_life", "lapse_shock"))
    corr = p.get("non_life", "module_correlation")
    sub = {"premium_reserve": pr["charge"], "catastrophe": cat["charge"], "lapse": lapse}
    return {"charge": aggregate([sub[k] for k in corr["labels"]], corr["matrix"]), **sub,
            "premium_reserve_detail": pr, "catastrophe_detail": cat}


def health_risk(e: EntityInputs, p: Params) -> dict:
    pr = premium_reserve_risk(e.health_premium, e.health_reserve, p, "health")
    lapse = lapse_risk(e.health_premium_provision, p.get("health", "lapse_shock"))
    p.get("health", "nslt_aggregation")
    nslt = math.hypot(pr["charge"], lapse)
    corr = p.get("health", "module_correlation")
    sub = {"nslt": nslt, "slt": e.health_slt_given, "catastrophe": e.health_cat_given}
    return {"charge": aggregate([sub[k] for k in corr["labels"]], corr["matrix"]), **sub,
            "premium_reserve": pr["charge"], "lapse": lapse, "premium_reserve_detail": pr}


# ---- market risk ------------------------------------------------------------
def interest_shock(maturity: float, table: dict) -> float:
    """Relative shock at a maturity: linear interpolation, flat outside the table (DR Art. 166-167)."""
    pts = sorted((float(k), float(v)) for k, v in table.items())
    if maturity <= pts[0][0]:
        return pts[0][1]
    if maturity >= pts[-1][0]:
        return pts[-1][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= maturity <= x1:
            return y0 + (y1 - y0) * (maturity - x0) / (x1 - x0)
    raise ValueError("maturity not covered")


def interest_rate_risk(assets, liabilities, rate: float, p: Params) -> dict:
    """DR Art. 165-167 by a first-order duration approximation on a flat risk-free rate:
    change in value = value x modified duration x change in rate at that duration."""
    up_t = p.get("market", "interest_rate", "shock_up_by_maturity")
    dn_t = p.get("market", "interest_rate", "shock_down_by_maturity")
    floor = p.get("market", "interest_rate", "shock_up_minimum_absolute")
    p.get("market", "interest_rate", "shock_down_negative_rates")

    def d_up(m):
        return max(rate * interest_shock(m, up_t), floor)

    def d_down(m):
        return rate * interest_shock(m, dn_t) if rate > 0 else 0.0

    up = sum(v * d * d_up(d) for v, d in assets) - sum(v * d * d_up(d) for v, d in liabilities)
    down = sum(v * d * d_down(d) for v, d in liabilities) - sum(v * d * d_down(d) for v, d in assets)
    charge = max(up, down, 0.0)
    scenario = "none" if charge <= 0 else ("up" if up >= down else "down")
    return {"charge": charge, "up": up, "down": down, "scenario": scenario}


def _banded(table: dict, cqs: int | None, dur: float) -> float:
    lows = table["band_lower_bounds"]
    a, b = (table["a"], table["b"]) if cqs is None else (table["a"][cqs], table["b"][cqs])
    k = max([i for i, lo in enumerate(lows) if dur > lo] or [0])
    return min(float(a[k]) + float(b[k]) * (dur - lows[k]), 1.0)


def spread_stress(kind: str, cqs: int | None, duration: float, p: Params) -> float:
    """Risk factor stress_i of DR Art. 176, 178 and 180 for one bond or securitisation position."""
    if kind not in BOND_KINDS:
        raise KeyError(f"unknown bond kind: {kind}")
    dur = max(float(duration), p.get("market", "spread", "duration_floor_years"))
    if cqs is not None and not 0 <= int(cqs) <= 6:
        raise ValueError(f"credit quality step out of range: {cqs}")
    cqs = None if cqs is None else int(cqs)
    if kind == "government_eea":
        return float(p.get("market", "spread", "government_eea_domestic_currency"))
    if kind == "securitisation_other":
        if cqs is None:
            return float(p.get("market", "spread", "securitisation_unrated_other"))
        return min(float(p.get("market", "spread", "securitisation_other_b")[cqs]) * dur, 1.0)
    if kind in ("securitisation_senior_sts", "securitisation_non_senior_sts"):
        if cqs is None:
            raise ValueError("unrated STS securitisations (DR Art. 178(5)-(6)) are not supported")
        return _banded(p.get("market", "spread", kind), cqs, dur)
    if cqs is None:
        return _banded(p.get("market", "spread", "bonds_unrated"), None, dur)
    if kind == "government_other":
        return _banded(p.get("market", "spread", "government_other"), cqs, dur)
    if kind == "covered" and cqs <= 1:
        return _banded(p.get("market", "spread", "covered_bonds"), cqs, dur)
    return _banded(p.get("market", "spread", "bonds_rated"), cqs, dur)


def spread_risk(bonds: list[Bond], p: Params) -> dict:
    """DR Art. 175: SCR_spread = SCR_bonds + SCR_securitisation (credit derivatives not modelled)."""
    by_kind: dict[str, float] = {}
    for b in bonds:
        by_kind[b.kind] = by_kind.get(b.kind, 0.0) + b.value * spread_stress(b.kind, b.cqs, b.duration, p)
    sec = sum(v for k, v in by_kind.items() if k.startswith("securitisation"))
    total = sum(by_kind.values())
    return {"charge": total, "bonds": total - sec, "securitisation": sec, "by_kind": by_kind}


def equity_risk(equities: dict[str, float], symmetric_adjustment: float, p: Params) -> dict:
    """DR Art. 168(4) and 169."""
    shock = p.get("market", "equity", "shock")
    weight = p.get("market", "equity", "symmetric_adjustment_weight")
    sa_rule = p.get("market", "equity", "symmetric_adjustment_formula")
    sa = min(max(symmetric_adjustment, sa_rule["floor"]), sa_rule["cap"])
    unknown = set(equities) - set(EQUITY_CLASSES)
    if unknown:
        raise KeyError(f"unknown equity classes: {sorted(unknown)}")
    bucket = {1: 0.0, 2: 0.0}
    by_class = {}
    for cls, mv in equities.items():
        key, b = EQUITY_CLASSES[cls]
        by_class[cls] = mv * max(float(shock[key]) + float(weight[key]) * sa, 0.0)
        bucket[b] += by_class[cls]
    rho = p.get("market", "equity", "type1_other_correlation")
    charge = math.sqrt(bucket[1] ** 2 + 2 * rho * bucket[1] * bucket[2] + bucket[2] ** 2)
    return {"charge": charge, "type1": bucket[1], "other": bucket[2], "by_class": by_class}


def currency_risk(fx_positions: dict[str, float], p: Params) -> float:
    """DR Art. 188: for each foreign currency the larger loss of a 25 % rise or fall, i.e. 25 % of
    the absolute net position for positions that move linearly with the exchange rate."""
    return p.get("market", "currency", "shock") * sum(abs(v) for v in fx_positions.values())


def concentration_risk(exposures: list[tuple[float, int]], assets: float, p: Params) -> float:
    """DR Art. 183-186."""
    if not exposures:
        return 0.0
    ct = p.get("market", "concentration", "relative_excess_exposure_threshold")
    g = p.get("market", "concentration", "risk_factor")
    return math.sqrt(sum((max(0.0, e - float(ct[int(q)]) * assets) * float(g[int(q)])) ** 2 for e, q in exposures))


def market_risk(e: EntityInputs, p: Params) -> dict:
    ir = interest_rate_risk(e.interest_assets, e.interest_liabilities, e.risk_free_rate, p)
    eq = equity_risk(e.equities, e.symmetric_adjustment, p)
    sp = spread_risk(e.bonds, p)
    sub = {"interest_rate": ir["charge"], "equity": eq["charge"],
           "property": p.get("market", "property", "shock") * e.property_value, "spread": sp["charge"],
           "concentration": concentration_risk(e.concentration_exposures, e.concentration_assets, p),
           "currency": currency_risk(e.fx_positions, p)}
    corr = p.get("market", "correlation")
    a_rule = p.get("market", "correlation_parameter_a")
    a = a_rule["interest_rate_up_scenario"] if ir["scenario"] == "up" else a_rule["otherwise"]
    matrix = [[a if x == "A" else x for x in row] for row in corr["matrix"]]
    return {"charge": aggregate([sub[k] for k in corr["labels"]], matrix), **sub, "parameter_a": a,
            "interest_rate_detail": ir, "equity_detail": eq, "spread_detail": sp}


# ---- counterparty default risk ----------------------------------------------
def reinsurance_lgd(recoverables: float, risk_mitigation: float, collateral: float, p: Params,
                    collateral_factor: float = 1.0, heavily_collateralised: bool = False) -> float:
    """DR Art. 192(2): max(50 % x (Recoverables + 50 % x RM_re) - F x Collateral; 0)."""
    k = p.get("counterparty_default", "type1", "lgd_reinsurance")
    share = k["heavily_collateralised_counterparty"] if heavily_collateralised else k["recovery_complement"]
    return max(share * (recoverables + k["risk_mitigation_weight"] * risk_mitigation)
               - collateral_factor * collateral, 0.0)


def type1_default(exposures: list[Exposure], p: Params) -> dict:
    """DR Art. 200-201. Exposures with a zero probability of default are left out."""
    pd_table = p.get("counterparty_default", "probability_of_default_by_cqs")
    k = p.get("counterparty_default", "type1", "variance")
    rule = p.get("counterparty_default", "type1", "thresholds_and_multipliers")
    groups: dict[float, list[float]] = {}
    for x in exposures:
        if x.pd is None and x.cqs is None:
            raise ValueError(f"type 1 exposure {x.name!r} needs a credit quality step or a PD")
        pd_x = float(x.pd) if x.pd is not None else float(pd_table[int(x.cqs)])
        if pd_x > 0 and x.lgd > 0:
            groups.setdefault(pd_x, []).append(float(x.lgd))
    total = sum(sum(v) for v in groups.values())
    if total <= 0:
        return {"charge": 0.0, "sigma": 0.0, "total_lgd": 0.0, "v_inter": 0.0, "v_intra": 0.0}
    tlgd = {q: sum(v) for q, v in groups.items()}
    v_inter = sum(qk * (1 - qk) * qj * (1 - qj) / (k["inter_denominator_factor"] * (qk + qj) - qk * qj)
                  * tlgd[qj] * tlgd[qk] for qj in tlgd for qk in tlgd)
    v_intra = sum(k["intra_numerator_factor"] * q * (1 - q) / (k["intra_denominator_constant"] - q)
                  * sum(x * x for x in v) for q, v in groups.items())
    sigma = math.sqrt(v_inter + v_intra)
    if sigma <= rule["low_threshold"] * total:
        charge = rule["low_multiplier"] * sigma
    elif sigma <= rule["high_threshold"] * total:
        charge = rule["high_multiplier"] * sigma
    else:
        charge = total
    return {"charge": charge, "sigma": sigma, "total_lgd": total, "v_inter": v_inter, "v_intra": v_intra}


def type2_default(other: float, overdue: float, p: Params) -> float:
    """DR Art. 202: 90 % of intermediary receivables due for more than three months + 15 % of the rest."""
    f = p.get("counterparty_default", "type2", "factors")
    return f["receivables_from_intermediaries_due_more_than_3_months"] * overdue + f["other"] * other


def counterparty_default_risk(e: EntityInputs, p: Params) -> dict:
    t1 = type1_default(e.type1, p)
    t2 = type2_default(e.type2_other, e.type2_overdue, p)
    c = p.get("counterparty_default", "aggregation")["cross_term_coefficient"]
    charge = math.sqrt(t1["charge"] ** 2 + c * t1["charge"] * t2 + t2 ** 2)
    return {"charge": charge, "type1": t1["charge"], "type2": t2, "type1_detail": t1}


# ---- operational risk, deferred taxes ---------------------------------------
def operational_risk(bscr: float, earned_nl: float, earned_life: float, tp_nl: float, tp_life: float, p: Params,
                     prior_earned_nl: float | None = None, prior_earned_life: float | None = None,
                     earned_life_ul: float = 0.0, prior_earned_life_ul: float = 0.0, tp_life_ul: float = 0.0,
                     expenses_ul: float = 0.0) -> dict:
    """DR Art. 204. Without prior-year premiums the growth terms are omitted."""
    fp = p.get("operational", "premium_factors")
    fv = p.get("operational", "provision_factors")
    prem = fp["life"] * (earned_life - earned_life_ul) + fp["non_life"] * earned_nl
    g = fp["growth_threshold"]
    if prior_earned_life is not None:
        prem += max(0.0, fp["life"] * (earned_life - g * prior_earned_life
                                       - (earned_life_ul - g * prior_earned_life_ul)))
    if prior_earned_nl is not None:
        prem += max(0.0, fp["non_life"] * (earned_nl - g * prior_earned_nl))
    prov = fv["life"] * max(0.0, tp_life - tp_life_ul) + fv["non_life"] * max(0.0, tp_nl)
    op = max(prem, prov)
    p.get("operational", "basic_requirement")
    charge = (min(p.get("operational", "bscr_cap") * bscr, op)
              + p.get("operational", "unit_linked_expense_factor") * expenses_ul)
    return {"charge": charge, "op_premiums": prem, "op_provisions": prov, "op": op,
            "capped_by_bscr": op > p.get("operational", "bscr_cap") * bscr}


def lac_dt(bscr: float, operational: float, tax_rate: float, cap: float | None = None) -> dict:
    """DR Art. 207 by the average tax rate: -(tax rate x (BSCR + operational)), limited by `cap`
    (the amount of the loss of deferred taxes that passes the recoverability test)."""
    uncapped = tax_rate * (bscr + operational)
    amount = uncapped if cap is None else min(uncapped, max(cap, 0.0))
    return {"adjustment": -amount if amount else 0.0, "uncapped": -uncapped if uncapped else 0.0,
            "capped": cap is not None and uncapped > cap}


# ---- entity calculation -----------------------------------------------------
def compute_entity(entity_inputs: EntityInputs, params: Params | None = None) -> CapitalResult:
    e, p = entity_inputs, params or Params("solvency2")
    mkt = market_risk(e, p)
    cpd = counterparty_default_risk(e, p)
    hlt = health_risk(e, p)
    nl = non_life_risk(e, p)
    modules = {"market": mkt["charge"], "counterparty_default": cpd["charge"], "life": e.life_given,
               "health": hlt["charge"], "non_life": nl["charge"]}
    corr = p.get("scr", "bscr_correlation")
    bscr = aggregate([modules[k] for k in corr["labels"]], corr["matrix"])
    op = operational_risk(bscr, e.earned_premium_gross_nl, e.earned_premium_gross_life, e.tp_gross_nl,
                          e.tp_gross_life, p, e.prior_earned_premium_gross_nl, e.prior_earned_premium_gross_life)
    dt = lac_dt(bscr, op["charge"], e.tax_rate, e.lac_dt_cap)
    p.get("scr", "structure")
    scr = bscr + op["charge"] + dt["adjustment"]
    notes = ["Approximation of the Solvency II standard formula on public inputs; not the undertaking's filing."]
    if e.life_given:
        notes.append("Life underwriting risk is an input (disclosed amount), not modelled.")
    if e.prior_earned_premium_gross_nl is None:
        notes.append("Operational risk: premium growth terms omitted (prior-year gross earned premium not supplied).")
    return CapitalResult(
        framework="Solvency II", required=scr, available=e.own_funds,
        by_module={**modules, "operational": op["charge"]},
        detail={"market": mkt, "counterparty_default": cpd, "health": hlt, "non_life": nl, "operational": op,
                "lac_dt": dt, "bscr": bscr, "diversification": bscr - sum(modules.values()), "scr": scr,
                "entity": e.name, "unit": e.unit},
        notes=notes, params_used=dict(p.used))


# ---- SiriusPoint International (solo), year-end 2025 ---------------------------
def _sint_ref() -> dict:
    return load_yaml("reference_company.yaml")["sint_solo_2025"]


def sint_inputs() -> EntityInputs:
    """Inputs for SiriusPoint International from its 2025 SFCR (SEK thousand); everything that is
    not disclosed comes from the `sint` section of config/assumptions_solvency2.yaml."""
    ref, extra, params = _sint_ref(), load_yaml(ASSUMPTIONS)["sint_additional_disclosures"], Params("solvency2").tree
    nl_labels = params["non_life"]["segments"]["value"]["labels"]
    h_labels = params["health"]["segments"]["value"]["labels"]
    tp, prem, bs = ref["technical_provisions_s1701"], ref["premiums_s0501"], ref["balance_sheet_s0201"]
    a, liab = bs["assets"], bs["liabilities"]

    def line(table, s):
        return float(val(table[s])) if s in table else 0.0

    def volumes(labels):
        p_ = {s: max(line(prem["net_written_premium_R0200"], s), line(prem["net_earned_premium_R0300"], s), 0.0)
              for s in labels}
        r_ = {s: max(line(tp["net_best_estimate_claims_provisions_R0250"], s), 0.0) for s in labels}
        pp = {s: line(tp["net_best_estimate_premium_provisions_R0150"], s) for s in labels}
        return p_, r_, pp

    nl_p, nl_r, nl_pp = volumes(nl_labels)
    h_p, h_r, h_pp = volumes(h_labels)

    dur = assumption("sint", "bonds", "duration_years")
    coll = assumption("sint", "bonds", "collateralised_treatment")
    bonds = [Bond(val(a["government_bonds"]), dur, None, "government_eea"),
             Bond(val(a["corporate_bonds"]), dur, assumption("sint", "bonds", "corporate_credit_quality_step")),
             Bond(val(a["collateralised_securities"]), dur, coll["credit_quality_step"], coll["kind"])]
    equities = {"strategic_type2": float(val(a["holdings_in_related_undertakings_incl_participations"])),
                "type2": float(val(a["collective_investment_undertakings"]))}
    l_dur = assumption("sint", "interest_rate", "liability_duration_years")
    net_be = float(val(tp["total_best_estimate_net_R0270"]["total_non_life"])) + (
        val(liab["tp_life_best_estimate"]) - val(a["reinsurance_recoverables_life"]))
    related = extra["related_undertakings"]["value"]
    fx = {ccy: float(related[k]) for ccy, k in assumption("sint", "currency", "open_positions").items()}

    # counterparty default risk
    n_re, n_bank = assumption("sint", "counterparty", "reinsurer_count"), assumption("sint", "counterparty", "bank_count")
    lgd_re = reinsurance_lgd(val(a["reinsurance_recoverables_total"]) + val(a["reinsurance_receivables"]),
                             assumption("sint", "counterparty", "reinsurance_risk_mitigating_effect"),
                             val(liab["deposits_from_reinsurers"]), Params("solvency2"))
    lgd_deriv = params["counterparty_default"]["type1"]["lgd_derivative"]["value"]["recovery_complement"] * val(
        a["derivatives"])
    type1 = [Exposure(lgd_re / n_re, assumption("sint", "counterparty", "reinsurer_credit_quality_step"),
                      name=f"reinsurer_{i + 1}") for i in range(n_re)]
    type1 += [Exposure(val(a["cash_and_cash_equivalents"]) / n_bank,
                       assumption("sint", "counterparty", "bank_credit_quality_step"), name=f"bank_{i + 1}")
              for i in range(n_bank)]
    type1.append(Exposure(lgd_deriv, assumption("sint", "counterparty", "derivative_counterparty_credit_quality_step"),
                          name="fx_derivative_counterparty"))
    type2 = sum(float(val(a[k])) for k in assumption("sint", "counterparty", "type2_base"))
    overdue = (assumption("sint", "counterparty", "receivables_due_more_than_3_months_share")
               * float(val(a["insurance_and_intermediaries_receivables"])))

    # catastrophe risk: premium-based formulas on 2025 gross earned premium
    gep = {**extra["gross_earned_premium_direct_and_proportional"]["value"],
           **extra["gross_earned_premium_non_proportional"]["value"]}
    nep = prem["net_earned_premium_R0300"]

    def ntg(s):
        return min(max(line(nep, s), 0.0) / gep[s], 1.0) if gep.get(s, 0) > 0 else 0.0

    share = assumption("sint", "catastrophe", "non_eea_share_of_property_premium")
    prop = "fire_and_other_property"
    cat = CatInputs(
        natural_given=assumption("sint", "catastrophe", "eea_natural_catastrophe"),
        natural_other_regions_premium={k: share * gep[prop]
                                       for k in assumption("sint", "catastrophe", "perils_covered_outside_eea")},
        np_property_premium=gep["np_property_reinsurance"],
        liability_premium={assumption("sint", "catastrophe", "liability_risk_group"): gep["general_liability"],
                           "np_reinsurance": max(gep["np_casualty_reinsurance"], 0.0)},
        credit_premium=gep["credit_and_suretyship"],
        credit_large_default=assumption("sint", "catastrophe", "credit_large_default"),
        other_premium={g: gep[g] for g in assumption("sint", "catastrophe", "other_catastrophe_groups")},
        div=assumption("sint", "catastrophe", "diversification_factor"),
        net_to_gross={"natural": ntg(prop), "np_property": ntg("np_property_reinsurance"),
                      "liability": ntg("general_liability"), "credit": ntg("credit_and_suretyship"),
                      "other": ntg("miscellaneous_financial_loss")})

    scr = ref["scr_s2501"]
    return EntityInputs(
        name="SiriusPoint International Insurance Corporation (solo), 31 December 2025", unit="SEK thousand",
        own_funds=float(val(ref["own_funds_s2301"]["total_eligible_own_funds_to_meet_scr"])),
        nl_premium=nl_p, nl_reserve=nl_r, nl_premium_provision=nl_pp,
        health_premium=h_p, health_reserve=h_r, health_premium_provision=h_pp,
        health_slt_given=assumption("sint", "health", "slt"), health_cat_given=assumption("sint", "health", "catastrophe"),
        life_given=float(val(scr["life_underwriting_risk"])), cat=cat, bonds=bonds, equities=equities,
        symmetric_adjustment=assumption("sint", "equity", "symmetric_adjustment"),
        interest_assets=[(float(val(a["bonds_total"])), dur)], interest_liabilities=[(net_be, l_dur)],
        risk_free_rate=assumption("sint", "interest_rate", "risk_free_rate"), fx_positions=fx,
        type1=type1, type2_other=type2 - overdue, type2_overdue=overdue,
        earned_premium_gross_nl=float(extra["gross_earned_premium_non_life_total"]["value"]),
        earned_premium_gross_life=float(extra["gross_earned_premium_life"]["value"]),
        prior_earned_premium_gross_nl=assumption("sint", "operational", "prior_year_gross_earned_premium"),
        tp_gross_nl=float(val(tp["total_best_estimate_gross_R0260"]["total_non_life"])),
        tp_gross_life=float(val(liab["tp_life_best_estimate"])),
        tax_rate=assumption("sint", "tax", "rate"),
        lac_dt_cap=abs(float(val(scr["loss_absorbing_capacity_of_deferred_taxes"]))))


def reconcile_sint(params: Params | None = None) -> pd.DataFrame:
    """Model against the disclosed S.25.01 of SiriusPoint International, module by module
    (SEK thousand; the ratio row is in per cent). Nothing is calibrated to the disclosure."""
    r = compute_entity(sint_inputs(), params)
    ref = _sint_ref()
    d = {k: float(val(v)) for k, v in ref["scr_s2501"].items()}
    basis = {
        "market": "modelled", "counterparty_default": "modelled", "life": "input (disclosed)",
        "health": "modelled (NSLT premium and reserve, lapse proxy; no health catastrophe)",
        "non_life": "modelled (premium-based catastrophe formulas only)", "diversification": "modelled",
        "basic_scr": "modelled", "operational": "modelled",
        "lac_dt": "average tax rate, capped at the disclosed amount", "scr": "modelled",
        "ratio_pct": "disclosed eligible own funds / SCR"}
    model = {"market": r.by_module["market"], "counterparty_default": r.by_module["counterparty_default"],
             "life": r.by_module["life"], "health": r.by_module["health"], "non_life": r.by_module["non_life"],
             "diversification": r.detail["diversification"], "basic_scr": r.detail["bscr"],
             "operational": r.by_module["operational"], "lac_dt": r.detail["lac_dt"]["adjustment"],
             "scr": r.required, "ratio_pct": 100.0 * r.ratio}
    disclosed = {"market": d["market_risk"], "counterparty_default": d["counterparty_default_risk"],
                 "life": d["life_underwriting_risk"], "health": d["health_underwriting_risk"],
                 "non_life": d["non_life_underwriting_risk"], "diversification": d["diversification"],
                 "basic_scr": d["basic_scr"], "operational": d["operational_risk"],
                 "lac_dt": d["loss_absorbing_capacity_of_deferred_taxes"], "scr": d["scr"],
                 "ratio_pct": float(val(ref["own_funds_s2301"]["ratio_eligible_own_funds_to_scr"]))}
    rows = [{"item": k, "model": model[k], "disclosed": disclosed[k], "gap": model[k] - disclosed[k],
             "gap_pct": 100.0 * (model[k] - disclosed[k]) / abs(disclosed[k]) if disclosed[k] else float("nan"),
             "basis": basis[k]} for k in model]
    return pd.DataFrame(rows).set_index("item")


# ---- reference group: hypothetical Solvency II lens ----------------------------
def group_entity(inp: CompanyInputs, params: Params | None = None) -> EntityInputs:
    """Map the group inputs (USD millions) to the entity inputs of the standard formula."""
    p = params or Params("solvency2")
    g = load_yaml(ASSUMPTIONS)["group"]

    def a(*path):
        node = g
        for k in path:
            node = node[k]
        return node["value"]

    nl_labels = p.get("non_life", "segments")["labels"]
    h_labels = p.get("health", "segments")["labels"]
    mapping = a("segment_mapping")

    def by_segment(by_book):
        out: dict[str, float] = {}
        for book, amount in by_book.items():
            if book not in mapping:
                raise KeyError(f"book not in the Solvency II segment mapping: {book}")
            for s, w in mapping[book].items():
                out[s] = out.get(s, 0.0) + max(float(amount), 0.0) * w
        return out

    prem, res = by_segment(inp.premium_by_book), by_segment(inp.reserve_by_book)
    unknown = (set(prem) | set(res)) - set(nl_labels) - set(h_labels)
    if unknown:
        raise KeyError(f"segments not in Annex II or XIV: {sorted(unknown)}")

    cqs = {int(k): int(v) for k, v in a("bscr_rating_to_credit_quality_step").items()}
    dur = float(inp.asset_duration)
    bonds = []
    for cls, buckets in inp.bonds.items():
        for rating, mv in buckets.items():
            r = int(rating)
            if cls == "corporate_and_sovereign":
                kind = "government_other" if r == 0 else "corporate"
            else:
                kind = a("structured_treatment")
            bonds.append(Bond(float(mv), dur, cqs[r], kind))
    eq_map = a("equity_class")
    eq_key = {"type1": "type1", "type2": "type2", "strategic": "strategic_type2"}
    equities: dict[str, float] = {}
    for cls, mv in inp.equities.items():
        k = eq_key[eq_map.get(cls, "type2")]
        equities[k] = equities.get(k, 0.0) + float(mv)

    n_re, n_bank = int(a("reinsurer_count_per_rating")), int(a("bank_count"))
    type1 = []
    for rating, amount in inp.reinsurance_net.items():
        lgd = reinsurance_lgd(float(amount), a("reinsurance_risk_mitigating_effect"), 0.0, p)
        type1 += [Exposure(lgd / n_re, cqs[int(rating)], name=f"reinsurer_r{rating}_{i + 1}") for i in range(n_re)]
    type1 += [Exposure(float(inp.cash) / n_bank, cqs[int(inp.cash_rating)], name=f"bank_{i + 1}")
              for i in range(n_bank)]

    metric = a("catastrophe", "natural_and_np_property")
    cat = CatInputs(
        natural_given=float(bscr_framework.cat_metrics(inp)[metric]),
        liability_premium={"other_general_liability": prem.get("general_liability", 0.0),
                           "np_reinsurance": prem.get("np_casualty_reinsurance", 0.0)},
        credit_premium=prem.get("credit_and_suretyship", 0.0))
    rates = a("risk_free_rate")
    rate = rates.get(inp.year, rates[max(rates)])
    total_prem = sum(prem.values())
    return EntityInputs(
        name=f"Reference group, {inp.year} (Solvency II lens)", unit="USD million",
        own_funds=float(inp.available_capital),
        nl_premium={s: v for s, v in prem.items() if s in nl_labels},
        nl_reserve={s: v for s, v in res.items() if s in nl_labels},
        health_premium={s: v for s, v in prem.items() if s in h_labels},
        health_reserve={s: v for s, v in res.items() if s in h_labels},
        health_cat_given=a("health_catastrophe"), cat=cat, bonds=bonds, equities=equities,
        symmetric_adjustment=a("symmetric_adjustment"),
        interest_assets=[(sum(b.value for b in bonds), dur)],
        interest_liabilities=[(sum(res.values()), float(inp.liability_duration))],
        risk_free_rate=rate,
        fx_positions={"non_usd": a("net_fx_position_share_of_available_capital") * float(inp.available_capital)},
        type1=type1, type2_other=float(inp.receivables_due) + float(inp.receivables_deferred),
        earned_premium_gross_nl=total_prem * a("operational", "gross_to_net_earned_premium"),
        tp_gross_nl=sum(res.values()) * a("operational", "gross_to_net_reserves"),
        tax_rate=float(inp.tax_rate), lac_dt_cap=a("tax", "lac_dt"))


def compute(inp: CompanyInputs, params: Params | None = None) -> CapitalResult:
    """Hypothetical Solvency II view of the reference group: required = SCR, available =
    `inp.available_capital` (own-funds valuation differences are not modelled)."""
    p = params or Params("solvency2")
    e = group_entity(inp, p)
    r = compute_entity(e, p)
    as_corporate = [Bond(b.value, b.duration, b.cqs, "corporate" if b.kind.startswith("securitisation") else b.kind)
                    for b in e.bonds]
    alt = compute_entity(replace(e, bonds=as_corporate), p)
    r.detail["sensitivities"] = {"structured_as_corporate_bonds": {
        "spread": alt.detail["market"]["spread"], "market": alt.by_module["market"], "scr": alt.required,
        "ratio": alt.ratio}}
    r.framework = "Solvency II (lens)"
    r.notes = [
        "Hypothetical Solvency II standard-formula view of a Bermuda group; not a regulatory figure.",
        "Available capital is the Bermuda statutory economic capital; Solvency II own-funds valuation, "
        "tiering and risk margin differences are not modelled.",
        "Catastrophe: natural catastrophe and non-proportional property replaced by the net aggregate "
        "1-in-200 loss of the synthetic event set; man-made from premium-based liability and credit formulas.",
        "Structured securities are treated as non-STS securitisations (DR Art. 178(8)).",
    ] + r.notes[1:]
    r.params_used = dict(p.used)
    return r
