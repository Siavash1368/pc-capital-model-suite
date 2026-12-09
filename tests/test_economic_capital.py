"""Economic capital model: marginals, allocation identities, copulas, convergence."""
import numpy as np
import pytest
from scipy import stats

from pccap import inputs as I
from pccap.engines import economic_capital as E


@pytest.fixture(scope="module")
def inp():
    return I.build("ye2025")


@pytest.fixture(scope="module")
def cal(inp):
    return E.calibrate(inp)


@pytest.fixture(scope="module")
def sim(inp, cal):
    return E.simulate(inp, cal, n_paths=100_000, seed=11)


def test_correlation_matrix_is_valid_and_adjustment_is_small(cal):
    m = cal.corr
    assert m.shape == (26, 26)
    assert np.allclose(m, m.T) and np.allclose(np.diag(m), 1.0)
    assert np.linalg.eigvalsh(m).min() > 0
    assert cal.corr_adjustment < 0.05


def test_nearest_correlation_leaves_valid_matrices_alone():
    good = np.array([[1, 0.5], [0.5, 1.0]])
    out, adj = E.nearest_correlation(good)
    assert adj == 0.0 and np.array_equal(out, good)
    bad = np.array([[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1.0]])
    fixed, adj = E.nearest_correlation(bad)
    assert adj > 0 and np.linalg.eigvalsh(fixed).min() > 0 and np.allclose(np.diag(fixed), 1.0)


def test_losses_are_centred_and_marginals_match_their_calibration(inp, cal, sim):
    L, keys = sim["losses"], sim["keys"]
    assert L.shape == (100_000, 26)
    sd = L.std(axis=0)
    assert np.all(np.abs(L.mean(axis=0)) < 0.02 * np.maximum(sd, 1.0))      # losses are excess over expected
    col = {k: L[:, i] for i, k in enumerate(keys)}
    b = "re_casualty"
    assert col[("reserve", b)].std() == pytest.approx(inp.reserve_by_book[b] * cal.reserve_cov[b], rel=0.03)
    assert col[("premium", b)].std() == pytest.approx(inp.premium_by_book[b] * cal.lr_sd[b], rel=0.02)
    gap = inp.total_bonds * inp.asset_duration - sum(inp.reserve_by_book.values()) * inp.liability_duration
    assert col[("rate", "all")].std() == pytest.approx(abs(gap) * cal.rate_sd, rel=0.02)
    # equity loss can never exceed the holding
    assert col[("equity", "all")].max() < sum(inp.equities.values())
    assert col[("premium", "corporate_runoff")].std() == 0.0                 # no premium, no premium risk


def test_capital_measures_are_ordered_and_euler_sums_to_total(sim):
    m = E.measure(sim)
    lv = m["levels"]
    assert 0 < lv[0.99]["var"] < lv[0.995]["var"] < lv[0.996]["var"]
    for level in lv:
        assert lv[level]["tvar"] > lv[level]["var"]
    cat = m["by_category"]
    for level, grp in cat.groupby("level"):
        assert grp["euler_tvar"].sum() == pytest.approx(lv[level]["tvar"], rel=1e-9)
        assert (grp["standalone_tvar"] >= grp["standalone_var"] - 1e-9).all()
    assert m["by_driver"]["euler_tvar_99"].sum() == pytest.approx(lv[0.99]["tvar"], rel=1e-9)
    assert m["by_segment"]["euler_tvar_99"].sum() == pytest.approx(lv[0.99]["tvar"], rel=1e-9)
    d = m["diversification_tvar_0.99"]
    assert d["diversified"] < d["standalone_sum"] and -0.7 < d["benefit_pct"] < -0.1


def test_independent_copula_gives_root_sum_of_squares_variance(inp, cal):
    import copy
    ind = copy.copy(cal)
    ind.corr = np.eye(26)
    s = E.simulate(inp, ind, n_paths=100_000, seed=5)
    L = s["losses"]
    assert L.sum(axis=1).var() == pytest.approx(L.var(axis=0).sum(), rel=0.03)
    dep = E.simulate(inp, cal, n_paths=100_000, seed=5)["losses"].sum(axis=1)
    assert dep.std() > L.sum(axis=1).std()


def test_t_copula_keeps_marginals_and_fattens_the_joint_tail(inp, cal):
    g = E.simulate(inp, cal, n_paths=150_000, seed=3)
    t = E.simulate(inp, cal, n_paths=150_000, seed=3, copula="t")
    i = g["keys"].index(("reserve", "re_casualty"))
    assert t["losses"][:, i].std() == pytest.approx(g["losses"][:, i].std(), rel=0.03)
    assert np.quantile(t["losses"][:, i], 0.99) == pytest.approx(np.quantile(g["losses"][:, i], 0.99), rel=0.05)
    mg, mt = E.measure(g), E.measure(t)
    assert mt["levels"][0.995]["tvar"] > mg["levels"][0.995]["tvar"]
    with pytest.raises(ValueError):
        E.simulate(inp, cal, n_paths=10, copula="clayton")


def test_seeded_and_convergent(inp, cal):
    a = E.simulate(inp, cal, n_paths=20_000, seed=9)["losses"]
    b = E.simulate(inp, cal, n_paths=20_000, seed=9)["losses"]
    assert np.array_equal(a, b)
    conv = E.convergence(inp, cal, n_batches=10)
    assert conv["paths_per_batch"] * conv["batches"] >= 100_000
    assert conv["var_batch_cv"] < 0.04 and conv["tvar_batch_cv"] < 0.05
    assert conv["var_se_full_sample"] / conv["var_mean"] < 0.015


def test_more_exposure_means_more_capital(inp, cal):
    base = E.measure(E.simulate(inp, cal, n_paths=60_000, seed=2))["levels"][0.995]["var"]
    big = inp.copy()
    big.reserve_by_book = {k: v * 1.3 for k, v in big.reserve_by_book.items()}
    more = E.measure(E.simulate(big, cal, n_paths=60_000, seed=2))["levels"][0.995]["var"]
    assert more > base


def test_lognormal_helper_has_unit_mean_and_requested_cov():
    z = stats.norm.ppf((np.arange(200_000) + 0.5) / 200_000)
    x = E._lognormal_mean_one(z, 0.3)
    assert x.mean() == pytest.approx(1.0, abs=1e-3) and x.std() == pytest.approx(0.3, abs=2e-3)
