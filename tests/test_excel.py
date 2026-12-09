"""Excel front end: structure of the generated workbook and agreement of its live
formulas with the Python model. The formulas are evaluated with the pure-Python
`formulas` package, so no Excel installation is needed. (A check against Excel
itself is in scripts/verify_excel_with_excel.py and is not part of the test suite.)"""
import re

import formulas
import openpyxl
import pytest

from pccap.analysis import actions, stress
from pccap.analysis import integrated as G
from pccap.frameworks import bcar, bscr, naic_rbc, solvency2, sp
from pccap.inputs import build, load_yaml
from pccap.report import excel

REL = 1e-6
MODULE_NAMES = {m: f"BSCR_{m.upper()}" for m in excel.BSCR_MODULES}


class Evaluated:
    """The workbook evaluated by `formulas`, addressed through its defined names."""

    def __init__(self, path):
        self.path = path
        self.wb = openpyxl.load_workbook(path)
        self.names = {n: dn.attr_text.replace("$", "") for n, dn in self.wb.defined_names.items()}
        self.model = formulas.ExcelModel().loads(str(path)).finish()
        self.base = self.model.calculate()
        self.keys = {k.upper(): k for k in self.base}

    def key(self, address: str) -> str:
        sheet, cell = address.split("!")
        return self.keys[f"'[{self.path.name}]{sheet}'!{cell}".upper()]

    def value(self, name: str, solution=None):
        v = (solution or self.base)[self.key(self.names[name])].value
        return v[0, 0]

    def calculate(self, changes: dict[str, object]):
        """Recalculate with some cells overwritten (address -> value)."""
        return self.model.calculate(inputs={self.key(a): v for a, v in changes.items()})

    def cell(self, name: str):
        sheet, cell = self.names[name].split("!")
        return self.wb[sheet][cell]


@pytest.fixture(scope="module")
def inp():
    return build("ye2025")


@pytest.fixture(scope="module")
def xl(tmp_path_factory):
    path = excel.build_workbook(tmp_path_factory.mktemp("excel") / "CapitalModel.xlsx")
    return Evaluated(path)


def close(a, b, rel=REL):
    return abs(a - b) <= rel * max(abs(b), 1e-9) or abs(a - b) <= 1e-9


def find(ws, text, column=1):
    """Row of the first cell in a column whose text equals `text`."""
    for row in ws.iter_rows(min_col=column, max_col=column):
        if row[0].value == text:
            return row[0].row
    raise KeyError(text)


# ---- structure ------------------------------------------------------------------
def test_sheets_exist(xl):
    assert xl.wb.sheetnames == excel.SHEETS
    for name in ["README", "Inputs", "Assumptions", "Factors", "BSCR", "NAIC_RBC", "SolvencyII", "BCAR", "SP", "Stress",
                 "Projection", "Actions", "Reconciliation", "Summary"]:
        assert name in xl.wb.sheetnames


def test_key_bscr_cells_are_formulas(xl):
    for name in xl.names:
        if name.startswith("BSCR_"):
            v = xl.cell(name).value
            assert isinstance(v, str) and v.startswith("="), f"{name} is not a formula: {v!r}"
    ws = xl.wb["BSCR"]
    n_lines = len(load_yaml("frameworks/bscr.yaml")["correlation_matrices"]["premium_risk_lines_of_business"]["value"]["labels"])
    for title in ("1. Premium risk", "2. Reserve risk"):
        r = find(ws, title)
        for i in range(1, n_lines + 1):
            for col in (3, 4, 5):
                assert str(ws.cell(r + i, col).value).startswith("=")
    # the aggregation is a correlation formula, not a pasted number
    for name in ("BSCR_PREMIUM_BEFORE_CAT", "BSCR_RESERVE", "BSCR_MARKET", "BSCR_EQUITY", "BSCR_P_AND_C", "BSCR_BASIC"):
        assert "MMULT" in xl.cell(name).value
    assert "MAX(" in xl.cell("BSCR_ECR").value


