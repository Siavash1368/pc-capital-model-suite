"""BCAR approximation: formula, assessment guide, hand-computed toy case, properties, parameter checks."""
import numpy as np
import pytest

from pccap import inputs as I
from pccap.frameworks import bcar, bscr
from pccap.frameworks.base import Params, audit, load_params

LEVELS = [95.0, 99.0, 99.5, 99.6]
M = {"95": 1.0, "99": 1.5, "99.5": 1.8, "99.6": 2.0}          # toy level multipliers
GUIDE = [{"assessment": "Strongest", "level": 99.6, "above": 25}, {"assessment": "Very Strong", "level": 99.6, "above": 10},
         {"assessment": "Strong", "level": 99.5, "above": 0}, {"assessment": "Adequate", "level": 99, "above": 0},
         {"assessment": "Weak", "level": 95, "above": 0}, {"assessment": "Very Weak", "level": 95, "above": None}]
TOLERANCE = {"Strongest": {"level": 99.6, "above": 10}, "Very Strong": {"level": 99.5, "above": 0},
             "Strong": {"level": 99, "above": 0}, "Adequate": {"level": 95, "above": 0, "otherwise": "Weak"},
             "Weak": {"level": 95, "above": 0, "otherwise": "Very Weak"}}
PML_NET = {20.0: 50.0, 100.0: 100.0, 200.0: 130.0, 250.0: 150.0}
PML_GROSS = {20.0: 200.0, 100.0: 400.0, 200.0: 500.0, 250.0: 600.0}


def leaf(v):
    return {"value": v, "source": "test", "status": "verified"}


def by_level(f):
    return {k: f(m) for k, m in M.items()}


def toy_params():
    lines = ["PROP", "OL OCC"]

    def uw(prop, ol, rho):
        return {"baseline_factors_by_size_and_line": leaf({"large": {"PROP": by_level(lambda m: prop * m), "OL OCC": by_level(lambda m: ol * m)}}),
                "large_size_threshold_usd_m": leaf({"PROP": 17.0, "OL OCC": 40.0}),
                "line_correlation": leaf({"labels": lines, "matrix": [[1.0, rho], [rho, 1.0]]})}
    return Params("toy", {
        "formula": {"confidence_levels": leaf([95, 99, 99.5, 99.6]), "credit_share_added_to_reserves": leaf(0.5)},
        "assessment": {"guide": leaf(GUIDE), "stressed_tolerance": leaf(TOLERANCE)},
        "fixed_income": {"bond_factors_by_rating_and_maturity": leaf(by_level(lambda m: {"a": [0.01 * i * m for i in range(1, 11)]})),
                         "government_bucket_factor": leaf(by_level(lambda m: 0.001 * m)),
                         "cash_factor": leaf(0.003), "spread_of_risk_factor": leaf(1.0)},
        "equity": {"common_stock_baseline": leaf(by_level(lambda m: 0.2 * m)), "other_investments_multiplier": leaf(1.1),
                   "affiliate_baseline_charge": leaf(1.0)},
        "interest_rate": {"rate_rise": leaf(by_level(lambda m: 0.01 * m)), "minimum_exposure_percentage": leaf(0.10),
                          "exposure_return_period_years": leaf(100)},
        "credit": {"reinsurance_factors_by_icr_and_year": leaf(by_level(lambda m: {"a": [0.02 * m] * 10})), "receivables_factor": leaf(0.05)},
        "reserve": {**uw(0.2, 0.3, 0.5), "discount_factor_by_line": leaf({"PROP": 0.9, "OL OCC": 0.8})},
        "premium": uw(0.25, 0.2, 0.25),
        "business_risk": {"off_balance_sheet_factor": leaf(0.01)},
        "catastrophe": {"return_period_by_level": leaf({"95": 20, "99": 100, "99.5": 200, "99.6": 250}),
                        "stress_test": leaf({"surplus_reduction_return_period": 100, "recoverables_increase_share_of_gross_less_net": 0.4,
                                             "reserves_increase_share_of_net": 0.4})},
        "available_capital": {"goodwill_and_intangibles_deduction": leaf(1.0), "unearned_premium_equity_under_us_gaap": leaf(0.0)},
    })


