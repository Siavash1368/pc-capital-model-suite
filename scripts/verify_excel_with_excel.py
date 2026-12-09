"""Open the generated workbook in Microsoft Excel and compare its formulas with Python.

    python scripts/verify_excel_with_excel.py [--no-build] [--path excel/CapitalModel.xlsx]

Windows with Excel and pywin32 only; not part of the test suite. Excel is started as a
separate, invisible instance through COM automation, the workbook is opened read-only,
fully recalculated, read, and closed without saving; the instance is always quit. The
Scenario cell is changed in memory only, to check the live stresses. No Excel security
or trust setting is read or changed, no macro is run, and the VBA module in
excel/CapitalModel.bas is not imported (that would need "Trust access to the VBA project
object model"). Exit status 0 if every comparison is within tolerance, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pccap.analysis import actions, stress  # noqa: E402
from pccap.frameworks import bcar, bscr, naic_rbc, solvency2, sp  # noqa: E402
from pccap.inputs import build, load_yaml  # noqa: E402
from pccap.report import excel as xl  # noqa: E402

REL = 1e-6
XL_CELL_TYPE_FORMULAS, XL_ERRORS, XL_DONE = -4123, 16, 0


def expected_base(inp) -> dict[str, float]:
    """Defined name -> Python value for the base case."""
    res = bscr.compute(inp)
    d = res.detail
    out = {"BSCR_ECR": res.required, "BSCR_RATIO": res.ratio, "BSCR_AVAILABLE": res.available,
           "BSCR_MARKET": d["market"]["charge"], "BSCR_P_AND_C": d["p_and_c"], "BSCR_BASIC": d["basic_bscr"],
           "BSCR_BSCR": d["bscr"], "BSCR_TCL": d["target_capital_level"],
           "BSCR_PREMIUM_BEFORE_CAT": d["premium"]["before_cat_adjustment"], "BSCR_NATCAT": d["catastrophe"]["natural"],
           "BSCR_STANDALONE": res.undiversified, "BSCR_DIVERSIFICATION": d["diversification"]}
    out.update({f"BSCR_{m.upper()}": res.by_module[m] for m in xl.BSCR_MODULES})
    rbc = naic_rbc.compute(inp)
    out.update({"RBC_ACL": rbc.required, "RBC_RATIO": rbc.ratio, "RBC_R3": rbc.by_module["R3"],
                "RBC_R4": rbc.by_module["R4"], "RBC_TOTAL": rbc.detail["total_rbc_after_covariance"]})
    sii, sint = solvency2.compute(inp), solvency2.compute_entity(solvency2.sint_inputs())
    out.update({"SII_BSCR": sii.detail["bscr"], "SII_SCR": sii.required, "SII_RATIO": sii.ratio,
                "SINT_SCR": sint.required, "SINT_RATIO": sint.ratio})
    b, s = bcar.compute(inp), sp.compute(inp)
    for level, score in b.detail["bcar"].items():
        tag = f"{level:g}".replace(".", "")
        out[f"BCAR_NRC_{tag}"], out[f"BCAR_SCORE_{tag}"] = b.detail["nrc"][level], score
    for level, req in s.detail["requirement"].items():
        out[f"SP_REQ_{f'{level:g}'.replace('.', '')}"] = req
    return out


def expected_scenario(inp, name: str) -> dict[str, float]:
    cfg = load_yaml("scenarios.yaml")
    state = actions.dividend(inp, **cfg["actions"]["dividend"]) if name == "dividend" else stress.apply(inp, name)
    res = bscr.compute(state)
    out = {"BSCR_AVAILABLE": res.available, "BSCR_ECR": res.required, "BSCR_RATIO": res.ratio}
    out.update({f"BSCR_{m.upper()}": res.by_module[m] for m in xl.BSCR_MODULES})
    return out


def compare(label: str, read, expected: dict[str, float], rows: list) -> None:
    for name, py in expected.items():
        got = read(name)
        ok = isinstance(got, (int, float)) and abs(got - py) <= REL * max(abs(py), 1e-9) + 1e-9
        rel = (got - py) / py if ok and py else (0.0 if ok else float("nan"))
        rows.append((label, name, got, py, rel, ok))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--path", default=str(ROOT / "excel" / "CapitalModel.xlsx"))
    parser.add_argument("--no-build", action="store_true", help="verify the existing file instead of regenerating it")
    args = parser.parse_args(argv)
    path = Path(args.path).resolve()
    if not args.no_build:
        xl.build_workbook(path)
    if not path.exists():
        print(f"workbook not found: {path}")
        return 1

    import win32com.client  # imported here so the module can be read without pywin32

    inp = build("ye2025")
    rows: list = []
    app = win32com.client.DispatchEx("Excel.Application")      # a new instance, never a running one
    wb = None
    try:
        app.Visible = False
        app.DisplayAlerts = False
        app.ScreenUpdating = False
        wb = app.Workbooks.Open(str(path), UpdateLinks=0, ReadOnly=True, AddToMru=False)
        print(f"Excel {app.Version} (build {app.Build}); workbook {path}; read-only: {bool(wb.ReadOnly)}; "
              f"has VBA project: {bool(wb.HasVBProject)}")
        app.CalculateFullRebuild()
        if app.CalculationState != XL_DONE:
            print("warning: Excel reports that calculation is not complete")

        def read(name: str):
            return wb.Names(name).RefersToRange.Value

        errors = 0
        n_formulas = 0
        for ws in wb.Worksheets:
            try:
                n_formulas += ws.UsedRange.SpecialCells(XL_CELL_TYPE_FORMULAS).Count
            except Exception:           # SpecialCells raises when no cell qualifies
                pass
            try:
                errors += ws.UsedRange.SpecialCells(XL_CELL_TYPE_FORMULAS, XL_ERRORS).Count
            except Exception:
                pass
        print(f"formula cells: {n_formulas}; formula cells showing an error value: {errors}")
        charts = sum(ws.ChartObjects().Count for ws in wb.Worksheets)
        print(f"embedded charts: {charts}")

        compare("base", read, expected_base(inp), rows)
        level = read("RBC_ACTION_LEVEL")
        py_level = naic_rbc.compute(inp).detail["action_level"]
        print(f"RBC action level: Excel {level!r}, Python {py_level!r}")
        text_ok = level == py_level
        scenario = wb.Names("SCENARIO").RefersToRange
        for name in xl.LIVE_STRESSES + ["dividend"]:
            scenario.Value = name               # in memory only; the workbook is read-only and is not saved
            app.Calculate()
            compare(name, read, expected_scenario(inp, name), rows)
        scenario.Value = "base"
        app.Calculate()
        compare("base (after the scenarios)", read, {k: v for k, v in expected_base(inp).items()
                                                      if k in ("BSCR_ECR", "BSCR_RATIO")}, rows)
    finally:
        try:
            if wb is not None:
                wb.Close(SaveChanges=False)
        finally:
            app.Quit()
            del app

    print(f"\n{'scenario':<28}{'cell':<26}{'Excel':>20}{'Python':>20}{'rel. diff':>12}  ok")
    for label, name, got, py, rel, ok in rows:
        shown = f"{got:>20.9f}" if isinstance(got, (int, float)) else f"{got!r:>20}"
        print(f"{label:<28}{name:<26}{shown}{py:>20.9f}{rel:>12.1e}  {'yes' if ok else 'NO'}")
    bad = [r for r in rows if not r[5]]
    worst = max((abs(r[4]) for r in rows if r[5]), default=0.0)
    print(f"\n{len(rows)} comparisons, {len(bad)} outside {REL:g} relative; largest relative difference {worst:.2e}; "
          f"error cells {errors}; action level text {'matches' if text_ok else 'DIFFERS'}")
    return 0 if not bad and errors == 0 and text_ok else 1


if __name__ == "__main__":
    sys.exit(main())