def test_no_formula_references_a_missing_sheet(xl):
    sheets = set(xl.wb.sheetnames)
    pattern = re.compile(r"(?:'([^']+)'|([A-Za-z_][A-Za-z0-9_.]*))!")
    n = 0
    for ws in xl.wb:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    n += 1
                    assert "#REF" not in c.value
                    for quoted, bare in pattern.findall(c.value):
                        assert (quoted or bare) in sheets, f"{ws.title}!{c.coordinate}: {c.value}"
        for chart in ws._charts:
            for series in chart.series:
                for ref in (series.val.numRef.f, series.cat.numRef.f if series.cat and series.cat.numRef else None,
                            series.cat.strRef.f if series.cat and series.cat.strRef else None):
                    if ref:
                        assert ref.split("!")[0].strip("'") in sheets
    for name, address in xl.names.items():
        assert address.split("!")[0] in sheets, name
    assert n > 500


def test_no_formula_evaluates_to_an_error(xl):
    errors = [k for k, v in xl.base.items()
              if hasattr(v, "value") and v.value.size == 1 and str(v.value[0, 0]).startswith("#")]
    assert errors == []


def test_document_properties_and_charts(xl):
    assert xl.wb.properties.creator == "pccap"
    assert xl.wb.properties.lastModifiedBy == "pccap"
    assert len(xl.wb["Summary"]._charts) >= 2


def test_colour_convention(xl):
    blue, grey = "0000FF", "808080"
    assert xl.cell("SCENARIO").font.color.rgb.endswith(blue)
    assert xl.cell("AVAILABLE_BASE").font.color.rgb.endswith(blue)
    assert xl.cell("BSCR_ECR").font.color.rgb.endswith("000000")
    ws = xl.wb["Inputs"]
    r = find(ws, "net_pml_tvar99", column=2)
    assert ws.cell(r, 3).font.color.rgb.endswith(grey) and not str(ws.cell(r, 3).value).startswith("=")
    # every formula cell is black, every grey cell is a constant
    for sheet in xl.wb:
        for row in sheet.iter_rows():
            for c in row:
                if c.value is None or c.font.color is None:
                    continue
                is_formula = isinstance(c.value, str) and c.value.startswith("=")
                if is_formula:
                    assert c.font.color.rgb.endswith("000000"), f"{sheet.title}!{c.coordinate}"
                if c.font.color.rgb.endswith(grey) or c.font.color.rgb.endswith(blue):
                    assert not is_formula, f"{sheet.title}!{c.coordinate}"


# ---- BSCR: Excel formulas against Python -----------------------------------------
def test_bscr_base_matches_python(xl, inp):
    res = bscr.compute(inp)
    assert close(xl.value("BSCR_ECR"), res.required)
    assert close(xl.value("BSCR_RATIO"), res.ratio)
    assert close(xl.value("BSCR_AVAILABLE"), res.available)
    for module, name in MODULE_NAMES.items():
        assert close(xl.value(name), res.by_module[module]), module
    d = res.detail
    for name, expected in [("BSCR_MARKET", d["market"]["charge"]), ("BSCR_P_AND_C", d["p_and_c"]),
                           ("BSCR_BASIC", d["basic_bscr"]), ("BSCR_BSCR", d["bscr"]),
                           ("BSCR_TCL", d["target_capital_level"]), ("BSCR_NATCAT", d["catastrophe"]["natural"]),
                           ("BSCR_PREMIUM_BEFORE_CAT", d["premium"]["before_cat_adjustment"]),
                           ("BSCR_STANDALONE", res.undiversified), ("BSCR_DIVERSIFICATION", d["diversification"])]:
        assert close(xl.value(name), expected), name


def test_bscr_line_charges_match_python(xl, inp):
    res = bscr.compute(inp)
    ws = xl.wb["BSCR"]
    for title, by_line in (("1. Premium risk", res.detail["premium"]["by_line"]),
                           ("2. Reserve risk", res.detail["reserve"]["by_line"])):
        r = find(ws, title)
        for i in range(1, len(by_line) + 1):
            line = ws.cell(r + i, 2).value
            got = xl.base[xl.key(f"BSCR!E{r + i}")].value[0, 0]
            assert close(got, by_line[line]), (title, line)


def test_bscr_checks_pass(xl):
    ws = xl.wb["BSCR"]
    r = find(ws, "Checks")
    assert [xl.base[xl.key(f"BSCR!E{r + i}")].value[0, 0] for i in (1, 2, 3)] == ["OK", "OK", "OK"]
    # the built-in comparison with the pasted Python values reports no difference
    statuses = {xl.base[xl.key(f"BSCR!I{c.row}")].value[0, 0] for c in ws["I"][4:] if c.value}
    assert statuses == {"OK"}