def v(x):
    return {"value": x, "rationale": "test"}


def toy_assumptions(**over):
    a = {"schedule_p_line_mapping": v({"a": {"PROP": 1.0}, "b": {"OL OCC": 1.0}}), "size_category": v("large"),
         "reserves": {"deficiency_factor": v(1.0), "stability_factor": v(1.0), "growth_factor": v(1.0)},
         "premiums": {"profitability_factor": v(1.0), "growth_factor": v(1.0)},
         "investments": {"bond_rating_map": v({3: "a"}), "bond_maturity_minus_duration_years": v(0.5), "equity_class_treatment": v({})},
         "credit": {"reinsurer_icr_map": v({3: "a"}), "stress_recoverable_bscr_rating": v(3)},
         "business_risk": {"off_balance_sheet_exposure": v(1000.0)},
         "catastrophe": {"stress_reserve_line": v("PROP")}}
    a.update(over)
    return a


def toy_inputs(**over):
    base = dict(
        year="toy", available_capital=1000.0, disclosed_ecr=0.0, disclosed_ratio=0.0, disclosed_msm=0.0,
        premium_by_book={"a": 200.0, "b": 300.0}, reserve_by_book={"a": 100.0, "b": 600.0},
        line_mapping={}, bonds={"corporate_and_sovereign": {0: 500.0, 3: 1000.0}},
        cash=100.0, cash_rating=3, cash_largest_share=1.0, equities={"other_equities": 50.0},
        asset_duration=3.0, liability_duration=3.0, reinsurance_net={3: 200.0}, largest_reinsurer_share=1.0,
        receivables_due=100.0, receivables_deferred=100.0, pml_net={"z": (1.0, 2.0)}, pml_gross={"z": (1.0, 2.0)},
        cat={"event_rate_per_zone": 0.5, "other_zones_load": 0.0}, tax_rate=0.2)
    base.update(over)
    return I.CompanyInputs(**base)


@pytest.fixture
def fixed_pml(monkeypatch):
    """Toy cases use fixed PMLs; the cat engine is tested separately."""
    monkeypatch.setattr(bcar, "cat_pml", lambda inp, rps, gross=False, **k: dict(PML_GROSS if gross else PML_NET))


def run(inp=None, **assume):
    return bcar.compute(inp or toy_inputs(), toy_params(), toy_assumptions(**assume))


# ---- formula --------------------------------------------------------------------
def test_bcar_formula():
    assert bcar.bcar_ratio(200.0, 150.0) == pytest.approx(25.0)
    assert bcar.bcar_ratio(100.0, 100.0) == 0.0
    assert bcar.bcar_ratio(100.0, 130.0) == pytest.approx(-30.0)
    assert np.isnan(bcar.bcar_ratio(0.0, 10.0))


def test_covariance_hand_example():
    b = dict(B1=30.0, B2=40.0, B3=0.0, B4=20.0, B5=50.0, B6=60.0, B7=5.0, B8=0.0)
    # sqrt(30^2 + 40^2 + 0 + 10^2 + (10 + 50)^2 + 60^2 + 0) + 5 = sqrt(9800) + 5
    assert bcar.net_required_capital(b) == pytest.approx(np.sqrt(9800.0) + 5.0)
    # B7 is added outside the root; B8 is inside it
    assert bcar.net_required_capital({**b, "B7": 105.0}) == pytest.approx(np.sqrt(9800.0) + 105.0)
    assert bcar.net_required_capital({**b, "B8": 100.0}) == pytest.approx(np.sqrt(19800.0) + 5.0)
    only_credit = dict.fromkeys(["B1", "B2", "B3", "B5", "B6", "B7", "B8"], 0.0) | {"B4": 100.0}
    assert bcar.net_required_capital(only_credit) == pytest.approx(np.sqrt(2 * 50.0**2))


