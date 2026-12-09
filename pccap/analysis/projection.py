"""Three-year projection of available capital, ECR and the ECR ratio.

A deliberately simple plan model: premium grows at a plan rate, reserves grow
at a fraction of that rate, earnings = underwriting result + investment income
- interest, taxed, less a payout. Investments grow with retained earnings.
Plan inputs are in config/scenarios.yaml and are illustrative.
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bscr
from ..inputs import CompanyInputs, assumption, load_yaml


def project(inp: CompanyInputs, plan: dict, years: int, reserve_beta: float,
            interest_expense: float) -> list[dict]:
    cur = inp.copy()
    target = assumption("management", "target_ecr_ratio")
    base = bscr.compute(cur)
    rows = [{"year": 0, "nwp": sum(cur.premium_by_book.values()), "net_income": float("nan"),
             "available": base.available, "ecr": base.required, "ratio": base.ratio,
             "buffer_over_target": base.available - target * base.required}]
    invested = cur.total_bonds + cur.cash + sum(cur.equities.values())
    for t in range(1, years + 1):
        g = plan["nwp_growth"]
        nwp = sum(cur.premium_by_book.values())
        uw = nwp * (1 - plan["combined_ratio"])
        pre_tax = uw + invested * plan["investment_yield"] - interest_expense
        net = pre_tax * (1 - cur.tax_rate)
        retained = net * (1 - plan["payout_ratio"])
        cur.premium_by_book = {k: v * (1 + g) for k, v in cur.premium_by_book.items()}
        cur.reserve_by_book = {k: v * (1 + g * reserve_beta) for k, v in cur.reserve_by_book.items()}
        scale = 1 + retained / invested
        for buckets in cur.bonds.values():
            for r in buckets:
                buckets[r] *= scale
        invested *= scale
        cur.available_capital += retained
        res = bscr.compute(cur)
        rows.append({"year": t, "nwp": sum(cur.premium_by_book.values()), "net_income": net,
                     "available": res.available, "ecr": res.required, "ratio": res.ratio,
                     "buffer_over_target": res.available - target * res.required})
    return rows


def run(inp: CompanyInputs) -> pd.DataFrame:
    cfg = load_yaml("scenarios.yaml")["projection"]
    frames = []
    for name, plan in cfg["plans"].items():
        df = pd.DataFrame(project(inp, plan, cfg["years"], cfg["reserve_to_premium_growth"],
                                  cfg["interest_expense"]))
        df.insert(0, "plan", name)
        frames.append(df)
    return pd.concat(frames, ignore_index=True)
