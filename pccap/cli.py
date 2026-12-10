"""Command line: python -m pccap <command>

  fetch      download all public sources (writes data/raw/MANIFEST.csv)
  reserve    Schedule P reserve and premium risk study with back-test
  bscr       BSCR for the reference company and reconciliation to disclosures
  analysis   BSCR stresses, capital actions, attribution, projection, gap analysis
  frameworks Solvency II, US RBC, BCAR and S&P proxy results and reconciliations
  economic   internal economic capital model (Monte Carlo, copula, Euler allocation)
  integrated all frameworks together: binding constraint, stresses, actions, attribution, projection
  audit      list framework parameters with source and status
  export     star-schema tables for a BI tool, CSV and Parquet (writes exports/)
  deck       board deck (PowerPoint) generated from the model results (writes reports/capital_deck.pptx)
  excel      Excel front end with a live-formula BSCR (writes excel/CapitalModel.xlsx)
  briefing   charts for the README and the capital briefing (writes reports/briefing/)
  fs-inputs  workbook of the financial-statement figures the model uses (reports/financial_statement_inputs.xlsx)
  run-all    everything above (fetches first if raw data is missing)
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from .io.manifest import ROOT

REPORTS = ROOT / "reports"


def _save(df: pd.DataFrame, name: str) -> None:
    REPORTS.mkdir(exist_ok=True)
    df.to_csv(REPORTS / f"{name}.csv", index=False, float_format="%.4f")


def cmd_fetch(args) -> None:
    from .io import sources
    failed = sources.fetch_all(force=args.force)
    for f in failed:
        print("FAILED", f)


def cmd_reserve(args) -> None:
    from .analysis import reserve_study
    out = reserve_study.run()
    _save(out["summary"], "reserve_backtest_summary")
    _save(out["reserve_params"], "reserve_risk_params")
    _save(out["premium_params"], "premium_risk_params")
    print(out["reserve_params"][["line", "companies", "cov_ultimate_mack", "cov_one_year_mw",
                                 "share_inside_mack_95", "aggregate_error"]].round(3).to_string(index=False))


def cmd_bscr(args) -> pd.DataFrame:
    from .analysis import reconcile
    from .frameworks import bscr
    from .inputs import build
    from .report import charts
    res = bscr.compute(build("ye2025"))
    if res.unverified_params and not args.allow_draft:
        sys.exit(f"Parameters still to verify used in the headline result: {res.unverified_params}. "
                 "Rerun with --allow-draft to proceed.")
    rec, mod = reconcile.run(), reconcile.modules("ye2025")
    _save(rec, "bscr_reconciliation"); _save(mod, "bscr_modules_ye2025")
    _save(reconcile.modules("ye2024"), "bscr_modules_ye2024")
    charts.modules_chart(mod, "2025")
    print(mod.round(1).to_string(index=False)); print(rec.round(3).to_string(index=False))
    return rec


def cmd_analysis(args) -> None:
    from .analysis import actions, attribution, projection, stress
    from .inputs import build
    from .report import charts
    cur, prev = build("ye2025"), build("ye2024")
    st, ac = stress.run(cur), actions.run(cur)
    at, pr = attribution.attribute(prev, cur), projection.run(cur)
    for df, name in [(st, "stress_results"), (ac, "capital_actions"), (at, "ratio_attribution"),
                     (pr, "projection")]:
        _save(df, name)
    charts.stress_chart(st); charts.waterfall_chart(at); charts.projection_chart(pr)
    for df in (st, ac, at, pr):
        print(df.round(2).to_string(index=False)); print()


def cmd_frameworks(args) -> None:
    from .frameworks import bcar, naic_rbc, solvency2, sp
    from .inputs import build
    sint = solvency2.reconcile_sint().reset_index()
    _save(sint, "solvency2_sint_reconciliation")
    _save(naic_rbc.reconcile(), "naic_rbc_reconciliation")
    rows = []
    for year in ("ye2025", "ye2024"):
        inp = build(year)
        for mod in (solvency2, naic_rbc, bcar, sp):
            r = mod.compute(inp)
            for k, v in r.by_module.items():
                rows.append({"year_end": year[2:], "framework": r.framework, "module": k, "standalone_charge": v})
            rows.append({"year_end": year[2:], "framework": r.framework, "module": "REQUIRED",
                         "standalone_charge": r.required})
            rows.append({"year_end": year[2:], "framework": r.framework, "module": "AVAILABLE",
                         "standalone_charge": r.available})
        b = bcar.summary_table(inp); b.insert(0, "year_end", year[2:]); _save(b, f"bcar_summary_{year}")
        s = sp.summary_table(inp); s.insert(0, "year_end", year[2:]); _save(s, f"sp_proxy_summary_{year}")
    _save(pd.DataFrame(rows), "framework_modules")
    print(sint.round(1).to_string(index=False)); print(naic_rbc.reconcile().round(2).to_string(index=False))


def cmd_economic(args) -> None:
    from .analysis import economic, undercoverage
    from .inputs import build
    from .report import charts
    for name, df in undercoverage.analyse().items():
        _save(df, f"reserve_undercoverage_{name}")
    out = economic.run(build("ye2025"))
    for name, df in out.items():
        _save(df, f"economic_capital_{name}")
    charts.economic_chart(out["by_category"], out["summary"])
    print(out["summary"].round(3).to_string(index=False)); print(out["by_segment"].round(3).to_string(index=False))


def cmd_integrated(args) -> None:
    from .analysis import gap
    from .analysis import integrated as G
    from .inputs import build
    from .report import charts
    cur, prev = build("ye2025"), build("ye2024")
    ev = pd.concat([G.evaluate(cur).assign(year_end="2025"), G.evaluate(prev).assign(year_end="2024")])
    st, ac = G.stress_all(cur), G.actions_all(cur)
    tables = {"framework_summary": ev, "integrated_stress": st, "integrated_stress_binding": G.binding(st),
              "integrated_actions": ac, "integrated_actions_binding": G.binding(ac),
              "integrated_attribution": G.attribution_all(prev, cur), "integrated_projection": G.projection_all(cur),
              "capital_efficiency": G.capital_efficiency(cur),
              "bscr_gap_analysis_ye2025": gap.run("ye2025"), "bscr_gap_analysis_ye2024": gap.run("ye2024")}
    for name, df in tables.items():
        _save(df, name)
    charts.framework_chart(ev[ev["year_end"] == "2025"]); charts.integrated_stress_chart(st)
    show = ["framework", "scope", "required", "available", "metric", "headroom", "headroom_pct_of_available", "binding"]
    print(ev[ev["year_end"] == "2025"][show].round(2).to_string(index=False))
    print(tables["integrated_stress_binding"].round(3).to_string(index=False))


def cmd_audit(args) -> None:
    from .frameworks.base import audit
    names = ["bscr", "solvency2", "naic_rbc_pc", "am_best_bcar", "sp_capital"]
    df = pd.concat([pd.DataFrame(audit(n)) for n in names], ignore_index=True)
    _save(df, "parameter_audit")
    from .report import registers
    registers.write_markdown()
    _save(registers.assumptions_register(), "assumptions_register")
    print(df.groupby(["framework", "status"]).size().unstack(fill_value=0).to_string())


def cmd_export(args) -> None:
    from .report.exports import build_exports
    for name, path in build_exports().items():
        print(f"{name}: {len(pd.read_csv(path))} rows -> {path.parent.name}/{path.stem}.csv and .parquet")


def cmd_deck(args) -> None:
    from .report import deck
    print(deck.build_deck())


def cmd_excel(args) -> None:
    from .report.excel import build_workbook
    print(f"workbook -> {build_workbook()}")


def cmd_fs_inputs(args) -> None:
    from .report import fs_inputs
    print("financial statement inputs ->", fs_inputs.build_workbook())


def cmd_briefing(args) -> None:
    from .report import briefing
    out = briefing.build()
    print("briefing charts ->", out["headroom"].parent)


def cmd_run_all(args) -> None:
    from .io.cas_lrdb import raw_path
    if not raw_path("wkcomp", "1998-07").exists():
        cmd_fetch(argparse.Namespace(force=False))
    for step in (cmd_reserve, cmd_bscr, cmd_analysis, cmd_frameworks, cmd_economic, cmd_integrated, cmd_audit,
                 cmd_export, cmd_deck, cmd_excel, cmd_fs_inputs, cmd_briefing):
        step(args)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="pccap", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-draft", action="store_true",
                        help="allow headline results that use parameters not yet verified")
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--force", action="store_true")
    for name in ("reserve", "bscr", "analysis", "frameworks", "economic", "integrated", "audit", "export",
                 "deck", "excel", "fs-inputs", "briefing", "run-all"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    {"fetch": cmd_fetch, "reserve": cmd_reserve, "bscr": cmd_bscr, "analysis": cmd_analysis,
     "frameworks": cmd_frameworks, "economic": cmd_economic, "integrated": cmd_integrated,
     "audit": cmd_audit, "export": cmd_export, "deck": cmd_deck,
     "excel": cmd_excel, "fs-inputs": cmd_fs_inputs, "briefing": cmd_briefing,
     "run-all": cmd_run_all}[args.command](args)


if __name__ == "__main__":
    main()
