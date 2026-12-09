"""Solvency II standard formula: hand-computed toy cases, properties, parameter checks, SINT reconciliation."""
import copy
import math
from dataclasses import replace

import numpy as np
import pytest

from pccap import inputs as I
from pccap.engines.aggregation import check_correlation
from pccap.frameworks import solvency2 as s2
from pccap.frameworks.base import Params, audit, load_params


@pytest.fixture()
def p():
    return Params("solvency2")


def toy_entity(**over):
    base = dict(
        name="toy", own_funds=1000.0,
        nl_premium={"fire_and_other_property": 100.0, "credit_and_suretyship": 50.0},
        nl_reserve={"fire_and_other_property": 200.0},
        health_premium={"medical_expense": 100.0}, health_reserve={"medical_expense": 50.0},
        bonds=[s2.Bond(500.0, 3.0, 2), s2.Bond(300.0, 3.0, None, "government_eea")],
        equities={"type1": 100.0, "type2": 100.0}, symmetric_adjustment=0.05,
        interest_assets=[(800.0, 3.0)], interest_liabilities=[(250.0, 2.0)], risk_free_rate=0.03,
        fx_positions={"USD": 80.0, "GBP": -20.0},
        type1=[s2.Exposure(100.0, 2), s2.Exposure(100.0, 2)], type2_other=200.0, type2_overdue=10.0,
        earned_premium_gross_nl=400.0, tp_gross_nl=500.0, tax_rate=0.2, lac_dt_cap=None)
    base.update(over)
    return s2.EntityInputs(**base)


# ---- non-life and health premium and reserve risk ---------------------------------
def test_segment_sigma_formula():
    # sqrt(8^2 + 8*20 + 20^2) / 300
    assert s2.segment_sigma(100, 200, 0.08, 0.10) == pytest.approx(math.sqrt(624) / 300)
    assert s2.segment_sigma(100, 0, 0.2, 0.3) == pytest.approx(0.2)
    assert s2.segment_sigma(0, 0, 0.2, 0.3) == 0.0


def test_non_life_premium_reserve_hand_calculation(p):
    r = s2.premium_reserve_risk({"fire_and_other_property": 100.0, "credit_and_suretyship": 50.0},
                                {"fire_and_other_property": 200.0}, p)
    prop = math.sqrt((0.08 * 0.8 * 100) ** 2 + (0.08 * 0.8 * 100) * (0.10 * 200) + (0.10 * 200) ** 2)   # NP factor 80 %
    credit = 0.19 * 50
    sigma_v = math.sqrt(prop ** 2 + credit ** 2 + 2 * 0.25 * prop * credit)                          # Annex IV (4,6) = 0.25
    assert r["charge"] == pytest.approx(3 * sigma_v)
    assert r["volume"] == pytest.approx(350.0)
    assert r["sigma"] == pytest.approx(sigma_v / 350.0)
    # negative volumes are floored at zero, unknown segments are rejected
    assert s2.premium_reserve_risk({"general_liability": -5.0}, {"general_liability": -1.0}, p)["charge"] == 0.0
    with pytest.raises(KeyError):
        s2.premium_reserve_risk({"no_such_segment": 1.0}, {}, p)


def test_health_nslt_hand_calculation(p):
    e = toy_entity(health_premium={"medical_expense": 100.0, "income_protection": 200.0},
                   health_reserve={"medical_expense": 50.0}, health_premium_provision={"medical_expense": -10.0},
                   health_cat_given=30.0)
    h = s2.health_risk(e, p)
    med = math.sqrt(5.0 ** 2 + 5.0 * 2.85 + 2.85 ** 2)       # 5 % x 100, 5.7 % x 50
    inc = 0.085 * 200
    pr = 3 * math.sqrt(med ** 2 + inc ** 2 + 2 * 0.5 * med * inc)
    nslt = math.hypot(pr, 0.4 * 10.0)
    assert h["premium_reserve"] == pytest.approx(pr)
    assert h["nslt"] == pytest.approx(nslt)
    assert h["charge"] == pytest.approx(math.sqrt(nslt ** 2 + 30.0 ** 2 + 2 * 0.25 * nslt * 30.0))