def test_published_sample_calculation_is_reproduced():
    """Exhibit B.2 of 'Understanding BCAR for US Property/Casualty Insurers' (PDF p.4): the eight
    components, net required capital and BCAR of AM Best's sample rating unit."""
    sample = {95: ([24760, 58950, 9495, 10012, 69886, 61779, 3080, 62000], 135265, 40.4),
              99: ([27721, 77400, 13405, 11846, 105551, 93674, 3080, 77000], 187753, 17.3),
              99.5: ([28671, 84450, 15080, 13842, 119715, 106278, 3080, 115000], 223955, 1.4),
              99.6: ([29216, 85980, 15639, 14926, 124175, 110233, 3080, 140000], 243135, -7.1)}
    scores = {}
    for level, (b, nrc, score) in sample.items():
        got = bcar.net_required_capital(dict(zip(["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8"], map(float, b))))
        assert got == pytest.approx(nrc, abs=1.0)
        scores[level] = bcar.bcar_ratio(227083.0, got)
        assert round(scores[level], 1) == score
    assert bcar.assessment(scores, GUIDE) == "Strong"


# ---- assessment guide -----------------------------------------------------------
@pytest.mark.parametrize("scores, expected", [
    ((60, 40, 30, 25.01), "Strongest"),
    ((60, 40, 30, 25.0), "Very Strong"),          # "> 25 at 99.6" is strict
    ((60, 40, 30, 10.01), "Very Strong"),
    ((60, 40, 30, 10.0), "Strong"),               # "> 0 at 99.5 & <= 10 at 99.6"
    ((60, 40, 0.01, -5), "Strong"),
    ((60, 40, 0.0, -5), "Adequate"),              # "> 0 at 99 & <= 0 at 99.5"
    ((60, 0.01, -3, -5), "Adequate"),
    ((60, 0.0, -3, -5), "Weak"),                  # "> 0 at 95 & <= 0 at 99"
    ((0.01, -2, -3, -5), "Weak"),
    ((0.0, -2, -3, -5), "Very Weak"),             # "<= 0 at 95"
    ((-10, -20, -30, -40), "Very Weak"),
])
def test_assessment_boundaries(scores, expected):
    assert bcar.assessment(dict(zip(LEVELS, scores)), GUIDE) == expected
    assert bcar.assessment(dict(zip(LEVELS, scores))) == expected          # same guide in the parameter file


def test_stressed_assessment_tolerance():
    def s(*x):
        return dict(zip(LEVELS, x))
    assert bcar.stressed_assessment("Strongest", s(50, 30, 20, 10.01), TOLERANCE)["revised"] == "Strongest"
    out = bcar.stressed_assessment("Strongest", s(50, 30, 20, 10.0), TOLERANCE)
    assert not out["within_tolerance"] and out["revised"].startswith("lower than Strongest")
    assert bcar.stressed_assessment("Very Strong", s(50, 30, 0.01, -9), TOLERANCE)["within_tolerance"]
    assert bcar.stressed_assessment("Adequate", s(0.0, -1, -2, -3), TOLERANCE)["revised"] == "Weak"
    assert bcar.stressed_assessment("Weak", s(-1, -2, -3, -4), TOLERANCE)["revised"] == "Very Weak"
    assert bcar.stressed_assessment("Very Weak", s(-1, -2, -3, -4), TOLERANCE)["revised"] == "Very Weak"


