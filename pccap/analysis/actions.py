"""Capital actions: quota share, loss portfolio transfer, dividend, acquisition.

Each action returns changed inputs; `evaluate` reruns the BSCR and reports the
change in required and available capital, the ratio, and the capital released
if the base ratio is held. Parameters are in config/scenarios.yaml and are
illustrative, not terms of any real transaction.
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bscr
from ..inputs import CompanyInputs, load_yaml


def quota_share(inp: CompanyInputs, book: str, cession: float, expected_loss_ratio: float = 0.65,
                reinsurer_bscr_rating: int = 3, **_) -> CompanyInputs:
    """Prospective quota share on one book: next year's net premium falls by
    the ceded share; reserves for past years stay. The recoverable that builds
    up in year one (ceded premium x expected loss ratio) adds credit risk."""
    out = inp.copy()
    ceded = inp.premium_by_book[book] * cession
    out.premium_by_book[book] -= ceded
    r = int(reinsurer_bscr_rating)
    out.reinsurance_net[r] = out.reinsurance_net.get(r, 0.0) + ceded * expected_loss_ratio
    return out


def lpt(inp: CompanyInputs, book: str, share: float = 1.0, premium_over_reserves: float = 0.05,
        collateral_share: float = 0.90, counterparty_bscr_rating: int = 4, **_) -> CompanyInputs:
    """Loss portfolio transfer: reserves of the book are ceded. Reserve risk on
    them goes; the uncollateralised recoverable adds credit risk; the price
    above the reserves ceded is a loss at inception (after tax)."""
    out = inp.copy()
    ceded = inp.reserve_by_book[book] * share
    out.reserve_by_book[book] -= ceded
    r = int(counterparty_bscr_rating)
    out.reinsurance_net[r] = out.reinsurance_net.get(r, 0.0) + ceded * (1 - collateral_share)
    out.available_capital -= ceded * premium_over_reserves * (1 - inp.tax_rate)
    return out


def dividend(inp: CompanyInputs, amount: float, **_) -> CompanyInputs:
    out = inp.copy()
    out.available_capital -= amount
    return out


def acquisition(inp: CompanyInputs, premium_by_book: dict, reserve_by_book: dict, price: float,
                net_assets_acquired: float, **_) -> CompanyInputs:
    """Cash acquisition of a book: exposures are added; goodwill and intangibles
    (price less net assets acquired) are deducted from available capital."""
    out = inp.copy()
    for b, v in premium_by_book.items():
        out.premium_by_book[b] += v
    for b, v in reserve_by_book.items():
        out.reserve_by_book[b] += v
    out.available_capital -= max(price - net_assets_acquired, 0.0)
    return out


def growth(inp: CompanyInputs, book: str, pct: float, reserve_build: float = 0.6, **_) -> CompanyInputs:
    """Organic growth of one book: premium up by pct; reserves of the book up by
    reserve_build x pct (reserves build more slowly than premium)."""
    out = inp.copy()
    out.premium_by_book[book] *= 1 + pct
    out.reserve_by_book[book] *= 1 + pct * reserve_build
    return out


def capital_issuance(inp: CompanyInputs, amount: float, eligible_share: float = 1.0, **_) -> CompanyInputs:
    """Debt or hybrid issuance: available capital rises by the eligible share of
    the proceeds. Tiering limits and rating-agency hybrid limits are not modelled;
    eligible_share is the user's estimate of the capital credit."""
    out = inp.copy()
    out.available_capital += amount * eligible_share
    return out


def preference_share_redemption(inp: CompanyInputs, amount: float, **_) -> CompanyInputs:
    """Capital restructuring: redemption of preference shares for cash."""
    out = inp.copy()
    out.available_capital -= amount
    return out


def evaluate(inp: CompanyInputs, after: CompanyInputs, label: str) -> dict:
    b, a = bscr.compute(inp), bscr.compute(after)
    d_ecr, d_av = a.required - b.required, a.available - b.available
    return {"action": label, "ecr_before": b.required, "ecr_after": a.required, "change_in_ecr": d_ecr,
            "change_in_available": d_av, "ratio_before": b.ratio, "ratio_after": a.ratio,
            # capital that could be released while keeping the base ratio
            "capital_released_at_base_ratio": a.available - b.ratio * a.required,
            "reserve_charge_change": a.by_module["reserve"] - b.by_module["reserve"],
            "premium_charge_change": a.by_module["premium"] - b.by_module["premium"],
            "credit_charge_change": a.by_module["credit"] - b.by_module["credit"]}


def run(inp: CompanyInputs) -> pd.DataFrame:
    cfg = load_yaml("scenarios.yaml")
    a = cfg["actions"]
    rows = [
        evaluate(inp, quota_share(inp, **a["quota_share"]),
                 f"{int(a['quota_share']['cession'] * 100)}% quota share, {a['quota_share']['book']}"),
        evaluate(inp, lpt(inp, **a["lpt"]), f"LPT of {a['lpt']['book']} reserves"),
        evaluate(inp, dividend(inp, **a["dividend"]), f"dividend / buyback of {a['dividend']['amount']:.0f}"),
        evaluate(inp, acquisition(inp, **a["acquisition"]), "acquisition of a casualty book"),
    ]
    out = pd.DataFrame(rows)
    qs = a["quota_share"]
    ceded = inp.premium_by_book[qs["book"]] * qs["cession"]
    out.loc[0, "annual_margin_given_up"] = ceded * qs["ceded_margin"]
    out.loc[0, "cost_of_capital_saved"] = -out.loc[0, "change_in_ecr"] * out.loc[0, "ratio_before"] * cfg["cost_of_capital"]
    return out
