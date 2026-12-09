"""Headless run of the Streamlit dashboard: every page renders, sliders recompute the frameworks."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from pccap.analysis import integrated as G  # noqa: E402
from pccap.analysis import stress  # noqa: E402
from pccap.inputs import build  # noqa: E402
from pccap.io.manifest import ROOT  # noqa: E402

PAGES = ["Overview", "BSCR", "Frameworks", "Economic capital", "Stress", "Actions", "Projection",
         "Reserve back-test", "Limitations"]
CAVEAT = "public-data approximation; not the company's model"


@pytest.fixture(scope="module")
def app():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=300).run()
    return at


def widget(at, kind, key):
    return next(w for w in getattr(at, kind) if w.key == key)


def frames(at):
    return [d.value for d in at.dataframe]


def test_default_page(app):
    assert not app.exception
    assert app.title[0].value == "Overview"
    assert any(CAVEAT in w.value.lower() for w in app.warning)
    table = frames(app)[0]
    assert list(table["framework"]) == list(G.FRAMEWORKS)
    assert table["binding"].sum() == 1
    assert any("Binding constraint" in m.value for m in app.markdown)


@pytest.mark.parametrize("page", PAGES[1:])
def test_every_page_renders(app, page):
    widget(app, "radio", "page").set_value(page).run()
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error, [e.value for e in app.error]
    assert app.title[0].value == page
    assert any(CAVEAT in w.value.lower() for w in app.warning)
    if page != "Limitations":
        assert len(app.dataframe) >= 1
    else:
        assert any("Limitations register" in m.value for m in app.markdown)


def test_stress_sliders_recompute(app):
    widget(app, "radio", "page").set_value("Stress").run()
    assert not app.exception
    before = frames(app)[-1].set_index("framework")
    widget(app, "slider", "stress_reserve_pct").set_value(20.0)
    widget(app, "slider", "stress_spread_bp").set_value(150)
    widget(app, "slider", "stress_equity_pct").set_value(25.0).run()
    assert not app.exception
    after = frames(app)[-1].set_index("framework")
    assert after.loc["BSCR", "available"] < before.loc["BSCR", "available"]
    inp = build("ye2025")
    state = stress.equities_down(stress.spreads_up(stress.reserve_deterioration(inp, 0.20), 150), 0.25)
    expect = G.evaluate(state).set_index("framework")
    for fw in G.FRAMEWORKS:
        assert after.loc[fw, "required"] == pytest.approx(expect.loc[fw, "required"], abs=0.06)
        assert after.loc[fw, "available"] == pytest.approx(expect.loc[fw, "available"], abs=0.06)


def test_action_sliders_recompute(app):
    widget(app, "radio", "page").set_value("Actions").run()
    assert not app.exception
    widget(app, "slider", "action_cession_pct").set_value(0)
    widget(app, "slider", "action_lpt_pct").set_value(0)
    widget(app, "slider", "action_dividend").set_value(300).run()
    assert not app.exception
    after = frames(app)[-1].set_index("framework")
    assert after.loc["BSCR", "change_in_available"] == pytest.approx(-300.0, abs=0.06)
    assert after.loc["BSCR", "change_in_required"] == pytest.approx(0.0, abs=0.06)
    widget(app, "slider", "action_lpt_pct").set_value(100).run()
    assert not app.exception
    assert frames(app)[-1].set_index("framework").loc["BSCR", "change_in_required"] < 0


def test_other_year_end(app):
    widget(app, "radio", "page").set_value("Overview")
    widget(app, "selectbox", "year").set_value("ye2024").run()
    assert not app.exception
    assert frames(app)[0].set_index("framework").loc["BSCR", "available"] == pytest.approx(2835.8, abs=0.06)
