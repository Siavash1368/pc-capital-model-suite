"""S&P capital adequacy proxy: hand-computed toy case, level logic, properties, parameter checks."""
import math

import numpy as np
import pandas as pd
import pytest
import yaml
from scipy.stats import norm

from pccap import inputs as I
from pccap.engines.aggregation import check_correlation
from pccap.frameworks import sp
from pccap.frameworks.base import Params, audit, load_params

LEVELS = [99.5, 99.8, 99.95, 99.99]
CAT = {"aal": 20.0, "aep_200": 120.0, "aep_500": 170.0, "aep_2000": 260.0, "aep_10000": 400.0}


def leaf(v):
    return {"value": v, "source": "test", "status": "approximated"}


def toy_params(levels=LEVELS):
    return Params("toy", {
        "confidence_levels": leaf(levels),
        "catastrophe_metric_by_level": leaf({"99.5": "aep_200", "99.8": "aep_500", "99.95": "aep_2000",
                                             "99.99": "aep_10000"}),
        "reserve_risk": {"cov_ultimate_industry": leaf({"x": 0.10, "y": 0.20}),
                         "cov_one_year_industry": leaf({"x": 0.05, "y": 0.10}),
                         "cov_ultimate_company_median": leaf({"x": 0.30, "y": 0.40}),
                         "one_year_share_of_ultimate": leaf({"x": 0.5, "y": 0.8})},
        "premium_risk": {"mean_loss_ratio": leaf({"x": 0.6, "y": 0.8}),
                         "sd_loss_ratio_industry": leaf({"x": 0.06, "y": 0.16}),
                         "sd_loss_ratio_company_median": leaf({"x": 0.12, "y": 0.24})},
        "proxy_scaling": {"reference_tvar_level": leaf(0.99), "factor_cap": leaf(1.0)},
        "bond_credit_risk": {"base_factors_by_class_and_rating": leaf({
            "corporate_and_sovereign_bonds": {"0": 0.0, "3": 0.015},
            "residential_mortgage_backed_securities": {"2": 0.012},
            "cmbs_and_asset_backed_securities": {"2": 0.01},
            "cash_and_cash_equivalents": {"3": 0.003}})},
        "equity_risk": {"base_shocks_by_class": leaf({"other_equities": 0.45, "listed": 0.35})},
        "reinsurer_credit_risk": {"base_factors_by_rating": leaf({"3": 0.035, "4": 0.07, "8": 0.9})},
        "correlation_matrices": {
            "market": leaf({"labels": ["bond_credit", "equity"], "matrix": [[1, .5], [.5, 1]]}),
            "p_and_c": leaf({"labels": ["premium", "reserve", "catastrophe"],
                             "matrix": [[1, .25, .125], [.25, 1, 0], [.125, 0, 1]]}),
            "top_level": leaf({"labels": ["market", "credit", "p_and_c"],
                               "matrix": [[1, .25, .125], [.25, 1, .5], [.125, .5, 1]]})}})


def toy_assumptions(**over):
    a = {"line_group_mapping": {"a": {"x": 1.0}, "b": {"x": 0.25, "y": 0.75}, "c": {"x": 1.0}},
         "premium_risk_excluded_books": ["c"], "volatility_basis": "industry", "reserve_view": "ultimate",
         "cross_line_correlation": 0.5, "catastrophe_charge_basis": "aep_less_aal", "cash_in_bond_credit": True,
         "tac_deduct_intangible_assets": True, "tac_follows_available_capital": True, "required_level": 99.99}
    a.update(over)
    return a


def toy_inputs(**over):
    base = dict(
        year="toy", available_capital=1000.0, disclosed_ecr=0.0, disclosed_ratio=0.0, disclosed_msm=0.0,
        premium_by_book={"a": 200.0, "b": 400.0, "c": 50.0}, reserve_by_book={"a": 100.0, "b": 800.0, "c": 0.0},
        line_mapping={}, bonds={"corporate_and_sovereign": {0: 500.0, 3: 1000.0}, "rmbs": {2: 100.0}, "cmbs_abs": {2: 100.0}},
        cash=100.0, cash_rating=3, cash_largest_share=1.0, equities={"other_equities": 50.0},
        asset_duration=3.0, liability_duration=3.0, reinsurance_net={3: 200.0, 4: 100.0}, largest_reinsurer_share=1.0,
        receivables_due=0.0, receivables_deferred=0.0, pml_net={}, pml_gross={}, cat={},
        gaap={"total_shareholders_equity": 900.0, "intangible_assets": 60.0, "base_available_capital": 1000.0})
    base.update(over)
    return I.CompanyInputs(**base)