def _stressed_inputs(inp, name):
    cfg = load_yaml("scenarios.yaml")
    if name == "dividend":
        return actions.dividend(inp, **cfg["actions"]["dividend"])
    return stress.apply(inp, name)


@pytest.mark.parametrize("scenario", excel.LIVE_STRESSES + ["dividend"])
def test_scenario_selector_matches_python(xl, inp, scenario):
    """Changing only the Scenario cell reproduces the Python stress on the BSCR."""
    expected = bscr.compute(_stressed_inputs(inp, scenario))
    sol = xl.calculate({xl.names["SCENARIO"]: scenario})
    assert close(xl.value("BSCR_AVAILABLE", sol), expected.available)
    assert close(xl.value("BSCR_ECR", sol), expected.required)
    assert close(xl.value("BSCR_RATIO", sol), expected.ratio)
    for module, name in MODULE_NAMES.items():
        assert close(xl.value(name, sol), expected.by_module[module]), module
    assert close(xl.value("STRESS_LIVE_RATIO_PCT", sol), expected.ratio * 100)
    # the pasted Python figure looked up for the selected scenario agrees with the live one
    assert close(xl.value("STRESS_PY_ECR", sol), expected.required)
    assert close(xl.value("STRESS_PY_RATIO_PCT", sol), expected.ratio * 100)
    assert abs(expected.ratio - bscr.compute(inp).ratio) > 1e-4          # the stress does something


def test_scenario_cell_does_not_stick(xl, inp):
    """A recalculation with a scenario leaves the base model untouched."""
    xl.calculate({xl.names["SCENARIO"]: "combined"})
    assert close(xl.value("BSCR_ECR", xl.model.calculate()), bscr.compute(inp).required)


def test_edited_inputs_flow_through_the_formulas(xl, inp):
    """Overwrite input cells (exposures, a stress size, a factor) and compare with Python on
    the same changes: the sheet is a calculation, not a copy of the base result."""
    ws = xl.wb["Inputs"]
    changes, mod = {}, inp.copy()
    r = find(ws, "re_casualty", column=2)            # first occurrence: the book table
    changes[f"Inputs!C{r}"], changes[f"Inputs!D{r}"] = 650.0, 1250.0
    mod.premium_by_book["re_casualty"], mod.reserve_by_book["re_casualty"] = 650.0, 1250.0
    r = find(ws, "re_property_catastrophe", column=2)
    changes[f"Inputs!C{r}"] = 300.0
    mod.premium_by_book["re_property_catastrophe"] = 300.0
    r = find(ws, "Bonds by BSCR rating (market value)")
    changes[f"Inputs!C{r + 1 + 4}"] = 1500.0          # corporate, rating 4
    mod.bonds["corporate_and_sovereign"][4] = 1500.0
    changes[f"Inputs!E{r + 1 + 6}"] = 80.0            # CMBS/ABS, rating 6 (empty in the base case)
    mod.bonds["cmbs_abs"][6] = 80.0
    r = find(ws, "listed_equity_securities_in_developed_markets", column=2)
    changes[f"Inputs!C{r}"] = 150.0
    mod.equities["listed_equity_securities_in_developed_markets"] = 150.0
    r = find(ws, "Reinsurance recoverables net of collateral, by BSCR rating")
    changes[f"Inputs!C{r + 1 + 6}"] = 40.0
    mod.reinsurance_net[6] = 40.0
    for key, value in [("available_capital", 3000.0), ("liability_duration", 1.4), ("operational_pct", 0.07),
                       ("cash_rating", 4), ("largest_reinsurer_share", 0.5)]:
        changes[f"Inputs!C{find(ws, key, column=2)}"] = value
    mod.available_capital, mod.liability_duration, mod.operational_pct = 3000.0, 1.4, 0.07
    mod.cash_rating, mod.largest_reinsurer_share = 4, 0.5
    expected = bscr.compute(mod)
    sol = xl.calculate(changes)
    assert close(xl.value("BSCR_ECR", sol), expected.required)
    assert close(xl.value("BSCR_RATIO", sol), expected.ratio)
    for module, name in MODULE_NAMES.items():
        assert close(xl.value(name, sol), expected.by_module[module]), module
    assert abs(expected.required / bscr.compute(inp).required - 1) > 0.02

    # a different stress size typed into the scenario table
    sws = xl.wb["Stress"]
    r = find(sws, "reserve_deterioration")
    sol = xl.calculate({xl.names["SCENARIO"]: "reserve_deterioration", f"Stress!C{r}": 0.15})
    expected = bscr.compute(stress.reserve_deterioration(inp, 0.15))
    assert close(xl.value("BSCR_ECR", sol), expected.required) and close(xl.value("BSCR_RATIO", sol), expected.ratio)