def test_lapse_proxy_and_catastrophe_formulas(p):
    assert s2.lapse_risk({"a": -100.0, "b": 40.0, "c": -10.0}, 0.4) == pytest.approx(44.0)
    cat = s2.CatInputs(natural_given=30.0, natural_other_regions_premium={"windstorm": 100.0, "earthquake": 100.0},
                       np_property_premium=40.0,
                       liability_premium={"other_general_liability": 200.0, "np_reinsurance": 10.0},
                       credit_premium=50.0, credit_large_default=20.0,
                       other_premium={"miscellaneous_financial_loss": 100.0, "mat_other_than_marine_aviation": 10.0,
                                      "np_mat_other_than_marine_aviation": 4.0},
                       man_made_given={"fire": 60.0}, div=0.5,
                       net_to_gross={"natural": 0.5, "liability": 0.4})
    c = s2.catastrophe_risk(cat, p)
    div = 0.5 * 0.5 + 0.5
    natural = math.sqrt(30.0 ** 2 + (1.75 * div * 100 * 0.5) ** 2 + (1.2 * div * 100 * 0.5) ** 2)
    np_prop = 2.5 * div * 40.0
    la, lb = 1.0 * 200 * 0.4, 2.1 * 10 * 0.4
    liability = math.sqrt(la ** 2 + lb ** 2 + 2 * 0.5 * la * lb)
    credit = math.hypot(20.0, 50.0)
    man_made = math.sqrt(liability ** 2 + credit ** 2 + 60.0 ** 2)
    other = math.sqrt((1.0 * 10 + 2.5 * 4) ** 2 + (0.4 * 100) ** 2)
    assert c["natural"] == pytest.approx(natural)
    assert c["np_property"] == pytest.approx(np_prop)
    assert c["liability"] == pytest.approx(liability)
    assert c["man_made"] == pytest.approx(man_made)
    assert c["other"] == pytest.approx(other)
    assert c["charge"] == pytest.approx(math.sqrt((natural + np_prop) ** 2 + man_made ** 2 + other ** 2))
    with pytest.raises(KeyError):
        s2.catastrophe_risk(s2.CatInputs(liability_premium={"no_such_group": 1.0}), p)


def test_non_life_module_aggregation(p):
    e = toy_entity(nl_premium_provision={"fire_and_other_property": -50.0}, cat=s2.CatInputs(natural_given=80.0))
    nl = s2.non_life_risk(e, p)
    pr, cat, lapse = nl["premium_reserve"], 80.0, 20.0
    assert nl["catastrophe"] == pytest.approx(cat) and nl["lapse"] == pytest.approx(lapse)
    assert nl["charge"] == pytest.approx(math.sqrt(pr ** 2 + cat ** 2 + lapse ** 2 + 2 * 0.25 * pr * cat))


# ---- market risk ----------------------------------------------------------------------
def test_interest_shock_interpolation(p):
    up = load_params("solvency2")["market"]["interest_rate"]["shock_up_by_maturity"]["value"]
    down = load_params("solvency2")["market"]["interest_rate"]["shock_down_by_maturity"]["value"]
    assert s2.interest_shock(0.5, up) == 0.70 and s2.interest_shock(0.5, down) == 0.75
    assert s2.interest_shock(2.5, up) == pytest.approx(0.67)
    assert s2.interest_shock(55, up) == pytest.approx(0.23)          # between 26 % (20y) and 20 % (90y)
    assert s2.interest_shock(120, down) == 0.20
    assert s2.interest_shock(10, down) == 0.31


def test_interest_rate_risk_hand_calculation(p):
    # rate 3 %: up shock at 3y = 64 % x 3 % = 1.92 pp; at 2y = 70 % x 3 % = 2.1 pp
    r = s2.interest_rate_risk([(800.0, 3.0)], [(250.0, 2.0)], 0.03, p)
    up = 800 * 3 * 0.0192 - 250 * 2 * 0.021
    down = 250 * 2 * 0.65 * 0.03 - 800 * 3 * 0.56 * 0.03
    assert r["up"] == pytest.approx(up) and r["down"] == pytest.approx(down)
    assert r["charge"] == pytest.approx(up) and r["scenario"] == "up"
    # the upward shock is at least one percentage point; no downward shock at non-positive rates
    low = s2.interest_rate_risk([(100.0, 5.0)], [], 0.01, p)
    assert low["charge"] == pytest.approx(100 * 5 * 0.01)
    neg = s2.interest_rate_risk([], [(100.0, 5.0)], -0.001, p)
    assert neg["charge"] == 0.0 and neg["scenario"] == "none"
    # liabilities longer than assets: the decrease binds
    d = s2.interest_rate_risk([(100.0, 1.0)], [(100.0, 10.0)], 0.03, p)
    assert d["scenario"] == "down"
    assert d["charge"] == pytest.approx(100 * 10 * 0.31 * 0.03 - 100 * 1 * 0.75 * 0.03)