# ---- toy case -------------------------------------------------------------------
def test_toy_case_matches_hand_calculation(fixed_pml):
    r = run()
    for level, m in zip(LEVELS, M.values()):
        b1 = 1000 * 0.035 * m + 500 * 0.001 * m + 100 * 0.003      # 3.5-year maturity: between the 3 and 4 year columns
        b2 = 50 * min(0.2 * m * 1.1, 1.0)
        b3 = 1500 * 3.0 * 0.01 * m * (400 / 1600)                  # gross 1-in-100 PML over bonds + cash
        b4 = 200 * 0.02 * m + 200 * 0.05
        c1, c2 = 100 * 0.9 * 0.2 * m, 600 * 0.8 * 0.3 * m          # discounted reserves x factor
        b5 = np.sqrt(c1**2 + c2**2 + 2 * 0.5 * c1 * c2)
        p1, p2 = 200 * 0.25 * m, 300 * 0.2 * m
        b6 = np.sqrt(p1**2 + p2**2 + 2 * 0.25 * p1 * p2)
        b7, b8 = 1000 * 0.01, {95.0: 50.0, 99.0: 100.0, 99.5: 130.0, 99.6: 150.0}[level]
        got = r.detail["components"][level]
        for key, want in zip(["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8"], [b1, b2, b3, b4, b5, b6, b7, b8]):
            assert got[key] == pytest.approx(want), (level, key)
        nrc = np.sqrt(b1**2 + b2**2 + b3**2 + (b4 / 2) ** 2 + (b4 / 2 + b5) ** 2 + b6**2 + b8**2) + b7
        assert r.detail["nrc"][level] == pytest.approx(nrc)
        assert r.detail["bcar"][level] == pytest.approx((1104 - nrc) / 1104 * 100)
        assert r.detail["gross_required_capital"][level] - r.detail["covariance_adjustment"][level] == pytest.approx(nrc)
    # available capital: 1000 reported + (700 carried - 570 discounted) x (1 - 20% tax)
    build = r.detail["available_capital_build"]
    assert build["loss_reserve_equity_pre_tax"] == pytest.approx(130.0)
    assert r.available == pytest.approx(1104.0) and build["available_capital"] == r.available
    assert r.required == r.detail["nrc"][99.6] and r.ratio == pytest.approx(1104.0 / r.required)
    assert r.by_module["reserve"] == r.detail["components"][99.6]["B5"] and set(r.by_module) == set(bcar.COMPONENTS.values())
    assert r.detail["assessment"] == bcar.assessment(r.detail["bcar"], GUIDE)
    assert r.unverified_params == []


def test_catastrophe_stress_test(fixed_pml):
    r = run()
    s = r.detail["cat_stress"]
    assert s["available_capital"] == pytest.approx(1104 - 100 * (1 - 0.2))          # post-tax 1-in-100 net PML
    m = 2.0
    b4 = (200 + 0.4 * (400 - 100)) * 0.02 * m + 10                                 # 40% of ceded loss added to recoverables
    c1, c2 = (100 + 0.4 * 100) * 0.9 * 0.2 * m, 600 * 0.8 * 0.3 * m                # 40% of net loss added to reserves
    b5 = np.sqrt(c1**2 + c2**2 + c1 * c2)
    b = r.detail["components"][99.6]
    nrc = np.sqrt(b["B1"]**2 + b["B2"]**2 + b["B3"]**2 + (b4 / 2) ** 2 + (b4 / 2 + b5) ** 2 + b["B6"]**2 + b["B8"]**2) + b["B7"]
    assert s["nrc"][99.6] == pytest.approx(nrc)
    assert all(s["bcar"][lv] < r.detail["bcar"][lv] for lv in LEVELS)


def test_summary_table(fixed_pml):
    df = bcar.summary_table(toy_inputs(), toy_params(), toy_assumptions())
    r = run()
    assert list(df.columns) == ["VaR 95", "VaR 99", "VaR 99.5", "VaR 99.6"]
    assert df.loc["Net required capital", "VaR 99.6"] == pytest.approx(r.required)
    assert df.loc["BCAR", "VaR 95"] == pytest.approx(r.detail["bcar"][95.0])
    assert df.loc["Available capital"].nunique() == 1 and df.attrs["assessment"] == r.detail["assessment"]
    assert df.iloc[:8].sum()["VaR 99"] == pytest.approx(df.loc["Gross required capital", "VaR 99"])


