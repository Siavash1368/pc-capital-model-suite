"""Driver attribution of the change in ECR and ECR ratio between two year-ends.

Inputs are grouped into drivers. Two attributions are produced:
- sequential: drivers are switched from the opening to the closing value in a
  fixed order (the usual waterfall; the result depends on the order);
- Shapley: the average contribution of each driver over all orders, which does
  not depend on the order and still sums to the total change.
"""
from __future__ import annotations

from itertools import combinations
from math import factorial

import pandas as pd

from ..frameworks import bscr
from ..inputs import CompanyInputs

DRIVERS = {
    "premium_volume": ["premium_by_book"],
    "reserve_volume": ["reserve_by_book"],
    "catastrophe_exposure": ["pml_net", "pml_gross"],
    "investments": ["bonds", "cash", "equities", "asset_duration", "liability_duration"],
    "reinsurance_and_receivables": ["reinsurance_net", "largest_reinsurer_share", "receivables_due",
                                    "receivables_deferred"],
    "other": ["prior_ecr_over_liabilities", "non_usd_liabilities", "disclosed_msm"],
    # year and gaap travel with available capital: some frameworks build their own
    # available capital from the year's reported equity
    "available_capital": ["available_capital", "year", "gaap"],
}


def _state(opening: CompanyInputs, closing: CompanyInputs, switched: frozenset) -> CompanyInputs:
    out = opening.copy()
    for d in switched:
        for attr in DRIVERS[d]:
            setattr(out, attr, getattr(closing.copy(), attr))
    return out


def attribute(opening: CompanyInputs, closing: CompanyInputs, compute=None) -> pd.DataFrame:
    """compute: framework calculator returning a CapitalResult (default: BSCR)."""
    compute = compute or bscr.compute
    names = list(DRIVERS)
    n = len(names)
    cache: dict[frozenset, tuple[float, float]] = {}

    def value(s: frozenset) -> tuple[float, float]:
        if s not in cache:
            r = compute(_state(opening, closing, s))
            cache[s] = (r.required, r.ratio)
        return cache[s]

    seq, done = {}, frozenset()
    for d in names:
        nxt = done | {d}
        seq[d] = tuple(b - a for a, b in zip(value(done), value(nxt)))
        done = nxt

    shap = {d: [0.0, 0.0] for d in names}
    for d in names:
        others = [x for x in names if x != d]
        for k in range(n):
            w = factorial(k) * factorial(n - k - 1) / factorial(n)
            for combo in combinations(others, k):
                s = frozenset(combo)
                a, b = value(s), value(s | {d})
                shap[d][0] += w * (b[0] - a[0])
                shap[d][1] += w * (b[1] - a[1])

    rows = [{"driver": d, "ecr_sequential": seq[d][0], "ecr_shapley": shap[d][0],
             "ratio_pts_sequential": seq[d][1] * 100, "ratio_pts_shapley": shap[d][1] * 100} for d in names]
    out = pd.DataFrame(rows)
    start, end = value(frozenset()), value(frozenset(names))
    out.attrs.update({"ecr_open": start[0], "ecr_close": end[0], "ratio_open": start[1], "ratio_close": end[1]})
    return out