@pytest.mark.parametrize("kind, cqs, dur, expected", [
    ("corporate", 2, 3.0, 0.014 * 3),
    ("corporate", 2, 0.5, 0.014),                       # duration floor of one year
    ("corporate", 3, 7.0, 0.125 + 0.015 * 2),
    ("corporate", 0, 5.0, 0.009 * 5),                   # "up to 5" includes 5
    ("corporate", 5, 25.0, 0.635 + 0.005 * 5),
    ("corporate", 6, 12.0, 0.585 + 0.005 * 2),
    ("corporate", None, 12.0, 0.235 + 0.012 * 2),
    ("corporate", None, 200.0, 1.0),                    # capped at 100 %
    ("government_eea", None, 8.0, 0.0),
    ("government_other", 1, 8.0, 0.0),
    ("government_other", 2, 3.0, 0.011 * 3),
    ("government_other", 4, 12.0, 0.20 + 0.010 * 2),
    ("covered", 0, 8.0, 0.035 + 0.005 * 3),
    ("covered", 1, 2.0, 0.009 * 2),
    ("covered", 2, 2.0, 0.014 * 2),                     # no relief below step 1
    ("securitisation_senior_sts", 0, 4.0, 0.010 * 4),
    ("securitisation_non_senior_sts", 3, 6.0, 0.395 + 0.047 * 1),
    ("securitisation_other", 1, 3.0, 0.134 * 3),
    ("securitisation_other", 4, 2.0, 1.0),
    ("securitisation_other", None, 2.0, 1.0),
])
def test_spread_stress_table_lookups(p, kind, cqs, dur, expected):
    assert s2.spread_stress(kind, cqs, dur, p) == pytest.approx(expected)


def test_spread_risk_sums_positions(p):
    bonds = [s2.Bond(500.0, 3.0, 2), s2.Bond(300.0, 3.0, None, "government_eea"),
             s2.Bond(100.0, 2.0, 1, "securitisation_other")]
    r = s2.spread_risk(bonds, p)
    assert r["bonds"] == pytest.approx(500 * 0.042)
    assert r["securitisation"] == pytest.approx(100 * 0.268)
    assert r["charge"] == pytest.approx(500 * 0.042 + 100 * 0.268)
    with pytest.raises(KeyError):
        s2.spread_stress("no_such_kind", 1, 2.0, p)
    with pytest.raises(ValueError):
        s2.spread_stress("corporate", 9, 2.0, p)


def test_equity_currency_concentration(p):
    e = s2.equity_risk({"type1": 100.0, "type2": 100.0, "strategic_type2": 50.0}, 0.05, p)
    e1, e2 = 100 * 0.44, 100 * 0.54 + 50 * 0.22          # strategic holdings take no symmetric adjustment
    assert e["charge"] == pytest.approx(math.sqrt(e1 ** 2 + 2 * 0.75 * e1 * e2 + e2 ** 2))
    # the symmetric adjustment is limited to +/- 10 %
    assert s2.equity_risk({"type1": 100.0}, 0.5, p)["charge"] == pytest.approx(49.0)
    assert s2.equity_risk({"type2": 100.0}, -0.5, p)["charge"] == pytest.approx(39.0)
    assert s2.currency_risk({"USD": 80.0, "GBP": -20.0}, p) == pytest.approx(25.0)
    # XS = 100 - 1.5 % x 1000 = 85 at 27 %; second name below its 3 % threshold
    assert s2.concentration_risk([(100.0, 3), (20.0, 1)], 1000.0, p) == pytest.approx(85 * 0.27)
    assert s2.concentration_risk([(100.0, 3), (100.0, 5)], 1000.0, p) == pytest.approx(85 * math.hypot(0.27, 0.73))


