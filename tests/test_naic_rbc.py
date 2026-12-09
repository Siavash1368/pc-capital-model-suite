"""NAIC P&C RBC calculator (R0-R5, Rcat; not life RBC): hand-computed cases, action levels, properties,
parameter-file checks and the reconciliation. No test reads data/raw."""
import copy

import numpy as np
import pandas as pd
import pytest

from pccap import inputs as I
from pccap.frameworks import naic_rbc as N
from pccap.frameworks.base import Params, audit, load_params


def leaf(v):
    return {"value": v, "source": "test", "status": "verified"}


def toy_params():
    return Params("toy", {
        "r1": {"bond_factors_by_naic_designation": leaf({"us_government": 0.0, "1.A": 0.002, "2.B": 0.021}),
               "bond_size_factor_tiers": leaf([[10, 7.8], [90, 1.75], [100, 1.0], [300, 0.8], [None, 0.75]]),
               "bond_size_factor_default_when_blank": leaf(6.8),
               "cash_factor": leaf(0.003),
               "rating_to_naic_designation": leaf({"government": "us_government", "AAA": "1.A", "BBB": "2.B"})},
        "r2": {"unaffiliated_common_stock_factor": leaf(0.15), "schedule_ba_factor": leaf(0.20)},
        "r3": {"reinsurance_recoverable_stress_factor": leaf(1.2),
               "reinsurance_factors_uncollateralized": leaf({"secure_3": 0.028, "vulnerable_6_or_unrated": 0.12}),
               "reinsurance_factors_collateralized": leaf({"secure_3": 0.028, "vulnerable_6_or_unrated": 0.03})},
        "r4": {"industry_loss_and_expense_rbc_pct": leaf({"a": 0.2, "b": 0.5}),
               "adjustment_for_investment_income": leaf({"a": 0.9, "b": 0.8}),
               "company_experience_weight": leaf(0.5), "company_development_cap": leaf(4.0),
               "loss_sensitive_discount_direct": leaf(0.30), "loss_sensitive_discount_assumed": leaf(0.15),
               "loss_concentration_factor_base": leaf(0.7), "loss_concentration_factor_slope": leaf(0.3),
               "health_claim_reserves_factor": leaf(0.05)},
        "r5": {"industry_rbc_loss_and_lae_ratio": leaf({"a": 0.9, "b": 1.1}),
               "adjustment_for_investment_income": leaf({"a": 0.95, "b": 0.8}),
               "company_experience_weight": leaf(0.5), "underwriting_expense_ratio_cap": leaf(4.0),
               "loss_sensitive_discount_direct": leaf(0.30), "loss_sensitive_discount_assumed": leaf(0.15),
               "premium_concentration_factor_base": leaf(0.7), "premium_concentration_factor_slope": leaf(0.3),
               "health_premium_factors": leaf({"other_health": 0.12, "stop_loss_first_25m": 0.35,
                                               "stop_loss_excess_of_25m": 0.25, "stop_loss_tier_usd": 25_000_000})},
        "growth_risk": {"threshold": leaf(0.10), "annual_growth_rate_cap": leaf(0.40),
                        "rbc_average_growth_rate_cap": leaf(0.30), "reserve_charge_multiplier": leaf(0.45),
                        "premium_charge_multiplier": leaf(0.225), "missing_year_growth_rate": leaf(0.40)},
        "rcat": {"perils_in_charge": leaf(["earthquake", "hurricane"]), "net_modeled_loss_factor": leaf(1.0),
                 "contingent_credit_risk_factor": leaf(0.018)},
        "covariance": {"reinsurance_half_credit_share": leaf(0.5), "operational_risk_factor": leaf(0.03),
                       "authorized_control_level_factor": leaf(0.5)},
        "action_levels": {"multiples_of_authorized_control_level": leaf(
            {"company_action_level": 2.0, "regulatory_action_level": 1.5, "authorized_control_level": 1.0,
             "mandatory_control_level": 0.7}),
            "trend_test": leaf({"ratio_lower": 2.0, "ratio_upper": 3.0, "combined_ratio_above": 1.20})}})


