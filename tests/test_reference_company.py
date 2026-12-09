"""Reference company inputs, reconciliation, stresses, actions, attribution."""
import pytest

from pccap import inputs as I
from pccap.analysis import actions, attribution, projection, reconcile, stress
from pccap.frameworks import bscr


@pytest.fixture(scope="module")
def cur():
    return I.build("ye2025")


@pytest.fixture(scope="module")
def prev():
    return I.build("ye2024")


def test_inputs_tie_to_disclosed_totals(cur):
    ref = I.load_yaml("reference_company.yaml")["ye2025"]
    v = I.val
    assert sum(cur.reserve_by_book.values()) == pytest.approx(
        v(ref["regulatory_capital"]["group"]["ebs_technical_provisions"]["best_estimate_net_loss_and_loss_expense_provision"]))
    assert sum(cur.premium_by_book.values()) == pytest.approx(v(ref["premiums"]["net_written_premium"]["core"]))
    assert cur.total_bonds == pytest.approx(v(ref["investments"]["total_debt_securities"]), abs=0.2)
    assert sum(cur.reinsurance_net.values()) == pytest.approx(
        v(ref["reinsurance"]["recoverable_by_rating"]["total"]["net_of_collateral"]), abs=0.1)
    for book, weights in cur.line_mapping.items():
        assert sum(weights.values()) == pytest.approx(1.0), book
    assert sum(cur.premium_by_line.values()) == pytest.approx(sum(cur.premium_by_book.values()))
    assert all(x >= 0 for b in cur.bonds.values() for x in b.values())


def test_every_disclosed_leaf_has_a_source():
    def walk(node, path):
        if isinstance(node, dict) and "value" in node and "status" in node:
            assert node.get("source"), path
            assert node["status"] in ("verified", "derived", "not_disclosed"), path
        elif isinstance(node, dict):
            for k, x in node.items():
                walk(x, f"{path}.{k}")
    walk(I.load_yaml("reference_company.yaml"), "")


def test_headline_uses_only_verified_parameters_and_reconciles_within_a_band(cur):
    r = bscr.compute(cur)
    assert r.unverified_params == []
    rec = reconcile.run()
    # the gap is reported, not tuned; this guards against a gross error
    assert (rec["ecr_gap_pct"].abs() < 0.25).all()
    assert rec.loc[0, "unexplained"] == pytest.approx(r.required - cur.disclosed_ecr)
    mod = reconcile.modules("ye2025").set_index("item")["amount"]
    assert mod["BSCR"] == pytest.approx(mod["sum of stand-alone charges"] + mod["diversification"])


def test_stress_monotonicity(cur):
    base = bscr.compute(cur).ratio
    r5, r10, r15 = (bscr.compute(stress.reserve_deterioration(cur, p)).ratio for p in (0.05, 0.10, 0.15))
    assert base > r5 > r10 > r15
    c100, c250 = (bscr.compute(stress.cat_event(cur, rp)).ratio for rp in (100, 250))
    assert base > c100 > c250
    s100, s200 = (bscr.compute(stress.spreads_up(cur, bp)).ratio for bp in (100, 200))
    assert base > s100 > s200
    e = bscr.compute(stress.equities_down(cur, 0.3))
    assert e.ratio < base and e.by_module["equity"] < bscr.compute(cur).by_module["equity"]
    d1, d2 = (bscr.compute(stress.reinsurer_downgrade(cur, n)).by_module["credit"] for n in (1, 2))
    assert d2 > d1 > bscr.compute(cur).by_module["credit"]
    table = stress.run(cur).set_index("scenario")
    assert table.loc["combined", "ratio"] < table.drop(index=["base", "combined"])["ratio"].min()
    assert cur.available_capital == pytest.approx(3419.3)        # stresses must not mutate the base


def test_capital_actions(cur):
    base = bscr.compute(cur)
    l = actions.evaluate(cur, actions.lpt(cur, "corporate_runoff", 1.0, 0.05, 0.9, 4), "lpt")
    assert l["reserve_charge_change"] < 0 < l["credit_charge_change"]
    assert l["change_in_available"] == pytest.approx(-cur.reserve_by_book["corporate_runoff"] * 0.05 * (1 - cur.tax_rate))
    assert l["ratio_after"] > l["ratio_before"] and l["capital_released_at_base_ratio"] > 0
    q = actions.evaluate(cur, actions.quota_share(cur, "re_casualty", 0.2), "qs")
    assert q["premium_charge_change"] < 0 < q["credit_charge_change"] and q["reserve_charge_change"] == 0
    q40 = actions.evaluate(cur, actions.quota_share(cur, "re_casualty", 0.4), "qs")
    assert q40["change_in_ecr"] < q["change_in_ecr"] < 0
    d = actions.evaluate(cur, actions.dividend(cur, 200.0), "div")
    assert d["change_in_ecr"] == 0 and d["ratio_after"] == pytest.approx((base.available - 200) / base.required)
    a = actions.evaluate(cur, actions.acquisition(cur, {"ins_casualty": 200.0}, {"ins_casualty": 300.0}, 180.0, 120.0), "acq")
    assert a["change_in_ecr"] > 0 and a["change_in_available"] == pytest.approx(-60.0)
    assert len(actions.run(cur)) == 4


def test_attribution_sums_to_the_total_change(cur, prev):
    at = attribution.attribute(prev, cur)
    d_ecr = at.attrs["ecr_close"] - at.attrs["ecr_open"]
    d_ratio = (at.attrs["ratio_close"] - at.attrs["ratio_open"]) * 100
    for col, total in [("ecr_sequential", d_ecr), ("ecr_shapley", d_ecr),
                       ("ratio_pts_sequential", d_ratio), ("ratio_pts_shapley", d_ratio)]:
        assert at[col].sum() == pytest.approx(total, abs=1e-6)
    row = at.set_index("driver")
    assert row.loc["available_capital", "ecr_shapley"] == pytest.approx(0.0, abs=1e-9)
    assert row.loc["available_capital", "ratio_pts_shapley"] > 0
    assert at.attrs["ecr_close"] == pytest.approx(bscr.compute(cur).required)


def test_projection_shape_and_start(cur):
    pr = projection.run(cur)
    assert set(pr["plan"]) == {"base", "upside", "downside"} and len(pr) == 12
    y0 = pr[pr["year"] == 0]
    assert (y0["ratio"] - bscr.compute(cur).ratio).abs().max() < 1e-12
    base = pr[pr["plan"] == "base"]
    assert base["nwp"].is_monotonic_increasing and base["ecr"].is_monotonic_increasing
