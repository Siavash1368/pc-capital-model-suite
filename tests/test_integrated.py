"""Cross-framework analysis, gap analysis, undercoverage analysis, new actions."""
import numpy as np
import pandas as pd
import pytest

from pccap import inputs as I
from pccap.analysis import actions as A
from pccap.analysis import gap, undercoverage
from pccap.analysis import integrated as G
from pccap.frameworks import bscr


@pytest.fixture(scope="module")
def cur():
    return I.build("ye2025")


@pytest.fixture(scope="module")
def prev():
    return I.build("ye2024")


@pytest.fixture(scope="module")
def base(cur):
    return G.evaluate(cur).set_index("framework")


def test_all_five_frameworks_are_evaluated_with_consistent_headroom(base):
    assert list(base.index) == ["BSCR", "Solvency II", "US RBC", "BCAR", "S&P proxy"]
    assert (base["required"] > 0).all() and (base["available"] > 0).all()
    assert np.allclose(base["headroom"], base["available"] - base["threshold_capital"])
    assert base["binding"].sum() == 1
    binding = base[base["binding"]].iloc[0]
    eligible = base[base["applies_to_the_company"]]
    assert binding["headroom_pct_of_available"] == eligible["headroom_pct_of_available"].min()
    assert not base.loc["Solvency II", "applies_to_the_company"]       # hypothetical lens, never binding
    assert not base.loc["Solvency II", "binding"]


def test_threshold_capital_definitions(cur, base):
    b = bscr.compute(cur)
    assert base.loc["BSCR", "threshold_capital"] == pytest.approx(1.2 * b.required)
    assert base.loc["US RBC", "threshold_capital"] == pytest.approx(2.0 * base.loc["US RBC", "required"])
    # BCAR of exactly 25 at 99.6 means available = NRC / 0.75
    need = base.loc["BCAR", "threshold_capital"]
    assert (need - base.loc["BCAR", "required"]) / need * 100 == pytest.approx(25.0)
    assert base.loc["BCAR", "metric"] > 25                                 # "strongest" in the base case
    assert base.loc["S&P proxy", "unverified_parameters_used"] > 0         # the proxy is flagged, not hidden


def test_every_stress_lowers_headroom_or_leaves_it_and_combined_is_worst(cur):
    st = G.stress_all(cur)
    piv = st.pivot(index="scenario", columns="framework", values="headroom")
    for fw in piv.columns:
        assert piv.loc["combined", fw] < piv.loc["base", fw]
        for s in ("cat_1_in_250", "reserve_deterioration", "spreads_up", "equities_down"):
            assert piv.loc[s, fw] <= piv.loc["base", fw] + 1e-6, (s, fw)
            assert piv.loc["combined", fw] <= piv.loc[s, fw] + 1e-6, (s, fw)
    bind = G.binding(st)
    assert len(bind) == st["scenario"].nunique()
    assert set(bind["binding_framework"]) <= {"BSCR", "US RBC", "BCAR", "S&P proxy"}


def test_actions_move_every_framework_in_the_expected_direction(cur):
    ac = G.actions_all(cur)
    d = ac.pivot(index="scenario", columns="framework", values="change_in_metric")
    lpt = next(s for s in d.index if s.startswith("LPT"))
    div = next(s for s in d.index if s.startswith("dividend"))
    debt = next(s for s in d.index if s.startswith("debt"))
    acq = next(s for s in d.index if s.startswith("acquisition"))
    red = next(s for s in d.index if s.startswith("redemption"))
    assert (d.loc[lpt] > 0).all() and (d.loc[debt] > 0).all()
    assert (d.loc[div] < 0).all() and (d.loc[acq] < 0).all()
    assert np.allclose(d.loc[div], d.loc[red])                 # same cash out, same effect
    terms = ac.drop_duplicates("scenario").set_index("scenario")["terms"]
    assert terms[red].startswith("disclosed") and terms[lpt] == "hypothetical terms"


