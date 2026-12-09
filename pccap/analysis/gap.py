"""Investigation of the gap between the model ECR and the disclosed ECR.

The model is not tuned. Instead, each assumption that could explain part of
the gap is switched to a plausible alternative, one at a time, and the effect
on the model ECR is recorded. The table shows how large each source of
uncertainty is relative to the gap; it does not claim to identify the cause.
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bscr
from ..inputs import CompanyInputs, load_yaml, val


def _region_shares(year: str) -> list[float]:
    loc = load_yaml("reference_company.yaml")[year]["premiums"]["net_written_premium_by_underwriting_location"]
    x = [max(val(v["total"]), 0.0) for v in loc.values()]
    return [v / sum(x) for v in x]


def geographic_factor(shares: list[float], reduction: float = 0.25) -> float:
    """Diversification multiplier 1 - reduction x (1 - sum of squared zone shares):
    1.0 for a single-zone book, approaching 1 - reduction for an evenly spread one."""
    hhi = sum(s * s for s in shares)
    return 1 - reduction * (1 - hhi)


def _scaled(inp: CompanyInputs, factor: float) -> CompanyInputs:
    out = inp.copy()
    out.premium_by_book = {k: v * factor for k, v in inp.premium_by_book.items()}
    out.reserve_by_book = {k: v * factor for k, v in inp.reserve_by_book.items()}
    return out


def _remap(inp: CompanyInputs, changes: dict[str, dict[str, float]]) -> CompanyInputs:
    out = inp.copy()
    out.line_mapping = {**inp.line_mapping, **changes}
    return out


def _set(inp: CompanyInputs, **attrs) -> CompanyInputs:
    out = inp.copy()
    for k, v in attrs.items():
        setattr(out, k, v)
    return out


def _cat_load(inp: CompanyInputs, load: float) -> CompanyInputs:
    out = inp.copy()
    out.cat = {**inp.cat, "other_zones_load": load}
    return out


def _unrated_to(inp: CompanyInputs, rating: int) -> CompanyInputs:
    out = inp.copy()
    ref = load_yaml("reference_company.yaml")[inp.year]["reinsurance"]["recoverable_by_rating"]
    nr = val(ref["not_rated"]["net_of_collateral"])
    r = dict(inp.reinsurance_net)
    r[4] = r.get(4, 0.0) - nr
    r[rating] = r.get(rating, 0.0) + nr
    out.reinsurance_net = {k: v for k, v in r.items() if abs(v) > 1e-9}
    return out


def alternatives(inp: CompanyInputs) -> list[tuple[str, str, CompanyInputs]]:
    geo = geographic_factor(_region_shares(inp.year))
    return [
        ("geographic diversification",
         f"three disclosed underwriting regions as zones, multiplier {geo:.3f} on premium and reserve exposure",
         _scaled(inp, geo)),
        ("line mapping: casualty less US",
         "insurance and reinsurance casualty mapped 50% international casualty, rest US casualty",
         _remap(inp, {"ins_casualty": {"us_casualty": 0.5, "international_casualty_non_motor": 0.5},
                      "re_casualty": {"us_casualty": 0.5, "international_casualty_non_motor": 0.5}})),
        ("line mapping: casualty all non-proportional US",
         "reinsurance casualty mapped 100% US casualty non-proportional (highest factors)",
         _remap(inp, {"re_casualty": {"us_casualty_non_proportional": 1.0}})),
        ("line mapping: specialty as structured / other",
         "other specialties mapped 50% US specialty, 50% credit and surety",
         _remap(inp, {"ins_other_specialties": {"us_specialty": 0.5, "credit_surety": 0.5},
                      "re_other_specialties": {"us_specialty": 0.5, "credit_surety": 0.5}})),
        ("line mapping: A&H as personal accident",
         "accident and health mapped to personal accident (factors 34.1% / 29.7%) instead of health (15.0% / 12.5%)",
         _remap(inp, {"ins_accident_health": {"personal_accident": 1.0}})),
        ("run-off reserves as structured / finite",
         "run-off reserves subject to loss portfolio transfers mapped to structured and finite reinsurance (24.1%)",
         _remap(inp, {"corporate_runoff": {"structured_finite_reinsurance": 1.0}})),
        ("operational risk 1%", "best score on the grid", _set(inp, operational_pct=0.01)),
        ("operational risk 9%", "mid-grid score", _set(inp, operational_pct=0.09)),
        ("currency charge zero", "no proxy-BSCR currency charge", _set(inp, non_usd_liabilities=0.0)),
        ("catastrophe: no load for other zones", "four disclosed zones only", _cat_load(inp, 0.0)),
        ("catastrophe: 40% load for other zones", "double the base load", _cat_load(inp, 0.40)),
        ("unrated reinsurers at BSCR rating 8", "not treated as regulated reinsurers", _unrated_to(inp, 8)),
        ("liability duration 2 years", "asset-liability duration gap of 1.2 years", _set(inp, liability_duration=2.0)),
    ]


def run(year: str = "ye2025") -> pd.DataFrame:
    from ..inputs import build
    inp = build(year)
    base = bscr.compute(inp)
    gap = base.required - inp.disclosed_ecr
    rows = [{"alternative": "base model", "description": "as in config/assumptions.yaml", "model_ecr": base.required,
             "change_in_ecr": 0.0, "share_of_gap_closed": 0.0, "gap_to_disclosed_after": gap}]
    for label, desc, alt in alternatives(inp):
        r = bscr.compute(alt)
        d = r.required - base.required
        rows.append({"alternative": label, "description": desc, "model_ecr": r.required, "change_in_ecr": d,
                     "share_of_gap_closed": -d / gap if gap else float("nan"),
                     "gap_to_disclosed_after": r.required - inp.disclosed_ecr})
    out = pd.DataFrame(rows)
    out.attrs.update({"disclosed_ecr": inp.disclosed_ecr, "gap": gap, "year": year})
    return out
