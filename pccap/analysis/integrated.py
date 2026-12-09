"""Capital management across all frameworks.

Every framework is measured against its own threshold (config/scenarios.yaml):
headroom = available capital - capital needed to meet the threshold. The
binding constraint is the framework with the smallest headroom as a share of
its own available capital, among the frameworks that actually apply to the
company (the group-level Solvency II view is a hypothetical lens and is shown
but not eligible). Frameworks differ in scope and in how far they are
verified, which the table carries with it:

  BSCR          group, published standard formula, factors verified
  Solvency II   group viewed through the EU standard formula (hypothetical lens)
  US RBC        a US legal entity built from assumptions, not the group
  BCAR          approximation from published AM Best criteria
  S&P proxy     public-data proxy; no S&P parameter verified
"""
from __future__ import annotations

import pandas as pd

from ..frameworks import bcar, bscr, naic_rbc, solvency2, sp
from ..frameworks.base import CapitalResult
from ..inputs import CompanyInputs, assumption, load_yaml, val
from . import actions as A
from . import attribution, stress

FRAMEWORKS = {
    "BSCR": {"compute": bscr.compute, "scope": "group", "basis": "published formula, verified factors",
             "applies": True},
    # the group is supervised by the BMA, not under Solvency II; only the Swedish entity is
    "Solvency II": {"compute": solvency2.compute, "scope": "group (hypothetical lens)",
                    "basis": "published formula, verified factors, simplified catastrophe", "applies": False},
    "US RBC": {"compute": naic_rbc.compute, "scope": "US legal entity (constructed)",
               "basis": "published formula, 2022 factors, entity inputs assumed", "applies": True},
    "BCAR": {"compute": bcar.compute, "scope": "group", "basis": "approximation from published criteria",
             "applies": True},
    "S&P proxy": {"compute": sp.compute, "scope": "group", "basis": "public-data proxy, nothing verified",
                  "applies": True},
}


def threshold_capital(name: str, r: CapitalResult) -> float:
    """Capital needed to meet the framework's threshold."""
    t = load_yaml("scenarios.yaml")["thresholds"][name]
    if "multiple_of_required" in t:
        return t["multiple_of_required"] * r.required
    if "bcar_floor" in t:        # (AC - NRC) / AC >= floor  <=>  AC >= NRC / (1 - floor)
        return r.required / (1 - t["bcar_floor"] / 100.0)
    return float(r.detail["requirement"][t["level"]])


def metric(name: str, r: CapitalResult) -> tuple[float, str]:
    """The number each framework is usually quoted in."""
    if name == "BCAR":
        return float(r.detail["bcar"][99.6]), "BCAR at 99.6"
    if name == "US RBC":
        return r.ratio * 100, "TAC / ACL, %"
    if name == "S&P proxy":
        t = load_yaml("scenarios.yaml")["thresholds"][name]["level"]
        return r.available / float(r.detail["requirement"][t]) * 100, f"TAC / requirement at {t}%, %"
    return r.ratio * 100, "available / required, %"


def evaluate(inp: CompanyInputs, frameworks=None) -> pd.DataFrame:
    rows = []
    th = load_yaml("scenarios.yaml")["thresholds"]
    for name in frameworks or FRAMEWORKS:
        spec = FRAMEWORKS[name]
        r = spec["compute"](inp)
        need = threshold_capital(name, r)
        m, mlabel = metric(name, r)
        rows.append({"framework": name, "scope": spec["scope"], "basis": spec["basis"],
                     "applies_to_the_company": spec["applies"],
                     "required": r.required, "available": r.available, "metric": m, "metric_definition": mlabel,
                     "threshold": th[name]["label"], "threshold_capital": need,
                     "headroom": r.available - need, "headroom_pct_of_available": (r.available - need) / r.available,
                     "unverified_parameters_used": len(r.unverified_params)})
    out = pd.DataFrame(rows)
    # binding constraint: smallest relative headroom among frameworks that apply to the company
    pool = out[out["applies_to_the_company"]] if out["applies_to_the_company"].any() else out
    out["binding"] = out.index == pool["headroom_pct_of_available"].idxmin()
    return out


def _scenario_table(inp: CompanyInputs, cases: list[tuple[str, CompanyInputs]]) -> pd.DataFrame:
    base = evaluate(inp).set_index("framework")
    frames = []
    for label, state in [("base", inp)] + cases:
        df = evaluate(state)
        df.insert(0, "scenario", label)
        df["change_in_required"] = df["framework"].map(base["required"]).rsub(df["required"])
        df["change_in_available"] = df["framework"].map(base["available"]).rsub(df["available"])
        df["change_in_metric"] = df["framework"].map(base["metric"]).rsub(df["metric"])
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def stress_all(inp: CompanyInputs) -> pd.DataFrame:
    cfg = load_yaml("scenarios.yaml")["stresses"]
    return _scenario_table(inp, [(name, stress.apply(inp, name)) for name in cfg])


