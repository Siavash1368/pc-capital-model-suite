"""Reserve engine tests: published Mack (1993) results, the chainladder package,
a simulation check of the one-year formula, and bootstrap sanity checks."""
import warnings

import numpy as np
import pytest

from pccap.engines import reserve as R

# Taylor & Ashe (1983) triangle, the example in Mack (1993); "genins" in chainladder
GENINS = np.array([
    [357848, 1124788, 1735330, 2218270, 2745596, 3319994, 3466336, 3606286, 3833515, 3901463],
    [352118, 1236139, 2170033, 3353322, 3799067, 4120063, 4647867, 4914039, 5339085, np.nan],
    [290507, 1292306, 2218525, 3235179, 3985995, 4132918, 4628910, 4909315, np.nan, np.nan],
    [310608, 1418858, 2195047, 3757447, 4029929, 4381982, 4588268, np.nan, np.nan, np.nan],
    [443160, 1136350, 2128333, 2897821, 3402672, 3873311, np.nan, np.nan, np.nan, np.nan],
    [396132, 1333217, 2180715, 2985752, 3691712, np.nan, np.nan, np.nan, np.nan, np.nan],
    [440832, 1288463, 2419861, 3483130, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
    [359480, 1421128, 2864498, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
    [376686, 1363294, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
    [344014, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan],
], dtype=float)


def test_chain_ladder_matches_published_mack_1993():
    m = R.mack(GENINS)
    assert m.total_reserve == pytest.approx(18_680_856, rel=1e-6)
    assert m.total_se == pytest.approx(2_447_095, rel=1e-5)
    # accident-year standard errors published in Mack (1993), Table 3
    assert m.se_by_ay[1] == pytest.approx(75_535, rel=1e-4)
    assert m.se_by_ay[-2] == pytest.approx(971_258, rel=1e-4)
    assert m.se_by_ay[-1] == pytest.approx(1_363_155, rel=1e-4)
    assert m.factors[0] == pytest.approx(3.4906, abs=5e-5)


def test_matches_chainladder_package():
    cl = pytest.importorskip("chainladder")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = cl.load_sample("genins")
        tri = g.to_frame().to_numpy(dtype=float)
        ref = cl.MackChainladder().fit(cl.Development(sigma_interpolation="mack").fit_transform(g))
    m = R.mack(tri)
    assert m.total_reserve == pytest.approx(float(ref.ibnr_.sum()), rel=1e-9)
    assert m.total_se == pytest.approx(float(np.asarray(ref.total_mack_std_err_).ravel()[0]), rel=1e-6)
    np.testing.assert_allclose(tri[~np.isnan(tri)], GENINS[~np.isnan(GENINS)])


def test_one_year_error_is_below_ultimate_error():
    mw = R.merz_wuthrich(GENINS)
    assert 0 < mw["one_year_se"] < mw["mack_ultimate_se"]
    assert mw["one_year_se"] ** 2 == pytest.approx(mw["process_se"] ** 2 + mw["parameter_se"] ** 2)


def test_one_year_process_term_matches_simulation():
    mw = R.merz_wuthrich(GENINS)
    sims = R.simulate_one_year_cdr(GENINS, n_sims=20000, seed=1)
    assert sims.std() == pytest.approx(mw["process_se"], rel=0.03)
    assert abs(sims.mean()) < 0.03 * mw["process_se"]


def test_one_year_equals_ultimate_for_year_with_one_period_left():
    # the second accident year is fully resolved after one more year
    m, mw = R.mack(GENINS), R.merz_wuthrich(GENINS)
    assert mw["se_by_ay"][1] == pytest.approx(m.se_by_ay[1], rel=1e-9)
    assert (mw["se_by_ay"][2:] < m.se_by_ay[2:]).all()


def test_bootstrap_is_seeded_and_consistent_with_mack():
    a = R.bootstrap_odp(GENINS, n_sims=4000, seed=7)
    b = R.bootstrap_odp(GENINS, n_sims=4000, seed=7)
    assert a["var_995"] == b["var_995"]
    m = R.mack(GENINS)
    assert a["mean"] == pytest.approx(m.total_reserve, rel=0.03)
    assert a["sd"] == pytest.approx(m.total_se, rel=0.30)       # different models, same order
    assert a["q95"] < a["q99"] < a["var_995"] <= a["tvar_995"]


def test_backtest_on_exact_chain_ladder_square():
    f = np.array([2.0, 1.5, 1.2, 1.1, 1.05])
    first = np.array([100.0, 110, 120, 130, 140, 150])
    sq = first[:, None] * np.concatenate([[1.0], np.cumprod(f)])[None, :]
    r = R.backtest_square(sq)
    assert r["predicted_reserve"] == pytest.approx(r["actual_runoff"])
    assert r["mack_se"] == pytest.approx(0.0, abs=1e-6)


def test_rejects_bad_triangles():
    with pytest.raises(ValueError):
        R.mack(np.ones((3, 3)))
    bad = GENINS.copy(); bad[0, 0] = np.nan
    with pytest.raises(ValueError):
        R.mack(bad)