def test_msm_floor_is_live(xl, inp):
    r = find(xl.wb["Inputs"], "msm", column=2)
    sol = xl.calculate({f"Inputs!C{r}": 2000.0})
    assert close(xl.value("BSCR_ECR", sol), 2000.0)
    assert close(xl.value("BSCR_BSCR", sol), bscr.compute(inp).detail["bscr"])


# ---- other frameworks: live top-level formulas -------------------------------------
def test_other_frameworks_top_level_formulas(xl, inp):
    rbc = naic_rbc.compute(inp)
    assert close(xl.value("RBC_ACL"), rbc.required) and close(xl.value("RBC_RATIO"), rbc.ratio)
    assert close(xl.value("RBC_R3"), rbc.by_module["R3"]) and close(xl.value("RBC_R4"), rbc.by_module["R4"])
    assert close(xl.value("RBC_OPERATIONAL"), rbc.by_module["operational"])
    assert xl.value("RBC_ACTION_LEVEL") == rbc.detail["action_level"]
    sii = solvency2.compute(inp)
    assert close(xl.value("SII_BSCR"), sii.detail["bscr"]) and close(xl.value("SII_SCR"), sii.required)
    assert close(xl.value("SII_RATIO"), sii.ratio)
    sint = solvency2.compute_entity(solvency2.sint_inputs())
    assert close(xl.value("SINT_SCR"), sint.required) and close(xl.value("SINT_RATIO"), sint.ratio)
    b = bcar.compute(inp)
    for level, score in b.detail["bcar"].items():
        tag = f"{level:g}".replace(".", "")
        assert close(xl.value(f"BCAR_SCORE_{tag}"), score) and close(xl.value(f"BCAR_NRC_{tag}"), b.detail["nrc"][level])
    s = sp.compute(inp)
    for level, req in s.detail["requirement"].items():
        tag = f"{level:g}".replace(".", "")
        assert close(xl.value(f"SP_REQ_{tag}"), req) and close(xl.value(f"SP_SURPLUS_{tag}"), s.detail["surplus"][level])


def test_summary_and_reconciliation(xl, inp):
    ev = G.evaluate(inp).set_index("framework")
    sheet, rng = xl.names["SUMMARY_HEADLINE"].split("!")
    ws = xl.wb[sheet]
    rows = list(ws[rng])[1:]
    assert [r[0].value for r in rows] == list(ev.index)
    for r in rows:
        fw = r[0].value

        def v(i):
            return xl.base[xl.key(f"{sheet}!{r[i].coordinate}")].value[0, 0]

        assert close(v(2), ev.loc[fw, "required"]) and close(v(3), ev.loc[fw, "available"]), fw
        assert close(v(4), ev.loc[fw, "metric"]) and close(v(8), ev.loc[fw, "threshold_capital"]), fw
        assert close(v(9), ev.loc[fw, "headroom"]), fw
        assert v(12) == ("yes" if ev.loc[fw, "binding"] else "no"), fw
    res = bscr.compute(inp)
    assert close(xl.value("REC_BSCR_GAP"), res.required - inp.disclosed_ecr)
    assert close(xl.value("REC_BSCR_GAP_PCT"), res.required / inp.disclosed_ecr - 1)
    rec = naic_rbc.reconcile(("ye2025",)).set_index("item")
    assert close(xl.value("REC_RBC_ACL_GAP"), rec.loc["authorized_control_level", "difference"])
    sint = solvency2.reconcile_sint()
    assert close(xl.value("REC_SINT_SCR_GAP"), sint.loc["scr", "gap"])


def test_projection_plan_financials_match_python(xl, inp):
    proj = G.projection_all(inp)
    proj = proj[proj["framework"] == "BSCR"].set_index(["plan", "year"])
    for (plan, year), row in proj.iterrows():
        assert close(xl.value(f"PROJ_AVAILABLE_{plan.upper()}_{year}"), row["available"]), (plan, year)