# ---- properties -----------------------------------------------------------------
def test_monotone_across_confidence_levels(fixed_pml):
    r = run()
    nrc, score = [r.detail["nrc"][lv] for lv in LEVELS], [r.detail["bcar"][lv] for lv in LEVELS]
    assert all(a <= b for a, b in zip(nrc, nrc[1:])) and all(a >= b for a, b in zip(score, score[1:]))


def test_responds_to_each_mutated_input(fixed_pml):
    base = run()

    def changed(**mut):
        inp = toy_inputs()
        for k, f in mut.items():
            setattr(inp, k, f(getattr(inp, k)))
        return run(inp)

    def scale(x):
        return lambda d: {k: (scale(x)(val) if isinstance(val, dict) else val * x) for k, val in d.items()}

    for field, module in [("premium_by_book", "premium"), ("reserve_by_book", "reserve"), ("bonds", "fixed_income"),
                          ("equities", "equity"), ("reinsurance_net", "credit")]:
        up = changed(**{field: scale(1.5)})
        assert up.by_module[module] > base.by_module[module], field
        assert up.required > base.required and up.detail["bcar"][99.6] < base.detail["bcar"][99.6], field
        others = set(base.by_module) - {module} - ({"interest_rate"} if field == "bonds" else set())
        assert all(up.by_module[k] == pytest.approx(base.by_module[k]) for k in others), field
    # a change in inp.available_capital moves BCAR available capital by the same amount, required capital not at all
    down = changed(available_capital=lambda x: x - 150.0)
    assert down.available == pytest.approx(base.available - 150.0) and down.required == pytest.approx(base.required)
    assert down.detail["bcar"][99.6] < base.detail["bcar"][99.6]
    # more reserves: more reserve equity in available capital, but less than the extra required capital
    more = changed(reserve_by_book=scale(1.5))
    assert more.available > base.available and more.available - more.required < base.available - base.required


def test_random_scalings_keep_the_properties(fixed_pml):
    rng = np.random.default_rng(2026)
    base = run()
    for _ in range(25):
        f = rng.uniform(1.0, 3.0, size=5)
        inp = toy_inputs()
        inp.premium_by_book = {k: x * f[0] for k, x in inp.premium_by_book.items()}
        inp.reserve_by_book = {k: x * f[1] for k, x in inp.reserve_by_book.items()}
        inp.bonds = {c: {k: x * f[2] for k, x in b.items()} for c, b in inp.bonds.items()}
        inp.equities = {k: x * f[3] for k, x in inp.equities.items()}
        inp.reinsurance_net = {k: x * f[4] for k, x in inp.reinsurance_net.items()}
        inp.available_capital -= rng.uniform(0.0, 500.0)
        r = run(inp)
        nrc, score = [r.detail["nrc"][lv] for lv in LEVELS], [r.detail["bcar"][lv] for lv in LEVELS]
        assert all(x >= 0 for x in r.by_module.values())
        assert all(a <= b for a, b in zip(nrc, nrc[1:])) and all(a >= b for a, b in zip(score, score[1:]))
        assert r.required >= base.required - 1e-9 and r.required <= r.undiversified + 1e-9
        assert all(r.detail["bcar"][lv] == pytest.approx((r.available - r.detail["nrc"][lv]) / r.available * 100) for lv in LEVELS)
        assert r.detail["assessment"] == bcar.assessment(r.detail["bcar"], GUIDE)


