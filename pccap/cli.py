"""Command line: python -m pccap <command>

  fetch      download all public sources (writes data/raw/MANIFEST.csv)
  reserve    Schedule P reserve and premium risk study with back-test
  bscr       BSCR for the reference company and reconciliation to disclosures
  analysis   stresses, capital actions, attribution, projection
  audit      list framework parameters with source and status
  run-all    reserve + bscr + analysis + audit (fetches first if raw data is missing)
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


def cmd_audit(args) -> None:
    from .frameworks.base import audit
    df = pd.DataFrame(audit("bscr"))
    _save(df, "parameter_audit")
    print(df.groupby("status").size().to_string())
    print(df[df["status"] != "verified"][["parameter", "status"]].to_string(index=False))


def cmd_run_all(args) -> None:
    from .io.cas_lrdb import raw_path
    if not raw_path("wkcomp", "1998-07").exists():
        cmd_fetch(argparse.Namespace(force=False))
    cmd_reserve(args); cmd_bscr(args); cmd_analysis(args); cmd_audit(args)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="pccap", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--allow-draft", action="store_true",
                        help="allow headline results that use parameters not yet verified")
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--force", action="store_true")
    for name in ("reserve", "bscr", "analysis", "audit", "run-all"):
        sub.add_parser(name)
    args = parser.parse_args(argv)
    {"fetch": cmd_fetch, "reserve": cmd_reserve, "bscr": cmd_bscr, "analysis": cmd_analysis,
     "audit": cmd_audit, "run-all": cmd_run_all}[args.command](args)


if __name__ == "__main__":
    main()
