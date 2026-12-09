"""Excel front end: `excel/CapitalModel.xlsx`, generated with openpyxl.

The BSCR sheet reproduces `pccap.frameworks.bscr.compute` in live formulas
driven by the Inputs and Factors sheets, so it recalculates without Python.
The other frameworks are pasted from Python with their top-level aggregation
as a live formula. Colour convention: blue font = input, black = formula,
grey = value pasted from Python (does not recalculate).

Key cells carry workbook-level defined names (BSCR_ECR, BSCR_RATIO, ...);
tests/test_excel.py and scripts/verify_excel_with_excel.py locate them by
name. See docs/excel_notes.md.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from types import SimpleNamespace

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from ..analysis import actions as A
from ..analysis import integrated as G
from ..analysis import reconcile
from ..frameworks import bcar, bscr, naic_rbc, solvency2, sp
from ..frameworks.base import load_params
from ..inputs import BOOKS, CONFIG, ROOT, build, load_yaml

SHEETS = ["README", "Summary", "Inputs", "Assumptions", "Factors", "BSCR", "NAIC_RBC", "SolvencyII", "BCAR", "SP",
          "Stress", "Projection", "Actions", "Reconciliation"]
RATINGS = list(range(9))
BOND_CLASSES = ["corporate_and_sovereign", "rmbs", "cmbs_abs"]
CAT_RESERVE_BOOK = "re_property_catastrophe"      # book that takes the unpaid loss in the catastrophe stress
# scenarios that the workbook recalculates live through the Scenario selector
LIVE_STRESSES = ["cat_1_in_250", "reserve_deterioration", "spreads_up", "equities_down", "rates_up", "rates_down",
                 "combined"]
BSCR_MODULES = ["fixed_income", "equity", "interest_rate", "currency", "concentration", "credit", "premium",
                "reserve", "catastrophe", "operational"]

FONTS = {
    "input": Font(color="0000FF"), "formula": Font(color="000000"), "pasted": Font(color="808080"),
    "label": Font(color="000000"), "head": Font(color="000000", bold=True),
    "title": Font(color="000000", bold=True, size=14), "note": Font(color="000000", italic=True),
}
HEAD_FILL = PatternFill("solid", fgColor="D9D9D9")
PASTED_FILL = PatternFill("solid", fgColor="F2F2F2")
NUM, PCT, FAC, RATIO = "#,##0.0", "0.0%", "0.0000", "0.000"


# ---- small helpers --------------------------------------------------------------
def _num(v):
    """Plain Python value for a cell (numpy scalars and NaN are not written as such)."""
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if f != f:
        return None
    return int(v) if isinstance(v, int) else f


def _put(ws, r: int, c: int, v, kind: str = "label", fmt: str | None = None):
    cell = ws.cell(row=r, column=c, value=_num(v))
    cell.font = FONTS[kind]
    if kind == "head":
        cell.fill = HEAD_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    elif kind == "pasted":
        cell.fill = PASTED_FILL
    if fmt:
        cell.number_format = fmt
    return cell


def _row(ws, r: int, c: int, values, kind: str = "label", fmt: str | None = None) -> None:
    for j, v in enumerate(values):
        _put(ws, r, c + j, v, kind, fmt)


def _ref(ws, r: int, c: int) -> str:
    return f"{ws.title}!${L(c)}${r}"


def _rng(ws, r1: int, c1: int, r2: int, c2: int) -> str:
    return f"{ws.title}!${L(c1)}${r1}:${L(c2)}${r2}"


def _agg(c: str, m: str) -> str:
    """sqrt(c' R c) for a column range c and a square range R; an ordinary formula
    (SUMPRODUCT evaluates its arguments as arrays), so no array entry is needed."""
    return f"SQRT(SUMPRODUCT({c},MMULT({m},{c})))"


def _widths(ws, widths: dict[int, float]) -> None:
    for c, w in widths.items():
        ws.column_dimensions[L(c)].width = w


def _leaf(tree: dict, *path) -> dict:
    node = tree
    for k in path:
        node = node[k]
    return node


def _by_rating(table: dict, rating: int) -> float:
    """Factor for a BSCR rating; 0.0 where the class has no such rating (see the note on the sheet)."""
    if str(rating) in table:
        return float(table[str(rating)])
    return float(table.get(rating, 0.0))


class _Names:
    """Workbook-level defined names for key cells and ranges."""

    def __init__(self):
        self.refs: dict[str, str] = {}

    def add(self, name: str, ref: str) -> str:
        if name in self.refs:
            raise KeyError(f"duplicate defined name {name}")
        self.refs[name] = ref
        return ref

    def write(self, wb: Workbook) -> None:
        for name, ref in self.refs.items():
            wb.defined_names[name] = DefinedName(name, attr_text=ref)


# ---- data from Python -----------------------------------------------------------
def _collect(year: str) -> SimpleNamespace:
    inp = build(year)
    res = bscr.compute(inp)
    scen = load_yaml("scenarios.yaml")
    div_amount = float(scen["actions"]["dividend"]["amount"])
    stress_all, actions_all = G.stress_all(inp), G.actions_all(inp)
    div_label = next(s for s in actions_all["scenario"].unique() if s.startswith("dividend"))
    us_entity = naic_rbc.us_entity_inputs(inp)
    return SimpleNamespace(
        year=year, inp=inp, bscr=res, params=load_params("bscr"), scen=scen,
        rbc=naic_rbc.compute(inp), rbc_entity=us_entity, rbc_params=load_params("naic_rbc_pc"),
        sii=solvency2.compute(inp), sint=solvency2.compute_entity(solvency2.sint_inputs()),
        sii_params=load_params("solvency2"), sint_rec=solvency2.reconcile_sint().reset_index(),
        bcar=bcar.compute(inp), bcar_params=load_params("am_best_bcar"),
        sp=sp.compute(inp), sp_params=load_params("sp_capital"),
        evaluate=G.evaluate(inp), stress_all=stress_all, stress_binding=G.binding(stress_all),
        actions_all=actions_all, actions_binding=G.binding(actions_all), dividend_label=div_label,
        dividend_amount=div_amount, dividend_bscr=bscr.compute(A.dividend(inp, div_amount)),
        projection=G.projection_all(inp), bscr_rec=reconcile.run(), rbc_rec=naic_rbc.reconcile())


# ---- README ---------------------------------------------------------------------
def _readme(ws, d) -> None:
    _put(ws, 1, 1, "P&C capital model - Excel front end", "title")
    lines = [
        ("What this is", ""),
        ("", "A spreadsheet view of the pccap capital model for the reference company (a stylised Bermuda specialty "
             "(re)insurer built from public disclosures). Amounts are USD millions unless a sheet says otherwise."),
        ("", "The BSCR sheet is a complete Bermuda BSCR / ECR calculation in live formulas driven by the Inputs and "
             "Factors sheets. It recalculates without Python when an input, a factor or the Scenario cell changes."),
        ("What this is not", ""),
        ("", "Not the company's internal model or regulatory filing. Built from public data and published "
             "methodologies; undisclosed inputs are assumptions (sheet Assumptions)."),
        ("", "Only the BSCR is fully live. The other frameworks are values pasted from the Python model with their "
             "top-level aggregation as a live formula; they do not respond to changes on the Inputs sheet."),
        ("", "Catastrophe metrics come from a Monte Carlo event set and are pasted values; the workbook cannot "
             "re-simulate them."),
        ("Colour convention", ""),
        ("", "Blue font = input (a typed number or text that feeds formulas; edit these)."),
        ("", "Black font = formula (do not overwrite)."),
        ("", "Grey font on a grey fill = value pasted from Python (does not recalculate; regenerate the workbook "
             "with `python -m pccap excel` to refresh)."),
        ("Sheet map", ""),
        ("Summary", "Headline table by framework, BSCR by module, charts."),
        ("Inputs", "Exposures for the selected year-end, the Scenario selector, the scenario-adjusted (effective) "
                   "inputs that the BSCR sheet reads."),
        ("Assumptions", "Assumption register from config/assumptions*.yaml (reference only)."),
        ("Factors", "BSCR factor tables and correlation matrices with source and status."),
        ("BSCR", "Live BSCR / ECR calculation and a check against the Python result."),
        ("NAIC_RBC", "US RBC: components pasted from Python; covariance, operational add-on, ACL, ratio and action "
                     "level live."),
        ("SolvencyII", "Module charges pasted; BSCR aggregation and SCR live (group lens and the Swedish entity)."),
        ("BCAR", "B1-B8 pasted at four VaR levels; net required capital and BCAR live."),
        ("SP", "Stand-alone charges pasted at four levels; aggregation, requirement and surplus live."),
        ("Stress", "Stress sizes (editable), live BSCR result for the selected scenario, all-framework results "
                   "pasted from Python, binding constraint."),
        ("Projection", "Three-year plan: plan inputs and plan financials live; framework results pasted."),
        ("Actions", "Capital actions pasted from Python, hypothetical terms separated from disclosed events."),
        ("Reconciliation", "Model against disclosed figures with live gap formulas."),
        ("How to use", ""),
        ("", "Change the Scenario cell on Inputs (cell named SCENARIO) to one of the names in the scenario table on "
             "Stress; the BSCR, Summary and Stress sheets recalculate. Set it back to 'base' for the base case."),
        ("", "Optional macros are in excel/CapitalModel.bas (import instructions in its header and in "
             "docs/excel_notes.md). The workbook works without them."),
        ("Provenance", ""),
        ("", f"Generated by pccap.report.excel for {d.year}. Verification status: docs/excel_notes.md."),
    ]
    for i, (a, b) in enumerate(lines, start=3):
        _put(ws, i, 1, a, "head" if a and not b else "label")
        _put(ws, i, 2, b).alignment = Alignment(wrap_text=True, vertical="top")
    _put(ws, 3 + len(lines) + 1, 1, "Example cells", "head")
    _put(ws, 3 + len(lines) + 2, 1, 100.0, "input"); _put(ws, 3 + len(lines) + 2, 2, "input")
    _put(ws, 3 + len(lines) + 3, 1, f"=A{3 + len(lines) + 2}*2", "formula"); _put(ws, 3 + len(lines) + 3, 2, "formula")
    _put(ws, 3 + len(lines) + 4, 1, 200.0, "pasted"); _put(ws, 3 + len(lines) + 4, 2, "value pasted from Python")
    _widths(ws, {1: 22, 2: 120})


# ---- Stress: scenario parameter table (written first; Inputs reads it) -------------
def _stress_parameters(ws, d, x) -> None:
    cfg = d.scen["stresses"]
    _put(ws, 1, 1, "Stress and scenario tests", "title")
    _put(ws, 2, 1, "Stress sizes are inputs. The Scenario cell on Inputs selects one row; the BSCR sheet recalculates "
                   "for that row. All amounts USD m.", "note")
    r0 = 4
    _put(ws, r0, 1, "1. Scenario parameters (editable)", "head")
    heads = ["scenario", "catastrophe loss, pre-tax", "reserve deterioration, %", "credit spread shock, bp",
             "equity fall, %", "parallel rate shift, bp", "dividend or buyback", "note"]
    _row(ws, r0 + 1, 1, heads, "head")

    def params(name):
        p = {"cat": 0.0, "res": 0.0, "spread": 0.0, "eq": 0.0, "rate": 0.0, "div": 0.0}
        for comp in (cfg[name]["components"] if name == "combined" else [name]):
            s = cfg[comp]
            if comp == "cat_1_in_250":
                p["cat"] = f"aep_{s['return_period']}"
            elif comp == "reserve_deterioration":
                p["res"] = float(s["pct"])
            elif comp == "spreads_up":
                p["spread"] = float(s["bp"])
            elif comp == "equities_down":
                p["eq"] = float(s["pct"])
            elif comp in ("rates_up", "rates_down"):
                p["rate"] = float(s["bp"])
            else:
                raise KeyError(f"stress {comp} has no live Excel transformation")
        return p

    rows = [("base", params("base") if "base" in cfg else {"cat": 0.0, "res": 0.0, "spread": 0.0, "eq": 0.0,
                                                           "rate": 0.0, "div": 0.0}, "no stress")]
    rows += [(n, params(n), "as config/scenarios.yaml") for n in LIVE_STRESSES if n in cfg]
    rows.append(("dividend", {"cat": 0.0, "res": 0.0, "spread": 0.0, "eq": 0.0, "rate": 0.0,
                              "div": d.dividend_amount}, "capital action 'dividend' in config/scenarios.yaml"))
    rows.append(("custom", {"cat": 0.0, "res": 0.0, "spread": 0.0, "eq": 0.0, "rate": 0.0, "div": 0.0},
                 "free row: type your own sizes; no Python comparison"))
    first = r0 + 2
    x.cat_loss_cells = []          # filled with a link to the pasted catastrophe loss once Inputs is written
    for i, (name, p, note) in enumerate(rows):
        r = first + i
        _put(ws, r, 1, name, "input")
        if isinstance(p["cat"], str):
            x.cat_loss_cells.append((r, 2, p["cat"]))
        else:
            _put(ws, r, 2, p["cat"], "input", NUM)
        _put(ws, r, 3, p["res"], "input", PCT); _put(ws, r, 4, p["spread"], "input", "0")
        _put(ws, r, 5, p["eq"], "input", PCT); _put(ws, r, 6, p["rate"], "input", "0")
        _put(ws, r, 7, p["div"], "input", NUM); _put(ws, r, 8, note)
    last = first + len(rows) - 1
    x.scenario_names = [n for n, _, _ in rows]
    x.scenario_list = x.names.add("SCENARIO_LIST", _rng(ws, first, 1, last, 1))

    r = last + 2
    _put(ws, r, 1, "2. Active parameters (row selected by the Scenario cell)", "head")
    x.active = {}
    keys = [("cat", "catastrophe loss, pre-tax", NUM), ("res", "reserve deterioration", PCT),
            ("spread", "credit spread shock, bp", "0"), ("eq", "equity fall", PCT),
            ("rate", "parallel rate shift, bp", "0"), ("div", "dividend or buyback", NUM)]
    for j, (key, label, fmt) in enumerate(keys):
        rr = r + 1 + j
        _put(ws, rr, 1, label)
        col = _rng(ws, first, 2 + j, last, 2 + j)
        _put(ws, rr, 2, f"=INDEX({col},MATCH({x.scenario_cell},{x.scenario_list},0))", "formula", fmt)
        x.active[key] = _ref(ws, rr, 2)
    rr = r + 1 + len(keys)
    _put(ws, rr, 1, "book taking the unpaid catastrophe loss"); _put(ws, rr, 2, CAT_RESERVE_BOOK, "input")
    x.cat_book = _ref(ws, rr, 2)
    _put(ws, rr + 1, 1, "Order of application when several sizes are non-zero: catastrophe loss added to reserves, "
                        "rate shift, spread shock, equity fall, reserve deterioration, dividend (same as the "
                        "'combined' scenario in pccap.analysis.stress).", "note")
    x.stress_next_row = rr + 3


# ---- Inputs ---------------------------------------------------------------------
def _inputs(ws, d, x) -> None:
    inp, cat = d.inp, d.bscr.detail["catastrophe"]
    act = x.active
    _put(ws, 1, 1, "Inputs", "title")
    _put(ws, 2, 1, "Blue = editable input. 'Effective' columns are formulas: the base input after the selected "
                   "scenario. The BSCR sheet reads the effective values. USD m.", "note")
    _put(ws, 3, 1, "Year-end"); _put(ws, 3, 3, d.year, "pasted")
    _put(ws, 4, 1, "Scenario"); _put(ws, 4, 3, "base", "input")
    _put(ws, 4, 4, "one of the names in the scenario table on sheet Stress (list in the cell's drop-down)", "note")
    assert _ref(ws, 4, 3) == x.scenario_cell
    dv = DataValidation(type="list", formula1=f"={x.scenario_list}", allow_blank=False)
    ws.add_data_validation(dv); dv.add("C4")

    # capital and scalars
    r = 6
    _row(ws, r, 1, ["Capital and scalar inputs", "key", "base", "effective (scenario)", "note"], "head")
    scalars = [
        ("available_capital", "Available statutory economic capital and surplus", inp.available_capital, NUM, "disclosed"),
        ("msm", "Minimum margin of solvency (MSM)", inp.disclosed_msm, NUM, "disclosed"),
        ("operational_pct", "Operational risk charge, % of Basic BSCR", inp.operational_pct, PCT, "assumption"),
        ("tax_rate", "Tax rate applied to stress losses", inp.tax_rate, PCT, "assumption"),
        ("disclosed_ecr", "Disclosed ECR", inp.disclosed_ecr, NUM, "disclosed; used on Reconciliation"),
        ("disclosed_ratio", "Disclosed ECR ratio", inp.disclosed_ratio, RATIO, "disclosed; used on Reconciliation"),
        ("cash", "Cash and short-term investments", inp.cash, NUM, "disclosed"),
        ("cash_rating", "BSCR rating of cash (0-8)", inp.cash_rating, "0", "assumption"),
        ("cash_largest_share", "Largest cash counterparty, share of cash", inp.cash_largest_share, PCT, "assumption"),
        ("asset_duration", "Asset duration, years", inp.asset_duration, "0.00", "disclosed"),
        ("liability_duration", "Liability duration, years", inp.liability_duration, "0.00", "assumption"),
        ("largest_reinsurer_share", "Largest reinsurer, share of net recoverables", inp.largest_reinsurer_share, PCT,
         "assumption"),
        ("receivables_due", "Receivables in course of collection", inp.receivables_due, NUM,
         "disclosed total; split assumed"),
        ("receivables_deferred", "Receivables deferred, not yet due", inp.receivables_deferred, NUM, ""),
        ("non_usd_liabilities", "Non-USD liabilities (currency proxy)", inp.non_usd_liabilities, NUM, "assumption"),
        ("prior_ecr_over_liabilities", "Prior-year ECR / EBS liabilities", inp.prior_ecr_over_liabilities, FAC, ""),
        ("concentration", "Concentration risk charge", inp.concentration, NUM, "not modelled (0)"),
        ("man_made_cat", "Man-made catastrophe charge", inp.man_made_cat, NUM, "not modelled (0)"),
        ("non_propcat_share_of_aal", "Share of AAL outside property catastrophe lines",
         float(inp.cat["non_propcat_share_of_aal"]), PCT, "assumption"),
        ("collateral_for_cat_recoverables", "Collateral for catastrophe recoverables",
         float(inp.cat["collateral_for_cat_recoverables"]), NUM, "assumption"),
    ]
    x.s = {}
    for i, (key, label, v, fmt, note) in enumerate(scalars):
        rr = r + 1 + i
        _put(ws, rr, 1, label); _put(ws, rr, 2, key); _put(ws, rr, 3, v, "input", fmt); _put(ws, rr, 5, note)
        x.s[key] = _ref(ws, rr, 3)
    avail_row = r + 1
    r = r + 1 + len(scalars) + 1

    # catastrophe metrics (pasted)
    _row(ws, r, 1, ["Catastrophe metrics - PASTED VALUES from Python", "key", "value", "", "note"], "head")
    cats = [
        ("net_pml_tvar99", "Net PML, 99% TVaR aggregate", cat["net_pml_tvar99"],
         "pccap.frameworks.bscr.cat_metrics(inp)['tvar_99_aggregate']"),
        ("gross_pml_tvar99", "Gross PML, 99% TVaR aggregate", cat["gross_pml_tvar99"],
         "cat_metrics(inp, gross=True)['tvar_99_aggregate']"),
        ("aal", "Average annual loss, net", cat["aal"], "cat_metrics(inp)['aal']"),
    ]
    for _, _, key in x.cat_loss_cells:
        cats.append((key, f"Net annual aggregate loss, {key.split('_')[1]}-year return period", cat["metrics_net"][key],
                     f"cat_metrics(inp)['{key}']; size of the catastrophe stress"))
    for i, (key, label, v, note) in enumerate(dict((c[0], c) for c in cats).values()):
        rr = r + 1 + i
        _put(ws, rr, 1, label); _put(ws, rr, 2, key); _put(ws, rr, 3, v, "pasted", NUM)
        _put(ws, rr, 5, "Monte Carlo event set (200,000 years, seeded); pasted from " + note)
        x.s[key] = _ref(ws, rr, 3)
    n_cat = len(dict((c[0], c) for c in cats))
    rr = r + 1 + n_cat
    _put(ws, rr, 1, "Property catastrophe premium (from the line mapping)"); _put(ws, rr, 2, "property_cat_premium")
    x.propcat_premium_cell = (rr, 3)        # formula written by the BSCR sheet
    _put(ws, rr, 5, "formula: effective premium mapped to the property_catastrophe line")
    stress_ws = ws.parent["Stress"]
    for sr, sc, key in x.cat_loss_cells:
        _put(stress_ws, sr, sc, f"={x.s[key]}", "formula", NUM)
    r = rr + 2

    # books
    books = list(BOOKS)
    _row(ws, r, 1, ["Net premium and best-estimate reserves by book", "key", "net premium written (base)",
                    "best-estimate net reserves (base)", "net premium (effective)", "reserves (effective)"], "head")
    b0 = r + 1
    for i, b in enumerate(books):
        rr = b0 + i
        _put(ws, rr, 1, b.replace("_", " ")); _put(ws, rr, 2, b)
        _put(ws, rr, 3, inp.premium_by_book.get(b, 0.0), "input", NUM)
        _put(ws, rr, 4, inp.reserve_by_book.get(b, 0.0), "input", NUM)
        _put(ws, rr, 5, f"=C{rr}", "formula", NUM)
        _put(ws, rr, 6, f"=(D{rr}+IF(B{rr}={x.cat_book},{act['cat']},0))*(1-{x.s['liability_duration']}*{act['rate']}"
                        f"/10000)*(1+{act['res']})", "formula", NUM)
    b1 = b0 + len(books) - 1
    _put(ws, b1 + 1, 1, "total", "head")
    for c in (3, 4, 5, 6):
        _put(ws, b1 + 1, c, f"=SUM({L(c)}{b0}:{L(c)}{b1})", "formula", NUM)
    x.prem_base_total, x.res_base_total = _ref(ws, b1 + 1, 3), _ref(ws, b1 + 1, 4)
    x.res_eff_total = _ref(ws, b1 + 1, 6)
    x.prem_eff, x.res_eff = _rng(ws, b0, 5, b1, 5), _rng(ws, b0, 6, b1, 6)
    r = b1 + 3

    # mapping
    lines = d.params["correlation_matrices"]["premium_risk_lines_of_business"]["value"]["labels"]
    unknown = {k for m in inp.line_mapping.values() for k in m} - set(lines)
    if unknown:
        raise KeyError(f"lines not in the BSCR line list: {sorted(unknown)}")
    _put(ws, r, 1, "Book to BSCR statutory line mapping (weights; each row sums to 1)", "head")
    _put(ws, r + 1, 1, "book", "head"); _put(ws, r + 1, 2, "key", "head")
    for j, ln in enumerate(lines):
        _put(ws, r + 1, 3 + j, ln, "head")
    _put(ws, r + 1, 3 + len(lines), "row sum", "head")
    m0 = r + 2
    for i, b in enumerate(books):
        rr = m0 + i
        _put(ws, rr, 1, b.replace("_", " ")); _put(ws, rr, 2, b)
        for j, ln in enumerate(lines):
            _put(ws, rr, 3 + j, float(inp.line_mapping.get(b, {}).get(ln, 0.0)), "input", "0.00")
        _put(ws, rr, 3 + len(lines), f"=SUM(C{rr}:{L(2 + len(lines))}{rr})", "formula", "0.00")
    m1 = m0 + len(books) - 1
    x.lines = lines
    x.map_col = {ln: _rng(ws, m0, 3 + j, m1, 3 + j) for j, ln in enumerate(lines)}
    x.map_sums = _rng(ws, m0, 3 + len(lines), m1, 3 + len(lines))
    r = m1 + 2

    # bonds
    _row(ws, r, 1, ["Bonds by BSCR rating (market value)", "BSCR rating"] + [f"{c} (base)" for c in BOND_CLASSES]
         + [f"{c} (effective)" for c in BOND_CLASSES], "head")
    q0 = r + 1
    known = {(c, int(k)) for c, b in inp.bonds.items() for k in b}
    if {c for c, _ in known} - set(BOND_CLASSES) or {k for _, k in known} - set(RATINGS):
        raise KeyError("bond class or rating outside the workbook layout")
    for i, rating in enumerate(RATINGS):
        rr = q0 + i
        _put(ws, rr, 1, f"rating {rating}"); _put(ws, rr, 2, rating)
        for j, cls in enumerate(BOND_CLASSES):
            _put(ws, rr, 3 + j, float(inp.bonds.get(cls, {}).get(rating, 0.0)), "input", NUM)
            _put(ws, rr, 6 + j, f"={L(3 + j)}{rr}*(1-{x.s['asset_duration']}*{act['rate']}/10000)"
                                f"*(1-IF($B{rr}=0,0,{x.s['asset_duration']}*{act['spread']}/10000))", "formula", NUM)
    q1 = q0 + len(RATINGS) - 1
    _put(ws, q1 + 1, 1, "total", "head")
    for c in range(3, 9):
        _put(ws, q1 + 1, c, f"=SUM({L(c)}{q0}:{L(c)}{q1})", "formula", NUM)
    x.bonds_eff = _rng(ws, q0, 6, q1, 8)
    x.bonds_base_total = f"SUM({_rng(ws, q1 + 1, 3, q1 + 1, 5)})"
    x.bonds_eff_total = f"SUM({_rng(ws, q1 + 1, 6, q1 + 1, 8)})"
    x.structured_rating0 = _rng(ws, q0, 4, q0, 5)
    _put(ws, q1 + 2, 1, "Rating 0 (sovereign) exists for corporate_and_sovereign only; the factor table has no rating 0 "
                        "for RMBS or CMBS/ABS, so leave those two cells at zero (see the checks on the BSCR sheet). "
                        "The spread shock is not applied to rating 0.", "note")
    r = q1 + 4

    # equities
    shocks = d.params["equity_risk"]["shocks_by_class"]["value"]
    classes = [(cls, t) for t in ("type1", "type2", "type3", "type4") for cls in shocks[t]]
    unknown = set(inp.equities) - {c for c, _ in classes}
    if unknown:
        raise KeyError(f"equity classes not in the BSCR shock table: {sorted(unknown)}")
    _row(ws, r, 1, ["Equities and other investments by BSCR class", "key", "market value (base)",
                    "market value (effective)", "BSCR equity type"], "head")
    e0 = r + 1
    for i, (cls, t) in enumerate(classes):
        rr = e0 + i
        _put(ws, rr, 1, cls.replace("_", " ")); _put(ws, rr, 2, cls)
        _put(ws, rr, 3, float(inp.equities.get(cls, 0.0)), "input", NUM)
        _put(ws, rr, 4, f"=C{rr}*(1-{act['eq']})", "formula", NUM); _put(ws, rr, 5, t)
    e1 = e0 + len(classes) - 1
    _put(ws, e1 + 1, 1, "total", "head")
    _put(ws, e1 + 1, 3, f"=SUM(C{e0}:C{e1})", "formula", NUM); _put(ws, e1 + 1, 4, f"=SUM(D{e0}:D{e1})", "formula", NUM)
    x.eq_classes, x.eq_eff_rows = classes, [(e0 + i, 4) for i in range(len(classes))]
    x.eq_base_total, x.eq_eff_total = _ref(ws, e1 + 1, 3), _ref(ws, e1 + 1, 4)
    r = e1 + 3

    # reinsurance recoverables
    if {int(k) for k in inp.reinsurance_net} - set(RATINGS):
        raise KeyError("reinsurer rating outside the workbook layout")
    _row(ws, r, 1, ["Reinsurance recoverables net of collateral, by BSCR rating", "BSCR rating", "amount"], "head")
    n0 = r + 1
    for i, rating in enumerate(RATINGS):
        _put(ws, n0 + i, 1, f"rating {rating}"); _put(ws, n0 + i, 2, rating)
        _put(ws, n0 + i, 3, float(inp.reinsurance_net.get(rating, 0.0)), "input", NUM)
    x.reins = _rng(ws, n0, 3, n0 + len(RATINGS) - 1, 3)

    # effective available capital
    hit = (f"(({x.res_eff_total}-{x.res_base_total})+({x.bonds_base_total}-{x.bonds_eff_total})"
           f"+({x.eq_base_total}-{x.eq_eff_total}))")
    _put(ws, avail_row, 4, f"={x.s['available_capital']}-(1-{x.s['tax_rate']})*{hit}-{act['div']}", "formula", NUM)
    _put(ws, avail_row, 5, "effective = base - (1 - tax) x (increase in reserves + fall in bonds + fall in equities) "
                           "- dividend")
    x.avail_eff = _ref(ws, avail_row, 4)
    x.names.add("AVAILABLE_BASE", x.s["available_capital"])
    _widths(ws, {1: 52, 2: 30, 3: 18, 4: 18, 5: 18, 6: 18, 7: 18, 8: 18})
    ws.freeze_panes = "C5"


# ---- Assumptions ----------------------------------------------------------------
def _assumptions(ws) -> None:
    _put(ws, 1, 1, "Assumption register", "title")
    _put(ws, 2, 1, "Everything the model needs that the reference company does not disclose. Reference copy of "
                   "config/assumptions*.yaml as read when the workbook was generated; the numbers that drive the BSCR "
                   "formulas are on Inputs.", "note")
    _row(ws, 4, 1, ["file", "key", "value", "rationale"], "head")
    rows = []

    def walk(node, path, fname):
        if isinstance(node, dict) and "value" in node:
            v = node["value"]
            rows.append((fname, ".".join(path), v if isinstance(v, (int, float, str, bool)) else json.dumps(v),
                         " ".join(str(node.get("rationale", "")).split())))
        elif isinstance(node, dict):
            for k, v in node.items():
                walk(v, path + [str(k)], fname)

    for f in sorted(CONFIG.glob("assumptions*.yaml")):
        walk(load_yaml(f.name), [], f.name)
    for i, (fname, key, v, why) in enumerate(rows, start=5):
        _put(ws, i, 1, fname); _put(ws, i, 2, key)
        _put(ws, i, 3, v if not isinstance(v, bool) else str(v), "pasted").alignment = Alignment(wrap_text=True)
        _put(ws, i, 4, why).alignment = Alignment(wrap_text=True, vertical="top")
    _widths(ws, {1: 28, 2: 55, 3: 50, 4: 110})
    ws.freeze_panes = "A5"


# ---- Factors --------------------------------------------------------------------
def _matrix(ws, r: int, title: str, node: dict, x, param_a: str | None = None) -> tuple[str, int]:
    labels, m = node["value"]["labels"], node["value"]["matrix"]
    _put(ws, r, 1, title, "head"); _put(ws, r, 2, "status: " + str(node.get("status", "")))
    _put(ws, r, 3, "source: " + str(node.get("source", "")))
    for j, lab in enumerate(labels):
        _put(ws, r + 1, 2 + j, lab, "head")
    for i, lab in enumerate(labels):
        _put(ws, r + 2 + i, 1, lab, "head")
        for j in range(len(labels)):
            v = m[i][j]
            if isinstance(v, str):
                if param_a is None:
                    raise ValueError(f"symbolic entry {v!r} in {title}")
                _put(ws, r + 2 + i, 2 + j, f"={param_a}", "formula", "0.000")
            else:
                _put(ws, r + 2 + i, 2 + j, float(v), "input", "0.000")
    n = len(labels)
    return _rng(ws, r + 2, 2, r + 1 + n, 1 + n), r + n + 3


def _factors(ws, d, x) -> None:
    p = d.params
    _put(ws, 1, 1, "BSCR factors and correlation matrices", "title")
    _put(ws, 2, 1, "Copied from config/frameworks/bscr.yaml with the source and status recorded there. Blue cells feed "
                   "the BSCR sheet.", "note")
    x.f = {}
    # scalars
    r = 4
    _row(ws, r, 1, ["Scalar parameters", "value", "status", "source"], "head")
    scalars = [
        ("cat_loss_ratio", "Industry catastrophe loss ratio", ("premium_risk", "industry_catastrophe_loss_ratio")),
        ("cash_div_max", "Cash diversification adjustment, maximum",
         ("fixed_income_risk", "cash_diversification_adjustment_max")),
        ("ir_shock", "Interest rate option 1 shock", ("interest_rate_liquidity_risk", "option_1_shock")),
        ("fx_shock", "Currency default shock", ("currency_risk", "default_shock")),
        ("reins_div_max", "Reinsurance diversification adjustment, maximum",
         ("credit_risk", "reinsurance_diversification_adjustment_max")),
        ("cat_credit_factor", "Credit risk factor on catastrophe recoverables (CR_PML)",
         ("catastrophe_risk", "natural_catastrophe", "reinsurance_credit_risk_factor")),
        ("cat_collateral_share", "Share of collateral recognised in CR_PML",
         ("catastrophe_risk", "natural_catastrophe", "collateral_recognition_share")),
        ("tcl_multiple", "Target capital level, multiple of ECR",
         ("capital_requirements", "target_capital_level_multiple_of_ecr")),
    ]
    for i, (key, label, path) in enumerate(scalars):
        node = _leaf(p, *path)
        rr = r + 1 + i
        _put(ws, rr, 1, label); _put(ws, rr, 2, float(node["value"]), "input", FAC)
        _put(ws, rr, 3, node.get("status", "")); _put(ws, rr, 4, node.get("source", ""))
        x.f[key] = _ref(ws, rr, 2)
    rr = r + 1 + len(scalars)
    node = p["correlation_matrices"]["market_risk_parameter_a"]
    _put(ws, rr, 1, "Market correlation parameter A (interest rate vs fixed income and equity)")
    _put(ws, rr, 2, float(node["value"]["otherwise"]), "input", FAC); _put(ws, rr, 3, node.get("status", ""))
    _put(ws, rr, 4, str(node.get("source", "")) + "; 'otherwise' case (option 1 interest rate charge)")
    x.f["param_a"] = _ref(ws, rr, 2)
    for key, label in (("due", "in_course_of_collection"), ("deferred", "deferred_not_yet_due")):
        rr += 1
        node = p["credit_risk"]["capital_factors_receivables"]
        _put(ws, rr, 1, f"Receivables capital factor: {label}"); _put(ws, rr, 2, float(node["value"][label]), "input", FAC)
        _put(ws, rr, 3, node.get("status", "")); _put(ws, rr, 4, node.get("source", ""))
        x.f[f"recv_{key}"] = _ref(ws, rr, 2)
    r = rr + 2

    # line factors
    pn, rn = p["premium_risk"]["capital_factor_base_exposure_by_line"], p["reserve_risk"]["capital_factor_by_line"]
    _row(ws, r, 1, ["Capital factors by statutory line", "premium risk factor (base exposure)", "reserve risk factor"],
         "head")
    _put(ws, r, 4, f"premium: {pn.get('status')}; {pn.get('source')}  |  reserve: {rn.get('status')}; {rn.get('source')}")
    l0 = r + 1
    for i, ln in enumerate(x.lines):
        _put(ws, l0 + i, 1, ln); _put(ws, l0 + i, 2, float(pn["value"][ln]), "input", FAC)
        _put(ws, l0 + i, 3, float(rn["value"][ln]), "input", FAC)
    x.f["prem_factor_rows"] = [(l0 + i, 2) for i in range(len(x.lines))]
    x.f["res_factor_rows"] = [(l0 + i, 3) for i in range(len(x.lines))]
    r = l0 + len(x.lines) + 1

    # fixed income factors
    fi = p["fixed_income_risk"]["capital_factors_by_class_and_rating"]
    fi_names = {"corporate_and_sovereign": "corporate_and_sovereign_bonds", "rmbs": "residential_mortgage_backed_securities",
                "cmbs_abs": "cmbs_and_asset_backed_securities"}
    _row(ws, r, 1, ["Fixed income capital factors", "BSCR rating"] + BOND_CLASSES + ["cash_and_cash_equivalents"], "head")
    _put(ws, r, 7, f"{fi.get('status')}; {fi.get('source')}")
    g0 = r + 1
    for i, rating in enumerate(RATINGS):
        _put(ws, g0 + i, 1, f"rating {rating}"); _put(ws, g0 + i, 2, rating)
        for j, cls in enumerate(BOND_CLASSES):
            _put(ws, g0 + i, 3 + j, _by_rating(fi["value"][fi_names[cls]], rating), "input", FAC)
        _put(ws, g0 + i, 6, _by_rating(fi["value"]["cash_and_cash_equivalents"], rating), "input", FAC)
    g1 = g0 + len(RATINGS) - 1
    x.f["fi"], x.f["cash"] = _rng(ws, g0, 3, g1, 5), _rng(ws, g0, 6, g1, 6)
    _put(ws, g1 + 1, 1, "RMBS and CMBS/ABS have no rating 0 in the rules; 0.0000 is a placeholder, not a factor.", "note")
    r = g1 + 3

    # reinsurance factors
    rf = p["credit_risk"]["capital_factors_reinsurance_by_bscr_rating"]
    _row(ws, r, 1, ["Reinsurance recoverable capital factors", "BSCR rating", "factor"], "head")
    _put(ws, r, 4, f"{rf.get('status')}; {rf.get('source')}")
    h0 = r + 1
    for i, rating in enumerate(RATINGS):
        _put(ws, h0 + i, 1, f"rating {rating}"); _put(ws, h0 + i, 2, rating)
        _put(ws, h0 + i, 3, _by_rating(rf["value"], rating), "input", FAC)
    x.f["reins"] = _rng(ws, h0, 3, h0 + len(RATINGS) - 1, 3)
    r = h0 + len(RATINGS) + 1

    # equity shocks
    eq = p["equity_risk"]["shocks_by_class"]
    _row(ws, r, 1, ["Equity shocks by class", "BSCR equity type", "shock"], "head")
    _put(ws, r, 4, f"{eq.get('status')}; {eq.get('source')}")
    k0 = r + 1
    for i, (cls, t) in enumerate(x.eq_classes):
        _put(ws, k0 + i, 1, cls); _put(ws, k0 + i, 2, t); _put(ws, k0 + i, 3, float(eq["value"][t][cls]), "input", FAC)
    x.f["eq_shock_rows"] = [(k0 + i, 3) for i in range(len(x.eq_classes))]
    r = k0 + len(x.eq_classes) + 1

    # correlation matrices
    cm = p["correlation_matrices"]
    x.corr, x.corr_labels = {}, {}
    for key, title in [("basic_bscr", "Basic BSCR correlation (Table A)"),
                       ("market_risk", "Market risk correlation (Table B)"),
                       ("p_and_c_risk", "P&C risk correlation (Table C)"),
                       ("equity_risk", "Equity risk correlation (Table 2A)"),
                       ("premium_risk_lines_of_business", "Premium risk: statutory lines of business"),
                       ("reserve_risk_lines_of_business", "Reserve risk: statutory lines of business")]:
        x.corr[key], r = _matrix(ws, r, title, cm[key], x, param_a=x.f["param_a"])
        x.corr_labels[key] = cm[key]["value"]["labels"]
    if x.corr_labels["reserve_risk_lines_of_business"] != x.lines:
        raise ValueError("premium and reserve line lists differ")
    _widths(ws, {1: 50, 2: 16, 3: 16, 4: 16, 5: 16, 6: 16})


# ---- BSCR -----------------------------------------------------------------------
def _bscr(ws, d, x) -> None:
    res, det = d.bscr, d.bscr.detail
    inputs_ws, f, s = ws.parent["Inputs"], x.f, x.s
    fws = ws.parent["Factors"]
    _put(ws, 1, 1, "Bermuda BSCR / ECR - live calculation", "title")
    _put(ws, 2, 1, "Every number in columns C-E is a formula on Inputs (effective values) and Factors. Columns G-I compare "
                   "with the Python result for the base scenario and the inputs as generated.", "note")
    _put(ws, 3, 1, "Scenario"); _put(ws, 3, 3, f"={x.scenario_cell}", "formula")
    checks = []              # (row, python value) for the comparison block

    def out(r, label, formula, name=None, py=None, fmt=NUM, key=""):
        _put(ws, r, 1, label); _put(ws, r, 2, key)
        _put(ws, r, 5, "=" + formula, "formula", fmt)
        if name:
            x.names.add(name, _ref(ws, r, 5))
        if py is not None:
            checks.append((r, float(py), fmt))
        return _ref(ws, r, 5)

    def line_block(r, title, exposure_rng, factor_rows, corr_key, by_line):
        _row(ws, r, 1, [title, "line", "exposure", "factor", "charge"], "head")
        r0 = r + 1
        for i, ln in enumerate(x.lines):
            rr = r0 + i
            _put(ws, rr, 1, ln.replace("_", " ")); _put(ws, rr, 2, ln)
            _put(ws, rr, 3, f"=SUMPRODUCT({exposure_rng},{x.map_col[ln]})", "formula", NUM)
            _put(ws, rr, 4, f"={_ref(fws, *factor_rows[i])}", "formula", FAC)
            _put(ws, rr, 5, f"=C{rr}*D{rr}", "formula", NUM)
            checks.append((rr, float(by_line[ln]), NUM))
        r1 = r0 + len(x.lines) - 1
        return r0, r1, _agg(_rng(ws, r0, 5, r1, 5), x.corr[corr_key])

    # 1. premium risk
    r0, r1, agg = line_block(5, "1. Premium risk", x.prem_eff, f["prem_factor_rows"], "premium_risk_lines_of_business",
                             det["premium"]["by_line"])
    r = r1 + 1
    prem_agg = out(r, "Premium risk before the catastrophe adjustment: sqrt(c' R c)", agg, "BSCR_PREMIUM_BEFORE_CAT",
                   det["premium"]["before_cat_adjustment"])
    pc_row = r0 + x.lines.index("property_catastrophe")
    propcat = _ref(ws, pc_row, 3)
    base = out(r + 1, "Premium exposure excluding property catastrophe",
               f'SUMIF({_rng(ws, r0, 2, r1, 2)},"<>property_catastrophe",{_rng(ws, r0, 3, r1, 3)})')
    avg = out(r + 2, "Average premium capital factor (avgpremcap)", f"IF({base}>0,{prem_agg}/{base},0)", fmt=FAC)
    aal_non = out(r + 3, "AAL outside property catastrophe lines", f"{s['aal']}*{s['non_propcat_share_of_aal']}",
                  py=det["catastrophe"]["aal_non_propcat"])
    adj = out(r + 4, "Catastrophe adjustment to premium risk", f"-MIN({avg}*{aal_non}/{f['cat_loss_ratio']},{prem_agg})",
              py=det["premium"]["cat_adjustment"])
    premium = out(r + 5, "Premium risk charge", f"{prem_agg}+{adj}", "BSCR_PREMIUM", res.by_module["premium"],
                  key="premium")
    _put(inputs_ws, *x.propcat_premium_cell, f"={propcat}", "formula", NUM)

    # 2. reserve risk
    r0, r1, agg = line_block(r + 7, "2. Reserve risk", x.res_eff, f["res_factor_rows"], "reserve_risk_lines_of_business",
                             det["reserve"]["by_line"])
    r = r1 + 1
    reserve = out(r, "Reserve risk charge: sqrt(c' R c)", agg, "BSCR_RESERVE", res.by_module["reserve"], key="reserve")

    # 3. catastrophe
    r += 2
    _row(ws, r, 1, ["3. Catastrophe risk", "", "", "", "amount"], "head")
    cat = det["catastrophe"]
    net_pml = out(r + 1, "Net PML, 99% TVaR (pasted value on Inputs)", s["net_pml_tvar99"])
    gross_pml = out(r + 2, "Gross PML, 99% TVaR (pasted value on Inputs)", s["gross_pml_tvar99"])
    ncp = out(r + 3, "Net catastrophe premium = property catastrophe premium + AAL outside / loss ratio",
              f"{propcat}+{aal_non}/{f['cat_loss_ratio']}", py=cat["net_cat_premium"])
    crpml = out(r + 4, "Credit risk on catastrophe recoverables (CR_PML)",
                f"MAX({gross_pml}-{net_pml}-{f['cat_collateral_share']}*{s['collateral_for_cat_recoverables']},0)"
                f"*{f['cat_credit_factor']}", py=cat["credit_on_pml"])
    natcat = out(r + 5, "Natural catastrophe charge = max(Net PML - net cat premium + CR_PML, 0)",
                 f"MAX({net_pml}-{ncp}+{crpml},0)", "BSCR_NATCAT", cat["natural"])
    mm = out(r + 6, "Man-made catastrophe charge (input)", s["man_made_cat"])
    catastrophe = out(r + 7, "Catastrophe risk charge = sqrt(natural^2 + man-made^2)", f"SQRT({natcat}^2+{mm}^2)",
                      "BSCR_CATASTROPHE", res.by_module["catastrophe"], key="catastrophe")

    # 4. market risk
    r += 9
    mk = det["market"]
    _row(ws, r, 1, ["4. Market risk", "", "", "", "amount"], "head")
    bonds = out(r + 1, "Bonds: sum of market value x factor by class and rating", f"SUMPRODUCT({x.bonds_eff},{f['fi']})")
    cash_f = out(r + 2, "Cash capital factor for the cash rating", f"INDEX({f['cash']},{s['cash_rating']}+1)", fmt=FAC)
    cash_d = out(r + 3, "Cash diversification adjustment", f"1-{f['cash_div_max']}*(1-{s['cash_largest_share']})", fmt=FAC)
    cash = out(r + 4, "Cash charge", f"{s['cash']}*{cash_f}*{cash_d}")
    out(r + 5, "Fixed income risk charge", f"{bonds}+{cash}", "BSCR_FIXED_INCOME", res.by_module["fixed_income"],
        key="fixed_income")
    fixed = _ref(ws, r + 5, 5)
    r += 7
    _row(ws, r, 1, ["Equity risk by class", "type", "market value (effective)", "shock", "charge"], "head")
    q0 = r + 1
    for i, (cls, t) in enumerate(x.eq_classes):
        rr = q0 + i
        _put(ws, rr, 1, cls.replace("_", " ")); _put(ws, rr, 2, t)
        _put(ws, rr, 3, f"={_ref(inputs_ws, *x.eq_eff_rows[i])}", "formula", NUM)
        _put(ws, rr, 4, f"={_ref(fws, *f['eq_shock_rows'][i])}", "formula", FAC)
        _put(ws, rr, 5, f"=C{rr}*D{rr}", "formula", NUM)
    q1 = q0 + len(x.eq_classes) - 1
    r = q1 + 1
    t0 = r
    for i, t in enumerate(x.corr_labels["equity_risk"]):
        out(r + i, f"Equity {t} charge", f'SUMIF({_rng(ws, q0, 2, q1, 2)},"{t}",{_rng(ws, q0, 5, q1, 5)})', key=t)
    r += len(x.corr_labels["equity_risk"])
    equity = out(r, "Equity risk charge: sqrt(c' R c)", _agg(_rng(ws, t0, 5, r - 1, 5), x.corr["equity_risk"]),
                 "BSCR_EQUITY", res.by_module["equity"], key="equity")
    gap = out(r + 1, "Duration gap = max(1, |asset - liability duration|)",
              f"MAX(1,ABS({s['asset_duration']}-{s['liability_duration']}))", fmt="0.00")
    interest = out(r + 2, "Interest rate risk charge = bonds x gap x shock (option 1)",
                   f"{x.bonds_eff_total}*{gap}*{f['ir_shock']}", "BSCR_INTEREST_RATE", res.by_module["interest_rate"],
                   key="interest")
    currency = out(r + 3, "Currency risk charge = shock x non-USD liabilities x proxy BSCR factor",
                   f"{f['fx_shock']}*{s['non_usd_liabilities']}*{s['prior_ecr_over_liabilities']}", "BSCR_CURRENCY",
                   res.by_module["currency"], key="currency")
    conc = out(r + 4, "Concentration risk charge (input)", s["concentration"], "BSCR_CONCENTRATION",
               res.by_module["concentration"], key="concentration")
    r += 6
    _row(ws, r, 1, ["Market risk vector (order of the correlation matrix)", "", "", "", "charge"], "head")
    vec = {"fixed_income": fixed, "equity": equity, "interest": interest, "currency": currency, "concentration": conc}
    labels = x.corr_labels["market_risk"]
    for i, k in enumerate(labels):
        out(r + 1 + i, k.replace("_", " "), vec[k], key=k)
    v0, v1 = r + 1, r + len(labels)
    market = out(v1 + 1, "Market risk charge: sqrt(c' R c)", _agg(_rng(ws, v0, 5, v1, 5), x.corr["market_risk"]),
                 "BSCR_MARKET", mk["charge"], key="market")

    # 5. credit risk
    r = v1 + 3
    cr = det["credit"]
    _row(ws, r, 1, ["5. Credit risk", "", "", "", "amount"], "head")
    recv = out(r + 1, "Receivables charge", f"{s['receivables_due']}*{f['recv_due']}+{s['receivables_deferred']}"
                                            f"*{f['recv_deferred']}", py=cr["receivables"])
    rein = out(r + 2, "Reinsurance recoverables charge before diversification", f"SUMPRODUCT({x.reins},{f['reins']})",
               py=cr["reinsurance_before_diversification"])
    rdiv = out(r + 3, "Reinsurance diversification adjustment", f"1-{f['reins_div_max']}*(1-{s['largest_reinsurer_share']})",
               fmt=FAC)
    credit = out(r + 4, "Credit risk charge", f"{recv}+{rein}*{rdiv}", "BSCR_CREDIT", res.by_module["credit"], key="credit")

    # 6. aggregation
    r += 6
    _row(ws, r, 1, ["6. Aggregation", "", "", "", "amount"], "head")
    vec = {"premium": premium, "reserve": reserve, "catastrophe": catastrophe}
    labels = x.corr_labels["p_and_c_risk"]
    for i, k in enumerate(labels):
        out(r + 1 + i, f"P&C vector: {k}", vec[k], key=k)
    v0, v1 = r + 1, r + len(labels)
    pc = out(v1 + 1, "P&C risk charge: sqrt(c' R c)", _agg(_rng(ws, v0, 5, v1, 5), x.corr["p_and_c_risk"]),
             "BSCR_P_AND_C", det["p_and_c"], key="p_and_c")
    r = v1 + 2
    vec = {"market": market, "credit": credit, "p_and_c": pc}
    labels = x.corr_labels["basic_bscr"]
    for i, k in enumerate(labels):
        out(r + 1 + i, f"Basic BSCR vector: {k}", vec[k], key=k)
    v0, v1 = r + 1, r + len(labels)
    basic = out(v1 + 1, "Basic BSCR: sqrt(c' R c)", _agg(_rng(ws, v0, 5, v1, 5), x.corr["basic_bscr"]), "BSCR_BASIC",
                det["basic_bscr"])
    r = v1 + 2
    op = out(r, "Operational risk charge = % x Basic BSCR", f"{s['operational_pct']}*{basic}", "BSCR_OPERATIONAL",
             res.by_module["operational"], key="operational")
    total = out(r + 1, "BSCR = Basic BSCR + operational (LAC DT taken as zero)", f"{basic}+{op}", "BSCR_BSCR", det["bscr"])
    msm = out(r + 2, "MSM (input)", s["msm"])
    ecr = out(r + 3, "ECR = max(MSM, BSCR)", f"MAX({msm},{total})", "BSCR_ECR", res.required)
    avail = out(r + 4, "Available statutory economic capital (effective)", x.avail_eff, "BSCR_AVAILABLE", res.available)
    out(r + 5, "ECR ratio = available / ECR", f"{avail}/{ecr}", "BSCR_RATIO", res.ratio, fmt=RATIO)
    out(r + 6, "Target capital level = multiple x ECR", f"{f['tcl_multiple']}*{ecr}", "BSCR_TCL",
        det["target_capital_level"])
    standalone = "+".join(x.names.refs[f"BSCR_{m.upper()}"] for m in BSCR_MODULES)
    sa = out(r + 7, "Sum of stand-alone charges", standalone, "BSCR_STANDALONE", res.undiversified)
    out(r + 8, "Diversification = BSCR - sum of stand-alone charges", f"{total}-{sa}", "BSCR_DIVERSIFICATION",
        det["diversification"])
    x.bscr = {"ecr": ecr, "avail": avail, "ratio": _ref(ws, r + 5, 5), "bscr": total}

    # checks
    r += 10
    _row(ws, r, 1, ["Checks", "", "", "", "result"], "head")
    out(r + 1, "Mapping weights sum to 1 for every book", f'IF(SUMPRODUCT(ABS({x.map_sums}-1))<0.000001,"OK","CHECK")',
        fmt=None)
    out(r + 2, "No RMBS or CMBS/ABS entered at rating 0", f'IF(SUM({x.structured_rating0})=0,"OK","CHECK")', fmt=None)
    out(r + 3, "Scenario name is in the scenario table",
        f'IF(ISNUMBER(MATCH({x.scenario_cell},{x.scenario_list},0)),"OK","CHECK")', fmt=None)

    # comparison with Python
    _row(ws, 4, 7, ["Python value (base)", "Excel - Python", "status"], "head")
    for rr, py, fmt in checks:
        _put(ws, rr, 7, py, "pasted", fmt)
        _put(ws, rr, 8, f'=IF({x.scenario_cell}="base",E{rr}-G{rr},"n/a")', "formula", "0.0000000")
        _put(ws, rr, 9, f'=IF({x.scenario_cell}<>"base","scenario selected",IF(ABS(E{rr}-G{rr})<=0.000001*MAX(1,ABS(G{rr}))'
                        ',"OK","DIFFERS"))', "formula")
    _widths(ws, {1: 70, 2: 26, 3: 16, 4: 12, 5: 16, 6: 3, 7: 18, 8: 16, 9: 18})
    ws.freeze_panes = "C5"


# ---- NAIC RBC -------------------------------------------------------------------
def _naic(ws, d, x) -> None:
    r_, det, p = d.rbc, d.rbc.detail, d.rbc_params
    cov, al = p["covariance"], p["action_levels"]
    mult = al["multiples_of_authorized_control_level"]["value"]
    trend = al["trend_test"]["value"]
    _put(ws, 1, 1, "US P&C RBC - constructed US entity", "title")
    _put(ws, 2, 1, "Components are values pasted from pccap.frameworks.naic_rbc (the component build depends on many "
                   "entity assumptions). The covariance step, operational add-on, ACL, ratio and action level are live.",
         "note")
    _put(ws, 3, 1, f"Entity: {det['entity']} ({d.year}). Not the company's filing.", "note")
    _row(ws, 5, 1, ["Components (pasted from Python)", "key", "amount"], "head")
    comp = [
        ("r0", "R0 affiliated insurers and off-balance-sheet", r_.by_module["R0"]),
        ("r1", "R1 fixed income", r_.by_module["R1"]),
        ("r2", "R2 equity", r_.by_module["R2"]),
        ("other_credit", "Other credit RBC (PR031 line 51)", det["credit"]["other"]),
        ("reins", "Reinsurance recoverable RBC", det["credit"]["reinsurance"]),
        ("health_credit", "Health credit RBC", det["credit"]["health"]),
        ("reserve", "Reserve RBC (PR017, line 57)", det["reserve"]["charge"]),
        ("r4_other", "Growth and A&H reserve charges (lines 58-59)",
         det["growth"]["reserves"] + det["health"]["claim_reserves"]),
        ("r5", "R5 premium risk incl. growth and A&H premium", r_.by_module["R5"]),
        ("rcat", "Rcat catastrophe", r_.by_module["Rcat"]),
        ("life_c4a", "C-4a of US life subsidiaries", d.rbc_entity.life_subsidiary_c4a),
        ("tac", "Total adjusted capital", r_.available),
        ("combined_ratio", "Combined ratio (trend test)", d.rbc_entity.combined_ratio),
    ]
    c = {}
    for i, (key, label, v) in enumerate(comp):
        _put(ws, 6 + i, 1, label); _put(ws, 6 + i, 2, key)
        _put(ws, 6 + i, 3, v, "pasted", RATIO if key == "combined_ratio" else NUM)
        c[key] = f"$C${6 + i}"
    r = 6 + len(comp) + 1
    _row(ws, r, 1, ["Parameters (config/frameworks/naic_rbc_pc.yaml)", "key", "value", "status / source"], "head")
    pars = [("half", "Share of reinsurance RBC kept in R3", cov["reinsurance_half_credit_share"]),
            ("opf", "Basic operational risk factor", cov["operational_risk_factor"]),
            ("aclf", "Authorized control level factor", cov["authorized_control_level_factor"])]
    for i, (key, label, node) in enumerate(pars):
        _put(ws, r + 1 + i, 1, label); _put(ws, r + 1 + i, 2, key)
        _put(ws, r + 1 + i, 3, float(node["value"]), "input", FAC)
        _put(ws, r + 1 + i, 4, f"{node.get('status')}; {node.get('source')}")
        c[key] = f"$C${r + 1 + i}"
    rr = r + 1 + len(pars)
    levels = [("mcl", "mandatory_control_level"), ("acl", "authorized_control_level"),
              ("ral", "regulatory_action_level"), ("cal", "company_action_level")]
    for key, name in levels:
        _put(ws, rr, 1, f"Multiple of ACL: {name}"); _put(ws, rr, 2, key); _put(ws, rr, 3, float(mult[name]), "input", FAC)
        _put(ws, rr, 4, f"{al['multiples_of_authorized_control_level'].get('status')}")
        c["m_" + key] = f"$C${rr}"
        rr += 1
    for key, name in [("t_lo", "ratio_lower"), ("t_hi", "ratio_upper"), ("t_cr", "combined_ratio_above")]:
        _put(ws, rr, 1, f"Trend test: {name}"); _put(ws, rr, 2, key); _put(ws, rr, 3, float(trend[name]), "input", FAC)
        _put(ws, rr, 4, f"{al['trend_test'].get('status')}")
        c[key] = f"$C${rr}"
        rr += 1
    r = rr + 1
    _row(ws, r, 1, ["Covariance calculation (live)", "", "amount", "Python value", "Excel - Python"], "head")
    rows = [
        ("half", "Half of reinsurance RBC (line 52)", f"{c['half']}*{c['reins']}", None),
        ("to_r4", "Other half moves to R4? (reserve RBC > other credit + half)",
         f"IF({c['reserve']}>{c['other_credit']}+{{half}},1,0)", float(det["reinsurance_half_moved_to_r4"])),
        ("R0", "R0", c["r0"], r_.by_module["R0"]),
        ("R1", "R1", c["r1"], r_.by_module["R1"]),
        ("R2", "R2", c["r2"], r_.by_module["R2"]),
        ("R3", "R3 credit", f"{c['other_credit']}+{{half}}+IF({{to_r4}}=1,0,{c['reins']}-{{half}})+{c['health_credit']}",
         r_.by_module["R3"]),
        ("R4", "R4 reserves", f"IF({{to_r4}}=1,{c['reins']}-{{half}},0)+{c['reserve']}+{c['r4_other']}", r_.by_module["R4"]),
        ("R5", "R5 premium", c["r5"], r_.by_module["R5"]),
        ("Rcat", "Rcat", c["rcat"], r_.by_module["Rcat"]),
        ("before_op", "Total before operational = R0 + sqrt(R1^2 + R2^2 + R3^2 + R4^2 + R5^2 + Rcat^2)",
         "{R0}+SQRT({R1}^2+{R2}^2+{R3}^2+{R4}^2+{R5}^2+{Rcat}^2)", det["total_before_operational"]),
        ("op", "Basic operational risk = max(factor x total - C-4a, 0)", f"MAX({c['opf']}*{{before_op}}-{c['life_c4a']},0)",
         r_.by_module["operational"]),
        ("total", "Total RBC after covariance", "{before_op}+{op}", det["total_rbc_after_covariance"]),
        ("ACL", "Authorized control level", f"{c['aclf']}*{{total}}", r_.required),
        ("ratio", "RBC ratio = TAC / ACL", f"{c['tac']}/{{ACL}}", r_.ratio),
    ]
    live = {}
    for i, (key, label, formula, py) in enumerate(rows):
        rr = r + 1 + i
        _put(ws, rr, 1, label); _put(ws, rr, 3, "=" + formula.format(**live), "formula", RATIO if key == "ratio" else NUM)
        live[key] = f"$C${rr}"
        if py is not None:
            _put(ws, rr, 4, py, "pasted", RATIO if key == "ratio" else NUM)
            _put(ws, rr, 5, f"=C{rr}-D{rr}", "formula", "0.0000000")
    rr = r + 1 + len(rows)
    tac, acl = c["tac"], live["ACL"]
    level = (f'=IF({acl}<=0,"None",IF({tac}<{c["m_mcl"]}*{acl},"Mandatory Control Level",'
             f'IF({tac}<{c["m_acl"]}*{acl},"Authorized Control Level",IF({tac}<{c["m_ral"]}*{acl},"Regulatory Action Level",'
             f'IF({tac}<{c["m_cal"]}*{acl},"Company Action Level",IF(AND({tac}/{acl}>={c["t_lo"]},{tac}/{acl}<={c["t_hi"]},'
             f'{c["combined_ratio"]}>{c["t_cr"]}),"Company Action Level (trend test)","None"))))))')
    _put(ws, rr, 1, "Action level (trend test included)"); _put(ws, rr, 3, level, "formula")
    _put(ws, rr, 4, det["action_level"], "pasted")
    _put(ws, rr, 5, f'=IF(C{rr}=D{rr},"OK","DIFFERS")', "formula")
    ws2 = ws.title
    for key, name in [("ACL", "RBC_ACL"), ("ratio", "RBC_RATIO"), ("total", "RBC_TOTAL"), ("R3", "RBC_R3"), ("R4", "RBC_R4"),
                      ("op", "RBC_OPERATIONAL")]:
        x.names.add(name, f"{ws2}!{live[key]}")
    x.names.add("RBC_ACTION_LEVEL", f"{ws2}!$C${rr}")
    x.rbc = {"acl": f"{ws2}!{live['ACL']}", "tac": f"{ws2}!{tac}", "ratio": f"{ws2}!{live['ratio']}",
             "total": f"{ws2}!{live['total']}"}
    _widths(ws, {1: 78, 2: 16, 3: 18, 4: 30, 5: 16})


# ---- Solvency II ----------------------------------------------------------------
def _sii_block(ws, r: int, title: str, res, corr_rng: str, labels: list[str], avail_formula: str | None, x, prefix: str):
    det = res.detail
    _row(ws, r, 1, [title, "key", "amount", "Python value", "Excel - Python"], "head")
    for i, k in enumerate(labels):
        _put(ws, r + 1 + i, 1, f"{k.replace('_', ' ')} (pasted)"); _put(ws, r + 1 + i, 2, k)
        _put(ws, r + 1 + i, 3, res.by_module[k], "pasted", NUM)
    v0, v1 = r + 1, r + len(labels)
    rr = v1 + 1
    items = [
        ("bscr", "Basic SCR: sqrt(c' R c) (live)", "=" + _agg(f"$C${v0}:$C${v1}", corr_rng), "formula", det["bscr"]),
        ("div", "Diversification = Basic SCR - sum of modules (live)", f"=C{rr}-SUM(C{v0}:C{v1})", "formula",
         det["diversification"]),
        ("op", "Operational risk (pasted)", res.by_module["operational"], "pasted", None),
        ("lac", "Loss-absorbing capacity of deferred taxes (pasted, negative reduces)", det["lac_dt"]["adjustment"],
         "pasted", None),
        ("scr", "SCR = Basic SCR + operational + LAC DT (live)", f"=C{rr}+C{rr + 2}+C{rr + 3}", "formula", res.required),
    ]
    for i, (key, label, v, kind, py) in enumerate(items):
        _put(ws, rr + i, 1, label); _put(ws, rr + i, 2, key); _put(ws, rr + i, 3, v, kind, NUM)
        if py is not None:
            _put(ws, rr + i, 4, py, "pasted", NUM); _put(ws, rr + i, 5, f"=C{rr + i}-D{rr + i}", "formula", "0.0000000")
    a = rr + len(items)
    _put(ws, a, 1, "Own funds / available capital"); _put(ws, a, 2, "available")
    if avail_formula:
        _put(ws, a, 3, "=" + avail_formula, "formula", NUM)
    else:
        _put(ws, a, 3, res.available, "pasted", NUM)
    _put(ws, a + 1, 1, "Ratio = available / SCR (live)"); _put(ws, a + 1, 2, "ratio")
    _put(ws, a + 1, 3, f"=C{a}/C{rr + 4}", "formula", RATIO)
    _put(ws, a + 1, 4, res.ratio, "pasted", RATIO); _put(ws, a + 1, 5, f"=C{a + 1}-D{a + 1}", "formula", "0.0000000")
    t = ws.title
    x.names.add(f"{prefix}_BSCR", f"{t}!$C${rr}"); x.names.add(f"{prefix}_SCR", f"{t}!$C${rr + 4}")
    x.names.add(f"{prefix}_RATIO", f"{t}!$C${a + 1}")
    cells = {"bscr": f"{t}!$C${rr}", "div": f"{t}!$C${rr + 1}", "scr": f"{t}!$C${rr + 4}", "avail": f"{t}!$C${a}",
             "ratio": f"{t}!$C${a + 1}"}
    return cells, a + 3


def _solvency2(ws, d, x) -> None:
    node = d.sii_params["scr"]["bscr_correlation"]
    labels = node["value"]["labels"]
    _put(ws, 1, 1, "Solvency II standard formula", "title")
    _put(ws, 2, 1, "Module charges are values pasted from pccap.frameworks.solvency2. The Basic SCR aggregation, the SCR "
                   "and the ratio are live. Operational risk and LAC DT are pasted.", "note")
    corr, r = _matrix(ws, 4, "Basic SCR correlation matrix", node, x)
    corr = corr.replace(f"{ws.title}!", "")
    x.sii, r = _sii_block(ws, r, f"A. Reference group viewed through Solvency II (hypothetical lens), {d.year}, USD m",
                          d.sii, corr, labels, x.s["available_capital"], x, "SII")
    _put(ws, r - 1, 1, "Available capital is the Bermuda statutory economic capital (base input); own-funds valuation "
                       "differences are not modelled.", "note")
    x.sint, r = _sii_block(ws, r + 1, "B. SiriusPoint International (solo), year-end 2025, SEK thousand", d.sint, corr,
                           labels, None, x, "SINT")
    _put(ws, r - 1, 1, "Model against the entity's SFCR by module: sheet Reconciliation.", "note")
    _widths(ws, {1: 72, 2: 22, 3: 18, 4: 18, 5: 16, 6: 12})


# ---- BCAR -----------------------------------------------------------------------
def _bcar(ws, d, x) -> None:
    res, det, p = d.bcar, d.bcar.detail, d.bcar_params
    levels = list(det["bcar"])
    share = p["formula"]["credit_share_added_to_reserves"]
    _put(ws, 1, 1, "AM Best BCAR (approximation)", "title")
    _put(ws, 2, 1, "B1-B8 are values pasted from pccap.frameworks.bcar at the four VaR levels. Net required capital and "
                   "BCAR are live. Not AM Best's model or published score.", "note")
    _put(ws, 4, 1, "Share of credit risk (B4) added to reserves before squaring")
    _put(ws, 4, 2, float(share["value"]), "input", FAC)
    _put(ws, 4, 3, f"{share.get('status')}; {share.get('source')}")
    _put(ws, 6, 1, "Component (pasted from Python)", "head")
    for j, lv in enumerate(levels):
        _put(ws, 6, 2 + j, f"VaR {lv:g}", "head")
    names = p["formula"]["components"]["value"]
    keys = [f"B{i}" for i in range(1, 9)]
    for i, k in enumerate(keys):
        _put(ws, 7 + i, 1, f"{k} {names.get(k, '')}")
        for j, lv in enumerate(levels):
            _put(ws, 7 + i, 2 + j, det["components"][lv][k], "pasted", NUM)
    b = {k: 7 + i for i, k in enumerate(keys)}
    r = 7 + len(keys)
    build_ = det["available_capital_build"]
    parts = [k for k in ("reported_capital", "change_in_available_capital", "goodwill_and_intangibles",
                         "loss_reserve_equity_after_tax", "unearned_premium_equity", "fixed_income_equity",
                         "equity_credit_for_debt") if k in build_]
    additive = abs(sum(float(build_[k]) for k in parts) - res.available) <= 1e-9 * max(1.0, abs(res.available))
    a0 = r + 9
    _put(ws, a0 - 1, 1, "Available capital build (pasted from Python)", "head"); _put(ws, a0 - 1, 2, "amount", "head")
    for i, k in enumerate(parts):
        _put(ws, a0 + i, 1, k.replace("_", " ")); _put(ws, a0 + i, 2, build_[k], "pasted", NUM)
    a1 = a0 + len(parts)
    _put(ws, a1, 1, "Available capital" + (" = sum of the build (live)" if additive else " (pasted)"))
    if additive:
        _put(ws, a1, 2, f"=SUM(B{a0}:B{a1 - 1})", "formula", NUM)
    else:
        _put(ws, a1, 2, res.available, "pasted", NUM)
    ac = f"$B${a1}"
    rows = ["Gross required capital = sum of B1-B8 (live)", "Net required capital (live)", "Covariance adjustment (live)",
            "Available capital", "BCAR = (available - net required) / available x 100 (live)",
            "Python: net required capital", "Python: BCAR", "Python: BCAR after the catastrophe stress"]
    for i, label in enumerate(rows):
        _put(ws, r + i, 1, label, "head" if i in (1, 4) else "label")
    for j, lv in enumerate(levels):
        c = L(2 + j)
        cell = {k: f"{c}{row}" for k, row in b.items()}
        _put(ws, r, 2 + j, f"=SUM({c}{b['B1']}:{c}{b['B8']})", "formula", NUM)
        _put(ws, r + 1, 2 + j, f"=SQRT({cell['B1']}^2+{cell['B2']}^2+{cell['B3']}^2+({cell['B4']}-$B$4*{cell['B4']})^2"
                               f"+($B$4*{cell['B4']}+{cell['B5']})^2+{cell['B6']}^2+{cell['B8']}^2)+{cell['B7']}",
             "formula", NUM)
        _put(ws, r + 2, 2 + j, f"={c}{r + 1}-{c}{r}", "formula", NUM)
        _put(ws, r + 3, 2 + j, f"={ac}", "formula", NUM)
        _put(ws, r + 4, 2 + j, f"=IF({c}{r + 3}>0,({c}{r + 3}-{c}{r + 1})/{c}{r + 3}*100,0)", "formula", "0.00")
        _put(ws, r + 5, 2 + j, det["nrc"][lv], "pasted", NUM)
        _put(ws, r + 6, 2 + j, det["bcar"][lv], "pasted", "0.00")
        _put(ws, r + 7, 2 + j, det["cat_stress"]["bcar"][lv], "pasted", "0.00")
        tag = f"{lv:g}".replace(".", "")
        x.names.add(f"BCAR_NRC_{tag}", f"{ws.title}!${c}${r + 1}")
        x.names.add(f"BCAR_SCORE_{tag}", f"{ws.title}!${c}${r + 4}")
    top = L(1 + len(levels))
    x.bcar = {"nrc": f"{ws.title}!${top}${r + 1}", "score": f"{ws.title}!${top}${r + 4}", "avail": f"{ws.title}!{ac}"}
    _put(ws, a1 + 2, 1, "Assessment (pasted from Python)"); _put(ws, a1 + 2, 2, det["assessment"], "pasted")
    _put(ws, a1 + 3, 1, "Assessment after the catastrophe stress (pasted)")
    _put(ws, a1 + 3, 2, det["cat_stress"]["revised"], "pasted")
    _widths(ws, {1: 66, 2: 16, 3: 16, 4: 16, 5: 16})


# ---- S&P proxy ------------------------------------------------------------------
def _sp(ws, d, x) -> None:
    res, det, p = d.sp, d.sp.detail, d.sp_params
    levels = list(det["requirement"])
    cm = p["correlation_matrices"]
    _put(ws, 1, 1, "S&P capital adequacy - public-data proxy", "title")
    _put(ws, 2, 1, "Stand-alone charges are values pasted from pccap.frameworks.sp. Aggregation, requirement and surplus "
                   "are live. No charge is taken from S&P's criteria; this is not S&P's model or view.", "note")
    r = 4
    corr = {}
    for key, title in [("market", "Market correlation"), ("p_and_c", "P&C correlation"),
                       ("top_level", "Top-level correlation")]:
        rng, r = _matrix(ws, r, title, cm[key], x)
        corr[key] = rng.replace(f"{ws.title}!", "")
    _put(ws, r, 1, "Stand-alone charge (pasted from Python)", "head")
    for j, lv in enumerate(levels):
        _put(ws, r, 2 + j, f"{lv:g}%", "head")
    credit_key = "reinsurer_credit"
    blocks = [("p_and_c", cm["p_and_c"]["value"]["labels"]), ("market", cm["market"]["value"]["labels"])]
    rr = r + 1
    span = {}
    for key, labels in blocks:
        span[key] = (rr, rr + len(labels) - 1)
        for k in labels:
            _put(ws, rr, 1, k.replace("_", " "))
            for j, lv in enumerate(levels):
                _put(ws, rr, 2 + j, det["by_module_by_level"][lv][k], "pasted", NUM)
            rr += 1
    credit_row = rr
    _put(ws, rr, 1, credit_key.replace("_", " "))
    for j, lv in enumerate(levels):
        _put(ws, rr, 2 + j, det["by_module_by_level"][lv][credit_key], "pasted", NUM)
    rr += 2
    _put(ws, rr, 1, "Aggregation (live)", "head")
    top = cm["top_level"]["value"]["labels"]
    t0 = rr + 1
    for i, k in enumerate(top):
        _put(ws, t0 + i, 1, {"market": "market: sqrt(c' R c)", "credit": "credit (reinsurer credit)",
                             "p_and_c": "P&C: sqrt(c' R c)"}[k])
    t1 = t0 + len(top) - 1
    labels_ = ["Requirement: sqrt(c' R c) (live)", "Total adjusted capital (pasted)", "Surplus = TAC - requirement (live)",
               "Requirement met (live)", "Python: requirement", "Excel - Python"]
    for i, label in enumerate(labels_):
        _put(ws, t1 + 1 + i, 1, label, "head" if i == 0 else "label")
    for j, lv in enumerate(levels):
        c = L(2 + j)
        for i, k in enumerate(top):
            if k == "credit":
                formula = f"={c}{credit_row}"
            else:
                a, b = span[k]
                formula = "=" + _agg(f"{c}${a}:{c}${b}", corr[k])
            _put(ws, t0 + i, 2 + j, formula, "formula", NUM)
        _put(ws, t1 + 1, 2 + j, "=" + _agg(f"{c}${t0}:{c}${t1}", corr["top_level"]), "formula", NUM)
        _put(ws, t1 + 2, 2 + j, res.available, "pasted", NUM)
        _put(ws, t1 + 3, 2 + j, f"={c}{t1 + 2}-{c}{t1 + 1}", "formula", NUM)
        _put(ws, t1 + 4, 2 + j, f'=IF({c}{t1 + 2}>={c}{t1 + 1},"yes","no")', "formula")
        _put(ws, t1 + 5, 2 + j, det["requirement"][lv], "pasted", NUM)
        _put(ws, t1 + 6, 2 + j, f"={c}{t1 + 1}-{c}{t1 + 5}", "formula", "0.0000000")
        tag = f"{lv:g}".replace(".", "")
        x.names.add(f"SP_REQ_{tag}", f"{ws.title}!${c}${t1 + 1}")
        x.names.add(f"SP_SURPLUS_{tag}", f"{ws.title}!${c}${t1 + 3}")
    x.sp = {lv: f"{ws.title}!${L(2 + j)}${t1 + 1}" for j, lv in enumerate(levels)}
    x.sp_tac = f"{ws.title}!$B${t1 + 2}"
    _put(ws, t1 + 9, 1, "TAC build (pasted from Python)", "head")
    for i, (k, v) in enumerate(det["tac_build"].items()):
        _put(ws, t1 + 10 + i, 1, k.replace("_", " ")); _put(ws, t1 + 10 + i, 2, v, "pasted", NUM)
    _widths(ws, {1: 50, 2: 16, 3: 16, 4: 16, 5: 16})


# ---- Stress: results ------------------------------------------------------------
def _stress_results(ws, d, x) -> None:
    r = x.stress_next_row
    st, frameworks = d.stress_all, list(G.FRAMEWORKS)
    scenarios = list(st["scenario"].unique())
    # pasted table first (the live block looks values up in it)
    t = r + 12
    _put(ws, t, 1, "4. Results by framework - values pasted from pccap.analysis.integrated.stress_all "
                   "(and actions_all for the dividend)", "head")
    _put(ws, t + 1, 1, "scenario", "head"); _put(ws, t + 1, 2, "live in Excel?", "head")
    for j, fw in enumerate(frameworks):
        for k, h in enumerate(("required", "available", "metric")):
            _put(ws, t + 1, 3 + 3 * j + k, f"{fw}: {h}", "head")
    rows = [(s, st[st["scenario"] == s]) for s in scenarios]
    rows.append(("dividend", d.actions_all[d.actions_all["scenario"] == d.dividend_label]))
    p0 = t + 2
    for i, (name, df) in enumerate(rows):
        df = df.set_index("framework")
        _put(ws, p0 + i, 1, name, "pasted")
        _put(ws, p0 + i, 2, "yes (BSCR)" if name in x.scenario_names else "no, Python only", "pasted")
        for j, fw in enumerate(frameworks):
            for k, h in enumerate(("required", "available", "metric")):
                _put(ws, p0 + i, 3 + 3 * j + k, df.loc[fw, h], "pasted", NUM)
    p1 = p0 + len(rows) - 1
    _put(ws, p1 + 1, 1, "metric: BSCR, Solvency II and US RBC = available / required in %; BCAR = score at 99.6; S&P proxy "
                        "= TAC / requirement at the threshold level in %. Only the BSCR columns have a live counterpart.",
         "note")
    names_rng = f"$A${p0}:$A${p1}"
    jb = frameworks.index("BSCR")
    col_req, col_av, col_m = (L(3 + 3 * jb + k) for k in range(3))
    x.stress_table = {"names": _rng(ws, p0, 1, p1, 1), "bscr_metric": _rng(ws, p0, 3 + 3 * jb + 2, p1, 3 + 3 * jb + 2),
                      "rows": (p0, p1)}

    # live block
    _put(ws, r, 1, "3. Live BSCR result for the selected scenario", "head")
    _row(ws, r, 2, ["Excel (live)", "Python (pasted)", "Excel - Python"], "head")
    _put(ws, r + 1, 1, "Scenario"); _put(ws, r + 1, 2, f"={x.scenario_cell}", "formula")
    live = [("Available capital", x.bscr["avail"], col_av, NUM, 1.0),
            ("ECR", x.bscr["ecr"], col_req, NUM, 1.0),
            ("ECR ratio, %", f"{x.bscr['ratio']}*100", col_m, "0.00", 1.0)]
    for i, (label, formula, c, fmt, _) in enumerate(live):
        rr = r + 2 + i
        _put(ws, rr, 1, label); _put(ws, rr, 2, "=" + formula, "formula", fmt)
        _put(ws, rr, 3, f'=IFERROR(INDEX(${c}${p0}:${c}${p1},MATCH({x.scenario_cell},{names_rng},0)),"n/a")', "formula", fmt)
        _put(ws, rr, 4, f'=IF(ISNUMBER(C{rr}),B{rr}-C{rr},"n/a")', "formula", "0.0000000")
    x.names.add("STRESS_LIVE_AVAILABLE", _ref(ws, r + 2, 2)); x.names.add("STRESS_LIVE_ECR", _ref(ws, r + 3, 2))
    x.names.add("STRESS_LIVE_RATIO_PCT", _ref(ws, r + 4, 2))
    x.names.add("STRESS_PY_ECR", _ref(ws, r + 3, 3)); x.names.add("STRESS_PY_RATIO_PCT", _ref(ws, r + 4, 3))
    base_row = p0 + scenarios.index("base")
    _put(ws, r + 5, 1, "Change in ECR ratio against the base case (Python base), points")
    _put(ws, r + 5, 2, f"=B{r + 4}-${col_m}${base_row}", "formula", "0.00")
    _put(ws, r + 6, 1, "Above the target capital level?")
    _put(ws, r + 6, 2, f'=IF({x.bscr["avail"]}>={x.names.refs["BSCR_TCL"]},"yes","no")', "formula")
    _put(ws, r + 7, 1, "Only one scenario is live at a time. The table in section 4 holds the Python results for all "
                       "scenarios; 'reinsurer_downgrade' moves exposures between rating classes and is not reproduced "
                       "in formulas. The live result covers the BSCR only.", "note")
    _put(ws, r + 8, 1, "The Python column is valid for the stress sizes and inputs as generated; after editing a size "
                       "or an input, the difference shows the effect of the edit, not an error.", "note")

    # binding constraint
    b = p1 + 4
    _put(ws, b, 1, "5. Binding constraint by scenario - values pasted from pccap.analysis.integrated.binding", "head")
    cols = ["scenario", "binding_framework", "metric", "metric_definition", "headroom", "headroom_pct_of_available",
            "thresholds_breached"]
    _row(ws, b + 1, 1, cols, "head")
    for i, row in enumerate(d.stress_binding[cols].itertuples(index=False)):
        for j, v in enumerate(row):
            _put(ws, b + 2 + i, 1 + j, v, "pasted", PCT if cols[j] == "headroom_pct_of_available" else
                 (NUM if isinstance(v, float) else None))
    _widths(ws, {1: 44, 2: 22, 3: 18, 4: 22, 5: 16, 6: 20, 7: 24, 8: 46})
    for c in range(9, 3 + 3 * len(frameworks)):
        ws.column_dimensions[L(c)].width = 16


# ---- Projection -----------------------------------------------------------------
def _projection(ws, d, x) -> None:
    cfg = d.scen["projection"]
    plans, years = cfg["plans"], int(cfg["years"])
    _put(ws, 1, 1, "Three-year projection", "title")
    _put(ws, 2, 1, "Plan inputs are editable and drive the plan financials in section 2 (live). The framework results in "
                   "section 3 are values pasted from pccap.analysis.integrated.projection_all and do NOT respond to the "
                   "plan inputs: there is no live-formula BSCR projection in this workbook.", "note")
    _put(ws, 4, 1, "1. Plan inputs (editable)", "head")
    keys = [("nwp_growth", "Net written premium growth", PCT), ("combined_ratio", "Combined ratio", PCT),
            ("investment_yield", "Investment yield", PCT), ("payout_ratio", "Payout ratio", PCT)]
    _put(ws, 5, 1, "input", "head")
    names = list(plans)
    for j, n in enumerate(names):
        _put(ws, 5, 2 + j, n, "head")
    for i, (k, label, fmt) in enumerate(keys):
        _put(ws, 6 + i, 1, label)
        for j, n in enumerate(names):
            _put(ws, 6 + i, 2 + j, float(plans[n][k]), "input", fmt)
    prow = {k: 6 + i for i, (k, _, _) in enumerate(keys)}
    r = 6 + len(keys)
    _put(ws, r, 1, "Reserves grow at this share of premium growth")
    _put(ws, r, 2, float(cfg["reserve_to_premium_growth"]), "input", PCT)
    _put(ws, r, 3, "used by Python for the reserve exposure; not used by the live plan financials", "note")
    _put(ws, r + 1, 1, "Interest expense per year"); _put(ws, r + 1, 2, float(cfg["interest_expense"]), "input", NUM)
    interest = f"$B${r + 1}"
    r += 3
    _put(ws, r, 1, "2. Plan financials (live)", "head")
    _row(ws, r + 1, 1, ["plan", "year", "net written premium", "invested assets", "pre-tax income", "net income",
                        "retained earnings", "available capital", "Python: available capital (BSCR basis)",
                        "Excel - Python"], "head")
    proj = d.projection[d.projection["framework"] == "BSCR"].set_index(["plan", "year"])
    rr = r + 2
    for j, n in enumerate(names):
        c = L(2 + j)
        for t in range(years + 1):
            _put(ws, rr, 1, n); _put(ws, rr, 2, t)
            if t == 0:
                _put(ws, rr, 3, f"={x.prem_base_total}", "formula", NUM)
                _put(ws, rr, 4, f"={x.bonds_base_total}+{x.s['cash']}+{x.eq_base_total}", "formula", NUM)
                _put(ws, rr, 8, f"={x.s['available_capital']}", "formula", NUM)
            else:
                _put(ws, rr, 3, f"=C{rr - 1}*(1+${c}${prow['nwp_growth']})", "formula", NUM)
                _put(ws, rr, 5, f"=C{rr - 1}*(1-${c}${prow['combined_ratio']})+D{rr - 1}*${c}${prow['investment_yield']}"
                                f"-{interest}", "formula", NUM)
                _put(ws, rr, 6, f"=E{rr}*(1-{x.s['tax_rate']})", "formula", NUM)
                _put(ws, rr, 7, f"=F{rr}*(1-${c}${prow['payout_ratio']})", "formula", NUM)
                _put(ws, rr, 4, f"=D{rr - 1}+G{rr}", "formula", NUM)
                _put(ws, rr, 8, f"=H{rr - 1}+G{rr}", "formula", NUM)
            _put(ws, rr, 9, proj.loc[(n, t), "available"], "pasted", NUM)
            _put(ws, rr, 10, f"=H{rr}-I{rr}", "formula", "0.0000000")
            x.names.add(f"PROJ_AVAILABLE_{n.upper()}_{t}", _ref(ws, rr, 8))
            rr += 1
    r = rr + 1
    _put(ws, r, 1, "3. Framework results by plan and year - values pasted from Python", "head")
    cols = ["plan", "year", "framework", "scope", "required", "available", "metric", "metric_definition",
            "threshold_capital", "headroom", "headroom_pct_of_available", "binding", "nwp", "net_income"]
    _row(ws, r + 1, 1, cols, "head")
    for i, row in enumerate(d.projection[cols].itertuples(index=False)):
        for j, v in enumerate(row):
            v = ("yes" if v else "no") if cols[j] == "binding" else v
            fmt = PCT if cols[j] == "headroom_pct_of_available" else (NUM if isinstance(v, float) else None)
            _put(ws, r + 2 + i, 1 + j, v, "pasted", fmt)
    x.proj_table = (r + 2, r + 1 + len(d.projection), cols)
    _widths(ws, {1: 46, 2: 12, 3: 20, 4: 26, 5: 16, 6: 16, 7: 16, 8: 26, 9: 22, 10: 16, 11: 16, 12: 10, 13: 14, 14: 14})


# ---- Actions --------------------------------------------------------------------
def _actions(ws, d, x) -> None:
    _put(ws, 1, 1, "Capital actions", "title")
    _put(ws, 2, 1, "Values pasted from pccap.analysis.integrated.actions_all. 'hypothetical terms' = the terms are "
                   "illustrative choices in config/scenarios.yaml, not a transaction; 'disclosed event, modelled effect' "
                   "= the event was disclosed by the company and its effect is modelled here.", "note")
    cols = ["scenario", "terms", "framework", "scope", "required", "available", "metric", "metric_definition",
            "change_in_required", "change_in_available", "change_in_metric", "headroom", "headroom_pct_of_available",
            "binding"]
    df = d.actions_all.copy()
    df["terms"] = df["terms"].where(df["terms"] != "", "base case")
    r = 4
    for title, kinds in [("A. Base case", ["base case"]), ("B. Hypothetical terms", ["hypothetical terms"]),
                         ("C. Disclosed events, modelled effect", ["disclosed event, modelled effect"])]:
        part = df[df["terms"].isin(kinds)]
        _put(ws, r, 1, title, "head")
        _row(ws, r + 1, 1, cols, "head")
        for i, row in enumerate(part[cols].itertuples(index=False)):
            for j, v in enumerate(row):
                v = ("yes" if v else "no") if cols[j] == "binding" else v
                fmt = PCT if cols[j] == "headroom_pct_of_available" else (NUM if isinstance(v, float) else None)
                _put(ws, r + 2 + i, 1 + j, v, "pasted", fmt)
        r += len(part) + 4
    _put(ws, r, 1, "Binding constraint by action - values pasted from pccap.analysis.integrated.binding", "head")
    bc = ["scenario", "binding_framework", "metric", "metric_definition", "headroom", "headroom_pct_of_available",
          "thresholds_breached"]
    _row(ws, r + 1, 1, bc, "head")
    for i, row in enumerate(d.actions_binding[bc].itertuples(index=False)):
        for j, v in enumerate(row):
            _put(ws, r + 2 + i, 1 + j, v, "pasted", PCT if bc[j] == "headroom_pct_of_available" else
                 (NUM if isinstance(v, float) else None))
    _widths(ws, {1: 46, 2: 32, 3: 16, 4: 28, 5: 14, 6: 14, 7: 14, 8: 30, 9: 16, 10: 16, 11: 16, 12: 14, 13: 16, 14: 10})


# ---- Reconciliation -------------------------------------------------------------
def _reconciliation(ws, d, x) -> None:
    _put(ws, 1, 1, "Reconciliation: model against disclosed figures", "title")
    _put(ws, 2, 1, "Disclosed figures are inputs (blue). Model figures are links to the live sheets where one exists "
                   "(black) or values pasted from Python (grey). Gaps are live formulas; nothing is tuned to close them.",
         "note")
    r = 4
    _put(ws, r, 1, "A. BSCR, group (USD m)", "head")
    _row(ws, r + 1, 1, ["year-end", "available capital (disclosed)", "model ECR", "disclosed ECR", "gap", "gap, %",
                        "model ratio", "disclosed ratio", "ratio gap, points", "model ECR source"], "head")
    for i, row in enumerate(d.bscr_rec.itertuples(index=False)):
        rr = r + 2 + i
        live = f"ye{row.year_end}" == d.year
        _put(ws, rr, 1, row.year_end)
        _put(ws, rr, 2, row.available_capital_disclosed, "input", NUM)
        if live:
            _put(ws, rr, 3, f"={x.bscr['ecr']}", "formula", NUM)
        else:
            _put(ws, rr, 3, row.model_ecr, "pasted", NUM)
        _put(ws, rr, 4, row.disclosed_ecr, "input", NUM)
        _put(ws, rr, 5, f"=C{rr}-D{rr}", "formula", NUM); _put(ws, rr, 6, f"=C{rr}/D{rr}-1", "formula", PCT)
        _put(ws, rr, 7, f"=B{rr}/C{rr}", "formula", RATIO); _put(ws, rr, 8, row.disclosed_ratio, "input", RATIO)
        _put(ws, rr, 9, f"=(G{rr}-H{rr})*100", "formula", "0.0")
        _put(ws, rr, 10, "live BSCR sheet (follows the Scenario selector)" if live else "pasted from Python")
        if live:
            x.names.add("REC_BSCR_GAP", _ref(ws, rr, 5)); x.names.add("REC_BSCR_GAP_PCT", _ref(ws, rr, 6))
    r += 2 + len(d.bscr_rec) + 1
    for j, reason in enumerate(reconcile.REASONS):
        _put(ws, r + j, 1, f"Known difference {j + 1}: {reason}", "note")
    r += len(reconcile.REASONS) + 1

    _put(ws, r, 1, "B. Solvency II, SiriusPoint International (solo), year-end 2025 (SEK thousand; ratio in %)", "head")
    _row(ws, r + 1, 1, ["item", "model", "disclosed", "gap", "gap, %", "basis", "model source"], "head")
    links = {"basic_scr": x.sint["bscr"], "scr": x.sint["scr"], "diversification": x.sint["div"],
             "ratio_pct": f"{x.sint['ratio']}*100"}
    for i, row in enumerate(d.sint_rec.itertuples(index=False)):
        rr = r + 2 + i
        _put(ws, rr, 1, row.item)
        if row.item in links:
            _put(ws, rr, 2, f"={links[row.item]}", "formula", NUM)
        else:
            _put(ws, rr, 2, row.model, "pasted", NUM)
        _put(ws, rr, 3, row.disclosed, "input", NUM)
        _put(ws, rr, 4, f"=B{rr}-C{rr}", "formula", NUM)
        _put(ws, rr, 5, f'=IF(C{rr}=0,"n/a",(B{rr}-C{rr})/ABS(C{rr}))', "formula", PCT)
        _put(ws, rr, 6, row.basis); _put(ws, rr, 7, "live, sheet SolvencyII" if row.item in links else "pasted from Python")
        if row.item == "scr":
            x.names.add("REC_SINT_SCR_GAP", _ref(ws, rr, 4))
    r += 2 + len(d.sint_rec) + 1

    _put(ws, r, 1, "C. US RBC, constructed US entity against the disclosed US subsidiary (USD m)", "head")
    _row(ws, r + 1, 1, ["year / item", "modelled", "disclosed", "difference", "difference, %", "note", "model source"],
         "head")
    links = {"total_adjusted_capital": x.rbc["tac"], "authorized_control_level": x.rbc["acl"],
             "total_rbc_after_covariance": x.rbc["total"], "rbc_ratio_tac_over_acl": x.rbc["ratio"]}
    for i, row in enumerate(d.rbc_rec.itertuples(index=False)):
        rr = r + 2 + i
        live = row.year == d.year and row.item in links
        _put(ws, rr, 1, f"{row.year}: {row.item}")
        if live:
            _put(ws, rr, 2, f"={links[row.item]}", "formula", RATIO)
        else:
            _put(ws, rr, 2, row.modelled, "pasted", RATIO)
        _put(ws, rr, 3, row.disclosed, "input", RATIO)
        _put(ws, rr, 4, f"=B{rr}-C{rr}", "formula", RATIO); _put(ws, rr, 5, f"=B{rr}/C{rr}-1", "formula", PCT)
        _put(ws, rr, 6, row.note); _put(ws, rr, 7, "live, sheet NAIC_RBC" if live else "pasted from Python")
        if live and row.item == "authorized_control_level":
            x.names.add("REC_RBC_ACL_GAP", _ref(ws, rr, 4))
    _widths(ws, {1: 60, 2: 22, 3: 18, 4: 18, 5: 14, 6: 60, 7: 26, 8: 16, 9: 16, 10: 44})


# ---- Summary --------------------------------------------------------------------
def _finish_chart(chart, single_series: bool = True) -> None:
    """Show both axes (openpyxl hides them by default) and keep the title off the plot area."""
    chart.x_axis.delete, chart.y_axis.delete = False, False
    chart.title.overlay = False
    chart.height, chart.width = 9, 16
    if single_series:
        chart.legend, chart.varyColors = None, False


def _summary(ws, d, x) -> None:
    th = d.scen["thresholds"]
    ev = d.evaluate.set_index("framework")
    _put(ws, 1, 1, "Executive summary", "title")
    _put(ws, 2, 1, f"Reference company, {d.year}, USD m. The BSCR row follows the Scenario cell on Inputs; the other "
                   "frameworks are base-case component values from Python with live top-level formulas.", "note")
    _put(ws, 3, 1, "Scenario"); _put(ws, 3, 2, f"={x.scenario_cell}", "formula")
    r = 5
    heads = ["framework", "scope", "required", "available", "metric", "metric definition", "threshold",
             "threshold parameter", "capital at threshold", "headroom", "headroom, % of available",
             "applies to the company", "binding (live)", "Python: required", "Python: metric", "Python: binding"]
    _row(ws, r, 1, heads, "head")
    sp_level = float(th["S&P proxy"]["level"])
    spec = {
        "BSCR": (x.bscr["ecr"], x.bscr["avail"], "{D}/{C}*100", th["BSCR"]["multiple_of_required"], "{H}*{C}"),
        "Solvency II": (x.sii["scr"], x.sii["avail"], "{D}/{C}*100", th["Solvency II"]["multiple_of_required"], "{H}*{C}"),
        "US RBC": (x.rbc["acl"], x.rbc["tac"], "{D}/{C}*100", th["US RBC"]["multiple_of_required"], "{H}*{C}"),
        "BCAR": (x.bcar["nrc"], x.bcar["avail"], x.bcar["score"], th["BCAR"]["bcar_floor"], "{C}/(1-{H}/100)"),
        "S&P proxy": (x.sp[float(d.sp.detail["required_level"])], x.sp_tac, f"{{D}}/{x.sp[sp_level]}*100", sp_level,
                      x.sp[sp_level]),
    }
    f0 = r + 1
    for i, fw in enumerate(G.FRAMEWORKS):
        rr = f0 + i
        req, avail, metric, par, cap = spec[fw]
        cells = {c: f"{c}{rr}" for c in "CDH"}
        _put(ws, rr, 1, fw); _put(ws, rr, 2, G.FRAMEWORKS[fw]["scope"])
        _put(ws, rr, 3, f"={req}", "formula", NUM); _put(ws, rr, 4, f"={avail}", "formula", NUM)
        _put(ws, rr, 5, "=" + metric.format(**cells), "formula", "0.0"); _put(ws, rr, 6, ev.loc[fw, "metric_definition"])
        _put(ws, rr, 7, th[fw]["label"]); _put(ws, rr, 8, float(par), "input", "0.00")
        _put(ws, rr, 9, "=" + cap.format(**cells), "formula", NUM)
        _put(ws, rr, 10, f"=D{rr}-I{rr}", "formula", NUM); _put(ws, rr, 11, f"=J{rr}/D{rr}", "formula", PCT)
        _put(ws, rr, 12, "yes" if G.FRAMEWORKS[fw]["applies"] else "no", "input")
        _put(ws, rr, 14, ev.loc[fw, "required"], "pasted", NUM); _put(ws, rr, 15, ev.loc[fw, "metric"], "pasted", "0.0")
        _put(ws, rr, 16, "yes" if bool(ev.loc[fw, "binding"]) else "no", "pasted")
    f1 = f0 + len(G.FRAMEWORKS) - 1
    for rr in range(f0, f1 + 1):
        # smallest relative headroom among the frameworks that apply to the company
        _put(ws, rr, 17, f'=IF(L{rr}="yes",K{rr},1E+99)', "formula", "0.000")
        _put(ws, rr, 13, f'=IF(AND(L{rr}="yes",Q{rr}=MIN($Q${f0}:$Q${f1})),"yes","no")', "formula")
    _put(ws, r, 17, "helper: headroom % if applicable", "head")
    x.names.add("SUMMARY_HEADLINE", _rng(ws, r, 1, f1, 16))
    x.names.add("SUMMARY_BINDING", _rng(ws, f0, 13, f1, 13))
    _put(ws, f1 + 1, 1, "Frameworks differ in scope and in how far they are verified (see the scope column and the notes "
                        "on each sheet). The S&P proxy threshold parameter is the confidence level whose requirement is "
                        "the threshold; the Solvency II view is a hypothetical lens and cannot be binding.", "note")

    # BSCR by module
    m = f1 + 3
    _put(ws, m, 1, "BSCR by module (live)", "head"); _put(ws, m, 2, "stand-alone charge", "head")
    for i, k in enumerate(BSCR_MODULES):
        _put(ws, m + 1 + i, 1, k.replace("_", " "))
        _put(ws, m + 1 + i, 2, f"={x.names.refs['BSCR_' + k.upper()]}", "formula", NUM)
    m1 = m + len(BSCR_MODULES)
    tail = [("sum of stand-alone charges", "BSCR_STANDALONE"), ("diversification", "BSCR_DIVERSIFICATION"),
            ("BSCR", "BSCR_BSCR"), ("ECR = max(MSM, BSCR)", "BSCR_ECR"), ("available capital", "BSCR_AVAILABLE"),
            ("ECR ratio", "BSCR_RATIO"), ("target capital level", "BSCR_TCL")]
    for i, (label, name) in enumerate(tail):
        _put(ws, m1 + 1 + i, 1, label)
        _put(ws, m1 + 1 + i, 2, f"={x.names.refs[name]}", "formula", RATIO if name == "BSCR_RATIO" else NUM)
    x.names.add("SUMMARY_BSCR", _rng(ws, m, 1, m1 + len(tail), 2))

    chart = BarChart()
    chart.type, chart.title, chart.style = "bar", "BSCR stand-alone charges by module (live)", 10
    chart.y_axis.title = "USD m"
    chart.add_data(Reference(ws, min_col=2, min_row=m, max_row=m1), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=m + 1, max_row=m1))
    _finish_chart(chart)
    ws.add_chart(chart, f"D{m}")

    chart = BarChart()
    chart.type, chart.title, chart.style = "col", "Headroom over each framework's threshold, % of available (live)", 10
    chart.add_data(Reference(ws, min_col=11, min_row=r, max_row=f1), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=f0, max_row=f1))
    _finish_chart(chart)
    ws.add_chart(chart, f"J{m}")

    sws = ws.parent["Stress"]
    p0, p1 = x.stress_table["rows"]
    jb = list(G.FRAMEWORKS).index("BSCR")
    chart = BarChart()
    chart.type, chart.title, chart.style = "col", "BSCR ECR ratio by scenario, % (Python values)", 10
    chart.add_data(Reference(sws, min_col=3 + 3 * jb + 2, min_row=p0 - 1, max_row=p1), titles_from_data=True)
    chart.set_categories(Reference(sws, min_col=1, min_row=p0, max_row=p1))
    _finish_chart(chart)
    ws.add_chart(chart, f"D{m + 20}")

    pws = ws.parent["Projection"]
    q0, q1, cols = x.proj_table
    proj = d.projection
    line = LineChart()
    line.title, line.style = "BSCR ECR ratio by plan, % (Python values)", 10
    line.y_axis.title, line.x_axis.title = "%", "year"
    years = sorted(proj["year"].unique())
    # the pasted table is ordered by plan, year, framework; pick the BSCR rows of each plan
    t = m1 + len(tail) + 3
    _put(ws, t, 1, "BSCR ECR ratio by plan and year, % (links to the pasted table on Projection)", "head")
    plans = list(proj["plan"].unique())
    for j, y in enumerate(years):
        _put(ws, t + 1 + j, 1, f"year {y}")
    mcol = 1 + cols.index("metric")
    for k, plan in enumerate(plans):
        _put(ws, t, 2 + k, plan, "head")
        for j, y in enumerate(years):
            idx = proj.index[(proj["plan"] == plan) & (proj["year"] == y) & (proj["framework"] == "BSCR")][0]
            _put(ws, t + 1 + j, 2 + k, f"={_ref(pws, q0 + int(idx), mcol)}", "formula", "0.0")
    line.add_data(Reference(ws, min_col=2, max_col=1 + len(plans), min_row=t, max_row=t + len(years)), titles_from_data=True)
    line.set_categories(Reference(ws, min_col=1, min_row=t + 1, max_row=t + len(years)))
    _finish_chart(line, single_series=False)
    ws.add_chart(line, f"J{m + 20}")
    assert q1 >= q0
    _widths(ws, {1: 44, 2: 26, 3: 14, 4: 14, 5: 12, 6: 30, 7: 44, 8: 12, 9: 14, 10: 14, 11: 14, 12: 12, 13: 12, 14: 14,
                 15: 14, 16: 12, 17: 16})


# ---- entry point ----------------------------------------------------------------
def build_workbook(path: Path | str = ROOT / "excel" / "CapitalModel.xlsx", year: str = "ye2025") -> Path:
    """Write the workbook and return its path. Cell contents are a function of the
    configuration and the model only (no run-dependent text or timestamps in cells)."""
    path = Path(path)
    d = _collect(year)
    wb = Workbook()
    wb.remove(wb.active)
    ws = {name: wb.create_sheet(name) for name in SHEETS}
    x = SimpleNamespace(names=_Names(), scenario_cell="Inputs!$C$4")
    x.names.add("SCENARIO", x.scenario_cell)

    _readme(ws["README"], d)
    _stress_parameters(ws["Stress"], d, x)
    _inputs(ws["Inputs"], d, x)
    _assumptions(ws["Assumptions"])
    _factors(ws["Factors"], d, x)
    _bscr(ws["BSCR"], d, x)
    _naic(ws["NAIC_RBC"], d, x)
    _solvency2(ws["SolvencyII"], d, x)
    _bcar(ws["BCAR"], d, x)
    _sp(ws["SP"], d, x)
    _stress_results(ws["Stress"], d, x)
    _projection(ws["Projection"], d, x)
    _actions(ws["Actions"], d, x)
    _reconciliation(ws["Reconciliation"], d, x)
    _summary(ws["Summary"], d, x)
    x.names.write(wb)

    wb.properties.creator = "pccap"
    wb.properties.lastModifiedBy = "pccap"
    wb.properties.title = "P&C capital model - Excel front end"
    wb.properties.created = dt.datetime(2026, 1, 1)
    wb.calculation.fullCalcOnLoad = True
    wb.active = SHEETS.index("Summary")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