def toy_entity(**over):
    base = dict(
        name="toy", year="toy", surplus=400.0,
        nwp_by_line={"a": 200.0, "b": 100.0}, reserves_by_line={"a": 100.0, "b": 300.0},
        bonds={"government": 300.0, "1.A": 1000.0, "BBB": 500.0}, bond_issuers=100, cash=100.0,
        common_stock=50.0, schedule_ba=100.0,
        reinsurance_uncollateralized={"secure_3": 100.0, "vulnerable_6_or_unrated": 50.0},
        reinsurance_collateralized={"vulnerable_6_or_unrated": 100.0}, other_credit_rbc=4.0,
        ah_premium=100.0, ah_claim_reserves=50.0, underwriting_expense_ratio=0.30,
        gwp_history=[150.0, 100.0, 100.0, 100.0],
        cat_net_1in100={"hurricane": 40.0, "earthquake": 30.0, "wildfire": 20.0},
        cat_ceded_1in100={"hurricane": 100.0}, r0_off_balance_sheet=5.0)
    base.update(over)
    return N.USEntity(**base)


# ---- covariance: hand calculation ---------------------------------------------
def test_covariance_half_credit_moves_to_r4_when_reserve_rbc_is_larger():
    # other credit 5, reinsurance 20 -> half 10; reserve RBC 120 > 5 + 10, so the other half goes to R4
    c = N.covariance(r0=10, r1=30, r2=40, other_credit=5, reinsurance_rbc=20, reserve_rbc=120, r4_other=0,
                     r5=80, rcat=60, p=toy_params())
    assert c["reinsurance_half_moved_to_r4"] is True
    assert c["R3"] == pytest.approx(15.0) and c["R4"] == pytest.approx(130.0)
    root = np.sqrt(30**2 + 40**2 + 15**2 + 130**2 + 80**2 + 60**2)          # sqrt(29,625) = 172.119
    assert root == pytest.approx(172.1191, abs=1e-4)
    assert c["total_before_operational"] == pytest.approx(10 + root)         # R0 is outside the square root
    assert c["operational"] == pytest.approx(0.03 * (10 + root))             # 5.4636
    assert c["total_rbc_after_covariance"] == pytest.approx(1.03 * (10 + root))
    assert c["authorized_control_level"] == pytest.approx(0.5 * 1.03 * (10 + root))
    assert c["authorized_control_level"] == pytest.approx(93.7913, abs=1e-4)


def test_covariance_all_reinsurance_rbc_stays_in_r3_otherwise():
    p = toy_params()
    c = N.covariance(0, 0, 0, other_credit=5, reinsurance_rbc=20, reserve_rbc=12, r4_other=3, r5=0, rcat=0, p=p)
    assert c["reinsurance_half_moved_to_r4"] is False
    assert c["R3"] == pytest.approx(25.0) and c["R4"] == pytest.approx(15.0)
    # equality: reserve RBC = other credit + one half -> "less than or equal", stays in R3
    eq = N.covariance(0, 0, 0, other_credit=5, reinsurance_rbc=20, reserve_rbc=15, r4_other=0, r5=0, rcat=0, p=p)
    assert eq["R3"] == pytest.approx(25.0) and eq["R4"] == pytest.approx(15.0)
    # the comparison uses the reserve RBC alone, not growth or A&H reserve charges
    oth = N.covariance(0, 0, 0, other_credit=5, reinsurance_rbc=20, reserve_rbc=12, r4_other=100, r5=0, rcat=0, p=p)
    assert oth["reinsurance_half_moved_to_r4"] is False and oth["R4"] == pytest.approx(112.0)
    # health credit risk is in R3 but not in the comparison
    hc = N.covariance(0, 0, 0, other_credit=5, reinsurance_rbc=20, reserve_rbc=16, r4_other=0, r5=0, rcat=0, p=p,
                      health_credit=50)
    assert hc["reinsurance_half_moved_to_r4"] is True and hc["R3"] == pytest.approx(65.0)