def test_neutral_factors_scale_and_unknown_inputs_fail(fixed_pml):
    base = run()
    worse = run(reserves={"deficiency_factor": v(1.1), "stability_factor": v(1.3), "growth_factor": v(1.0)})
    assert worse.by_module["reserve"] == pytest.approx(base.by_module["reserve"] * 1.1 * 1.3)
    assert worse.available < base.available                      # a deficiency reduces reserve equity
    aff = run(investments={"bond_rating_map": v({3: "a"}), "bond_maturity_minus_duration_years": v(0.5),
                           "equity_class_treatment": v({"other_equities": "affiliate"})})
    assert aff.by_module["equity"] == pytest.approx(50.0)
    with pytest.raises(KeyError):
        run(toy_inputs(reserve_by_book={"a": 100.0, "no_such_book": 5.0}))
    with pytest.raises(KeyError):
        run(toy_inputs(reinsurance_net={6: 10.0}))
    small = run(toy_inputs(premium_by_book={"a": 10.0, "b": 300.0}))
    assert any("PROP" in n for n in small.notes)


# ---- the reference company and the real parameter file ---------------------------
@pytest.mark.parametrize("year", ["ye2025", "ye2024"])
def test_reference_company(year):
    inp = I.build(year)
    r = bcar.compute(inp)
    nrc, score = [r.detail["nrc"][lv] for lv in LEVELS], [r.detail["bcar"][lv] for lv in LEVELS]
    assert all(a <= b for a, b in zip(nrc, nrc[1:])) and all(a >= b for a, b in zip(score, score[1:]))
    for a, b in zip(LEVELS, LEVELS[1:]):
        assert all(r.detail["components"][a][k] <= r.detail["components"][b][k] + 1e-9 for k in bcar.COMPONENTS)
    assert r.detail["assessment"] in {g["assessment"] for g in GUIDE}
    assert 0 < r.required < r.undiversified
    build = r.detail["available_capital_build"]
    assert build["reported_capital"] == inp.gaap["total_shareholders_equity"] and build["change_in_available_capital"] == 0.0
    assert r.detail["by_level"][99.6]["reserve"]["carried"] == pytest.approx(inp.gaap["net_reserves"])
    # same event set as the BSCR cat metrics at the two disclosed return periods
    m = bscr.cat_metrics(inp)
    assert r.detail["cat_pml_net"][100.0] == pytest.approx(m["oep_100"]) and r.detail["cat_pml_net"][250.0] == pytest.approx(m["oep_250"])
    # stress on the BSCR available capital passes through one for one
    hit = inp.copy()
    hit.available_capital -= 300.0
    assert bcar.compute(hit).available == pytest.approx(r.available - 300.0)
    assert set(r.unverified_params) == {"fixed_income.government_bucket_factor", "reserve.discount_factor_by_line"}


def test_every_parameter_has_source_and_one_of_three_statuses():
    rows = audit("am_best_bcar")
    assert len(rows) > 40
    counts = {s: sum(r["status"] == s for r in rows) for s in ("verified", "approximated", "to_verify")}
    assert sum(counts.values()) == len(rows) and all(counts.values()), counts
    for r in rows:
        assert r["source"], r
        if r["status"] == "verified":
            assert r["has_value"] and ("PDF p." in r["source"] or "press release" in r["source"]), r
        if r["status"] == "to_verify":
            assert not r["has_value"], r                         # never a number without a document behind it


def test_nothing_approximated_is_labelled_verified():
    tree = load_params("am_best_bcar")
    seen = {"approximated": 0}

    def walk(node, path):
        if isinstance(node, dict) and "value" in node and "status" in node:
            text = (str(node.get("source", "")) + " " + str(node.get("rationale", ""))).lower()
            if node["status"] == "approximated":
                seen["approximated"] += 1
                assert node.get("rationale"), path                # every stand-in says why
            else:
                assert "rationale" not in node, path
            if node["status"] == "verified":                      # sample-unit values and stand-ins are never "verified"
                assert not any(w in text for w in ("sample rating unit", "stand-in", "proxy", "assum", "this model", "this repo")), path
        elif isinstance(node, dict):
            for k, x in node.items():
                walk(x, path + [str(k)])

    walk(tree, [])
    assert seen["approximated"] >= 2
    a = I.load_yaml("assumptions_bcar.yaml")

    def leaves(node):
        if isinstance(node, dict) and "value" in node:
            assert node.get("rationale"), node
            assert "status" not in node
        elif isinstance(node, dict):
            for x in node.values():
                leaves(x)
    leaves(a)


