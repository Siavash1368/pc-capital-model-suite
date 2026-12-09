"""BI exports: schema, keys, referential integrity, totals against the Python results, DAX references."""
import re

import pandas as pd
import pytest

from pccap.analysis import economic
from pccap.analysis import integrated as G
from pccap.frameworks import bscr
from pccap.inputs import build
from pccap.io.manifest import ROOT
from pccap.report import exports

DAX = ROOT / "docs" / "powerbi_measures.dax"
SCHEMA = {
    "fact_capital": ["scenario_key", "framework_key", "module_key", "year_key", "measure_type", "amount"],
    "fact_allocation": ["allocation_key", "year_key", "allocation_basis", "item", "confidence_level", "confidence_label",
                        "risk_measure", "standalone_amount", "allocated_amount", "underwriting_income"],
    "fact_attribution": ["framework_key", "driver", "from_year_key", "to_year_key", "required_shapley",
                         "required_sequential", "ratio_points_shapley", "ratio_points_sequential", "required_open",
                         "required_close"],
    "dim_framework": ["framework_key", "framework", "scope", "basis", "applies_to_the_company", "threshold_label",
                      "metric_definition", "unverified_parameters_used", "verification_note"],
    "dim_module": ["module_key", "module", "risk_group", "is_total", "frameworks"],
    "dim_scenario": ["scenario_key", "scenario", "scenario_label", "scenario_type", "terms", "terms_detail"],
    "dim_year": ["year_key", "year", "year_end", "projection_year", "is_projected"],
}
PRIMARY = {"dim_framework": ["framework_key"], "dim_module": ["module_key"], "dim_scenario": ["scenario_key"],
           "dim_year": ["year_key"], "fact_allocation": ["allocation_key"],
           "fact_capital": ["scenario_key", "framework_key", "module_key", "year_key", "measure_type"],
           "fact_attribution": ["framework_key", "driver", "from_year_key", "to_year_key"]}
FOREIGN = [("fact_capital", "scenario_key", "dim_scenario", "scenario_key"),
           ("fact_capital", "framework_key", "dim_framework", "framework_key"),
           ("fact_capital", "module_key", "dim_module", "module_key"),
           ("fact_capital", "year_key", "dim_year", "year_key"),
           ("fact_allocation", "year_key", "dim_year", "year_key"),
           ("fact_attribution", "framework_key", "dim_framework", "framework_key"),
           ("fact_attribution", "from_year_key", "dim_year", "year_key"),
           ("fact_attribution", "to_year_key", "dim_year", "year_key")]


@pytest.fixture(scope="module")
def out_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("exports")
    paths = exports.build_exports(d)
    assert set(paths) == set(SCHEMA)
    return d


@pytest.fixture(scope="module")
def tables(out_dir):
    return {name: pd.read_csv(out_dir / f"{name}.csv") for name in SCHEMA}


@pytest.fixture(scope="module")
def capital(tables):
    """fact_capital joined to its dimensions."""
    f = tables["fact_capital"]
    for dim, key in (("dim_scenario", "scenario_key"), ("dim_framework", "framework_key"),
                     ("dim_module", "module_key"), ("dim_year", "year_key")):
        f = f.merge(tables[dim], on=key, validate="m:1")
    return f


def pick(capital, measure, framework, scenario="base", kind="base", year=2025, module="total"):
    m = capital[(capital["measure_type"] == measure) & (capital["framework"] == framework)
                & (capital["scenario"] == scenario) & (capital["scenario_type"] == kind)
                & (capital["year"] == year) & (capital["module"] == module)]
    assert len(m) == 1
    return float(m["amount"].iloc[0])


def test_schema_and_files(out_dir, tables):
    for name, cols in SCHEMA.items():
        assert list(tables[name].columns) == cols
        assert (out_dir / f"{name}.parquet").exists()
        assert len(tables[name]) > 0


def test_surrogate_keys_are_integers(tables):
    for name, df in tables.items():
        for c in df.columns:
            if c.endswith("_key"):
                assert pd.api.types.is_integer_dtype(df[c]), (name, c)


def test_keys_unique(tables):
    for name, key in PRIMARY.items():
        assert not tables[name].duplicated(key).any(), name
    assert not tables["dim_scenario"].duplicated(["scenario", "scenario_type"]).any()
    assert not tables["dim_scenario"]["scenario_label"].duplicated().any()
    assert not tables["dim_framework"]["framework"].duplicated().any()
    assert not tables["dim_module"]["module"].duplicated().any()