def test_operational_add_on_offset_by_life_subsidiary_c4a():
    p = toy_params()
    c = N.covariance(0, 30, 40, 0, 0, 0, 0, 0, 0, p, life_c4a=1.0)
    assert c["operational"] == pytest.approx(0.03 * 50 - 1.0)
    assert N.covariance(0, 30, 40, 0, 0, 0, 0, 0, 0, p, life_c4a=99.0)["operational"] == 0.0


def test_full_entity_matches_hand_calculation():
    r = N.compute_entity(toy_entity(), toy_params())
    d = r.detail
    # R1: 1,000 x 0.2% + 500 x 2.1% = 12.5; 100 issuers -> (10 x 7.8 + 90 x 1.75)/100 - 1 = 1.355; cash 100 x 0.3%
    r1 = 12.5 + 12.5 * 1.355 + 0.3
    r2 = 50 * 0.15 + 100 * 0.20
    reins = 1.2 * (100 * 0.028 + 50 * 0.12 + 100 * 0.03)                     # 14.16
    # PR017: a (1.2 x 0.9 - 1) x 100 = 8; b (1.5 x 0.8 - 1) x 300 = 60; LCF 0.7 + 0.3 x 300/400 = 0.925
    lcf = 0.925
    reserve = (8 + 60) * lcf
    # PR018: a 200 x (0.9 x 0.95 + 0.3 - 1) = 31; b 100 x (1.1 x 0.8 + 0.3 - 1) = 18; PCF 0.7 + 0.3 x 200/400
    premium = (31 + 18) * 0.85
    # growth: rates 40% (capped), 0, 0 -> average 13.33%, excess 3.33%
    excess = 0.4 / 3 - 0.10
    growth_res, growth_prem = excess * 0.45 * 400, excess * 0.225 * 400
    health_prem, health_res = 100 * 0.12, 50 * 0.05 * lcf
    rcat = np.hypot(40 + 0.018 * 100, 30)                                    # wildfire is not charged
    half = reins / 2
    assert reserve > 4.0 + half
    r3, r4 = 4.0 + half, half + reserve + growth_res + health_res
    r5 = premium + growth_prem + health_prem
    before = 5.0 + np.sqrt(r1**2 + r2**2 + r3**2 + r4**2 + r5**2 + rcat**2)

    assert d["reserve"]["by_line"] == pytest.approx({"a": 8.0, "b": 60.0})
    assert d["premium"]["by_line"] == pytest.approx({"a": 31.0, "b": 18.0})
    assert d["reserve"]["loss_concentration_factor"] == pytest.approx(0.925)
    assert d["premium"]["premium_concentration_factor"] == pytest.approx(0.85)
    assert d["growth"]["reserves"] == pytest.approx(6.0) and d["growth"]["premium"] == pytest.approx(3.0)
    assert d["catastrophe"]["not_charged"] == pytest.approx({"wildfire": 20.0})
    assert r.by_module == pytest.approx({"R0": 5.0, "R1": r1, "R2": r2, "R3": r3, "R4": r4, "R5": r5, "Rcat": rcat,
                                         "operational": 0.03 * before})
    assert d["total_rbc_after_covariance"] == pytest.approx(1.03 * before)
    assert r.required == pytest.approx(0.515 * before)
    assert r.available == 400.0 and r.ratio == pytest.approx(400.0 / (0.515 * before))
    assert r.unverified_params == []