def test_new_action_functions(cur):
    g = A.growth(cur, "ins_accident_health", 0.25, 0.6)
    assert g.premium_by_book["ins_accident_health"] == pytest.approx(cur.premium_by_book["ins_accident_health"] * 1.25)
    assert g.reserve_by_book["ins_accident_health"] == pytest.approx(cur.reserve_by_book["ins_accident_health"] * 1.15)
    assert bscr.compute(g).required > bscr.compute(cur).required
    assert A.capital_issuance(cur, 300.0, 0.5).available_capital == pytest.approx(cur.available_capital + 150.0)
    assert A.preference_share_redemption(cur, 200.0).available_capital == pytest.approx(cur.available_capital - 200.0)
    assert cur.available_capital == pytest.approx(3419.3)


def test_attribution_sums_for_every_framework(prev, cur):
    at = G.attribution_all(prev, cur)
    for fw, g in at.groupby("framework"):
        total = g["required_close"].iloc[0] - g["required_open"].iloc[0]
        assert g["required_shapley"].sum() == pytest.approx(total, abs=1e-6), fw
        assert g["required_sequential"].sum() == pytest.approx(total, abs=1e-6), fw
        closing = G.FRAMEWORKS[fw]["compute"](cur).required
        assert g["required_close"].iloc[0] == pytest.approx(closing, rel=1e-9), fw


def test_projection_covers_all_frameworks_and_starts_at_base(cur, base):
    pr = G.projection_all(cur)
    assert len(pr) == 3 * 4 * 5
    y0 = pr[(pr["year"] == 0) & (pr["plan"] == "base")].set_index("framework")
    assert np.allclose(y0["required"], base["required"])
    b = pr[(pr["plan"] == "base") & (pr["framework"] == "BSCR")]
    assert b["nwp"].is_monotonic_increasing and b["available"].is_monotonic_increasing


def test_capital_efficiency_is_income_over_capital(cur):
    ce = G.capital_efficiency(cur)
    assert np.allclose(ce["return"], ce["net_income_to_common_disclosed"] / ce["capital"])
    assert not ce["basis"].str.contains("US RBC").any()        # group income is not compared with entity capital


def test_gap_analysis_is_one_at_a_time_and_never_changes_the_base(cur):
    g = gap.run("ye2025")
    base_row = g.iloc[0]
    assert base_row["model_ecr"] == pytest.approx(bscr.compute(cur).required)
    assert g.attrs["gap"] == pytest.approx(base_row["model_ecr"] - cur.disclosed_ecr)
    assert np.allclose(g["change_in_ecr"], g["model_ecr"] - base_row["model_ecr"])
    assert (g["change_in_ecr"].abs() > g.attrs["gap"] * 0.5).sum() >= 3    # several assumptions rival the gap
    assert bscr.compute(I.build("ye2025")).required == pytest.approx(base_row["model_ecr"])


def test_geographic_factor_follows_the_bma_consultation_paper_form():
    assert gap.geographic_factor([1.0]) == pytest.approx(1.0)              # one zone: no credit
    assert gap.geographic_factor([1 / 18] * 18) == pytest.approx(0.75 + 0.25 / 18)
    assert gap.geographic_factor([0.5, 0.5]) == pytest.approx(0.875)


def test_undercoverage_statistics_on_a_synthetic_sample():
    rng = np.random.default_rng(0)
    n, cov = 4000, 0.2
    s = np.sqrt(np.log1p(cov ** 2))
    pred = np.full(n, 100.0)

    def sample(scale):
        z = rng.standard_normal(n) * scale
        return pd.DataFrame({"line": "x", "release": "r", "predicted_reserve": pred, "cov": cov,
                             "actual_runoff": np.exp(np.log(pred) - s * s / 2 + s * z)})
    ok = undercoverage.standardised_errors(sample(1.0))["z"]
    wide = undercoverage.standardised_errors(sample(2.0))["z"]
    assert ok.std() == pytest.approx(1.0, abs=0.05) and wide.std() == pytest.approx(2.0, abs=0.1)
    assert (ok.abs() <= 1.96).mean() == pytest.approx(0.95, abs=0.02)
    assert (wide.abs() <= 1.96).mean() < 0.75
