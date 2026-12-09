"""Star-schema exports for a BI tool (CSV and Parquet), written to exports/.

Facts
  fact_capital      one amount per scenario x framework x module x year x measure_type
  fact_allocation   economic capital: stand-alone and Euler-allocated amounts by risk category and by segment
  fact_attribution  year-on-year driver attribution of required capital and of the ratio, by framework
Dimensions
  dim_framework, dim_module, dim_scenario, dim_year

Every table is rebuilt from the Python functions (seeded simulations), so two runs
give identical files. Amounts are USD millions unless the measure is a ratio. The
`metric` measure is in each framework's own unit (see dim_framework[metric_definition]).
Public-data approximation; not the company's model.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..analysis import economic, stress
from ..analysis import integrated as G
from ..engines import economic_capital as E
from ..inputs import CompanyInputs, build, load_yaml
from ..io.manifest import ROOT

EXPORTS = ROOT / "exports"
BASE_YEAR = 2025
FRAMEWORK_MEASURES = ["required", "available", "threshold_capital", "headroom", "metric"]
TOTAL_MODULE = "total"          # module row that carries the framework-level measures

VERIFICATION = {
    "BSCR": "Published BMA standard formula with verified factors; reconciled to the disclosed group ECR "
            "(gap reported, not tuned).",
    "Solvency II": "Hypothetical lens: the group is not supervised under Solvency II. Formula checked against the "
                   "Swedish entity's SFCR; catastrophe simplified.",
    "US RBC": "A constructed US legal entity, not the group. Published formula with 2022 factors; entity inputs "
              "are assumptions.",
    "BCAR": "Approximation from published AM Best criteria with baseline factors; not AM Best's model or score.",
    "S&P proxy": "Public-data proxy; no S&P parameter verified; not S&P's model or view.",
}
# common risk group of each framework module, for slicing across frameworks
MODULE_GROUP = {
    "reserve": "reserve", "R4": "reserve", "premium": "premium", "R5": "premium", "non_life": "underwriting",
    "health": "underwriting", "life": "underwriting", "catastrophe": "catastrophe", "Rcat": "catastrophe",
    "fixed_income": "market", "equity": "market", "interest_rate": "market", "currency": "market",
    "concentration": "market", "market": "market", "R0": "market", "R1": "market", "R2": "market",
    "bond_credit": "market", "credit": "credit", "counterparty_default": "credit", "R3": "credit",
    "reinsurer_credit": "credit", "operational": "operational", "business": "operational",
    TOTAL_MODULE: "total",
}
PLAN_TERMS = "hypothetical"


def _states(inp: CompanyInputs) -> list[tuple[str, str, CompanyInputs]]:
    """(scenario, type, inputs) for the year-end 2025 stresses and actions."""
    cfg = load_yaml("scenarios.yaml")["stresses"]
    out = [(name, "stress", stress.apply(inp, name)) for name in cfg]
    out += [(label, "action", state) for label, state, _ in G.action_cases(inp)]
    return out


def _module_rows(scenario: str, kind: str, year: int, inp: CompanyInputs) -> list[dict]:
    rows = []
    for name, spec in G.FRAMEWORKS.items():
        r = spec["compute"](inp)
        rows += [{"scenario": scenario, "scenario_type": kind, "framework": name, "module": k, "year": year,
                  "measure_type": "standalone_charge", "amount": float(v)} for k, v in r.by_module.items()]
    return rows


def _framework_rows(table: pd.DataFrame, kind: str, year=None) -> pd.DataFrame:
    """Long form of an `integrated.evaluate`-style table."""
    t = table.copy()
    if "scenario" not in t:
        t["scenario"] = "base"
    t["year"] = year if year is not None else t["year"]
    long = t.melt(id_vars=["scenario", "framework", "year"], value_vars=FRAMEWORK_MEASURES,
                  var_name="measure_type", value_name="amount")
    long["scenario_type"], long["module"] = kind, TOTAL_MODULE
    return long


def _capital_long(cur: CompanyInputs, prev: CompanyInputs) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """fact_capital before keys are assigned, the scenario list and the year-end 2025 evaluation."""
    ev = G.evaluate(cur)
    st, ac, pr = G.stress_all(cur), G.actions_all(cur), G.projection_all(cur)
    frames = [_framework_rows(ev, "base", BASE_YEAR), _framework_rows(G.evaluate(prev), "base", BASE_YEAR - 1),
              _framework_rows(st[st["scenario"] != "base"], "stress", BASE_YEAR),
              _framework_rows(ac[ac["scenario"] != "base"], "action", BASE_YEAR),
              _framework_rows(pr.rename(columns={"plan": "scenario"}).assign(year=lambda d: BASE_YEAR + d["year"]), "plan")]
    rows = _module_rows("base", "base", BASE_YEAR, cur) + _module_rows("base", "base", BASE_YEAR - 1, prev)
    for scenario, kind, state in _states(cur):
        rows += _module_rows(scenario, kind, BASE_YEAR, state)
    long = pd.concat(frames + [pd.DataFrame(rows)], ignore_index=True)

    terms = {"base": ("disclosed", "disclosed inputs and stated assumptions; modelled result")}
    scen = [{"scenario": "base", "scenario_type": "base"}]
    for name in st["scenario"].unique():
        if name != "base":
            scen.append({"scenario": name, "scenario_type": "stress"})
            terms[name] = ("hypothetical", "illustrative stress size from config/scenarios.yaml")
    for name, kind in ac.drop_duplicates("scenario")[["scenario", "terms"]].itertuples(index=False):
        if name != "base":
            scen.append({"scenario": name, "scenario_type": "action"})
            terms[name] = ("disclosed" if kind.startswith("disclosed") else "hypothetical", kind)
    scenarios = pd.DataFrame(scen)
    scenarios["terms"] = scenarios["scenario"].map(lambda s: terms[s][0])
    scenarios["terms_detail"] = scenarios["scenario"].map(lambda s: terms[s][1])
    plans = pd.DataFrame([{"scenario": p, "scenario_type": "plan", "terms": PLAN_TERMS,
                           "terms_detail": "illustrative plan assumptions from config/scenarios.yaml"}
                          for p in pr["plan"].unique()])
    scenarios = pd.concat([scenarios, plans], ignore_index=True)
    scenarios["scenario_label"] = scenarios.apply(
        lambda r: r["scenario"] if r["scenario_type"] != "plan" else f"plan: {r['scenario']}", axis=1)
    scenarios.insert(0, "scenario_key", range(1, len(scenarios) + 1))
    return long, scenarios, ev


def _dim_framework(ev: pd.DataFrame) -> pd.DataFrame:
    d = ev[["framework", "scope", "basis", "applies_to_the_company", "threshold", "metric_definition",
            "unverified_parameters_used"]].rename(columns={"threshold": "threshold_label"})
    d = d.assign(verification_note=d["framework"].map(VERIFICATION))
    d.insert(0, "framework_key", range(1, len(d) + 1))
    return d.reset_index(drop=True)


def _dim_module(long: pd.DataFrame) -> pd.DataFrame:
    names = [TOTAL_MODULE] + [m for m in long["module"].drop_duplicates() if m != TOTAL_MODULE]
    used = long.groupby("module")["framework"].unique()
    return pd.DataFrame({"module_key": range(len(names)), "module": names,
                         "risk_group": [MODULE_GROUP.get(m, "other") for m in names],
                         "is_total": [m == TOTAL_MODULE for m in names],
                         "frameworks": [", ".join(used[m]) for m in names]})


def _dim_year(long: pd.DataFrame) -> pd.DataFrame:
    years = sorted(int(y) for y in long["year"].unique())
    return pd.DataFrame({"year_key": range(1, len(years) + 1), "year": years,
                         "year_end": [f"YE{y}" for y in years],
                         "projection_year": [y - BASE_YEAR for y in years],
                         "is_projected": [y > BASE_YEAR for y in years]})


def _segment_standalone(inp: CompanyInputs, level: float = 0.99) -> pd.DataFrame:
    """Stand-alone and Euler TVaR by segment from the same seeded simulation as the base run."""
    sim = E.simulate(inp, E.calibrate(inp))
    by_driver = E.measure(sim)["by_driver"]
    total = sim["losses"].sum(axis=1)
    tail = total >= np.quantile(total, level)
    segment = by_driver["segment"].to_numpy()
    rows = []
    for seg in sorted(set(segment)):
        x = sim["losses"][:, segment == seg].sum(axis=1)
        rows.append({"item": seg, "standalone_amount": E._tail(x, level)[1] - x.mean(),
                     "allocated_check": float(x[tail].mean() - x.mean())})
    return pd.DataFrame(rows)


def _fact_allocation(inp: CompanyInputs, year_key: int) -> pd.DataFrame:
    ec = economic.run(inp)
    cat = ec["by_category"].rename(columns={"level": "confidence_level", "category": "item",
                                            "standalone_tvar": "standalone_amount", "euler_tvar": "allocated_amount"})
    cat = cat[["item", "confidence_level", "standalone_amount", "allocated_amount"]].assign(
        allocation_basis="risk_category", underwriting_income=float("nan"))
    seg = ec["by_segment"].rename(columns={"segment": "item", "euler_tvar_99": "allocated_amount",
                                           "underwriting_income_disclosed": "underwriting_income"})
    alone = _segment_standalone(inp).set_index("item")
    if not (alone["allocated_check"] - seg.set_index("item")["allocated_amount"]).abs().max() < 1e-6:
        raise ValueError("segment allocation does not reproduce the economic capital run")
    seg = seg.assign(confidence_level=0.99, allocation_basis="segment",
                     standalone_amount=seg["item"].map(alone["standalone_amount"]))
    out = pd.concat([cat, seg[cat.columns]], ignore_index=True)
    out["risk_measure"], out["year_key"] = "TVaR", year_key
    out["confidence_label"] = (out["confidence_level"] * 100).map("{:.1f}%".format)   # text key for filters
    out.insert(0, "allocation_key", range(1, len(out) + 1))
    return out[["allocation_key", "year_key", "allocation_basis", "item", "confidence_level", "confidence_label",
                "risk_measure", "standalone_amount", "allocated_amount", "underwriting_income"]]


def build_tables() -> dict[str, pd.DataFrame]:
    cur, prev = build(f"ye{BASE_YEAR}"), build(f"ye{BASE_YEAR - 1}")
    long, dim_scenario, ev = _capital_long(cur, prev)
    dim_framework, dim_module, dim_year = _dim_framework(ev), _dim_module(long), _dim_year(long)

    fact = long.merge(dim_scenario[["scenario_key", "scenario", "scenario_type"]], on=["scenario", "scenario_type"],
                      how="left", validate="m:1")
    fact = fact.merge(dim_framework[["framework_key", "framework"]], on="framework", how="left", validate="m:1")
    fact = fact.merge(dim_module[["module_key", "module"]], on="module", how="left", validate="m:1")
    fact = fact.merge(dim_year[["year_key", "year"]], on="year", how="left", validate="m:1")
    keys = ["scenario_key", "framework_key", "module_key", "year_key", "measure_type"]
    fact = fact[keys + ["amount"]].sort_values(keys).reset_index(drop=True)
    fact["amount"] = fact["amount"].astype(float)

    year_key = dict(zip(dim_year["year"], dim_year["year_key"]))
    at = G.attribution_all(prev, cur).rename(columns={"ratio_pts_shapley": "ratio_points_shapley",
                                                      "ratio_pts_sequential": "ratio_points_sequential"})
    at = at.merge(dim_framework[["framework_key", "framework"]], on="framework", how="left", validate="m:1")
    at["from_year_key"], at["to_year_key"] = year_key[BASE_YEAR - 1], year_key[BASE_YEAR]
    at = at[["framework_key", "driver", "from_year_key", "to_year_key", "required_shapley", "required_sequential",
             "ratio_points_shapley", "ratio_points_sequential", "required_open", "required_close"]]

    return {"fact_capital": fact, "fact_allocation": _fact_allocation(cur, year_key[BASE_YEAR]),
            "fact_attribution": at, "dim_framework": dim_framework, "dim_module": dim_module,
            "dim_scenario": dim_scenario[["scenario_key", "scenario", "scenario_label", "scenario_type", "terms",
                                          "terms_detail"]],
            "dim_year": dim_year}


def build_exports(out_dir: Path = EXPORTS) -> dict[str, Path]:
    """Write every table as <name>.csv and <name>.parquet; returns name -> CSV path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, df in build_tables().items():
        df.to_csv(out_dir / f"{name}.csv", index=False, float_format="%.6f", lineterminator="\n")
        df.to_parquet(out_dir / f"{name}.parquet", index=False)
        paths[name] = out_dir / f"{name}.csv"
    return paths