def test_referential_integrity(tables):
    for fact, col, dim, key in FOREIGN:
        assert tables[fact][col].isin(tables[dim][key]).all(), (fact, col)
        assert tables[fact][col].notna().all()


def test_dimension_content(tables):
    sc = tables["dim_scenario"]
    assert set(sc["scenario_type"]) == {"base", "stress", "action", "plan"}
    assert set(sc["terms"]) == {"disclosed", "hypothetical"}
    assert sc.groupby("scenario_type").size().to_dict() == {"base": 1, "stress": 8, "action": 7, "plan": 3}
    assert list(tables["dim_framework"]["framework"]) == list(G.FRAMEWORKS)
    assert tables["dim_framework"]["verification_note"].str.len().gt(20).all()
    assert list(tables["dim_year"]["year"]) == [2024, 2025, 2026, 2027, 2028]
    assert set(tables["fact_capital"]["measure_type"]) == {"standalone_charge", "required", "available",
                                                           "threshold_capital", "headroom", "metric"}


def test_coverage(capital):
    level = capital[capital["measure_type"] == "required"]
    # both base year-ends, every stress and action at year-end 2025, plan years 0 to 3: all five frameworks
    assert level.groupby(["scenario_type", "scenario", "year"])["framework"].nunique().eq(5).all()
    assert set(level[level["scenario_type"] == "base"]["year"]) == {2024, 2025}
    assert set(level[level["scenario_type"].isin(["stress", "action"])]["year"]) == {2025}
    plans = level[level["scenario_type"] == "plan"]
    assert plans.groupby("scenario")["projection_year"].apply(lambda x: sorted(set(x)) == [0, 1, 2, 3]).all()
    assert len(plans) == 3 * 4 * 5
    assert capital[capital["measure_type"] == "standalone_charge"]["is_total"].eq(False).all()
    assert capital[capital["measure_type"] != "standalone_charge"]["is_total"].all()


def test_totals_equal_python_results(capital):
    cur, prev = build("ye2025"), build("ye2024")
    ev = G.evaluate(cur).set_index("framework")
    for fw in G.FRAMEWORKS:
        for m in ("required", "available", "threshold_capital", "headroom", "metric"):
            assert pick(capital, m, fw) == pytest.approx(ev.loc[fw, m], abs=1e-5)
    assert pick(capital, "required", "BSCR", year=2024) == pytest.approx(bscr.compute(prev).required, abs=1e-5)
    r = bscr.compute(cur)
    assert pick(capital, "standalone_charge", "BSCR", module="reserve") == pytest.approx(r.by_module["reserve"], abs=1e-5)
    mods = capital[(capital["measure_type"] == "standalone_charge") & (capital["framework"] == "BSCR")
                   & (capital["scenario_type"] == "base") & (capital["year"] == 2025)]
    assert mods["amount"].sum() == pytest.approx(r.undiversified, abs=1e-4)

    st = G.stress_all(cur).set_index(["scenario", "framework"])
    assert pick(capital, "headroom", "BCAR", "combined", "stress") == pytest.approx(st.loc[("combined", "BCAR"), "headroom"], abs=1e-5)
    assert pick(capital, "available", "BSCR", "spreads_up", "stress") == pytest.approx(
        st.loc[("spreads_up", "BSCR"), "available"], abs=1e-5)
    ac = G.actions_all(cur).set_index(["scenario", "framework"])
    name = "dividend or buyback of 200"
    assert pick(capital, "available", "BSCR", name, "action") == pytest.approx(ac.loc[(name, "BSCR"), "available"], abs=1e-5)
    assert pick(capital, "available", "BSCR", name, "action") == pytest.approx(pick(capital, "available", "BSCR") - 200, abs=1e-5)
    pr = G.projection_all(cur).set_index(["plan", "year", "framework"])
    assert pick(capital, "required", "BSCR", "upside", "plan", 2028) == pytest.approx(pr.loc[("upside", 3, "BSCR"), "required"], abs=1e-5)
    # plan year 0 is the base position
    assert pick(capital, "required", "S&P proxy", "downside", "plan", 2025) == pytest.approx(pick(capital, "required", "S&P proxy"), abs=1e-5)


def test_binding_framework_from_exports(capital):
    """The rule the DAX measure applies (minimum headroom % among applicable frameworks) gives the Python answer."""
    ev = G.evaluate(build("ye2025"))
    base = capital[(capital["scenario_type"] == "base") & (capital["year"] == 2025) & capital["is_total"]]
    wide = base.pivot(index="framework", columns="measure_type", values="amount")
    applies = base.drop_duplicates("framework").set_index("framework")["applies_to_the_company"]
    pct = (wide["headroom"] / wide["available"])[applies[wide.index]]
    assert pct.idxmin() == ev.loc[ev["binding"], "framework"].iloc[0]


