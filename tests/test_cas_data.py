"""Data tests for the CAS Schedule P files. Skipped when the raw files have not
been downloaded (run `python -m pccap fetch` first)."""
import numpy as np
import pandas as pd
import pytest

from pccap.engines import premium as P
from pccap.io import cas_lrdb as C
from pccap.io.sources import CAS_LINES

have_raw = all(C.raw_path(line, rel).exists() for line in CAS_LINES for rel in C.RELEASES)
pytestmark = pytest.mark.skipif(not have_raw, reason="CAS raw files not downloaded")

CASES = [(line, rel) for line in CAS_LINES for rel in C.RELEASES]


@pytest.mark.parametrize("line,release", CASES)
def test_header_years_and_no_duplicates(line, release):
    df = C.load_line(line, release)          # asserts the header and duplicates
    lo, hi = C.RELEASES[release]
    assert df["ay"].min() == lo and df["ay"].max() == hi
    assert set(df["lag"]) == set(range(1, 11))
    assert (df["dev_year"] == df["ay"] + df["lag"] - 1).all()


@pytest.mark.parametrize("line,release", CASES)
def test_kept_companies_have_complete_squares(line, release):
    kept, stats = C.clean(C.load_line(line, release))
    assert stats["kept"] == kept["grcode"].nunique() > 0
    assert (kept.groupby("grcode").size() == 100).all()
    assert (kept["ep_net"] > 0).all()
    sq = C.industry_square(kept)
    assert sq.shape == (10, 10) and np.isfinite(sq).all()
    tri = C.upper(sq)
    assert np.isnan(tri).sum() == 45


def test_incurred_includes_bulk_reserves():
    # reported loss = incurred - bulk must not fall below cumulative paid in aggregate
    df = C.load_line("wkcomp", "1998-07")
    agg = df[["incurred", "paid", "bulk"]].sum()
    assert agg["incurred"] - agg["bulk"] >= agg["paid"]
    assert agg["bulk"] > 0
    # at lag 10 almost no bulk reserve is left relative to lag 1
    by_lag = df.groupby("lag")["bulk"].sum()
    assert by_lag.loc[10] < 0.25 * by_lag.loc[1]


def test_workers_comp_2001_premium_anomaly_is_present_and_excluded():
    kept, _ = C.clean(C.load_line("wkcomp", "1998-07"))
    ep = kept[kept["lag"] == 1].groupby("ay")["ep_net"].sum()
    assert ep.loc[2001] < 0.5 * (ep.loc[2000] + ep.loc[2002]) / 2   # the source anomaly
    lr = P.loss_ratios(kept)
    assert 2001 not in set(lr["ay"])
    assert 2001 in set(P.loss_ratios(kept, apply_exclusions=False)["ay"])


def test_premium_params_are_plausible():
    frames = [C.clean(C.load_line(line, rel))[0] for line, rel in CASES]
    out = P.premium_risk_params(pd.concat(frames)).set_index("line")
    assert out["mean_loss_ratio"].between(0.2, 1.2).all()
    assert (out["sd_industry"] < 0.3).all()
    assert (out["factor_995_industry"] > 0).all()