def test_company_experience_loss_sensitive_and_floors():
    p = toy_params()
    base = N.reserve_risk(toy_entity(), p)["by_line"]
    # company development 1.5 x industry: company RBC % = pct x 1.5 x 0.5 + pct x 0.5 = 1.25 x pct
    adverse = N.reserve_risk(toy_entity(company_to_industry_development=1.5), p)["by_line"]
    assert adverse["b"] == pytest.approx((1.625 * 0.8 - 1) * 300)
    # the company development factor is capped at 400%
    capped = N.reserve_risk(toy_entity(company_to_industry_development=9.0), p)["by_line"]
    assert capped["b"] == pytest.approx(((0.5 * 4.0 * 0.5 + 0.25 + 1) * 0.8 - 1) * 300)
    # loss-sensitive discount: 30% x direct share + 15% x assumed share
    ls = N.reserve_risk(toy_entity(loss_sensitive_direct=0.5, loss_sensitive_assumed=0.2), p)["by_line"]
    assert ls["b"] == pytest.approx(base["b"] * (1 - 0.30 * 0.5 - 0.15 * 0.2))
    # negative premium or reserves and a negative factor give zero, not a credit
    assert N.premium_risk(toy_entity(nwp_by_line={"a": -50.0, "b": 100.0}), p)["by_line"]["a"] == 0.0
    assert N.premium_risk(toy_entity(underwriting_expense_ratio=0.0), p)["by_line"] == {"a": 0.0, "b": 0.0}
    assert N.reserve_risk(toy_entity(reserves_by_line={"a": -10.0, "b": 300.0}), p)["by_line"]["a"] == 0.0
    with pytest.raises(KeyError):
        N.reserve_risk(toy_entity(reserves_by_line={"no_such_line": 1.0}), p)


def test_bond_size_factor_growth_and_stop_loss_rules():
    p = toy_params()
    assert N.bond_size_factor(802, p) == pytest.approx(0.0)                   # neutral portfolio
    assert N.bond_size_factor(10, p) == pytest.approx(6.8)
    assert N.bond_size_factor(500, p) == pytest.approx((78 + 157.5 + 100 + 240) / 500 - 1)
    assert N.bond_size_factor(0, p) == pytest.approx(6.8)                     # blank count -> maximum
    g = N.growth_risk(toy_entity(gwp_history=[100.0, 100.0, 100.0, 100.0]), p, 400, 400)
    assert g["reserves"] == 0.0 and g["premium"] == 0.0
    big = N.growth_risk(toy_entity(gwp_history=[800.0, 400.0, 200.0, 100.0]), p, 400, 400)
    assert big["excess_growth_rate"] == pytest.approx(0.30)                   # 40% cap each year, then 40% - 10%
    padded = N.growth_risk(toy_entity(gwp_history=[100.0, 100.0], pad_missing_growth_years=True), p, 400, 400)
    assert padded["average_growth_rate"] == pytest.approx(0.8 / 3)
    assert N.growth_risk(toy_entity(gwp_history=[0.0, 100.0, 100.0]), p, 400, 400)["excess_growth_rate"] == 0.0
    sl = N.health_risk(toy_entity(ah_premium=100.0, ah_product_mix={"stop_loss": 1.0}), p, 1.0)
    assert sl["premium"] == pytest.approx(25 * 0.35 + 75 * 0.25)


# ---- action levels ------------------------------------------------------------
@pytest.mark.parametrize("tac, expected", [
    (250.0, "None"), (200.0, "None"), (199.99, "Company Action Level"), (150.0, "Company Action Level"),
    (149.99, "Regulatory Action Level"), (100.0, "Regulatory Action Level"), (99.99, "Authorized Control Level"),
    (70.0, "Authorized Control Level"), (69.99, "Mandatory Control Level"), (-5.0, "Mandatory Control Level")])
def test_action_level_boundaries(tac, expected):
    assert N.action_level(tac, 100.0, Params(N.FRAMEWORK)) == expected


def test_action_level_amounts_and_trend_test():
    p = Params(N.FRAMEWORK)
    assert N.action_levels(100.0, p) == {"company_action_level": 200.0, "regulatory_action_level": 150.0,
                                         "authorized_control_level": 100.0, "mandatory_control_level": 70.0}
    assert N.action_level(250.0, 100.0, p, combined_ratio=1.25) == "Company Action Level (trend test)"
    assert N.action_level(200.0, 100.0, p, combined_ratio=1.25) == "Company Action Level (trend test)"
    assert N.action_level(300.0, 100.0, p, combined_ratio=1.25) == "Company Action Level (trend test)"
    assert N.action_level(300.01, 100.0, p, combined_ratio=1.25) == "None"
    assert N.action_level(250.0, 100.0, p, combined_ratio=1.20) == "None"      # must exceed 120%
    assert N.action_level(120.0, 100.0, p, combined_ratio=1.50) == "Regulatory Action Level"
    assert N.action_level(50.0, 0.0, p) == "None"