@pytest.fixture(autouse=True)
def fixed_cat(monkeypatch):
    """The cat engine is tested separately; toy cases with a zone get fixed metrics."""
    monkeypatch.setattr(sp, "cat_metrics", lambda inp, **k: dict(CAT))


def excess(cov, level):
    """Unit-mean lognormal quantile less 1, written out independently of the module."""
    s2 = math.log(1 + cov**2)
    return math.exp(math.sqrt(s2) * norm.ppf(level / 100) - s2 / 2) - 1


def scale(level):
    return norm.ppf(level / 100) / (norm.pdf(norm.ppf(0.99)) / 0.01)


def hand(level, cat=0.0):
    # exposure by line group: reserves x = 100 + 0.25*800, y = 0.75*800; premium excludes book c
    rx, ry = 300.0 * excess(0.10, level), 600.0 * excess(0.20, level)
    reserve = math.sqrt(rx**2 + ry**2 + 2 * 0.5 * rx * ry)
    px, py = 300.0 * 0.6 * excess(0.06 / 0.6, level), 300.0 * 0.8 * excess(0.16 / 0.8, level)
    premium = math.sqrt(px**2 + py**2 + 2 * 0.5 * px * py)
    s = scale(level)
    bond = (1000 * 0.015 + 100 * 0.012 + 100 * 0.01 + 100 * 0.003) * s
    equity = 50 * 0.45 * s
    reins = (200 * 0.035 + 100 * 0.07) * s
    market = math.sqrt(bond**2 + equity**2 + 2 * 0.5 * bond * equity)
    pc = math.sqrt(premium**2 + reserve**2 + cat**2 + 2 * (0.25 * premium * reserve + 0.125 * premium * cat))
    total = math.sqrt(market**2 + reins**2 + pc**2 + 2 * (0.25 * market * reins + 0.125 * market * pc + 0.5 * reins * pc))
    return {"reserve": reserve, "premium": premium, "catastrophe": cat, "bond_credit": bond, "equity": equity,
            "reinsurer_credit": reins}, total


# ---- toy case ---------------------------------------------------------------
def test_known_points_of_the_building_blocks():
    assert scale(99.5) == pytest.approx(2.5758 / 2.6652, rel=1e-4)       # z(99.5%) / normal 99% TVaR multiple
    assert sp.scale_factor(99.99, 0.99) == pytest.approx(3.7190 / 2.6652, rel=1e-4)
    # CoV 10%: sigma = sqrt(ln 1.01) = 0.09975; exp(0.09975 * 2.5758 - 0.004975) - 1 = 0.2864
    assert sp.lognormal_excess(0.10, 99.5) == pytest.approx(0.2864, abs=2e-4)
    assert sp.lognormal_excess(0.0, 99.5) == 0.0


def test_toy_case_matches_hand_calculation():
    r = sp.compute(toy_inputs(), toy_params(), toy_assumptions())
    for level in LEVELS:
        mods, total = hand(level)
        assert r.detail["by_module_by_level"][level] == pytest.approx(mods)
        assert r.detail["requirement"][level] == pytest.approx(total)
        assert r.detail["surplus"][level] == pytest.approx(840.0 - total)
        assert r.detail["diversification"][level] == pytest.approx(total - sum(mods.values()))
    mods, total = hand(99.99)
    assert r.by_module == pytest.approx(mods) and list(r.by_module) == sp.MODULES
    assert r.required == pytest.approx(total)
    assert r.available == pytest.approx(900.0 - 60.0)
    assert r.ratio == pytest.approx(840.0 / total)
    assert r.detail["tac_build"]["less_intangible_assets"] == -60.0
    assert set(r.params_used.values()) == {"approximated"} and "confidence_levels" in r.params_used


def test_catastrophe_charge_is_aggregate_loss_less_mean():
    r = sp.compute(toy_inputs(pml_net={"z": (100.0, 150.0)}), toy_params(), toy_assumptions())
    for level, key in zip(LEVELS, ["aep_200", "aep_500", "aep_2000", "aep_10000"]):
        mods, total = hand(level, cat=CAT[key] - 20.0)
        assert r.detail["by_module_by_level"][level]["catastrophe"] == pytest.approx(CAT[key] - 20.0)
        assert r.detail["requirement"][level] == pytest.approx(total)