def test_market_aggregation_and_parameter_a(p):
    e = toy_entity()
    m = s2.market_risk(e, p)
    c = {"ir": m["interest_rate"], "eq": m["equity"], "sp": 500 * 0.042, "fx": 25.0}
    assert m["spread"] == pytest.approx(c["sp"]) and m["currency"] == pytest.approx(c["fx"])
    assert m["parameter_a"] == 0.0                         # the increase scenario binds
    total = math.sqrt(c["ir"] ** 2 + c["eq"] ** 2 + c["sp"] ** 2 + c["fx"] ** 2 + 2 * 0.75 * c["eq"] * c["sp"]
                      + 2 * 0.25 * c["fx"] * (c["ir"] + c["eq"] + c["sp"]))
    assert m["charge"] == pytest.approx(total)
    down = s2.market_risk(toy_entity(interest_assets=[(100.0, 1.0)], interest_liabilities=[(800.0, 8.0)]), p)
    assert down["parameter_a"] == 0.5
    ir = down["interest_rate"]
    total = math.sqrt(ir ** 2 + c["eq"] ** 2 + c["sp"] ** 2 + c["fx"] ** 2 + 2 * 0.75 * c["eq"] * c["sp"]
                      + 2 * 0.5 * ir * (c["eq"] + c["sp"]) + 2 * 0.25 * c["fx"] * (ir + c["eq"] + c["sp"]))
    assert down["charge"] == pytest.approx(total)


# ---- counterparty default risk ----------------------------------------------------------
def test_type1_single_exposure_is_a_bernoulli_loss(p):
    # V_inter + V_intra of one exposure collapses to PD (1 - PD) LGD^2
    r = s2.type1_default([s2.Exposure(1000.0, pd=0.002)], p)
    sigma = 1000.0 * math.sqrt(0.002 * 0.998)
    assert r["sigma"] == pytest.approx(sigma)
    assert r["charge"] == pytest.approx(3 * sigma)        # sigma / LGD = 4.5 % <= 7 %


def test_type1_hand_calculation_and_thresholds(p):
    pd2 = 0.0005                                          # credit quality step 2
    r = s2.type1_default([s2.Exposure(100.0, 2), s2.Exposure(300.0, 2)], p)
    v_inter = pd2 * (1 - pd2) * pd2 * (1 - pd2) / (1.25 * 2 * pd2 - pd2 ** 2) * 400.0 ** 2
    v_intra = 1.5 * pd2 * (1 - pd2) / (2.5 - pd2) * (100.0 ** 2 + 300.0 ** 2)
    assert r["v_inter"] == pytest.approx(v_inter) and r["v_intra"] == pytest.approx(v_intra)
    assert r["charge"] == pytest.approx(3 * math.sqrt(v_inter + v_intra))
    # two probability classes: cross terms count once for each ordered pair
    a, b = 0.0005, 0.012
    mixed = s2.type1_default([s2.Exposure(100.0, 2), s2.Exposure(50.0, 4)], p)

    def term(x, y, lx, ly):
        return x * (1 - x) * y * (1 - y) / (1.25 * (x + y) - x * y) * lx * ly

    v = (term(a, a, 100, 100) + term(b, b, 50, 50) + 2 * term(a, b, 100, 50)
         + 1.5 * a * (1 - a) / (2.5 - a) * 100 ** 2 + 1.5 * b * (1 - b) / (2.5 - b) * 50 ** 2)
    assert mixed["sigma"] == pytest.approx(math.sqrt(v))
    # 7 % < sigma / LGD <= 20 %: five standard deviations; above 20 %: the whole loss-given-default
    mid = s2.type1_default([s2.Exposure(100.0, 4)], p)
    assert mid["charge"] == pytest.approx(5 * 100 * math.sqrt(0.012 * 0.988))
    assert s2.type1_default([s2.Exposure(100.0, 5)], p)["charge"] == pytest.approx(100.0)
    assert s2.type1_default([], p)["charge"] == 0.0
    assert s2.type1_default([s2.Exposure(100.0, pd=0.0)], p)["charge"] == 0.0
    with pytest.raises(ValueError):
        s2.type1_default([s2.Exposure(100.0)], p)


