"""BSCR calculator: hand-computed toy cases, properties, and parameter checks."""
import numpy as np
import pytest

from pccap import inputs as I
from pccap.engines.aggregation import check_correlation
from pccap.frameworks import bscr
from pccap.frameworks.base import Params, audit, load_params


def leaf(v):
    return {"value": v, "source": "test", "status": "verified"}


def toy_params():
    lines = ["property_catastrophe", "property", "us_casualty"]
    corr = {"labels": lines, "matrix": [[1, 0.25, 0.25], [0.25, 1, 0.25], [0.25, 0.25, 1]]}
    return Params("toy", {
        "premium_risk": {"capital_factor_base_exposure_by_line": leaf({"property_catastrophe": 0.0, "property": 0.5, "us_casualty": 0.4}),
                         "industry_catastrophe_loss_ratio": leaf(0.4)},
        "reserve_risk": {"capital_factor_by_line": leaf({"property_catastrophe": 0.4, "property": 0.4, "us_casualty": 0.5})},
        "fixed_income_risk": {"capital_factors_by_class_and_rating": leaf({
            "corporate_and_sovereign_bonds": {"0": 0.0, "3": 0.015},
            "residential_mortgage_backed_securities": {"2": 0.012},
            "cmbs_and_asset_backed_securities": {"2": 0.01},
            "cash_and_cash_equivalents": {"3": 0.005}}),
            "cash_diversification_adjustment_max": leaf(0.4)},
        "equity_risk": {"shocks_by_class": leaf({"type1": {"listed": 0.35}, "type2": {"other_equities": 0.45},
                                                 "type3": {}, "type4": {}})},
        "interest_rate_liquidity_risk": {"option_1_shock": leaf(0.02)},
        "currency_risk": {"default_shock": leaf(0.25)},
        "credit_risk": {"capital_factors_receivables": leaf({"in_course_of_collection": 0.05, "deferred_not_yet_due": 0.05}),
                        "capital_factors_reinsurance_by_bscr_rating": leaf({"3": 0.035}),
                        "reinsurance_diversification_adjustment_max": leaf(0.4)},
        "capital_requirements": {"target_capital_level_multiple_of_ecr": leaf(1.2)},
        "correlation_matrices": {
            "premium_risk_lines_of_business": leaf(corr), "reserve_risk_lines_of_business": leaf(corr),
            "equity_risk": leaf({"labels": ["type1", "type2", "type3", "type4"],
                                 "matrix": [[1, .75, .75, .5], [.75, 1, .75, .5], [.75, .75, 1, .5], [.5, .5, .5, 1]]}),
            "market_risk": leaf({"labels": ["fixed_income", "equity", "interest", "currency", "concentration"],
                                 "matrix": [[1, .5, "A", .25, 0], [.5, 1, "A", .25, 0], ["A", "A", 1, .25, 0],
                                            [.25, .25, .25, 1, 0], [0, 0, 0, 0, 1]]}),
            "market_risk_parameter_a": leaf({"otherwise": 0.25}),
            "p_and_c_risk": leaf({"labels": ["premium", "reserve", "catastrophe"],
                                  "matrix": [[1, .25, .125], [.25, 1, 0], [.125, 0, 1]]}),
            "basic_bscr": leaf({"labels": ["market", "credit", "p_and_c"],
                                "matrix": [[1, .25, .125], [.25, 1, .5], [.125, .5, 1]]}),
        }})


def toy_inputs(**over):
    base = dict(
        year="toy", available_capital=1000.0, disclosed_ecr=0.0, disclosed_ratio=0.0, disclosed_msm=50.0,
        premium_by_book={"a": 200.0, "b": 300.0}, reserve_by_book={"a": 100.0, "b": 600.0},
        line_mapping={"a": {"property": 1.0}, "b": {"us_casualty": 1.0}},
        bonds={"corporate_and_sovereign": {0: 500.0, 3: 1000.0}, "rmbs": {2: 100.0}, "cmbs_abs": {2: 100.0}},
        cash=100.0, cash_rating=3, cash_largest_share=1.0, equities={"other_equities": 50.0},
        asset_duration=3.0, liability_duration=3.0, reinsurance_net={3: 200.0}, largest_reinsurer_share=1.0,
        receivables_due=100.0, receivables_deferred=100.0, pml_net={}, pml_gross={},
        cat={"event_rate_per_zone": 0.5, "other_zones_load": 0.0, "collateral_for_cat_recoverables": 0.0,
             "non_propcat_share_of_aal": 0.0},
        non_usd_liabilities=0.0, prior_ecr_over_liabilities=0.0, operational_pct=0.05, tax_rate=0.2)
    base.update(over)
    return I.CompanyInputs(**base)


@pytest.fixture(autouse=True)
def no_cat(monkeypatch):
    """Toy cases have no cat zones; the cat engine is tested separately."""
    zero = {"aal": 0.0, "tvar_99_aggregate": 0.0, "aep_250": 0.0}
    monkeypatch.setattr(bscr, "cat_metrics", lambda inp, gross=False, **k: zero if not inp.pml_net else
                        {"aal": 20.0, "tvar_99_aggregate": 400.0 if gross else 150.0, "aep_250": 180.0})