def test_volatility_basis_reserve_view_and_cap():
    p = toy_params()
    one = sp.compute(toy_inputs(), p, toy_assumptions(reserve_view="one_year"))
    rx, ry = 300 * excess(0.05, 99.5), 600 * excess(0.10, 99.5)
    assert one.detail["by_module_by_level"][99.5]["reserve"] == pytest.approx(math.sqrt(rx**2 + ry**2 + rx * ry))
    co = sp.compute(toy_inputs(), p, toy_assumptions(volatility_basis="company_median", reserve_view="one_year"))
    rx, ry = 300 * excess(0.30 * 0.5, 99.5), 600 * excess(0.40 * 0.8, 99.5)
    px, py = 180 * excess(0.2, 99.5), 240 * excess(0.3, 99.5)
    assert co.detail["by_module_by_level"][99.5]["reserve"] == pytest.approx(math.sqrt(rx**2 + ry**2 + rx * ry))
    assert co.detail["by_module_by_level"][99.5]["premium"] == pytest.approx(math.sqrt(px**2 + py**2 + px * py))
    capped = sp.compute(toy_inputs(reinsurance_net={8: 100.0}), p, toy_assumptions())
    assert capped.by_module["reinsurer_credit"] == pytest.approx(100.0)        # 0.9 x 1.395 capped at 100%
    with pytest.raises(ValueError):
        sp.compute(toy_inputs(), p, toy_assumptions(volatility_basis="other"))
    with pytest.raises(KeyError):
        sp.compute(toy_inputs(premium_by_book={"unmapped": 1.0}), p, toy_assumptions())


# ---- surplus / deficiency and highest level met -----------------------------
def test_highest_level_met_at_the_boundaries():
    req = {99.5: 100.0, 99.8: 150.0, 99.95: 200.0, 99.99: 300.0}
    assert sp.highest_level_met(99.999, req) is None
    assert sp.highest_level_met(100.0, req) == 99.5          # equality counts as met
    assert sp.highest_level_met(149.999, req) == 99.5
    assert sp.highest_level_met(150.0, req) == 99.8
    assert sp.highest_level_met(299.999, req) == 99.95
    assert sp.highest_level_met(300.0, req) == 99.99
    assert sp.highest_level_met(1e9, req) == 99.99


def test_surplus_deficiency_follow_tac_through_available_capital():
    p, a = toy_params(), toy_assumptions()
    base = sp.compute(toy_inputs(), p, a)
    req = base.detail["requirement"]
    for i, level in enumerate(LEVELS):
        # set TAC exactly on the requirement at this level: met here, not at the next level
        on = sp.compute(toy_inputs(available_capital=1000.0 + (req[level] - 840.0)), p, a)
        assert on.available == pytest.approx(req[level])
        assert on.detail["surplus"][level] == pytest.approx(0.0, abs=1e-9)
        below = sp.compute(toy_inputs(available_capital=1000.0 + (req[level] - 840.0) - 0.01), p, a)
        assert below.detail["surplus"][level] == pytest.approx(-0.01)
        assert below.detail["highest_level_met"] == (LEVELS[i - 1] if i else None)
        above = sp.compute(toy_inputs(available_capital=1000.0 + (req[level] - 840.0) + 0.01), p, a)
        assert above.detail["highest_level_met"] == level
        assert on.detail["requirement"] == pytest.approx(req)       # capital does not move the requirement
    lost = sp.compute(toy_inputs(available_capital=700.0), p, a)
    assert lost.available == pytest.approx(540.0)
    assert lost.detail["tac_build"]["change_in_available_capital_vs_disclosed"] == pytest.approx(-300.0)
    fixed = sp.compute(toy_inputs(available_capital=700.0), p, toy_assumptions(tac_follows_available_capital=False))
    assert fixed.available == pytest.approx(840.0)


def test_summary_table():
    t = sp.summary_table(toy_inputs(), toy_params(), toy_assumptions())
    r = sp.compute(toy_inputs(), toy_params(), toy_assumptions())
    assert isinstance(t, pd.DataFrame) and list(t["confidence_level"]) == LEVELS
    assert np.allclose(t["requirement"], list(r.detail["requirement"].values()))
    assert np.allclose(t["undiversified"] + t["diversification"], t["requirement"])
    assert np.allclose(t["tac"] - t["requirement"], t["surplus"])
    assert list(t["met"]) == [s >= 0 for s in t["surplus"]]


