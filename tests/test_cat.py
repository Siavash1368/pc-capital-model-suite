import numpy as np
import pytest

from pccap.engines import cat


def test_calibration_reproduces_both_anchor_points_analytically():
    z = cat.calibrate_zone("wind", 108.0, 132.0, rate=0.5)
    assert z.oep(100) == pytest.approx(108.0, rel=1e-10)
    assert z.oep(250) == pytest.approx(132.0, rel=1e-10)


def test_simulation_reproduces_anchor_points():
    z = cat.calibrate_zone("quake", 87.0, 110.0, rate=0.4)
    sims = cat.simulate([z], n_years=400_000, seed=3)
    assert cat.var(sims["max:quake"], 0.99) == pytest.approx(87.0, rel=0.03)
    assert cat.var(sims["max:quake"], 0.996) == pytest.approx(110.0, rel=0.04)
    assert sims["agg:quake"].mean() == pytest.approx(z.mean_annual_loss, rel=0.03)


def test_aggregate_exceeds_occurrence_and_tvar_exceeds_var():
    zones = [cat.calibrate_zone("a", 100, 130), cat.calibrate_zone("b", 70, 115)]
    sims = cat.simulate(zones, n_years=200_000, seed=1)
    s = cat.summary(zones, sims)
    assert s["aep_250"] >= s["oep_250"] >= s["oep_100"]
    assert s["tvar_99_aggregate"] > s["aep_100"]
    assert s["aal"] == pytest.approx(sum(s["aal_by_zone"].values()))
    # diversification: combined 1-in-250 is below the sum of zone 1-in-250s
    assert s["oep_250"] < sum(z.oep(250) for z in zones)


def test_common_shock_fattens_the_combined_tail_and_is_seeded():
    zones = [cat.calibrate_zone("a", 100, 130), cat.calibrate_zone("b", 70, 115)]
    ind = cat.simulate(zones, 200_000, seed=5)
    dep = cat.simulate(zones, 200_000, seed=5, common_shock=0.9)
    assert cat.tvar(dep["agg:total"], 0.99) > cat.tvar(ind["agg:total"], 0.99)
    again = cat.simulate(zones, 200_000, seed=5)
    np.testing.assert_array_equal(ind["agg:total"], again["agg:total"])


def test_bad_inputs_rejected():
    with pytest.raises(ValueError):
        cat.calibrate_zone("x", 100, 90)
    with pytest.raises(ValueError):
        cat.calibrate_zone("x", 100, 120, rate=0.005)