def test_allocation_and_attribution(tables):
    ec = economic.run(build("ye2025"))
    al = tables["fact_allocation"]
    cat = al[(al["allocation_basis"] == "risk_category") & (al["confidence_label"] == "99.0%")]
    seg = al[al["allocation_basis"] == "segment"]
    tvar99 = ec["measures"].set_index("confidence_level").loc[0.99, "tvar_gaussian"]
    # Euler allocation is additive: both views sum to the diversified 99% TVaR
    assert cat["allocated_amount"].sum() == pytest.approx(tvar99, abs=1e-3)
    assert seg["allocated_amount"].sum() == pytest.approx(tvar99, abs=1e-3)
    assert (al["standalone_amount"] >= al["allocated_amount"] - 1e-6).all()
    py = ec["by_segment"].set_index("segment")
    row = seg.set_index("item").loc["Reinsurance"]
    assert row["underwriting_income"] / row["allocated_amount"] == pytest.approx(
        py.loc["Reinsurance", "return_on_allocated_capital"], rel=1e-6)

    at = tables["fact_attribution"].merge(tables["dim_framework"], on="framework_key")
    for _, g in at.groupby("framework"):
        change = g["required_close"].iloc[0] - g["required_open"].iloc[0]
        assert g["required_shapley"].sum() == pytest.approx(change, abs=1e-3)
        assert g["required_sequential"].sum() == pytest.approx(change, abs=1e-3)


def test_csv_and_parquet_agree(out_dir, tables):
    for name, csv in tables.items():
        pq = pd.read_parquet(out_dir / f"{name}.parquet")
        assert list(pq.columns) == list(csv.columns) and len(pq) == len(csv)
        for c in csv.columns:
            if pd.api.types.is_float_dtype(pq[c]):
                assert pq[c].to_numpy() == pytest.approx(csv[c].to_numpy(dtype=float), abs=1e-6, nan_ok=True), (name, c)
            else:
                assert pq[c].astype(str).tolist() == csv[c].astype(str).tolist(), (name, c)


def test_exports_are_deterministic(out_dir, tables):
    again = exports.build_tables()
    for name, csv in tables.items():
        num = csv.select_dtypes("number").columns
        assert again[name][num].to_numpy(dtype=float) == pytest.approx(csv[num].to_numpy(dtype=float), abs=1e-6, nan_ok=True)


def dax_text():
    return "\n".join(line.split("//")[0] for line in DAX.read_text(encoding="utf-8").splitlines())


def test_dax_references_exist(tables):
    text = dax_text()
    measures = set(re.findall(r"^([A-Za-z][A-Za-z0-9 %]*?)\s*=\s*$", text, flags=re.M))
    required = {"Required Capital", "Available Capital", "Capital Ratio", "Threshold Capital", "Headroom", "Headroom %",
                "Change vs Base Required", "Change vs Base Available", "Change vs Base Ratio", "Binding Framework",
                "Allocated Capital", "Allocation Share", "Diversification Benefit", "Return on Allocated Capital"}
    assert required <= measures
    refs = re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\[([^\]]+)\]", text)
    assert len(refs) > 30
    for table, column in refs:
        assert table in tables, f"unknown table {table}"
        assert column in tables[table].columns, f"unknown column {table}[{column}]"
    # bare table references inside functions
    for table in re.findall(r"\b((?:fact|dim)_[a-z_]+)\b(?!\[)", text):
        assert table in tables, f"unknown table {table}"
    # measure references: [Name] not preceded by a table name; "@..." are local columns
    for name in re.findall(r"(?<![A-Za-z0-9_])\[([^\]@][^\]]*)\]", text):
        assert name in measures, f"unknown measure [{name}]"


def test_dax_literals_exist_in_data(tables):
    """String literals compared with a column are values that occur in that column."""
    pairs = re.findall(r"([a-z_]+)\[([a-z_]+)\]\s*=\s*\"([^\"]+)\"", dax_text())
    assert pairs
    for table, column, value in pairs:
        assert value in set(tables[table][column].astype(str)), (table, column, value)
    for value in re.findall(r"SELECTEDVALUE \( fact_allocation\[confidence_label\], \"([^\"]+)\"", dax_text()):
        assert value in set(tables["fact_allocation"]["confidence_label"])