# ---- properties ---------------------------------------------------------------
def test_monotone_across_confidence_levels():
    r = sp.compute(toy_inputs(pml_net={"z": (100.0, 150.0)}), toy_params(), toy_assumptions())
    reqs = [r.detail["requirement"][lv] for lv in LEVELS]
    assert all(b > a for a, b in zip(reqs, reqs[1:]))
    for m in sp.MODULES:
        xs = [r.detail["by_module_by_level"][lv][m] for lv in LEVELS]
        assert all(b > a for a, b in zip(xs, xs[1:])), m
    sur = [r.detail["surplus"][lv] for lv in LEVELS]
    assert all(b < a for a, b in zip(sur, sur[1:]))


def test_properties_on_random_inputs():
    rng = np.random.default_rng(2026)
    p, a = toy_params(), toy_assumptions()
    for _ in range(40):
        u = rng.uniform(0.0, 2000.0, size=12)
        inp = toy_inputs(premium_by_book={"a": u[0], "b": u[1], "c": u[2]}, reserve_by_book={"a": u[3], "b": u[4], "c": u[5]},
                         bonds={"corporate_and_sovereign": {0: u[6], 3: u[7]}, "rmbs": {2: u[8]}, "cmbs_abs": {2: u[9]}},
                         equities={"other_equities": u[10]}, reinsurance_net={3: u[11], 4: 10.0})
        r = sp.compute(inp, p, a)
        reqs = [r.detail["requirement"][lv] for lv in LEVELS]
        assert all(v >= 0 for lv in LEVELS for v in r.detail["by_module_by_level"][lv].values())
        assert all(b >= a_ for a_, b in zip(reqs, reqs[1:]))
        for lv in LEVELS:                                    # diversified total between largest charge and the sum
            mods = r.detail["by_module_by_level"][lv]
            assert max(mods.values()) - 1e-9 <= r.detail["requirement"][lv] <= sum(mods.values()) + 1e-9
        # homogeneity: doubling every exposure doubles the requirement
        big = inp.copy()
        for name in ("premium_by_book", "reserve_by_book", "equities", "reinsurance_net"):
            setattr(big, name, {k: 2 * v for k, v in getattr(big, name).items()})
        big.bonds = {c: {k: 2 * v for k, v in b.items()} for c, b in big.bonds.items()}
        big.cash = 2 * big.cash
        assert sp.compute(big, p, a).required == pytest.approx(2 * r.required)


@pytest.mark.parametrize("field,module", [("premium_by_book", "premium"), ("reserve_by_book", "reserve"),
                                          ("equities", "equity"), ("reinsurance_net", "reinsurer_credit")])
def test_each_mutated_input_moves_its_own_charge(field, module):
    p, a = toy_params(), toy_assumptions()
    base = sp.compute(toy_inputs(), p, a)
    inp = toy_inputs()
    setattr(inp, field, {k: v * 1.3 for k, v in getattr(inp, field).items()})
    r = sp.compute(inp, p, a)
    for lv in LEVELS:
        for m in sp.MODULES:
            ratio = 1.3 if m == module else 1.0
            assert r.detail["by_module_by_level"][lv][m] == pytest.approx(ratio * base.detail["by_module_by_level"][lv][m])
        assert r.detail["requirement"][lv] > base.detail["requirement"][lv]
    assert r.ratio < base.ratio and r.available == base.available


def test_bond_mutation_and_negative_premium():
    p, a = toy_params(), toy_assumptions()
    base = sp.compute(toy_inputs(), p, a)
    inp = toy_inputs()
    inp.bonds["corporate_and_sovereign"][3] += 500.0
    assert sp.compute(inp, p, a).by_module["bond_credit"] == pytest.approx(
        base.by_module["bond_credit"] + 500 * 0.015 * scale(99.99))
    gov = toy_inputs()
    gov.bonds["corporate_and_sovereign"][0] += 500.0          # government bonds carry no charge
    assert sp.compute(gov, p, a).required == pytest.approx(base.required)
    neg = toy_inputs(premium_by_book={"a": 200.0, "b": 400.0, "c": 50.0, "d": -5.0})
    with pytest.raises(KeyError):
        sp.compute(neg, p, a)
    a2 = toy_assumptions()
    a2["line_group_mapping"] = {**a2["line_group_mapping"], "d": {"x": 1.0}}
    assert sp.compute(neg, p, a2).by_module["premium"] == pytest.approx(base.by_module["premium"])   # floored at zero