def test_published_tables_are_complete_and_consistent():
    p = load_params("am_best_bcar")
    keys = ["95", "99", "99.5", "99.6"]
    assert p["formula"]["confidence_levels"]["value"] == [95, 99, 99.5, 99.6]
    assert p["assessment"]["guide"]["value"] == GUIDE and p["assessment"]["stressed_tolerance"]["value"] == TOLERANCE
    assert p["catastrophe"]["return_period_by_level"]["value"] == {"95": 20, "99": 100, "99.5": 200, "99.6": 250}
    for section, n_rows in (("fixed_income", 17), ("credit", 18)):
        name = "bond_factors_by_rating_and_maturity" if section == "fixed_income" else "reinsurance_factors_by_icr_and_year"
        t = p[section][name]["value"]
        assert list(t) == keys
        for lo, hi in zip(keys, keys[1:]):
            assert set(t[lo]) == set(t[hi]) and len(t[lo]) == n_rows
            for row in t[lo]:
                assert len(t[lo][row]) == 10 and all(0 <= x <= y <= 1 for x, y in zip(t[lo][row], t[hi][row])), (section, row)
                assert all(x <= y for x, y in zip(t[lo][row], t[lo][row][1:])), (section, lo, row)   # longer term, higher charge
    assert p["fixed_income"]["bond_factors_by_rating_and_maturity"]["value"]["95"]["bbb"][0] == 0.0088
    assert p["credit"]["reinsurance_factors_by_icr_and_year"]["value"]["99"]["a"][:3] == [0.025, 0.03, 0.034]
    for section in ("reserve", "premium"):
        f = p[section]["baseline_factors_by_size_and_line"]["value"]
        corr = p[section]["line_correlation"]["value"]
        m = np.array(corr["matrix"])
        assert len(corr["labels"]) == 21 and m.shape == (21, 21) and np.allclose(m, m.T) and np.allclose(np.diag(m), 1.0)
        assert m.min() >= 0 and m.max() <= 1
        assert set(p[section]["large_size_threshold_usd_m"]["value"]) == set(corr["labels"])
        assert list(f) == ["very_small", "small", "medium", "large"]
        for size, smaller in zip(list(f)[1:], list(f)):
            assert set(f[size]) == set(corr["labels"])
            for line in f[size]:
                x = [f[size][line][k] for k in keys]
                assert all(0 < a <= b < 1 for a, b in zip(x, x[1:])), (section, size, line)
                assert all(f[size][line][k] <= f[smaller][line][k] for k in keys), (section, size, line)   # larger book, lower factor
    assert p["reserve"]["baseline_factors_by_size_and_line"]["value"]["large"]["REIN B"] == {"95": 0.298, "99": 0.452, "99.5": 0.512, "99.6": 0.531}
    disc = p["reserve"]["discount_factor_by_line"]
    assert disc["status"] == "approximated" and set(disc["value"]) == set(p["reserve"]["line_correlation"]["value"]["labels"])
    assert all(0.5 < x <= 1 for x in disc["value"].values())
    # the assumptions map every book and rating class of the reference company to a published row
    a = I.load_yaml("assumptions_bcar.yaml")
    mapping = a["schedule_p_line_mapping"]["value"]
    assert set(mapping) == set(I.BOOKS)
    for book, w in mapping.items():
        assert sum(w.values()) == pytest.approx(1.0) and set(w) <= set(corr["labels"]), book
    assert set(a["investments"]["bond_rating_map"]["value"].values()) <= set(p["fixed_income"]["bond_factors_by_rating_and_maturity"]["value"]["95"])
    assert set(a["credit"]["reinsurer_icr_map"]["value"].values()) <= set(p["credit"]["reinsurance_factors_by_icr_and_year"]["value"]["95"])