# ---- properties ---------------------------------------------------------------
def random_entity(rng):
    lines = list(load_params(N.FRAMEWORK)["r4"]["industry_loss_and_expense_rbc_pct"]["value"])
    pick = list(rng.choice(lines, size=int(rng.integers(1, 8)), replace=False))
    return N.USEntity(
        name="random", year="toy", surplus=float(rng.uniform(100, 2000)),
        nwp_by_line={k: float(rng.uniform(-20, 500)) for k in pick},
        reserves_by_line={k: float(rng.uniform(-20, 900)) for k in pick},
        bonds={k: float(rng.uniform(0, 800)) for k in ("government", "AAA", "A", "BBB", "BB", "2.C", "6")},
        bond_issuers=int(rng.integers(1, 2000)), cash=float(rng.uniform(-50, 300)),
        common_stock=float(rng.uniform(0, 100)), schedule_ba=float(rng.uniform(0, 100)),
        reinsurance_uncollateralized={"secure_2": float(rng.uniform(0, 300)),
                                      "vulnerable_6_or_unrated": float(rng.uniform(0, 100))},
        reinsurance_collateralized={"secure_5": float(rng.uniform(0, 100))},
        other_credit_rbc=float(rng.uniform(0, 30)), ah_premium=float(rng.uniform(0, 300)),
        ah_claim_reserves=float(rng.uniform(0, 100)), underwriting_expense_ratio=float(rng.uniform(0, 0.5)),
        company_to_industry_loss_ratio=float(rng.uniform(0.5, 2.0)),
        company_to_industry_development=float(rng.uniform(0.5, 2.0)),
        gwp_history=[float(x) for x in rng.uniform(100, 1000, size=4)],
        cat_net_1in100={"hurricane": float(rng.uniform(0, 200)), "earthquake": float(rng.uniform(0, 200))},
        cat_ceded_1in100={"hurricane": float(rng.uniform(0, 300))}, r0_off_balance_sheet=float(rng.uniform(0, 10)))


def scaled(e, k):
    out = copy.deepcopy(e)
    for name in ("nwp_by_line", "reserves_by_line", "bonds", "reinsurance_uncollateralized",
                 "reinsurance_collateralized", "cat_net_1in100", "cat_ceded_1in100"):
        setattr(out, name, {a: v * k for a, v in getattr(e, name).items()})
    for name in ("cash", "common_stock", "schedule_ba", "other_credit_rbc", "ah_premium", "ah_claim_reserves",
                 "r0_off_balance_sheet"):
        setattr(out, name, getattr(e, name) * k)
    return out


def test_properties_on_random_entities():
    rng = np.random.default_rng(2026)
    p = Params(N.FRAMEWORK)
    for _ in range(200):
        e = random_entity(rng)
        r = N.compute_entity(e, p)
        assert set(r.by_module) == set(N.MODULES)
        assert all(v >= 0 for v in r.by_module.values())
        total = r.detail["total_rbc_after_covariance"]
        assert total <= r.undiversified + 1e-9                                # covariance never adds capital
        assert total >= max(r.by_module.values()) - 1e-9
        assert r.required == pytest.approx(0.5 * total)
        assert r.detail["diversification"] <= 1e-9
        bigger = N.compute_entity(scaled(e, 1.5), p)
        assert bigger.required == pytest.approx(1.5 * r.required)             # the formula is linear in exposure
        assert bigger.ratio < r.ratio
        more_cat = copy.deepcopy(e)
        more_cat.cat_net_1in100["hurricane"] += 50.0
        assert N.compute_entity(more_cat, p).ratio < r.ratio