def test_reinsurance_lgd_type2_and_module(p):
    assert s2.reinsurance_lgd(1000.0, 200.0, 100.0, p) == pytest.approx(0.5 * 1100 - 100)
    assert s2.reinsurance_lgd(1000.0, 200.0, 100.0, p, collateral_factor=0.5) == pytest.approx(0.5 * 1100 - 50)
    assert s2.reinsurance_lgd(1000.0, 0.0, 0.0, p, heavily_collateralised=True) == pytest.approx(900.0)
    assert s2.reinsurance_lgd(100.0, 0.0, 500.0, p) == 0.0
    assert s2.type2_default(200.0, 10.0, p) == pytest.approx(0.15 * 200 + 0.9 * 10)
    c = s2.counterparty_default_risk(toy_entity(), p)
    t1, t2 = c["type1"], 39.0
    assert c["charge"] == pytest.approx(math.sqrt(t1 ** 2 + 1.5 * t1 * t2 + t2 ** 2))


# ---- operational risk, deferred taxes, SCR ------------------------------------------------
def test_operational_risk_hand_calculation(p):
    r = s2.operational_risk(10_000.0, 400.0, 100.0, 500.0, 1000.0, p)
    assert r["op_premiums"] == pytest.approx(0.04 * 100 + 0.03 * 400)
    assert r["op_provisions"] == pytest.approx(0.0045 * 1000 + 0.03 * 500)
    assert r["charge"] == pytest.approx(19.5)
    # growth above 20 %: 0.03 x (400 - 1.2 x 300) = 1.2 and 0.04 x (100 - 1.2 x 50) = 1.6
    g = s2.operational_risk(10_000.0, 400.0, 100.0, 0.0, 0.0, p, prior_earned_nl=300.0, prior_earned_life=50.0)
    assert g["charge"] == pytest.approx(16.0 + 1.2 + 1.6)
    # cap at 30 % of the BSCR, plus 25 % of unit-linked expenses
    capped = s2.operational_risk(50.0, 400.0, 100.0, 500.0, 1000.0, p, expenses_ul=8.0)
    assert capped["charge"] == pytest.approx(15.0 + 2.0) and capped["capped_by_bscr"]


def test_lac_dt():
    assert s2.lac_dt(1000.0, 100.0, 0.2)["adjustment"] == pytest.approx(-220.0)
    assert s2.lac_dt(1000.0, 100.0, 0.2, cap=50.0)["adjustment"] == pytest.approx(-50.0)
    assert s2.lac_dt(1000.0, 100.0, 0.2, cap=0.0)["adjustment"] == 0.0
    assert s2.lac_dt(1000.0, 100.0, 0.2, cap=50.0)["uncapped"] == pytest.approx(-220.0)


def test_compute_entity_matches_hand_aggregation(p):
    e = toy_entity(life_given=40.0)
    r = s2.compute_entity(e, p)
    m, d, life, h, nl = (r.by_module[k] for k in s2.MODULES)
    assert life == 40.0
    bscr = math.sqrt(m ** 2 + d ** 2 + life ** 2 + h ** 2 + nl ** 2
                     + 2 * 0.25 * (m * d + m * life + m * h + m * nl + d * life + d * h + life * h) + 2 * 0.5 * d * nl)
    assert r.detail["bscr"] == pytest.approx(bscr)
    op = max(0.03 * 400.0, 0.03 * 500.0)
    assert r.by_module["operational"] == pytest.approx(op)
    assert r.required == pytest.approx((bscr + op) * (1 - 0.2))
    assert r.ratio == pytest.approx(1000.0 / r.required)
    assert r.detail["diversification"] == pytest.approx(bscr - (m + d + life + h + nl))
    assert r.unverified_params == []
    assert set(r.params_used.values()) == {"verified"}


def test_results_follow_the_parameter_tree():
    tree = copy.deepcopy(load_params("solvency2"))
    n = len(s2.MODULES)
    tree["scr"]["bscr_correlation"]["value"]["matrix"] = np.eye(n).tolist()
    tree["non_life"]["premium_reserve_multiplier"]["value"] = 2
    tree["operational"]["provision_factors"]["status"] = "to_verify"
    e = toy_entity(nl_premium={"credit_and_suretyship": 50.0}, nl_reserve={})
    r = s2.compute_entity(e, Params("toy", tree))
    assert r.by_module["non_life"] == pytest.approx(2 * 0.19 * 50)
    assert r.detail["bscr"] == pytest.approx(math.sqrt(sum(r.by_module[k] ** 2 for k in s2.MODULES)))
    assert r.unverified_params == ["operational.provision_factors"]


