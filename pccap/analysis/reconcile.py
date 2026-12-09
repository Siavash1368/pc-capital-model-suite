"""Reconciliation of the model BSCR to the disclosed group ECR and ratio.

The gap is reported as it is. Nothing is tuned to close it; the reasons listed
are the known differences between the model and a company filing.
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bscr
from ..inputs import build

REASONS = [
    "Split of premium and reserves across the 24 BSCR lines is assumed (not disclosed).",
    "No geographic diversification credit is taken (zone split not disclosed).",
    "Catastrophe charge uses a synthetic event set fitted to four disclosed zones, plus a judgemental load.",
    "Operational risk percentage, currency positions and cash counterparties are assumed.",
    "Concentration and man-made catastrophe charges are not modelled (these would raise the model figure).",
    "Reserve exposure is the disclosed EBS total spread by GAAP mix; premium exposure uses NWP only.",
]


def run(years=("ye2025", "ye2024")) -> pd.DataFrame:
    rows = []
    for y in years:
        inp = build(y)
        r = bscr.compute(inp)
        rows.append({
            "year_end": y[2:], "available_capital_disclosed": inp.available_capital,
            "model_ecr": r.required, "disclosed_ecr": inp.disclosed_ecr,
            "ecr_gap": r.required - inp.disclosed_ecr,
            "ecr_gap_pct": r.required / inp.disclosed_ecr - 1,
            "model_ratio": r.ratio, "disclosed_ratio": inp.disclosed_ratio,
            "ratio_gap_pts": (r.ratio - inp.disclosed_ratio) * 100,
            "unexplained": r.required - inp.disclosed_ecr,   # one explicit line; not allocated to causes
        })
    out = pd.DataFrame(rows)
    if len(out) == 2:
        out.attrs["model_ecr_change_pct"] = out.loc[0, "model_ecr"] / out.loc[1, "model_ecr"] - 1
        out.attrs["disclosed_ecr_change_pct"] = out.loc[0, "disclosed_ecr"] / out.loc[1, "disclosed_ecr"] - 1
    return out


def modules(year: str = "ye2025") -> pd.DataFrame:
    """Stand-alone charges by module and the path to the ECR."""
    r = bscr.compute(build(year))
    d = r.detail
    rows = [{"item": k, "amount": v} for k, v in r.by_module.items()]
    rows += [{"item": "sum of stand-alone charges", "amount": r.undiversified},
             {"item": "diversification", "amount": d["diversification"]},
             {"item": "BSCR", "amount": d["bscr"]},
             {"item": "MSM (disclosed)", "amount": d["msm"]},
             {"item": "ECR = max(MSM, BSCR)", "amount": r.required},
             {"item": "available capital (disclosed)", "amount": r.available},
             {"item": "ECR ratio", "amount": r.ratio}]
    return pd.DataFrame(rows)
