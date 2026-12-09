"""NAIC Property & Casualty Risk-Based Capital (P&C RBC), 2022 edition, for a US legal entity.

This is the PROPERTY/CASUALTY formula. Its components are R0 (affiliated insurers and off-balance
sheet items), R1 (fixed income assets), R2 (equity assets), R3 (credit), R4 (reserves), R5 (net
written premium) and Rcat (catastrophe). It is NOT the NAIC life RBC formula, whose components are
C-0 to C-4 (C-1 is asset risk, C-2 insurance risk, C-3 interest rate risk, C-4 business risk) and
which is the formula used in the separate `multiyear-credit-engine` project. The two share the words
"authorized control level" and "total adjusted capital" and nothing else in this module.

Formulas follow the NAIC 2022 Property and Casualty Risk-Based Capital Report including Overview and
Instructions; see docs/naic_rbc_formula_notes.md for page references. All factors are read from
config/frameworks/naic_rbc_pc.yaml.

    total RBC before operational risk = R0 + sqrt(R1^2 + R2^2 + R3^2 + R4^2 + R5^2 + Rcat^2)
    total RBC after covariance        = that amount x (1 + 3%)          (basic operational risk add-on)
    Authorized Control Level (ACL)    = 50% of total RBC after covariance
    RBC ratio                         = total adjusted capital / ACL

Half of the reinsurance recoverable RBC sits in R3; the other half moves to R4 when the reserve RBC
exceeds other credit RBC plus that half, and stays in R3 otherwise.

The formula applies to a US insurer filing the P&C annual statement, not to the Bermuda group. The
detailed statutory inputs of the group's US insurer are not public, so `us_entity_inputs` builds a
"SiriusPoint America-like" entity from the group inputs and config/assumptions_naic_rbc.yaml. Every
amount of the entity is a fixed share of a group amount, so a stress or management action applied to
the group inputs moves the entity in proportion. `reconcile` compares the result with the disclosed
SiriusPoint America figures; the assumptions are not fitted to them.

Simplifications (each listed in docs/naic_rbc_formula_notes.md): company experience adjustments set
to the industry average, no loss-sensitive discount, no asset concentration charge, R0 zero,
collateralised recoverables and other receivables left out, A&H charged with the "Other Health"
factor, catastrophe losses from disclosed group occurrence PMLs.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..inputs import CompanyInputs, build, load_yaml, val
from .base import CapitalResult, Params

FRAMEWORK = "naic_rbc_pc"
ASSUMPTIONS_FILE = "assumptions_naic_rbc.yaml"
AH_LINE = "accident_and_health"                      # pseudo-line used only in the book mapping
SCHEDULE_P_OTHER = "other_incl_credit_accident_health"
MODULES = ("R0", "R1", "R2", "R3", "R4", "R5", "Rcat", "operational")


@dataclass
class USEntity:
    """Statutory inputs of one US P&C insurer for the RBC formula. Amounts in USD millions."""
    name: str
    year: str
    surplus: float                                   # statutory capital and surplus (page 3 line 37)
    nwp_by_line: dict[str, float]                    # Schedule P line -> current-year net written premium
    reserves_by_line: dict[str, float]               # Schedule P line -> net loss and LAE unpaid, undiscounted
    bonds: dict[str, float] = field(default_factory=dict)       # NAIC designation or letter rating -> carrying value
    bond_issuers: int = 802
    cash: float = 0.0                                # cash, cash equivalents and other short-term investments
    common_stock: float = 0.0                        # unaffiliated common stock
    schedule_ba: float = 0.0                         # Schedule BA other invested assets
    reinsurance_uncollateralized: dict[str, float] = field(default_factory=dict)   # reinsurer category -> amount
    reinsurance_collateralized: dict[str, float] = field(default_factory=dict)
    other_credit_rbc: float = 0.0                    # PR012 lines (3)-(7), already an RBC amount
    health_credit_rbc: float = 0.0                   # PR013
    ah_premium: float = 0.0                          # accident and health premium charged on the health pages
    ah_claim_reserves: float = 0.0
    ah_product_mix: dict[str, float] = field(default_factory=lambda: {"other_health": 1.0})
    underwriting_expense_ratio: float = 0.0          # PR018 line (6)
    company_to_industry_loss_ratio: float = 1.0      # PR018 line (3), one value for all lines
    company_to_industry_development: float = 1.0     # PR017 line (3), one value for all lines
    loss_sensitive_direct: float = 0.0               # share of business, PR017/PR018 line (10)
    loss_sensitive_assumed: float = 0.0              # share of business, PR017/PR018 line (11)
    other_discount: float = 0.0                      # PR017 line (7) total; also deducted from capital
    gwp_history: list[float] = field(default_factory=list)      # gross written premium, latest year first
    pad_missing_growth_years: bool = False           # True: apply the 40% rule for missing years
    cat_net_1in100: dict[str, float] = field(default_factory=dict)      # peril -> net modelled loss
    cat_ceded_1in100: dict[str, float] = field(default_factory=dict)    # peril -> ceded recoverable with credit charge
    r0_affiliated_insurers: float = 0.0              # RBC of insurance affiliates, already an RBC amount
    r0_off_balance_sheet: float = 0.0                # PR014 total, already an RBC amount
    asset_concentration_fixed_income: float = 0.0    # PR011, already an RBC amount
    asset_concentration_equity: float = 0.0
    life_subsidiary_c4a: float = 0.0                 # offset to the operational risk add-on
    combined_ratio: float | None = None              # for the trend test

    @property
    def total_adjusted_capital(self) -> float:
        """PR029 with no affiliates and no capital notes: surplus less non-tabular discount."""
        return self.surplus - self.other_discount


# ---- small helpers ----------------------------------------------------------
def _assumption(tree: dict, *path, year: str | None = None):
    node = tree
    for k in path:
        node = node[k]
    if "by_year" in node:
        return node["by_year"].get(year, node["default"])
    return node["value"]


def _lookup(table: dict, key):
    """Factor tables are keyed by strings in YAML; accept int keys too."""
    if key in table:
        return table[key]
    return table[str(key)]


def _check_lines(by_line: dict[str, float], factors: dict) -> None:
    unknown = set(by_line) - set(factors)
    if unknown:
        raise KeyError(f"lines not in the Schedule P line list: {sorted(unknown)}")


def _loss_sensitive_discount(base: float, direct: float, assumed: float, d_direct: float, d_assumed: float) -> float:
    """Line (12): shares are floored at zero and capped at 100% before use."""
    return base * d_direct * min(max(direct, 0.0), 1.0) + base * d_assumed * min(max(assumed, 0.0), 1.0)


def concentration_factor(by_line: dict[str, float], base: float, slope: float, total: float | None = None) -> float:
    """base + slope x (largest line / total); 1.0 for a single line or a non-positive total."""
    tot = sum(by_line.values()) if total is None else total
    if tot <= 0 or not by_line:
        return 1.0
    return base + slope * min(max(max(by_line.values()), 0.0) / tot, 1.0)


# ---- R1, R2: asset risk -----------------------------------------------------
def bond_size_factor(n_issuers: int, p: Params) -> float:
    """PR006: total weighted issuers / total issuers - 1 (zero at 802 issuers)."""
    if n_issuers <= 0:
        return float(p.get("r1", "bond_size_factor_default_when_blank"))
    left, weighted = float(n_issuers), 0.0
    for width, weight in p.get("r1", "bond_size_factor_tiers"):
        n = left if width is None else min(left, float(width))
        weighted += n * float(weight)
        left -= n
    return weighted / n_issuers - 1.0


def fixed_income_risk(e: USEntity, p: Params) -> dict:
    factors = p.get("r1", "bond_factors_by_naic_designation")
    by_designation: dict[str, float] = {}
    for key, amount in e.bonds.items():
        k = str(key)
        if k not in factors:
            k = _lookup(p.get("r1", "rating_to_naic_designation"), key)
        by_designation[k] = by_designation.get(k, 0.0) + amount
    exempt = by_designation.get("us_government", 0.0) * float(factors["us_government"])
    subject = sum(v * float(factors[k]) for k, v in by_designation.items() if k != "us_government")
    size = subject * bond_size_factor(e.bond_issuers, p)
    cash = max(e.cash, 0.0) * p.get("r1", "cash_factor")
    total = exempt + subject + size + cash + e.asset_concentration_fixed_income
    return {"charge": total, "bonds": exempt + subject, "bond_size_factor_rbc": size, "cash": cash,
            "asset_concentration": e.asset_concentration_fixed_income, "bonds_by_designation": by_designation}


def equity_risk(e: USEntity, p: Params) -> dict:
    common = e.common_stock * p.get("r2", "unaffiliated_common_stock_factor")
    ba = e.schedule_ba * p.get("r2", "schedule_ba_factor")
    return {"charge": common + ba + e.asset_concentration_equity, "common_stock": common, "schedule_ba": ba,
            "asset_concentration": e.asset_concentration_equity}


# ---- R3: credit risk --------------------------------------------------------
def credit_risk(e: USEntity, p: Params) -> dict:
    """PR012. Recoverables are stressed by 120%, then charged by reinsurer category. The result is
    split between R3 and R4 in `covariance`."""
    stress = p.get("r3", "reinsurance_recoverable_stress_factor")
    unc = p.get("r3", "reinsurance_factors_uncollateralized")
    col = p.get("r3", "reinsurance_factors_collateralized")
    reins = sum(max(v, 0.0) * stress * float(unc[k]) for k, v in e.reinsurance_uncollateralized.items())
    reins += sum(max(v, 0.0) * stress * float(col[k]) for k, v in e.reinsurance_collateralized.items())
    return {"reinsurance": reins, "other": e.other_credit_rbc, "health": e.health_credit_rbc}


# ---- R4, R5: underwriting risk ----------------------------------------------
def reserve_risk(e: USEntity, p: Params) -> dict:
    """PR017. Returns the reserve RBC after the loss concentration factor (PR032 line 57)."""
    rbc_pct = p.get("r4", "industry_loss_and_expense_rbc_pct")
    inv = p.get("r4", "adjustment_for_investment_income")
    w = p.get("r4", "company_experience_weight")
    _check_lines(e.reserves_by_line, rbc_pct)
    ratio = min(e.company_to_industry_development, p.get("r4", "company_development_cap"))
    d_dir, d_ass = p.get("r4", "loss_sensitive_discount_direct"), p.get("r4", "loss_sensitive_discount_assumed")
    total_res = sum(e.reserves_by_line.values())
    by_line = {}
    for line, res in e.reserves_by_line.items():
        gross = res + (e.other_discount * res / total_res if total_res > 0 else 0.0)
        company_pct = float(rbc_pct[line]) * ratio * w + float(rbc_pct[line]) * (1 - w)
        base = max(0.0, ((company_pct + 1.0) * float(inv[line]) - 1.0) * gross) if gross > 0 else 0.0
        by_line[line] = base - _loss_sensitive_discount(base, e.loss_sensitive_direct, e.loss_sensitive_assumed,
                                                        d_dir, d_ass)
    lcf = concentration_factor(e.reserves_by_line, p.get("r4", "loss_concentration_factor_base"),
                               p.get("r4", "loss_concentration_factor_slope"))
    return {"charge": sum(by_line.values()) * lcf, "before_concentration": sum(by_line.values()),
            "loss_concentration_factor": lcf, "by_line": by_line, "total_reserves": total_res}


def premium_risk(e: USEntity, p: Params) -> dict:
    """PR018. The premium concentration factor uses total net written premium including A&H."""
    rbc_lr = p.get("r5", "industry_rbc_loss_and_lae_ratio")
    inv = p.get("r5", "adjustment_for_investment_income")
    w = p.get("r5", "company_experience_weight")
    _check_lines(e.nwp_by_line, rbc_lr)
    expense = min(max(e.underwriting_expense_ratio, 0.0), p.get("r5", "underwriting_expense_ratio_cap"))
    d_dir, d_ass = p.get("r5", "loss_sensitive_discount_direct"), p.get("r5", "loss_sensitive_discount_assumed")
    by_line = {}
    for line, nwp in e.nwp_by_line.items():
        company_lr = e.company_to_industry_loss_ratio * float(rbc_lr[line]) * w + float(rbc_lr[line]) * (1 - w)
        base = max(0.0, nwp * (company_lr * float(inv[line]) + expense - 1.0)) if nwp > 0 else 0.0
        by_line[line] = base - _loss_sensitive_discount(base, e.loss_sensitive_direct, e.loss_sensitive_assumed,
                                                        d_dir, d_ass)
    total_nwp = sum(e.nwp_by_line.values()) + e.ah_premium
    pcf = concentration_factor(e.nwp_by_line, p.get("r5", "premium_concentration_factor_base"),
                               p.get("r5", "premium_concentration_factor_slope"), total=total_nwp)
    return {"charge": sum(by_line.values()) * pcf, "before_concentration": sum(by_line.values()),
            "premium_concentration_factor": pcf, "by_line": by_line, "total_nwp": total_nwp}


def health_risk(e: USEntity, p: Params, loss_concentration_factor: float) -> dict:
    """A&H business on the health pages: PR019 premium factors and PR024 claim reserves."""
    f = p.get("r5", "health_premium_factors")
    tier = float(f["stop_loss_tier_usd"]) / 1e6          # entity amounts are in USD millions
    premium = 0.0
    for product, share in e.ah_product_mix.items():
        amount = max(e.ah_premium, 0.0) * share
        if product == "stop_loss":
            premium += min(amount, tier) * f["stop_loss_first_25m"] + max(amount - tier, 0.0) * f["stop_loss_excess_of_25m"]
        else:
            premium += amount * float(f[product])
    reserves = max(e.ah_claim_reserves, 0.0) * p.get("r4", "health_claim_reserves_factor") * loss_concentration_factor
    return {"premium": premium, "claim_reserves": reserves}


def growth_risk(e: USEntity, p: Params, total_reserves: float, total_nwp: float) -> dict:
    """PR016 excessive premium growth. Latest-year gross written premium comes first in the history."""
    g = [float(x) for x in e.gwp_history[:4]]
    cap = p.get("growth_risk", "annual_growth_rate_cap")
    rates = [min((g[i] - g[i + 1]) / g[i + 1], cap) for i in range(len(g) - 1) if g[i + 1] > 0]
    if e.pad_missing_growth_years and g:
        rates += [p.get("growth_risk", "missing_year_growth_rate")] * (3 - len(rates))
    average = float(np.mean(rates)) if rates and g[0] > 0 else 0.0
    excess = min(max(average - p.get("growth_risk", "threshold"), 0.0), p.get("growth_risk", "rbc_average_growth_rate_cap"))
    return {"average_growth_rate": average, "excess_growth_rate": excess, "annual_growth_rates": rates,
            "reserves": excess * p.get("growth_risk", "reserve_charge_multiplier") * max(total_reserves, 0.0),
            "premium": excess * p.get("growth_risk", "premium_charge_multiplier") * max(total_nwp, 0.0)}


# ---- Rcat -------------------------------------------------------------------
def catastrophe_risk(e: USEntity, p: Params) -> dict:
    """PR027: sqrt(earthquake^2 + hurricane^2); each peril is the net 1-in-100 modelled loss plus
    1.8% of the ceded recoverable. Other perils (wildfire) are reported but not charged."""
    f_net, f_credit = p.get("rcat", "net_modeled_loss_factor"), p.get("rcat", "contingent_credit_risk_factor")
    charged = p.get("rcat", "perils_in_charge")
    by_peril = {k: f_net * max(e.cat_net_1in100.get(k, 0.0), 0.0) + f_credit * max(e.cat_ceded_1in100.get(k, 0.0), 0.0)
                for k in sorted(set(e.cat_net_1in100) | set(e.cat_ceded_1in100))}
    total = float(np.sqrt(sum(v ** 2 for k, v in by_peril.items() if k in charged)))
    return {"charge": total, "by_peril": by_peril,
            "not_charged": {k: v for k, v in by_peril.items() if k not in charged}}


# ---- covariance, ACL and action levels --------------------------------------
def covariance(r0: float, r1: float, r2: float, other_credit: float, reinsurance_rbc: float, reserve_rbc: float,
               r4_other: float, r5: float, rcat: float, p: Params, health_credit: float = 0.0,
               life_c4a: float = 0.0) -> dict:
    """PR030-PR032. `reserve_rbc` is PR032 line (57) (PR017 result); `r4_other` is the growth and A&H
    reserve charges (lines 58-59); `other_credit` is PR031 line (51)."""
    half = p.get("covariance", "reinsurance_half_credit_share") * reinsurance_rbc      # line (52)
    to_r4 = reserve_rbc > other_credit + half
    r3 = other_credit + half + (0.0 if to_r4 else reinsurance_rbc - half) + health_credit
    r4 = (reinsurance_rbc - half if to_r4 else 0.0) + reserve_rbc + r4_other
    before_op = r0 + float(np.sqrt(r1 ** 2 + r2 ** 2 + r3 ** 2 + r4 ** 2 + r5 ** 2 + rcat ** 2))
    operational = max(p.get("covariance", "operational_risk_factor") * before_op - life_c4a, 0.0)
    total = before_op + operational
    return {"R0": r0, "R1": r1, "R2": r2, "R3": r3, "R4": r4, "R5": r5, "Rcat": rcat, "operational": operational,
            "reinsurance_half_moved_to_r4": to_r4, "total_before_operational": before_op,
            "total_rbc_after_covariance": total,
            "authorized_control_level": p.get("covariance", "authorized_control_level_factor") * total}


def action_levels(acl: float, p: Params) -> dict[str, float]:
    """RBC amount of each level (PR034): 200%, 150%, 100% and 70% of the ACL."""
    return {k: float(m) * acl for k, m in p.get("action_levels", "multiples_of_authorized_control_level").items()}


def action_level(tac: float, acl: float, p: Params, combined_ratio: float | None = None) -> str:
    """Level of regulatory action triggered. A level is triggered when total adjusted capital is
    below its amount (boundary convention is `to_verify`, see the parameter file). The trend test
    (PR033) raises "None" to the Company Action Level when the ratio is between 200% and 300% and the
    combined ratio is above 120%."""
    names = {"mandatory_control_level": "Mandatory Control Level", "authorized_control_level": "Authorized Control Level",
             "regulatory_action_level": "Regulatory Action Level", "company_action_level": "Company Action Level"}
    if acl <= 0:
        return "None"
    for key, amount in sorted(action_levels(acl, p).items(), key=lambda kv: kv[1]):
        if tac < amount:
            return names[key]
    t = p.get("action_levels", "trend_test")
    if combined_ratio is not None and t["ratio_lower"] <= tac / acl <= t["ratio_upper"] \
            and combined_ratio > t["combined_ratio_above"]:
        return "Company Action Level (trend test)"
    return "None"


# ---- US entity from the group inputs ----------------------------------------
def us_entity_inputs(inp: CompanyInputs, assumptions: dict | None = None) -> USEntity:
    """Derive the US entity from the group inputs. Every amount is a fixed share of a group amount
    (`premium_by_book`, `reserve_by_book`, `bonds`, `cash`, `equities`, `reinsurance_net`, `pml_net`,
    `pml_gross`, `available_capital`), so changes to those flow through in proportion."""
    a = assumptions if assumptions is not None else load_yaml(ASSUMPTIONS_FILE)
    year = inp.year

    us_share = _assumption(a, "premium", "us_share_of_group_nwp_by_segment", year=year)
    scale = (_assumption(a, "premium", "entity_share_of_us_underwritten")
             * _assumption(a, "premium", "retention_after_affiliate_reinsurance"))
    segment = _assumption(a, "premium", "book_segment")
    mapping = _assumption(a, "premium", "schedule_p_line_mapping")
    unknown = (set(inp.premium_by_book) | set(inp.reserve_by_book)) - set(mapping)
    if unknown:
        raise KeyError(f"books without a Schedule P mapping: {sorted(unknown)}")

    def by_line(by_book: dict[str, float], factor: float) -> dict[str, float]:
        out: dict[str, float] = {}
        for book, amount in by_book.items():
            us = amount * us_share[segment[book]] * scale * factor
            for line, w in mapping[book].items():
                out[line] = out.get(line, 0.0) + us * w
        return out

    gaap, ebs = inp.gaap.get("net_reserves"), inp.gaap.get("ebs_best_estimate_net_loss")
    gross_up = gaap / ebs if gaap and ebs else 1.0
    nwp, reserves = by_line(inp.premium_by_book, 1.0), by_line(inp.reserve_by_book, gross_up)
    ah_premium, ah_reserves = nwp.pop(AH_LINE, 0.0), reserves.pop(AH_LINE, 0.0)
    if _assumption(a, "accident_and_health", "treatment") == "schedule_p_other":
        nwp[SCHEDULE_P_OTHER] = nwp.get(SCHEDULE_P_OTHER, 0.0) + ah_premium
        reserves[SCHEDULE_P_OTHER] = reserves.get(SCHEDULE_P_OTHER, 0.0) + ah_reserves
        ah_premium = ah_reserves = 0.0

    asset_share = _assumption(a, "investments", "us_entity_share_of_group_invested_assets", year=year)
    letter = _assumption(a, "investments", "bscr_rating_to_letter")
    bonds: dict[str, float] = {}
    for buckets in inp.bonds.values():
        for rating, mv in buckets.items():
            k = _lookup(letter, rating)
            bonds[k] = bonds.get(k, 0.0) + mv * asset_share
    treatment = _assumption(a, "investments", "other_long_term_investments_treatment")
    held = {"schedule_ba": 0.0, "common_stock": 0.0}
    for cls, mv in inp.equities.items():
        held[treatment[cls]] += mv * asset_share

    re_share = _assumption(a, "credit", "us_entity_share_of_group_reinsurance_recoverables", year=year)
    category = _assumption(a, "credit", "bscr_rating_to_reinsurer_category")
    reins: dict[str, float] = {}
    for rating, amount in inp.reinsurance_net.items():
        k = category.get(rating, category.get(str(rating), "vulnerable_6_or_unrated"))
        reins[k] = reins.get(k, 0.0) + amount * re_share

    cat_share = _assumption(a, "catastrophe", "us_entity_share_of_group_pml", year=year)
    combine = _assumption(a, "catastrophe", "combine_zones_within_peril")
    cat_net, cat_ceded = {}, {}
    for peril, zones in _assumption(a, "catastrophe", "peril_zones").items():
        zs = [z for z in zones if z in inp.pml_net]
        if not zs:
            continue
        if combine != "max":
            raise ValueError(f"unknown zone combination rule: {combine}")
        z = max(zs, key=lambda k: inp.pml_net[k][0])
        cat_net[peril] = inp.pml_net[z][0] * cat_share
        cat_ceded[peril] = max(inp.pml_gross[z][0] - inp.pml_net[z][0], 0.0) * cat_share if z in inp.pml_gross else 0.0

    r0 = _assumption(a, "r0", "affiliated_insurers_rbc"), _assumption(a, "r0", "off_balance_sheet_and_deferred_tax")
    return USEntity(
        name=_assumption(a, "entity", "name"), year=year,
        surplus=inp.available_capital * _assumption(a, "capital", "surplus_share_of_group_available_capital", year=year),
        nwp_by_line=nwp, reserves_by_line=reserves, bonds=bonds,
        bond_issuers=int(_assumption(a, "investments", "bond_issuers")),
        cash=inp.cash * asset_share, common_stock=held["common_stock"], schedule_ba=held["schedule_ba"],
        reinsurance_uncollateralized=reins,
        other_credit_rbc=_assumption(a, "credit", "other_credit_rbc"),
        ah_premium=ah_premium, ah_claim_reserves=ah_reserves,
        ah_product_mix=dict(_assumption(a, "accident_and_health", "health_product_mix")),
        underwriting_expense_ratio=_assumption(a, "premium", "company_underwriting_expense_ratio", year=year),
        company_to_industry_loss_ratio=_assumption(a, "premium", "company_to_industry_loss_ratio"),
        company_to_industry_development=_assumption(a, "reserves", "company_to_industry_development"),
        loss_sensitive_direct=_assumption(a, "premium", "loss_sensitive_share_direct"),
        loss_sensitive_assumed=_assumption(a, "premium", "loss_sensitive_share_assumed"),
        other_discount=_assumption(a, "reserves", "non_tabular_discount"),
        gwp_history=list(_assumption(a, "growth", "gross_written_premium_history", year=year)),
        pad_missing_growth_years=_assumption(a, "growth", "missing_year_treatment") == "assign_40_percent",
        cat_net_1in100=cat_net, cat_ceded_1in100=cat_ceded,
        r0_affiliated_insurers=r0[0], r0_off_balance_sheet=r0[1],
        asset_concentration_fixed_income=_assumption(a, "investments", "asset_concentration_charge"),
        combined_ratio=_assumption(a, "trend_test", "combined_ratio", year=year))


# ---- calculation ------------------------------------------------------------
def compute_entity(e: USEntity, params: Params | None = None) -> CapitalResult:
    """P&C RBC of one US entity. required = Authorized Control Level; available = total adjusted capital."""
    p = params or Params(FRAMEWORK)
    fixed, equity, credit = fixed_income_risk(e, p), equity_risk(e, p), credit_risk(e, p)
    res, prem, cat = reserve_risk(e, p), premium_risk(e, p), catastrophe_risk(e, p)
    health = health_risk(e, p, res["loss_concentration_factor"])
    growth = growth_risk(e, p, res["total_reserves"], prem["total_nwp"])
    r5 = prem["charge"] + growth["premium"] + health["premium"]
    c = covariance(e.r0_affiliated_insurers + e.r0_off_balance_sheet, fixed["charge"], equity["charge"],
                   credit["other"], credit["reinsurance"], res["charge"], growth["reserves"] + health["claim_reserves"],
                   r5, cat["charge"], p, health_credit=credit["health"], life_c4a=e.life_subsidiary_c4a)
    acl, tac = c["authorized_control_level"], e.total_adjusted_capital
    by_module = {k: c[k] for k in MODULES}
    return CapitalResult(
        framework="NAIC P&C RBC", required=acl, available=tac, by_module=by_module,
        detail={"entity": e.name, "fixed_income": fixed, "equity": equity, "credit": credit, "reserve": res,
                "premium": prem, "health": health, "growth": growth, "catastrophe": cat,
                "reinsurance_half_moved_to_r4": c["reinsurance_half_moved_to_r4"],
                "total_before_operational": c["total_before_operational"],
                "total_rbc_after_covariance": c["total_rbc_after_covariance"],
                "authorized_control_level": acl, "total_adjusted_capital": tac,
                "action_level_amounts": action_levels(acl, p),
                "action_level": action_level(tac, acl, p, e.combined_ratio),
                "action_level_excluding_trend_test": action_level(tac, acl, p),
                "diversification": c["total_rbc_after_covariance"] - sum(by_module.values())},
        notes=["P&C RBC (R0-R5, Rcat) of a constructed US entity; not the life RBC formula (C-0 to C-4).",
               "Entity inputs are built from group disclosures and stated assumptions; not the company's filing.",
               "Factors are those of the 2022 edition of the NAIC instructions."],
        params_used=dict(p.used))


def compute(inp: CompanyInputs, params: Params | None = None, assumptions: dict | None = None) -> CapitalResult:
    """P&C RBC of the US entity derived from the group inputs."""
    return compute_entity(us_entity_inputs(inp, assumptions), params)


# ---- reconciliation ---------------------------------------------------------
def reconcile(years: tuple[str, ...] = ("ye2025", "ye2024"), subsidiary: str = "siriuspoint_america") -> pd.DataFrame:
    """Model result against the disclosed figures of the US subsidiary (10-K Note 22; the disclosed
    'required statutory capital and surplus' is the Authorized Control Level). Capital is anchored to
    the disclosure by assumption, so the test of the model is the ACL row. The last row per year is a
    balance-sheet check of the constructed entity, not an RBC quantity."""
    ref, a = load_yaml("reference_company.yaml"), load_yaml(ASSUMPTIONS_FILE)
    rows = []
    for year in years:
        node = ref[year]["regulatory_capital"]["us_subsidiaries_naic_rbc"][subsidiary]
        surplus = val(next(v for k, v in node.items() if k.endswith("statutory_capital_and_surplus")))
        acl = val(node["required_statutory_capital_and_surplus_acl"])
        inp = build(year)
        e = us_entity_inputs(inp)
        r = compute_entity(e)
        items = [
            ("total_adjusted_capital", r.available, surplus, "anchored to the disclosure by assumption"),
            ("authorized_control_level", r.required, acl, "model output; disclosed as required capital"),
            ("total_rbc_after_covariance", r.detail["total_rbc_after_covariance"], 2 * acl,
             "disclosed = 2 x disclosed ACL"),
            ("rbc_ratio_tac_over_acl", r.ratio, surplus / acl, "ratio, not USD m"),
        ]
        admitted = a["disclosed_us_entity_facts"]["admitted_assets"]["value"].get(year)
        if admitted is not None:
            liabilities = sum(e.reserves_by_line.values()) + e.ah_claim_reserves + 0.5 * r.detail["premium"]["total_nwp"]
            items.append(("check_net_reserves_plus_half_nwp_vs_admitted_assets_less_surplus", liabilities,
                          admitted - surplus, "balance-sheet check: modelled technical liabilities vs disclosed room"))
        for item, modelled, disclosed, note in items:
            rows.append({"year": year, "entity": subsidiary, "item": item, "modelled": modelled, "disclosed": disclosed,
                         "difference": modelled - disclosed, "difference_pct": 100.0 * (modelled / disclosed - 1.0),
                         "note": note})
    return pd.DataFrame(rows)