# ---- properties ---------------------------------------------------------------------------
def test_properties_of_the_entity_calculation(p):
    base = s2.compute_entity(toy_entity(), p)
    assert all(v >= 0 for v in base.by_module.values())
    assert base.detail["bscr"] <= sum(base.by_module[k] for k in s2.MODULES)
    assert base.required <= base.undiversified
    assert base.detail["lac_dt"]["adjustment"] <= 0
    e = toy_entity()
    big = replace(e, nl_premium={k: 2 * v for k, v in e.nl_premium.items()},
                  nl_reserve={k: 2 * v for k, v in e.nl_reserve.items()})
    assert s2.compute_entity(big, p).ratio < base.ratio
    risky = replace(e, bonds=[s2.Bond(b.value, b.duration, 4 if b.cqs is not None else None, b.kind) for b in e.bonds])
    assert s2.compute_entity(risky, p).by_module["market"] > base.by_module["market"]
    rng = np.random.default_rng(7)
    for _ in range(20):
        x = rng.uniform(0.0, 500.0, size=8)
        r = s2.compute_entity(toy_entity(
            nl_premium={"general_liability": x[0], "np_property_reinsurance": x[1]},
            nl_reserve={"general_liability": x[2]}, equities={"type2": x[3]},
            bonds=[s2.Bond(x[4], 1 + x[5] / 50, int(x[6] // 100))], type2_other=x[7]), p)
        assert all(v >= 0 for v in r.by_module.values())
        assert 0 < r.required <= r.undiversified + 1e-9


# ---- group lens ---------------------------------------------------------------------------
def toy_company(**over):
    base = dict(
        year="toy", available_capital=1000.0, disclosed_ecr=0.0, disclosed_ratio=0.0, disclosed_msm=0.0,
        premium_by_book={"ins_casualty": 200.0, "re_property_other": 300.0, "ins_accident_health": 100.0},
        reserve_by_book={"ins_casualty": 600.0, "re_property_other": 100.0, "ins_accident_health": 50.0},
        line_mapping={}, bonds={"corporate_and_sovereign": {0: 500.0, 3: 1000.0}, "rmbs": {2: 100.0}},
        cash=100.0, cash_rating=3, cash_largest_share=1.0, equities={"other_equities": 50.0},
        asset_duration=3.0, liability_duration=3.0, reinsurance_net={3: 200.0}, largest_reinsurer_share=1.0,
        receivables_due=100.0, receivables_deferred=100.0, pml_net={}, pml_gross={}, tax_rate=0.2)
    base.update(over)
    return I.CompanyInputs(**base)


@pytest.fixture()
def flat_cat(monkeypatch):
    """The cat engine is tested elsewhere; the lens only reads the net 1-in-200 aggregate loss."""
    monkeypatch.setattr(s2.bscr_framework, "cat_metrics", lambda inp, **k: {"aep_200": 80.0})


def test_group_lens_mapping_and_hand_checks(p, flat_cat):
    inp = toy_company()
    e = s2.group_entity(inp, p)
    assert e.nl_premium == pytest.approx({"general_liability": 200.0, "fire_and_other_property": 180.0,
                                          "np_property_reinsurance": 120.0})
    assert e.health_premium == pytest.approx({"medical_expense": 70.0, "income_protection": 30.0})
    assert sum(e.nl_reserve.values()) + sum(e.health_reserve.values()) == pytest.approx(750.0)
    r = s2.compute(inp, p)
    # sovereign 0 %, A-rated corporates 1.4 % x 3, AA structured 13.4 % x 3 (non-STS securitisation)
    assert r.detail["market"]["spread"] == pytest.approx(1000 * 0.042 + 100 * 0.402)
    assert r.detail["market"]["equity"] == pytest.approx(50 * 0.49)
    assert r.detail["market"]["currency"] == pytest.approx(0.25 * 0.30 * 1000.0)
    assert r.detail["counterparty_default"]["type2"] == pytest.approx(0.15 * 200.0)
    cat = r.detail["non_life"]["catastrophe_detail"]
    assert cat["natural"] == pytest.approx(80.0) and cat["liability"] == pytest.approx(200.0)
    assert r.by_module["life"] == 0.0 and r.detail["lac_dt"]["adjustment"] == 0.0
    assert r.available == 1000.0 and r.ratio == pytest.approx(1000.0 / r.required)
    assert r.detail["sensitivities"]["structured_as_corporate_bonds"]["scr"] < r.required
    assert r.unverified_params == []
    with pytest.raises(KeyError):
        s2.compute(toy_company(premium_by_book={"no_such_book": 1.0}), p)


def test_group_lens_responds_to_mutated_inputs(p, flat_cat):
    base = s2.compute(toy_company(), p)
    assert all(v >= 0 for v in base.by_module.values()) and base.required <= base.undiversified

    def changed(mutate):
        inp = toy_company()
        mutate(inp)
        return s2.compute(inp, p)

    more_premium = changed(lambda i: i.premium_by_book.update({k: 1.5 * v for k, v in i.premium_by_book.items()}))
    assert more_premium.by_module["non_life"] > base.by_module["non_life"] and more_premium.ratio < base.ratio
    more_reserve = changed(lambda i: i.reserve_by_book.update({k: 1.5 * v for k, v in i.reserve_by_book.items()}))
    assert more_reserve.by_module["non_life"] > base.by_module["non_life"] and more_reserve.ratio < base.ratio
    downgraded = changed(lambda i: i.bonds.update({"corporate_and_sovereign": {0: 500.0, 5: 1000.0}}))
    assert downgraded.detail["market"]["spread"] > base.detail["market"]["spread"]
    more_equity = changed(lambda i: i.equities.update({"other_equities": 500.0}))
    assert more_equity.detail["market"]["equity"] == pytest.approx(500 * 0.49)
    more_reins = changed(lambda i: i.reinsurance_net.update({6: 400.0}))
    assert more_reins.detail["counterparty_default"]["type1"] > base.detail["counterparty_default"]["type1"]
    less_capital = changed(lambda i: setattr(i, "available_capital", 600.0))
    assert less_capital.available == 600.0 and less_capital.ratio < base.ratio
    negative = changed(lambda i: i.premium_by_book.update({"ins_casualty": -5.0}))
    assert negative.required > 0


def test_group_lens_on_the_reference_company():
    r = s2.compute(I.build("ye2025"))
    assert r.framework.startswith("Solvency II") and r.unverified_params == []
    assert 0.5 < r.ratio < 5.0
    assert r.required == pytest.approx(r.detail["bscr"] + r.by_module["operational"] + r.detail["lac_dt"]["adjustment"])


# ---- checks on the real parameter and assumption files -------------------------------------
def test_every_parameter_has_source_and_status():
    rows = audit("solvency2")
    assert len(rows) > 70
    for r in rows:
        assert r["status"] in ("verified", "to_verify"), r
        assert r["source"], r
        assert r["has_value"] == (r["status"] == "verified"), r


def test_correlation_matrices_are_symmetric_psd():
    tree = load_params("solvency2")
    found = []

    def walk(node, path):
        if isinstance(node, dict) and "value" in node and "status" in node:
            v = node["value"]
            if isinstance(v, dict) and "matrix" in v:
                found.append(path)
                for a in (0.0, 0.5):
                    m = [[a if x == "A" else x for x in row] for row in v["matrix"]]
                    assert check_correlation(m).shape == (len(v["labels"]),) * 2, path
        elif isinstance(node, dict):
            for k, x in node.items():
                walk(x, f"{path}.{k}")

    walk(tree, "")
    assert len(found) == 7


def test_factor_tables_are_complete_and_in_range():
    t = load_params("solvency2")
    for module, n in (("non_life", 12), ("health", 4)):
        labels = t[module]["segment_correlation"]["value"]["labels"]
        assert len(labels) == n and labels == t[module]["segments"]["value"]["labels"]
        for leaf in ("sigma_premium_gross", "sigma_reserve", "np_adjustment_factor"):
            v = t[module][leaf]["value"]
            assert set(v) == set(labels), (module, leaf)
            assert all(0 < float(x) <= 1 for x in v.values())
    sp = t["market"]["spread"]
    for name in ("bonds_rated", "government_other", "securitisation_senior_sts", "securitisation_non_senior_sts"):
        tab = sp[name]["value"]
        assert set(tab["a"]) == set(tab["b"]) == set(range(7)), name
        for q in range(7):
            assert len(tab["a"][q]) == len(tab["b"][q]) == len(tab["band_lower_bounds"])
            # the stress does not fall at a band boundary (0.2 pp rounding tolerance) and rises with the step
            for k in range(1, len(tab["band_lower_bounds"])):
                width = tab["band_lower_bounds"][k] - tab["band_lower_bounds"][k - 1]
                end_of_band = min(tab["a"][q][k - 1] + tab["b"][q][k - 1] * width, 1.0)
                assert tab["a"][q][k] >= end_of_band - 0.002, (name, q, k)
            if q:
                assert all(x >= y for x, y in zip(tab["a"][q], tab["a"][q - 1])), (name, q)
    pd_table = t["counterparty_default"]["probability_of_default_by_cqs"]["value"]
    assert [pd_table[q] for q in range(7)] == sorted(pd_table.values()) and pd_table[6] == 0.042
    for name in ("shock_up_by_maturity", "shock_down_by_maturity"):
        tab = t["market"]["interest_rate"][name]["value"]
        assert sorted(tab) == list(range(1, 21)) + [90] and all(0.2 <= x <= 0.75 for x in tab.values())


def test_every_assumption_has_a_rationale_or_source():
    tree = I.load_yaml(s2.ASSUMPTIONS)
    count = 0

    def walk(node, path):
        nonlocal count
        if isinstance(node, dict) and "value" in node:
            assert node.get("rationale") or node.get("source"), path
            count += 1
        elif isinstance(node, dict):
            for k, x in node.items():
                walk(x, f"{path}.{k}")

    walk(tree, "")
    assert count > 60
    for book, weights in tree["group"]["segment_mapping"]["value"].items():
        assert sum(weights.values()) == pytest.approx(1.0), book
    assert set(tree["group"]["segment_mapping"]["value"]) == set(I.BOOKS)


# ---- SiriusPoint International reconciliation ---------------------------------------------
def test_sint_inputs_tie_to_the_disclosures():
    e = s2.sint_inputs()
    ref = I.load_yaml("reference_company.yaml")["sint_solo_2025"]
    v = I.val
    assert sum(b.value for b in e.bonds) == pytest.approx(v(ref["balance_sheet_s0201"]["assets"]["bonds_total"]))
    assert e.own_funds == v(ref["own_funds_s2301"]["total_eligible_own_funds_to_meet_scr"])
    claims = ref["technical_provisions_s1701"]["net_best_estimate_claims_provisions_R0250"]
    # only the negative non-proportional casualty provision (-4,680) is floored
    assert sum(e.nl_reserve.values()) + sum(e.health_reserve.values()) == pytest.approx(v(claims["total_non_life"]) + 4680)
    assert all(x >= 0 for x in list(e.nl_premium.values()) + list(e.health_premium.values()))
    assert all(0 <= x <= 1 for x in e.cat.net_to_gross.values())


def test_reconcile_sint_runs_and_reports_the_gap():
    df = s2.reconcile_sint()
    assert list(df.index) == ["market", "counterparty_default", "life", "health", "non_life", "diversification",
                              "basic_scr", "operational", "lac_dt", "scr", "ratio_pct"]
    assert {"model", "disclosed", "gap", "gap_pct", "basis"} <= set(df.columns)
    assert np.allclose(df["gap"], df["model"] - df["disclosed"])
    assert df["model"].notna().all() and df["disclosed"].notna().all()
    # disclosed figures are internally consistent
    d = df["disclosed"]
    assert d[s2.MODULES].sum() + d["diversification"] == pytest.approx(d["basic_scr"], abs=1)
    assert d["basic_scr"] + d["operational"] + d["lac_dt"] == pytest.approx(d["scr"], abs=1)
    # so are the modelled ones
    m = df["model"]
    assert m[s2.MODULES].sum() + m["diversification"] == pytest.approx(m["basic_scr"])
    assert m["basic_scr"] + m["operational"] + m["lac_dt"] == pytest.approx(m["scr"])
    # the life module is an input; operational risk is reproduced from disclosed volumes
    assert df.loc["life", "gap"] == 0.0
    assert df.loc["operational", "model"] == pytest.approx(df.loc["operational", "disclosed"], abs=1)
    # the remaining gap is reported, not closed: it is non-zero and of a plausible order
    assert df.loc["scr", "gap"] != 0.0
    assert abs(df.loc["scr", "gap_pct"]) < 50.0
    assert df.loc["scr", "gap"] == pytest.approx(df.loc["basic_scr", "gap"] + df.loc["operational", "gap"]
                                                 + df.loc["lac_dt", "gap"])