def action_cases(inp: CompanyInputs) -> list[tuple[str, CompanyInputs, str]]:
    a = load_yaml("scenarios.yaml")["actions"]
    qs, g, ci = a["quota_share"], a["growth"], a["capital_issuance"]
    hyp, dis = "hypothetical terms", "disclosed event, modelled effect"
    return [
        (f"LPT of run-off reserves ({a['lpt']['book']})", A.lpt(inp, **a["lpt"]), hyp),
        (f"{int(qs['cession'] * 100)}% quota share of {qs['book']}", A.quota_share(inp, **qs), hyp),
        (f"dividend or buyback of {a['dividend']['amount']:.0f}", A.dividend(inp, **a["dividend"]), hyp),
        (f"{int(g['pct'] * 100)}% growth of {g['book']}", A.growth(inp, **g), hyp),
        ("acquisition of a casualty book", A.acquisition(inp, **a["acquisition"]), hyp),
        (f"debt or hybrid issuance of {ci['amount']:.0f}", A.capital_issuance(inp, **ci), hyp),
        (f"redemption of {a['preference_share_redemption']['amount']:.0f} of preference shares",
         A.preference_share_redemption(inp, **a["preference_share_redemption"]), dis),
    ]


def actions_all(inp: CompanyInputs) -> pd.DataFrame:
    cases = action_cases(inp)
    out = _scenario_table(inp, [(label, state) for label, state, _ in cases])
    out["terms"] = out["scenario"].map({label: kind for label, _, kind in cases}).fillna("")
    return out


def binding(table: pd.DataFrame) -> pd.DataFrame:
    """One row per scenario: the binding framework and its headroom."""
    idx = table[table["binding"]].groupby("scenario", sort=False)["headroom_pct_of_available"].idxmin()
    cols = ["scenario", "framework", "metric", "metric_definition", "headroom", "headroom_pct_of_available"]
    out = table.loc[idx, cols].rename(columns={"framework": "binding_framework"})
    breaches = table[table["headroom"] < 0].groupby("scenario")["framework"].apply(", ".join)
    out["thresholds_breached"] = out["scenario"].map(breaches).fillna("none")
    return out.reset_index(drop=True)


def attribution_all(opening: CompanyInputs, closing: CompanyInputs) -> pd.DataFrame:
    frames = []
    for name, spec in FRAMEWORKS.items():
        at = attribution.attribute(opening, closing, spec["compute"])
        at.insert(0, "framework", name)
        at["required_open"], at["required_close"] = at.attrs["ecr_open"], at.attrs["ecr_close"]
        frames.append(at.rename(columns={"ecr_sequential": "required_sequential", "ecr_shapley": "required_shapley"}))
    return pd.concat(frames, ignore_index=True)


def projection_all(inp: CompanyInputs) -> pd.DataFrame:
    """Three-year plan projection with every framework recomputed each year."""
    cfg = load_yaml("scenarios.yaml")["projection"]
    rows = []
    for plan_name, plan in cfg["plans"].items():
        cur = inp.copy()
        invested = cur.total_bonds + cur.cash + sum(cur.equities.values())
        for t in range(cfg["years"] + 1):
            net = float("nan")
            if t > 0:
                g = plan["nwp_growth"]
                nwp = sum(cur.premium_by_book.values())
                pre_tax = nwp * (1 - plan["combined_ratio"]) + invested * plan["investment_yield"] - cfg["interest_expense"]
                net = pre_tax * (1 - cur.tax_rate)
                retained = net * (1 - plan["payout_ratio"])
                cur.premium_by_book = {k: v * (1 + g) for k, v in cur.premium_by_book.items()}
                cur.reserve_by_book = {k: v * (1 + g * cfg["reserve_to_premium_growth"])
                                       for k, v in cur.reserve_by_book.items()}
                scale = 1 + retained / invested
                for buckets in cur.bonds.values():
                    for r in buckets:
                        buckets[r] *= scale
                invested *= scale
                cur.available_capital += retained
            df = evaluate(cur)
            df.insert(0, "year", t)
            df.insert(0, "plan", plan_name)
            df["nwp"], df["net_income"] = sum(cur.premium_by_book.values()), net
            rows.append(df)
    return pd.concat(rows, ignore_index=True)


def capital_efficiency(inp: CompanyInputs) -> pd.DataFrame:
    """Return on capital: disclosed net income to common over each framework's
    required and threshold capital, and over GAAP common equity."""
    inc = load_yaml("reference_company.yaml")[inp.year]["income_statement"]
    ni = val(inc["net_income_available_to_common_shareholders"])
    ev = evaluate(inp)
    rows = [{"basis": f"{r.framework}: required capital", "capital": r.required, "scope": r.scope,
             "net_income_to_common_disclosed": ni, "return": ni / r.required}
            for r in ev.itertuples() if r.framework != "US RBC"]
    rows += [{"basis": f"{r.framework}: capital at threshold", "capital": r.threshold_capital, "scope": r.scope,
              "net_income_to_common_disclosed": ni, "return": ni / r.threshold_capital}
             for r in ev.itertuples() if r.framework != "US RBC"]
    ce = inp.gaap["common_shareholders_equity"]
    rows.append({"basis": "US GAAP common shareholders' equity (disclosed)", "capital": ce, "scope": "group",
                 "net_income_to_common_disclosed": ni, "return": ni / ce})
    target = assumption("management", "target_ecr_ratio")
    b = bscr.compute(inp)
    rows.append({"basis": f"BSCR at the illustrative {target:.0%} management target", "capital": target * b.required,
                 "scope": "group", "net_income_to_common_disclosed": ni, "return": ni / (target * b.required)})
    return pd.DataFrame(rows)
