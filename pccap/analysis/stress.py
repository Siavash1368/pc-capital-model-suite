"""Stress and scenario tests on the BSCR ratio.

Each stress changes the inputs (exposures and available capital) and the
calculator is rerun. Losses reduce available capital after tax. Sizes are in
config/scenarios.yaml.
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bscr
from ..inputs import CompanyInputs, load_yaml


def _hit(inp: CompanyInputs, pre_tax_loss: float) -> None:
    inp.available_capital -= pre_tax_loss * (1 - inp.tax_rate)


def cat_event(inp: CompanyInputs, return_period: int = 250) -> CompanyInputs:
    """Annual aggregate net cat loss at the return period; the unpaid loss is
    added to property catastrophe reserves."""
    out = inp.copy()
    loss = bscr.cat_metrics(inp)[f"aep_{return_period}"]
    _hit(out, loss)
    out.reserve_by_book["re_property_catastrophe"] += loss
    return out


def reserve_deterioration(inp: CompanyInputs, pct: float = 0.10) -> CompanyInputs:
    out = inp.copy()
    _hit(out, pct * sum(inp.reserve_by_book.values()))
    out.reserve_by_book = {k: v * (1 + pct) for k, v in inp.reserve_by_book.items()}
    return out


def spreads_up(inp: CompanyInputs, bp: float = 200) -> CompanyInputs:
    """Mark-to-market loss = spread duration x shock on all bonds except
    government bonds (BSCR rating 0). Spread duration = asset duration."""
    out = inp.copy()
    fall = inp.asset_duration * bp / 10_000
    loss = 0.0
    for cls, buckets in out.bonds.items():
        for r in list(buckets):
            if r == 0:
                continue
            loss += buckets[r] * fall
            buckets[r] *= 1 - fall
    _hit(out, loss)
    return out


def equities_down(inp: CompanyInputs, pct: float = 0.30) -> CompanyInputs:
    out = inp.copy()
    _hit(out, pct * sum(inp.equities.values()))
    out.equities = {k: v * (1 - pct) for k, v in inp.equities.items()}
    return out


def rates_shift(inp: CompanyInputs, bp: float = 100) -> CompanyInputs:
    """Parallel shift. Bonds lose duration x shift; discounted (EBS) loss
    reserves fall by liability duration x shift, which offsets part of it."""
    out = inp.copy()
    d = bp / 10_000
    asset_loss = inp.total_bonds * inp.asset_duration * d
    liab_gain = sum(inp.reserve_by_book.values()) * inp.liability_duration * d
    for buckets in out.bonds.values():
        for r in buckets:
            buckets[r] *= 1 - inp.asset_duration * d
    out.reserve_by_book = {k: v * (1 - inp.liability_duration * d) for k, v in inp.reserve_by_book.items()}
    _hit(out, asset_loss - liab_gain)
    return out


def reinsurer_downgrade(inp: CompanyInputs, notches: int = 2) -> CompanyInputs:
    """Reinsurers rated A and below (BSCR rating 3 and worse) move down by the
    given number of BSCR rating classes."""
    out = inp.copy()
    moved: dict[int, float] = {}
    for r, mv in inp.reinsurance_net.items():
        new = min(r + notches, 8) if r >= 3 else r
        moved[new] = moved.get(new, 0.0) + mv
    out.reinsurance_net = moved
    return out


STRESS_FUNCS = {
    "cat_1_in_250": lambda i, s: cat_event(i, s["return_period"]),
    "reserve_deterioration": lambda i, s: reserve_deterioration(i, s["pct"]),
    "spreads_up": lambda i, s: spreads_up(i, s["bp"]),
    "equities_down": lambda i, s: equities_down(i, s["pct"]),
    "rates_up": lambda i, s: rates_shift(i, s["bp"]),
    "rates_down": lambda i, s: rates_shift(i, s["bp"]),
    "reinsurer_downgrade": lambda i, s: reinsurer_downgrade(i, s["notches"]),
}


def apply(inp: CompanyInputs, name: str, spec: dict | None = None) -> CompanyInputs:
    cfg = load_yaml("scenarios.yaml")["stresses"]
    spec = spec or cfg[name]
    if name == "combined":
        out = inp
        for comp in spec["components"]:
            out = apply(out, comp)
        return out
    return STRESS_FUNCS[name](inp, spec)


def run(inp: CompanyInputs) -> pd.DataFrame:
    cfg = load_yaml("scenarios.yaml")["stresses"]
    base = bscr.compute(inp)
    rows = [{"scenario": "base", "available": base.available, "ecr": base.required, "ratio": base.ratio}]
    for name in cfg:
        r = bscr.compute(apply(inp, name))
        rows.append({"scenario": name, "available": r.available, "ecr": r.required, "ratio": r.ratio})
    for pct in cfg["reserve_deterioration"].get("sensitivities", []):
        r = bscr.compute(reserve_deterioration(inp, pct))
        rows.append({"scenario": f"reserve_deterioration_{int(pct * 100)}pct", "available": r.available,
                     "ecr": r.required, "ratio": r.ratio})
    out = pd.DataFrame(rows)
    out["change_in_available"] = out["available"] - base.available
    out["change_in_ecr"] = out["ecr"] - base.required
    out["change_in_ratio_pts"] = (out["ratio"] - base.ratio) * 100
    out["above_target_capital_level"] = out["ratio"] >= 1.2
    return out