def test_toy_case_matches_hand_calculation():
    r = bscr.compute(toy_inputs(), toy_params())
    prem = np.sqrt(100**2 + 120**2 + 2 * 0.25 * 100 * 120)          # 0.5*200, 0.4*300
    res = np.sqrt(40**2 + 300**2 + 2 * 0.25 * 40 * 300)             # 0.4*100, 0.5*600
    fixed = 1000 * 0.015 + 100 * 0.012 + 100 * 0.01 + 100 * 0.005   # cash: one bank, no diversification
    equity, interest = 50 * 0.45, 1700 * 1.0 * 0.02
    market = np.sqrt(fixed**2 + equity**2 + interest**2 + 2 * (0.5 * fixed * equity + 0.25 * fixed * interest
                                                              + 0.25 * equity * interest))
    credit = 200 * 0.05 + 200 * 0.035
    pc = np.sqrt(prem**2 + res**2 + 2 * 0.25 * prem * res)
    basic = np.sqrt(market**2 + credit**2 + pc**2 + 2 * (0.25 * market * credit + 0.125 * market * pc
                                                        + 0.5 * credit * pc))
    assert r.by_module["premium"] == pytest.approx(prem)
    assert r.by_module["reserve"] == pytest.approx(res)
    assert r.by_module["fixed_income"] == pytest.approx(fixed)
    assert r.by_module["equity"] == pytest.approx(equity)
    assert r.by_module["interest_rate"] == pytest.approx(interest)
    assert r.by_module["credit"] == pytest.approx(credit)
    assert r.detail["basic_bscr"] == pytest.approx(basic)
    assert r.required == pytest.approx(basic * 1.05)
    assert r.ratio == pytest.approx(1000 / (basic * 1.05))
    assert r.detail["target_capital_level"] == pytest.approx(1.2 * r.required)
    assert r.unverified_params == []


def test_diversification_adjustments_and_msm_floor():
    p = toy_params()
    one = bscr.compute(toy_inputs(), p)
    spread = bscr.compute(toy_inputs(largest_reinsurer_share=0.0, cash_largest_share=0.0), p)
    assert spread.detail["credit"]["reinsurance"] == pytest.approx(200 * 0.035 * 0.6)
    assert spread.by_module["fixed_income"] == pytest.approx(one.by_module["fixed_income"] - 100 * 0.005 * 0.4)
    floored = bscr.compute(toy_inputs(disclosed_msm=5000.0), p)
    assert floored.required == 5000.0


def test_natural_catastrophe_formula():
    inp = toy_inputs(pml_net={"z": (100.0, 150.0)}, pml_gross={"z": (300.0, 400.0)},
                     premium_by_book={"a": 200.0, "b": 300.0, "c": 30.0},
                     reserve_by_book={"a": 100.0, "b": 600.0, "c": 0.0},
                     line_mapping={"a": {"property": 1.0}, "b": {"us_casualty": 1.0}, "c": {"property_catastrophe": 1.0}})
    inp.cat["non_propcat_share_of_aal"] = 0.5
    r = bscr.compute(inp, toy_params())
    c = r.detail["catastrophe"]
    assert c["net_cat_premium"] == pytest.approx(30 + 10 / 0.4)           # cat premium + AAL(non-cat lines)/40%
    assert c["credit_on_pml"] == pytest.approx((400 - 150) * 0.10)
    assert c["charge"] == pytest.approx(150 - 55 + 25)
    # premium charge is reduced by avgpremcap x AAL / 40%
    before = r.detail["premium"]["before_cat_adjustment"]
    assert r.by_module["premium"] == pytest.approx(before - before / 500 * 10 / 0.4)


def test_properties_on_the_toy_case():
    p = toy_params()
    base = bscr.compute(toy_inputs(), p)
    assert all(v >= 0 for v in base.by_module.values())
    assert base.detail["bscr"] <= base.undiversified
    big = toy_inputs()
    big.premium_by_book = {k: v * 1.5 for k, v in big.premium_by_book.items()}
    big.reserve_by_book = {k: v * 1.5 for k, v in big.reserve_by_book.items()}
    assert bscr.compute(big, p).ratio < base.ratio
    with pytest.raises(KeyError):
        bscr.compute(toy_inputs(line_mapping={"a": {"no_such_line": 1.0}, "b": {"us_casualty": 1.0}}), p)


# ---- checks on the real parameter file ------------------------------------
def test_every_parameter_has_source_and_status():
    rows = audit("bscr")
    assert len(rows) > 50
    for r in rows:
        assert r["status"] in ("verified", "to_verify"), r
        assert r["source"], r
        if r["status"] == "verified":
            assert r["has_value"], r


def test_correlation_matrices_are_valid():
    cm = load_params("bscr")["correlation_matrices"]
    for name, node in cm.items():
        v = node["value"]
        if not (isinstance(v, dict) and "matrix" in v):
            continue
        m = [[0.25 if x == "A" else x for x in row] for row in v["matrix"]]
        assert check_correlation(m).shape == (len(v["labels"]),) * 2, name


def test_factors_are_in_range_and_cover_all_24_lines():
    p = load_params("bscr")
    prem = p["premium_risk"]["capital_factor_base_exposure_by_line"]["value"]
    res = p["reserve_risk"]["capital_factor_by_line"]["value"]
    labels = p["correlation_matrices"]["premium_risk_lines_of_business"]["value"]["labels"]
    assert len(labels) == 24 and set(prem) == set(res) == set(labels)
    assert all(0 <= float(v) < 1 for v in prem.values()) and prem["property_catastrophe"] == 0
    assert all(0 < float(v) < 1 for v in res.values())
    assert p["capital_requirements"]["target_capital_level_multiple_of_ecr"]["value"] == 1.2