# ---- checks on the real parameter and assumption files ------------------------
VALID = ("verified", "approximated", "to_verify")


def test_every_parameter_has_source_and_valid_status():
    rows = audit("sp_capital")
    assert len(rows) >= 25
    for r in rows:
        assert r["status"] in VALID, r
        assert r["source"], r
        if r["status"] != "to_verify":
            assert r["has_value"], r


def test_no_leaf_is_missed_by_the_audit():
    """Every dict below the top level that holds a value also holds source and status."""
    def walk(node, path):
        if isinstance(node, dict) and ("value" in node or "status" in node or "source" in node):
            assert {"value", "source", "status"} <= set(node), path
        elif isinstance(node, dict):
            assert node, path
            for k, v in node.items():
                walk(v, path + [k])
        else:
            raise AssertionError(f"bare value outside a leaf: {path}")
    tree = load_params("sp_capital")
    for k, v in tree.items():
        if k != "meta":
            walk(v, [k])


def test_nothing_approximated_or_unread_is_labelled_verified():
    """The S&P article was not readable, so nothing in the file may be verified; a verified leaf
    must cite an S&P document and must not cite a repository proxy source."""
    tree = load_params("sp_capital")
    assert "403" in tree["meta"]["access_attempt"]
    for r in audit("sp_capital"):
        src = r["source"].lower()
        proxy = any(s in src for s in ("data/processed", "bma", "bscr", "pccap/", "modelling choice", "task spec"))
        if r["status"] == "verified":
            assert not proxy and ("s&p" in src) and ("paragraph" in src or "table" in src), r
        if proxy or "not readable" in src:
            assert r["status"] != "verified", r
    assert [r for r in audit("sp_capital") if r["status"] == "verified"] == []
    used = sp.compute(toy_inputs(), assumptions=toy_assumptions(
        line_group_mapping={"a": {"othliab": 1.0}, "b": {"medmal": 1.0}, "c": {"comauto": 1.0}}))
    assert used.params_used and "verified" not in used.params_used.values()
    assert used.params_used["confidence_levels"] == "to_verify"


def test_unavailable_tables_are_null_and_levels_are_unconfirmed():
    tree = load_params("sp_capital")
    for name, node in tree["sp_charge_tables"].items():
        assert node["value"] is None and node["status"] == "to_verify", name
    assert tree["confidence_levels"]["value"] == LEVELS and tree["confidence_levels"]["status"] == "to_verify"
    assert set(tree["catastrophe_metric_by_level"]["value"]) == {f"{lv:g}" for lv in LEVELS}


def test_stand_in_values_equal_the_bscr_file():
    s, b = load_params("sp_capital"), load_params("bscr")
    fi = b["fixed_income_risk"]["capital_factors_by_class_and_rating"]["value"]
    for cls, table in s["bond_credit_risk"]["base_factors_by_class_and_rating"]["value"].items():
        assert {str(k): v for k, v in table.items()} == {str(k): v for k, v in fi[cls].items()}, cls
    flat = {k: v for t in b["equity_risk"]["shocks_by_class"]["value"].values() for k, v in t.items()}
    for cls, v in s["equity_risk"]["base_shocks_by_class"]["value"].items():
        assert flat[cls] == v, cls
    assert ({str(k): v for k, v in s["reinsurer_credit_risk"]["base_factors_by_rating"]["value"].items()}
            == {str(k): v for k, v in b["credit_risk"]["capital_factors_reinsurance_by_bscr_rating"]["value"].items()})
    cm, bm = s["correlation_matrices"], b["correlation_matrices"]
    assert cm["p_and_c"]["value"] == bm["p_and_c_risk"]["value"]
    assert cm["top_level"]["value"]["matrix"] == bm["basic_bscr"]["value"]["matrix"]
    mk = bm["market_risk"]["value"]
    i, j = mk["labels"].index("fixed_income"), mk["labels"].index("equity")
    assert cm["market"]["value"]["matrix"][0][1] == mk["matrix"][i][j]
    for name, node in cm.items():
        assert check_correlation(node["value"]["matrix"]).shape == (len(node["value"]["labels"]),) * 2, name
    assert "99.0% TVaR" in b["capital_requirements"]["calibration"]["value"]
    assert s["proxy_scaling"]["reference_tvar_level"]["value"] == 0.99