def test_group_changes_flow_to_the_us_entity_in_proportion():
    inp = I.build("ye2025")
    base_e, base = N.us_entity_inputs(inp), N.compute(inp)
    assert base.framework == "NAIC P&C RBC" and base.required > 0 and np.isfinite(base.ratio)
    assert base.unverified_params == ["r1.rating_to_naic_designation"]
    assert base.detail["action_level"] in ("None", "Company Action Level", "Company Action Level (trend test)")

    s = inp.copy()
    s.premium_by_book = {k: v * 1.2 for k, v in s.premium_by_book.items()}
    s.reserve_by_book = {k: v * 1.2 for k, v in s.reserve_by_book.items()}
    e = N.us_entity_inputs(s)
    assert sum(e.nwp_by_line.values()) + e.ah_premium == pytest.approx(
        1.2 * (sum(base_e.nwp_by_line.values()) + base_e.ah_premium))
    assert sum(e.reserves_by_line.values()) == pytest.approx(1.2 * sum(base_e.reserves_by_line.values()))
    grown = N.compute(s)
    assert grown.by_module["R4"] > base.by_module["R4"] and grown.by_module["R5"] > base.by_module["R5"]
    assert grown.ratio < base.ratio

    s = inp.copy()
    s.available_capital *= 0.8
    assert N.us_entity_inputs(s).surplus == pytest.approx(0.8 * base_e.surplus)
    assert N.compute(s).ratio == pytest.approx(0.8 * base.ratio)

    s = inp.copy()
    s.bonds = {c: {r: v * 2 for r, v in b.items()} for c, b in s.bonds.items()}
    s.equities = {k: v * 2 for k, v in s.equities.items()}
    s.reinsurance_net = {k: v * 2 for k, v in s.reinsurance_net.items()}
    e = N.us_entity_inputs(s)
    assert sum(e.bonds.values()) == pytest.approx(2 * sum(base_e.bonds.values()))
    assert e.schedule_ba == pytest.approx(2 * base_e.schedule_ba)
    assert sum(e.reinsurance_uncollateralized.values()) == pytest.approx(2 * sum(base_e.reinsurance_uncollateralized.values()))
    more = N.compute(s)
    assert more.by_module["R1"] > base.by_module["R1"] and more.by_module["R2"] == pytest.approx(2 * base.by_module["R2"])
    assert more.ratio < base.ratio

    s = inp.copy()
    s.premium_by_book["no_such_book"] = 1.0
    with pytest.raises(KeyError):
        N.us_entity_inputs(s)


def test_accident_and_health_treatment_switch():
    inp = I.build("ye2025")
    a = copy.deepcopy(I.load_yaml(N.ASSUMPTIONS_FILE))
    a["accident_and_health"]["treatment"]["value"] = "schedule_p_other"
    e = N.us_entity_inputs(inp, a)
    health = N.us_entity_inputs(inp)
    assert e.ah_premium == 0.0 and e.nwp_by_line[N.SCHEDULE_P_OTHER] == pytest.approx(health.ah_premium)
    assert e.reserves_by_line[N.SCHEDULE_P_OTHER] == pytest.approx(health.ah_claim_reserves)
    assert N.compute(inp, assumptions=a).required > 0


# ---- checks on the real parameter and assumption files -------------------------
def test_every_parameter_has_source_and_status():
    rows = audit(N.FRAMEWORK)
    assert len(rows) > 70
    for r in rows:
        assert r["status"] in ("verified", "to_verify"), r
        assert r["source"], r
        if r["status"] == "verified":
            assert r["has_value"], r
            assert "PDF p." in r["source"], r
    assert sum(r["status"] == "verified" for r in rows) / len(rows) > 0.9
    meta = load_params(N.FRAMEWORK)["meta"]
    assert "2022" in meta["edition"] and "life" in meta["formula_family"].lower()


