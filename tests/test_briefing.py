"""Briefing charts: the disclosed ratio walk is an identity on disclosed figures."""
import pandas as pd
import pytest

from pccap.report import briefing


def test_two_factor_split_sums_to_the_ratio_change():
    avail, req = briefing.two_factor_shapley(2835.8, 1243.7, 3419.3, 1336.6)
    assert avail + req == pytest.approx(3419.3 / 1336.6 * 100 - 2835.8 / 1243.7 * 100)
    assert avail > 0 > req


def test_two_factor_split_with_one_factor_unchanged():
    avail, req = briefing.two_factor_shapley(100.0, 50.0, 120.0, 50.0)
    assert avail == pytest.approx(40.0)
    assert req == pytest.approx(0.0)


def test_disclosed_bridge_uses_the_disclosed_figures():
    rec = pd.DataFrame({"year_end": [2025, 2024],
                        "available_capital_disclosed": [3419.3, 2835.8],
                        "disclosed_ecr": [1336.6, 1243.7], "model_ecr": [1474.5, 1335.1]})
    b = briefing.disclosed_bridge(rec)
    assert round(b["open"]) == 228 and round(b["close"]) == 256
    assert b["open"] + b["available_pts"] + b["required_pts"] == pytest.approx(b["close"])
    assert b["required_change"] == pytest.approx(92.9)


def test_charts_are_written(tmp_path, monkeypatch):
    if not (briefing.REPORTS / "integrated_stress.csv").exists():
        pytest.skip("result tables not generated")
    monkeypatch.setattr(briefing, "OUT", tmp_path)
    ev = pd.read_csv(briefing.REPORTS / "framework_summary.csv")
    stress = pd.read_csv(briefing.REPORTS / "integrated_stress.csv")
    rec = pd.read_csv(briefing.REPORTS / "bscr_reconciliation.csv")
    attr = pd.read_csv(briefing.REPORTS / "ratio_attribution.csv")
    assert briefing.headroom_chart(ev, stress).stat().st_size > 0
    assert briefing.bridge_chart(rec, attr).stat().st_size > 0