def test_volatility_parameters_equal_the_processed_study():
    s = load_params("sp_capital")
    res = pd.read_csv(I.ROOT / "data" / "processed" / "reserve_risk_params.csv").set_index("line")
    prem = pd.read_csv(I.ROOT / "data" / "processed" / "premium_risk_params.csv").set_index("line")
    pairs = [(s["reserve_risk"]["cov_ultimate_industry"], res["cov_ultimate_mack"]),
             (s["reserve_risk"]["cov_one_year_industry"], res["cov_one_year_mw"]),
             (s["reserve_risk"]["cov_ultimate_company_median"], res["median_company_cov_ultimate"]),
             (s["reserve_risk"]["one_year_share_of_ultimate"], res["one_year_share_of_ultimate"]),
             (s["premium_risk"]["mean_loss_ratio"], prem["mean_loss_ratio"]),
             (s["premium_risk"]["sd_loss_ratio_industry"], prem["sd_industry"]),
             (s["premium_risk"]["sd_loss_ratio_company_median"], prem["sd_company_median"])]
    for node, col in pairs:
        assert set(node["value"]) == set(col.index)
        for line, v in node["value"].items():
            assert v == pytest.approx(col[line], abs=1e-6), (line, col.name)
    # the lognormal form reproduces the study's own 99.5% factors
    for line in res.index:
        assert sp.lognormal_excess(s["reserve_risk"]["cov_one_year_industry"]["value"][line], 99.5) == pytest.approx(
            res.loc[line, "factor_995_one_year_industry"], rel=1e-3)
        m = s["premium_risk"]["mean_loss_ratio"]["value"][line]
        sd = s["premium_risk"]["sd_loss_ratio_industry"]["value"][line]
        assert m * sp.lognormal_excess(sd / m, 99.5) == pytest.approx(prem.loc[line, "factor_995_industry"], rel=1e-3)


def test_assumptions_file():
    with open(I.CONFIG / "assumptions_sp.yaml", encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    for name, node in raw.items():
        assert set(node) == {"value", "rationale"} and str(node["rationale"]).strip(), name
    a = sp.load_assumptions()
    assert set(a) == set(toy_assumptions())
    groups = set(load_params("sp_capital")["reserve_risk"]["cov_ultimate_industry"]["value"])
    assert set(a["line_group_mapping"]) == set(I.BOOKS)
    for book, w in a["line_group_mapping"].items():
        assert set(w) <= groups and sum(w.values()) == pytest.approx(1.0), book
    assert set(a["premium_risk_excluded_books"]) <= set(I.BOOKS)
    assert a["required_level"] == max(LEVELS)


# ---- reference company (config only; cat engine replaced by the fixture) --------
@pytest.mark.parametrize("year", ["ye2025", "ye2024"])
def test_reference_company_runs_and_responds_to_stress(year):
    inp = I.build(year)
    r = sp.compute(inp)
    bs = I.load_yaml("reference_company.yaml")[year]["balance_sheet"]
    tac = bs["total_shareholders_equity"]["value"] - bs["intangible_assets"]["value"]
    assert r.available == pytest.approx(tac)
    assert r.detail["tac_build"]["change_in_available_capital_vs_disclosed"] == 0.0
    reqs = list(r.detail["requirement"].values())
    assert list(r.detail["requirement"]) == LEVELS and all(b > a for a, b in zip(reqs, reqs[1:]))
    assert r.required == reqs[-1] and 0 < r.required < r.undiversified
    assert r.unverified_params == sorted(r.params_used)          # nothing used is verified
    hit = inp.copy()
    hit.available_capital -= 250.0
    hit.reserve_by_book = {k: v * 1.1 for k, v in hit.reserve_by_book.items()}
    s = sp.compute(hit)
    assert s.available == pytest.approx(tac - 250.0)
    assert all(s.detail["surplus"][lv] < r.detail["surplus"][lv] - 250.0 for lv in LEVELS)
    assert s.by_module["reserve"] == pytest.approx(1.1 * r.by_module["reserve"])