def test_line_tables_cover_the_19_schedule_p_lines_and_are_in_range():
    p = load_params(N.FRAMEWORK)
    lines = set(p["lines_of_business"]["schedule_p_lines"]["value"])
    assert len(lines) == 19 == p["lines_of_business"]["count"]["value"]
    tables = [p["r4"][k]["value"] for k in ("industry_average_development", "industry_loss_and_expense_rbc_pct",
                                            "adjustment_for_investment_income")]
    tables += [p["r5"][k]["value"] for k in ("industry_average_loss_and_lae_ratio", "industry_rbc_loss_and_lae_ratio",
                                             "adjustment_for_investment_income")]
    for t in tables:
        assert set(t) == lines
    assert all(0 < v < 1 for v in p["r4"]["industry_loss_and_expense_rbc_pct"]["value"].values())
    assert all(0.7 < v < 1 for v in p["r4"]["adjustment_for_investment_income"]["value"].values())
    assert all(0.7 < v < 1 for v in p["r5"]["adjustment_for_investment_income"]["value"].values())
    assert all(0.8 < v < 1.7 for v in p["r5"]["industry_rbc_loss_and_lae_ratio"]["value"].values())
    assert set(p["r5"]["catastrophe_lines"]["value"]) <= lines
    # spot values as printed on PR017 / PR018
    assert p["r4"]["industry_loss_and_expense_rbc_pct"]["value"]["other_liability"] == 0.531
    assert p["r4"]["adjustment_for_investment_income"]["value"]["reinsurance_liability"] == 0.838
    assert p["r5"]["industry_rbc_loss_and_lae_ratio"]["value"]["reinsurance_property_and_financial"] == 1.170
    assert p["r5"]["adjustment_for_investment_income"]["value"]["special_property"] == 0.949
    # effective reserve factor for other liability at industry experience: (1 + 0.531) x 0.852 - 1
    e = N.USEntity(name="x", year="x", surplus=1.0, nwp_by_line={}, reserves_by_line={"other_liability": 100.0})
    assert N.reserve_risk(e, Params(N.FRAMEWORK))["charge"] == pytest.approx(100 * (1.531 * 0.852 - 1))


def test_asset_credit_and_top_level_parameters():
    p = load_params(N.FRAMEWORK)
    bonds = list(p["r1"]["bond_factors_by_naic_designation"]["value"].values())
    assert len(bonds) == 21 and bonds[0] == 0.0 and bonds[-1] == 0.30
    assert bonds == sorted(bonds)
    unc, col = p["r3"]["reinsurance_factors_uncollateralized"]["value"], p["r3"]["reinsurance_factors_collateralized"]["value"]
    assert set(unc) == set(col) == set(p["r3"]["reinsurer_rating_categories"]["value"])
    assert list(unc.values()) == sorted(unc.values()) and all(col[k] <= unc[k] for k in unc)
    assert unc["vulnerable_6_or_unrated"] == 0.12 and col["vulnerable_6_or_unrated"] == 0.03
    assert p["r3"]["reinsurance_recoverable_stress_factor"]["value"] == 1.20
    assert p["r2"]["unaffiliated_common_stock_factor"]["value"] == 0.15
    assert p["covariance"]["operational_risk_factor"]["value"] == 0.03
    assert p["covariance"]["authorized_control_level_factor"]["value"] == 0.5
    assert "R0 + SQRT(R1^2 + R2^2 + R3^2 + R4^2 + R5^2 + Rcat^2)" in p["covariance"]["formula"]["value"]
    assert p["rcat"]["perils_in_charge"]["value"] == ["earthquake", "hurricane"]
    assert p["rcat"]["perils_informational_only"]["value"] == ["wildfire"]
    assert p["action_levels"]["boundary_convention"]["status"] == "to_verify"
    assert p["r1"]["rating_to_naic_designation"]["status"] == "to_verify"
    assert set(p["r1"]["rating_to_naic_designation"]["value"].values()) <= set(p["r1"]["bond_factors_by_naic_designation"]["value"])


