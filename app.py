"""Capital dashboard. Run with:  python -m streamlit run app.py

Every number is recomputed from the Python model (pccap); nothing is read from a
BI extract. Public-data approximation; not the company's model.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from pccap.analysis import actions as A
from pccap.analysis import economic, gap, reconcile, stress
from pccap.analysis import integrated as G
from pccap.frameworks import bcar, naic_rbc, solvency2, sp
from pccap.inputs import build, load_yaml
from pccap.report.exports import VERIFICATION

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
CAVEAT = "Public-data approximation; not the company's model."
BLUE, RED, GREY, GREEN, AMBER = "#2a6f97", "#c1121f", "#8d99ae", "#588157", "#e09f3e"
FRAMEWORK_COLOURS = alt.Scale(domain=list(G.FRAMEWORKS), range=[BLUE, GREEN, RED, GREY, AMBER])
PAGES = ["Overview", "BSCR", "Frameworks", "Economic capital", "Stress", "Actions", "Projection",
         "Reserve back-test", "Limitations"]
SHOW = ["framework", "scope", "required", "available", "metric", "metric_definition", "threshold",
        "threshold_capital", "headroom", "headroom_pct_of_available", "binding"]


# ---- cached model calls ------------------------------------------------------------------------

@st.cache_data(show_spinner="Running the five frameworks")
def evaluate(year: str) -> pd.DataFrame:
    return G.evaluate(build(year))


@st.cache_data(show_spinner="Running the configured stresses")
def stress_table(year: str) -> pd.DataFrame:
    return G.stress_all(build(year))


@st.cache_data(show_spinner="Running the configured actions")
def action_table(year: str) -> pd.DataFrame:
    return G.actions_all(build(year))


@st.cache_data(show_spinner="Projecting the plans")
def projection_table(year: str) -> pd.DataFrame:
    return G.projection_all(build(year))


@st.cache_data(show_spinner="Simulating economic capital")
def economic_tables(year: str) -> dict[str, pd.DataFrame]:
    return economic.run(build(year))


@st.cache_data
def bscr_tables(year: str) -> dict[str, pd.DataFrame]:
    return {"modules": reconcile.modules(year), "reconciliation": reconcile.run(), "gap": gap.run(year)}


@st.cache_data
def framework_tables(year: str) -> dict[str, pd.DataFrame]:
    inp = build(year)
    out = {"bcar": bcar.summary_table(inp).reset_index(), "sp": sp.summary_table(inp),
           "sint": solvency2.reconcile_sint().reset_index(), "rbc": naic_rbc.reconcile()}
    for key, mod in (("s2_modules", solvency2), ("rbc_modules", naic_rbc)):
        r = mod.compute(inp)
        out[key] = pd.DataFrame({"module": list(r.by_module), "standalone_charge": list(r.by_module.values())})
    return out


@st.cache_data(show_spinner="Recomputing all frameworks")
def custom_stress(year: str, reserve_pct: float, spread_bp: float, equity_pct: float) -> pd.DataFrame:
    """Reserve deterioration, then spread widening, then an equity fall, applied to the same inputs."""
    state = build(year)
    if reserve_pct:
        state = stress.reserve_deterioration(state, reserve_pct / 100)
    if spread_bp:
        state = stress.spreads_up(state, spread_bp)
    if equity_pct:
        state = stress.equities_down(state, equity_pct / 100)
    return G.evaluate(state)


@st.cache_data(show_spinner="Recomputing all frameworks")
def custom_action(year: str, cession_pct: float, dividend: float, lpt_share_pct: float) -> pd.DataFrame:
    """Quota share, dividend and loss portfolio transfer with the other terms as in config/scenarios.yaml."""
    cfg = load_yaml("scenarios.yaml")["actions"]
    state = build(year)
    if cession_pct:
        state = A.quota_share(state, **{**cfg["quota_share"], "cession": cession_pct / 100})
    if dividend:
        state = A.dividend(state, amount=dividend)
    if lpt_share_pct:
        state = A.lpt(state, **{**cfg["lpt"], "share": lpt_share_pct / 100})
    return G.evaluate(state)


@st.cache_data
def read_report(name: str) -> pd.DataFrame | None:
    path = REPORTS / f"{name}.csv"
    return pd.read_csv(path) if path.exists() else None


# ---- display helpers ---------------------------------------------------------------------------

def show(df: pd.DataFrame, decimals: int = 1) -> None:
    out = df.copy()
    for c in out.columns:
        if c.endswith("_pct_of_available") or c in ("return", "return_on_allocated_capital", "share_of_diversified",
                                                    "t_over_gaussian_tvar", "share_of_gap_closed", "ecr_gap_pct"):
            out[c] = (out[c] * 100).round(1)
            out = out.rename(columns={c: f"{c} (%)"})
    st.dataframe(out.round(decimals), hide_index=True)


def versus_base(after: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    b = base.set_index("framework")
    out = after[["framework", "required", "available", "metric", "headroom", "headroom_pct_of_available",
                 "binding"]].copy()
    for c in ("required", "available", "metric"):
        out.insert(out.columns.get_loc(c) + 1, f"change_in_{c}", out[c] - out["framework"].map(b[c]))
    return out


def binding_line(df: pd.DataFrame) -> str:
    row = df[df["binding"]].iloc[0]
    breached = df.loc[df["headroom"] < 0, "framework"].tolist()
    text = (f"Binding constraint: **{row['framework']}** ({row['threshold']}), headroom "
            f"{row['headroom']:,.0f} or {row['headroom_pct_of_available']:.0%} of its available capital.")
    return text + (f" Thresholds breached: {', '.join(breached)}." if breached else " No threshold is breached.")


def headroom_chart(df: pd.DataFrame, title: str) -> alt.Chart:
    d = df.assign(headroom_pct=df["headroom_pct_of_available"] * 100)
    return alt.Chart(d, title=title).mark_bar().encode(
        x=alt.X("framework:N", sort=list(G.FRAMEWORKS), title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("headroom_pct:Q", title="Headroom over threshold, % of available capital"),
        color=alt.Color("framework:N", scale=FRAMEWORK_COLOURS, legend=None),
        tooltip=["framework", alt.Tooltip("headroom:Q", format=",.0f"), alt.Tooltip("headroom_pct:Q", format=".1f")])


def framework_caveat(name: str) -> None:
    spec = G.FRAMEWORKS[name]
    applies = "applies to the company" if spec["applies"] else "does not apply to the company (shown as a lens)"
    st.warning(f"**Scope:** {spec['scope']}; {applies}. **Basis:** {spec['basis']}. {VERIFICATION[name]}")


# ---- pages -------------------------------------------------------------------------------------

def page_overview(year: str) -> None:
    ev = evaluate(year)
    st.markdown(binding_line(ev))
    show(ev[SHOW])
    st.caption("Frameworks differ in scope and in how far they are verified; amounts are not additive across rows. "
               "The group-level Solvency II view is a hypothetical lens and cannot be the binding constraint.")
    long = ev.melt(id_vars="framework", value_vars=["required", "threshold_capital", "available"],
                   var_name="measure", value_name="USD m")
    chart = alt.Chart(long, title=f"Required, threshold and available capital by framework, year-end {year[2:]}")
    st.altair_chart(chart.mark_bar().encode(
        x=alt.X("framework:N", sort=list(G.FRAMEWORKS), title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("measure:N", sort=["required", "threshold_capital", "available"]),
        y="USD m:Q",
        color=alt.Color("measure:N", sort=["required", "threshold_capital", "available"],
                        scale=alt.Scale(range=[RED, GREY, BLUE])),
        tooltip=["framework", "measure", alt.Tooltip("USD m:Q", format=",.0f")]))
    st.altair_chart(headroom_chart(ev, "Headroom over each framework's threshold"))
    with st.expander("Scope and verification of each framework"):
        st.dataframe(ev[["framework", "scope", "basis", "applies_to_the_company", "unverified_parameters_used"]]
                     .assign(verification=ev["framework"].map(VERIFICATION)), hide_index=True)


def page_bscr(year: str) -> None:
    t = bscr_tables(year)
    framework_caveat("BSCR")
    mod = t["modules"]
    get = mod.set_index("item")["amount"]
    cols = st.columns(4)
    cols[0].metric("Model ECR", f"{get['ECR = max(MSM, BSCR)']:,.0f}")
    cols[1].metric("Available (disclosed)", f"{get['available capital (disclosed)']:,.0f}")
    cols[2].metric("Model ECR ratio", f"{get['ECR ratio']:.0%}")
    cols[3].metric("Diversification", f"{get['diversification']:,.0f}")
    risks = mod.iloc[:mod.index[mod["item"] == "sum of stand-alone charges"][0]]
    st.altair_chart(alt.Chart(risks[risks["amount"] > 0], title="Stand-alone charge by module, USD m").mark_bar(
        color=BLUE).encode(x=alt.X("amount:Q", title="USD m"), y=alt.Y("item:N", sort="-x", title=None),
                           tooltip=["item", alt.Tooltip("amount:Q", format=",.1f")]))
    show(mod, 3)
    st.subheader("Reconciliation to the disclosed group ECR")
    show(t["reconciliation"], 3)
    st.caption("The gap is reported as one unexplained line and is not tuned away. Known differences:")
    st.markdown("\n".join(f"- {r}" for r in reconcile.REASONS))
    st.subheader("Gap analysis: one assumption changed at a time")
    show(t["gap"])
    st.caption("The table sizes each source of uncertainty against the gap; it does not identify the cause.")


def page_frameworks(year: str) -> None:
    t = framework_tables(year)
    tabs = st.tabs(["Solvency II", "US RBC", "BCAR", "S&P proxy"])
    with tabs[0]:
        framework_caveat("Solvency II")
        st.markdown("**Group viewed through the standard formula: stand-alone charge by module, USD m**")
        show(t["s2_modules"])
        st.markdown("**Reconciliation of the calculator to the Swedish entity's disclosed SCR** (entity currency, "
                    "thousands; the only place the formula can be checked against a filing)")
        show(t["sint"])
    with tabs[1]:
        framework_caveat("US RBC")
        st.markdown("**Constructed US entity: charge by component, USD m**")
        show(t["rbc_modules"])
        st.markdown("**Reconciliation to the disclosed US entity figures**")
        show(t["rbc"], 3)
    with tabs[2]:
        framework_caveat("BCAR")
        st.markdown("**Required capital and BCAR by confidence level**")
        show(t["bcar"])
    with tabs[3]:
        framework_caveat("S&P proxy")
        st.markdown("**Requirement, total adjusted capital and surplus by confidence level**")
        show(t["sp"])


def page_economic(year: str) -> None:
    t = economic_tables(year)
    st.info("Internal economic view: Monte Carlo with a Gaussian copula, Euler allocation of TVaR. Calibrated on "
            "public data and stated assumptions (config/assumptions_ec.yaml).")
    st.subheader("Summary")
    show(t["summary"], 3)
    st.subheader("Capital measures and t-copula sensitivity")
    show(t["measures"])
    m = t["measures"].melt(id_vars="confidence_level", value_vars=["tvar_gaussian", "tvar_t_copula"],
                           var_name="copula", value_name="TVaR, USD m")
    st.altair_chart(alt.Chart(m, title="TVaR by confidence level: Gaussian against t-copula").mark_bar().encode(
        x=alt.X("confidence_level:N", title="Confidence level", axis=alt.Axis(labelAngle=0)), xOffset="copula:N",
        y="TVaR, USD m:Q", color=alt.Color("copula:N", scale=alt.Scale(range=[BLUE, AMBER]))))
    st.subheader("Allocation by risk category")
    level = st.selectbox("Confidence level", sorted(t["by_category"]["level"].unique()), key="ec_level")
    cat = t["by_category"][t["by_category"]["level"] == level]
    long = cat.melt(id_vars="category", value_vars=["standalone_tvar", "euler_tvar"], var_name="view",
                    value_name="USD m")
    st.altair_chart(alt.Chart(long, title=f"Stand-alone and allocated TVaR at {level:.1%}").mark_bar().encode(
        x=alt.X("category:N", sort=list(cat["category"]), title=None, axis=alt.Axis(labelAngle=0)),
        xOffset="view:N", y="USD m:Q", color=alt.Color("view:N", scale=alt.Scale(range=[BLUE, GREY]))))
    show(cat)
    st.subheader("Allocation by segment and return on allocated capital")
    show(t["by_segment"])
    st.caption("Return = disclosed underwriting income over 99% TVaR Euler capital. Investment income is not "
               "allocated to segments, so the returns are not a full return on capital.")
    with st.expander("Allocation by driver and Monte Carlo convergence"):
        show(t["by_driver"])
        show(t["convergence"], 4)


def page_stress(year: str) -> None:
    base, table = evaluate(year), stress_table(year)
    cfg = load_yaml("scenarios.yaml")["stresses"]
    st.subheader("Configured scenarios")
    name = st.selectbox("Scenario", [s for s in table["scenario"].unique() if s != "base"], key="stress_scenario")
    st.caption(f"Definition in config/scenarios.yaml: {cfg[name]}. Illustrative sizes, not company figures.")
    sel = table[table["scenario"] == name]
    st.markdown(binding_line(sel))
    show(versus_base(sel, base))
    st.altair_chart(headroom_chart(sel, f"Headroom under '{name}'"))
    with st.expander("Binding constraint in every configured scenario"):
        show(G.binding(table), 3)

    st.subheader("Build a scenario")
    cols = st.columns(3)
    reserve = cols[0].slider("Reserve deterioration, %", 0.0, 30.0, 10.0, 1.0, key="stress_reserve_pct")
    spread = cols[1].slider("Credit spread shock, bp", 0, 400, 0, 25, key="stress_spread_bp")
    equity = cols[2].slider("Equity fall, %", 0.0, 60.0, 0.0, 5.0, key="stress_equity_pct")
    live = custom_stress(year, float(reserve), float(spread), float(equity))
    st.markdown(binding_line(live))
    show(versus_base(live, base))
    st.altair_chart(headroom_chart(live, "Headroom in the scenario built above"))
    st.caption("Losses reduce available capital after tax; exposures are restated and every framework is rerun.")


def page_actions(year: str) -> None:
    base, table = evaluate(year), action_table(year)
    st.subheader("Configured actions")
    name = st.selectbox("Action", [s for s in table["scenario"].unique() if s != "base"], key="action_scenario")
    sel = table[table["scenario"] == name]
    st.caption(f"Terms: {sel['terms'].iloc[0]} (config/scenarios.yaml). Not the terms of any real transaction.")
    st.markdown(binding_line(sel))
    show(versus_base(sel, base))
    with st.expander("Binding constraint after every configured action"):
        show(G.binding(table), 3)

    st.subheader("Size an action")
    cfg = load_yaml("scenarios.yaml")["actions"]
    cols = st.columns(3)
    cession = cols[0].slider(f"Quota share of {cfg['quota_share']['book']}, cession %", 0, 50, 20, 5,
                             key="action_cession_pct")
    dividend = cols[1].slider("Dividend or buyback, USD m", 0, 600, 0, 25, key="action_dividend")
    lpt = cols[2].slider(f"Loss portfolio transfer of {cfg['lpt']['book']}, share %", 0, 100, 0, 10,
                         key="action_lpt_pct")
    live = custom_action(year, float(cession), float(dividend), float(lpt))
    st.markdown(binding_line(live))
    show(versus_base(live, base))
    st.altair_chart(headroom_chart(live, "Headroom after the actions sized above"))


def page_projection(year: str) -> None:
    pr = projection_table(year)
    measure = st.selectbox("Measure", ["headroom_pct_of_available", "metric", "required", "available", "headroom"],
                           key="projection_measure")
    chosen = st.multiselect("Frameworks", list(G.FRAMEWORKS), default=list(G.FRAMEWORKS), key="projection_frameworks")
    d = pr[pr["framework"].isin(chosen)].assign(year_end=lambda x: int(year[2:]) + x["year"])
    st.altair_chart(alt.Chart(d, title=f"{measure} by plan and framework").mark_line(point=True).encode(
        x=alt.X("year_end:O", title="Year-end", axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{measure}:Q", scale=alt.Scale(zero=False)),
        color=alt.Color("framework:N", scale=FRAMEWORK_COLOURS), strokeDash="plan:N",
        tooltip=["plan", "framework", "year_end", alt.Tooltip(f"{measure}:Q", format=",.2f")]))
    st.caption("metric is in each framework's own unit; the plans are illustrative (config/scenarios.yaml).")
    show(d.pivot_table(index=["plan", "framework"], columns="year_end", values=measure).reset_index()
         .rename(columns=str), 3)
    with st.expander("Plan assumptions"):
        st.json(load_yaml("scenarios.yaml")["projection"])


def page_reserve() -> None:
    params, by_line = read_report("reserve_risk_params"), read_report("reserve_undercoverage_by_line")
    if params is None or by_line is None:
        st.error("Back-test tables not found in reports/. Run `python -m pccap run-all` first.")
        return
    st.markdown("Chain-ladder with Mack standard errors fitted on the upper Schedule P triangle and compared with "
                "the actual run-off. A calibrated 95% interval would contain 95% of companies.")
    d = params.assign(coverage=params["share_inside_mack_95"] * 100)
    bars = alt.Chart(d, title="Share of companies inside the Mack 95% interval, by line").mark_bar(color=BLUE).encode(
        x=alt.X("line_name:N", sort="-y", title=None, axis=alt.Axis(labelAngle=0, labelLimit=140)),
        y=alt.Y("coverage:Q", title="% of companies", scale=alt.Scale(domain=[0, 100])),
        tooltip=["line_name", "companies", alt.Tooltip("coverage:Q", format=".1f")])
    rule = alt.Chart(pd.DataFrame({"nominal": [95]})).mark_rule(color=RED, strokeDash=[4, 4]).encode(y="nominal:Q")
    st.altair_chart(bars + rule)
    show(params[["line_name", "companies", "cov_ultimate_mack", "cov_one_year_mw", "share_inside_mack_95",
                 "aggregate_error"]], 3)
    st.subheader("Why the interval under-covers")
    st.caption("z = standardised error under Mack's lognormal approximation. mean_z measures bias, sd_z how much "
               "wider the true error is than the model's, rms_z the factor the standard error would need.")
    for name, title in (("by_line", "By line"), ("by_release", "By data release"), ("by_size", "By reserve size"),
                        ("overall", "All lines")):
        df = read_report(f"reserve_undercoverage_{name}")
        if df is not None:
            st.markdown(f"**{title}**")
            show(df, 3)


def page_limitations() -> None:
    st.markdown((ROOT / "docs" / "limitations.md").read_text(encoding="utf-8"))


def main() -> None:
    st.set_page_config(page_title="P&C capital model", layout="wide")
    page = st.sidebar.radio("Page", PAGES, key="page")
    year = st.sidebar.selectbox("Year-end", ["ye2025", "ye2024"], format_func=lambda y: y[2:], key="year")
    st.sidebar.caption("Amounts in USD millions. Reference company: a stylised Bermuda specialty (re)insurer built "
                       "from public disclosures.")
    st.title(page)
    st.warning(CAVEAT, icon=":material/info:")
    if page == "Overview":
        page_overview(year)
    elif page == "BSCR":
        page_bscr(year)
    elif page == "Frameworks":
        page_frameworks(year)
    elif page == "Economic capital":
        page_economic(year)
    elif page == "Stress":
        page_stress(year)
    elif page == "Actions":
        page_actions(year)
    elif page == "Projection":
        page_projection(year)
    elif page == "Reserve back-test":
        page_reserve()
    else:
        page_limitations()


main()