def test_assumptions_have_a_rationale_and_are_consistent_with_disclosures():
    a = I.load_yaml(N.ASSUMPTIONS_FILE)
    for section, entries in a.items():
        for name, node in entries.items():
            assert isinstance(node, dict) and (node.get("rationale") or node.get("source")), (section, name)
            assert "value" in node or "by_year" in node, (section, name)
            if "by_year" in node:
                assert "default" in node, (section, name)
    lines = set(load_params(N.FRAMEWORK)["lines_of_business"]["schedule_p_lines"]["value"]) | {N.AH_LINE}
    mapping, segment = a["premium"]["schedule_p_line_mapping"]["value"], a["premium"]["book_segment"]["value"]
    assert set(mapping) == set(segment) == set(I.BOOKS)
    for book, w in mapping.items():
        assert sum(w.values()) == pytest.approx(1.0), book
        assert set(w) <= lines, book
    categories = set(load_params(N.FRAMEWORK)["r3"]["reinsurer_rating_categories"]["value"])
    assert set(a["credit"]["bscr_rating_to_reinsurer_category"]["value"].values()) <= categories

    ref = I.load_yaml("reference_company.yaml")
    facts = a["disclosed_us_entity_facts"]
    for year in ("ye2025", "ye2024"):
        loc = ref[year]["premiums"]["net_written_premium_by_underwriting_location"]["united_states_and_canada"]
        nwp = ref[year]["premiums"]["net_written_premium"]
        share = a["premium"]["us_share_of_group_nwp_by_segment"]["by_year"][year]
        for seg in ("insurance_and_services", "reinsurance"):
            assert share[seg] == pytest.approx(I.val(loc[seg]) / I.val(nwp[seg]), abs=1e-5)
        total = I.val(loc["total"]) / I.val(nwp["total"])
        assert share["corporate"] == pytest.approx(total, abs=1e-5)
        assert a["credit"]["us_entity_share_of_group_reinsurance_recoverables"]["by_year"][year] == pytest.approx(total, abs=1e-5)
        assert a["catastrophe"]["us_entity_share_of_group_pml"]["by_year"][year] == pytest.approx(share["reinsurance"])
        reg = ref[year]["regulatory_capital"]
        node = reg["us_subsidiaries_naic_rbc"]["siriuspoint_america"]
        surplus = I.val(next(v for k, v in node.items() if k.endswith("statutory_capital_and_surplus")))
        group = I.val(reg["group"]["available_statutory_economic_capital_and_surplus"])
        assert a["capital"]["surplus_share_of_group_available_capital"]["by_year"][year] == pytest.approx(surplus / group, abs=1e-5)
        invested = I.val(ref[year]["investments"]["total_invested_assets_and_cash"])
        assert a["investments"]["us_entity_share_of_group_invested_assets"]["by_year"][year] == pytest.approx(
            a["investments"]["invested_assets_share_of_admitted_assets"]["value"] * facts["admitted_assets"]["value"][year] / invested, abs=1e-5)
        p = ref[year]["premiums"]
        expense = (I.val(p["acquisition_costs_net"]["total"]) + I.val(p["other_underwriting_expenses"]["total"])) / I.val(nwp["total"])
        assert a["premium"]["company_underwriting_expense_ratio"]["by_year"][year] == pytest.approx(expense, abs=1e-4)
        assert a["growth"]["gross_written_premium_history"]["by_year"][year][0] == I.val(p["gross_written_premium"]["total"])


# ---- reconciliation -------------------------------------------------------------
def test_reconcile_runs_and_reports_the_gap_without_fitting():
    df = N.reconcile()
    assert isinstance(df, pd.DataFrame)
    assert {"year", "item", "modelled", "disclosed", "difference", "difference_pct", "note"} <= set(df.columns)
    assert set(df["year"]) == {"ye2025", "ye2024"}
    assert np.isfinite(df[["modelled", "disclosed", "difference", "difference_pct"]].to_numpy()).all()
    row = df[(df.year == "ye2025")].set_index("item")
    assert row.loc["authorized_control_level", "disclosed"] == 263.4
    assert row.loc["total_adjusted_capital", "disclosed"] == 777.8
    assert row.loc["total_adjusted_capital", "modelled"] == pytest.approx(777.8, abs=0.01)   # anchored
    assert row.loc["total_rbc_after_covariance", "disclosed"] == pytest.approx(526.8)
    assert row.loc["rbc_ratio_tac_over_acl", "disclosed"] == pytest.approx(777.8 / 263.4)
    assert row.loc["authorized_control_level", "modelled"] > 0
    assert row.loc["authorized_control_level", "difference"] == pytest.approx(
        row.loc["authorized_control_level", "modelled"] - 263.4)
    assert N.reconcile(years=("ye2024",)).set_index("item").loc["authorized_control_level", "disclosed"] == 192.0
