"""Charts for the README and the management summary (docs/SiriusPoint_capital_summary.md).

Built only from tables already written to reports/ by the earlier steps, so every number on a chart
can be found in a CSV. Written to reports/briefing/.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from ..io.manifest import ROOT  # noqa: E402

REPORTS = ROOT / "reports"
OUT = REPORTS / "briefing"
NAVY, BLUE, LIGHT, GREY, DGREY, RED = "#1b2a49", "#2a6f97", "#a9cce3", "#8d99ae", "#4a5568", "#c1121f"
DPI = 200

DRIVER_NAMES = {"premium_volume": "premium\nvolume", "reserve_volume": "reserve\nvolume",
                "catastrophe_exposure": "catastrophe\nexposure", "investments": "invest-\nments",
                "reinsurance_and_receivables": "reinsurance,\nreceivables"}


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GREY)
    ax.tick_params(colors=DGREY, labelsize=9)
    ax.yaxis.label.set_color(DGREY); ax.xaxis.label.set_color(DGREY)


def _save(fig, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{name}.png"
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    return path


def two_factor_shapley(avail0: float, req0: float, avail1: float, req1: float) -> tuple[float, float]:
    """Split the change in available / required (in ratio points) between its two factors,
    averaging over both orders of replacement. Returns (available effect, required effect)."""
    r = lambda a, q: a / q * 100  # noqa: E731
    avail = 0.5 * ((r(avail1, req0) - r(avail0, req0)) + (r(avail1, req1) - r(avail0, req1)))
    req = 0.5 * ((r(avail0, req1) - r(avail0, req0)) + (r(avail1, req1) - r(avail1, req0)))
    return avail, req


def disclosed_bridge(rec: pd.DataFrame) -> dict:
    """The company's disclosed ECR ratio walk between the two year-ends, from disclosed figures only."""
    y = rec.set_index("year_end")
    a0, q0 = y.loc[2024, "available_capital_disclosed"], y.loc[2024, "disclosed_ecr"]
    a1, q1 = y.loc[2025, "available_capital_disclosed"], y.loc[2025, "disclosed_ecr"]
    avail, req = two_factor_shapley(a0, q0, a1, q1)
    return {"open": a0 / q0 * 100, "close": a1 / q1 * 100, "available_pts": avail, "required_pts": req,
            "available_change": a1 - a0, "required_change": q1 - q0,
            "model_required_change": y.loc[2025, "model_ecr"] - y.loc[2024, "model_ecr"]}


HEADROOM_VIEWS = ("BSCR", "US RBC", "BCAR")
HEADROOM_TITLE = "On this model, the rating-agency view has the least headroom"


def headroom_rows(ev: pd.DataFrame, stress: pd.DataFrame) -> pd.DataFrame:
    """Base and combined-stress headroom for the views shown on the chart, least headroom last.

    Only views that apply to the company and rest on a published formula or public criteria are shown:
    the S&P-style proxy (no parameter verified) and the hypothetical group Solvency II figure are left out."""
    base = ev[ev["year_end"] == 2025].set_index("framework")
    comb = stress[stress["scenario"] == "combined"].set_index("framework")
    rows = pd.DataFrame({"headroom": base["headroom"],
                         "base_pct": base["headroom_pct_of_available"] * 100,
                         "combined_pct": comb["headroom_pct_of_available"] * 100}).loc[list(HEADROOM_VIEWS)]
    return rows.sort_values("base_pct", ascending=False)


def headroom_chart(ev: pd.DataFrame, stress: pd.DataFrame):
    """Headroom over each view's own threshold, base and combined stress, as % of available capital."""
    rows = headroom_rows(ev, stress).iloc[::-1]          # barh draws bottom-up: least headroom at the bottom
    labels = {"BSCR": "Bermuda BSCR\n(group regulator)", "US RBC": "US RBC\n(US entity, constructed)",
              "BCAR": "AM Best BCAR\n(rating agency, approximation)"}
    fig, ax = plt.subplots(figsize=(9.2, 3.9))
    for k, (fw, r) in enumerate(rows.iterrows()):
        b, c = r["base_pct"], r["combined_pct"]
        ax.barh(k + 0.19, b, height=0.36, color=NAVY)
        ax.barh(k - 0.19, c, height=0.36, color=RED if c < 0 else LIGHT)
        ax.text(b + 1, k + 0.19, f"{b:.0f}%  (USD {r['headroom']:,.0f}m)", va="center", fontsize=9, color=NAVY)
        ax.text(c + 1 if c >= 0 else c - 1, k - 0.19, f"{c:.0f}%", va="center",
                ha="left" if c >= 0 else "right", fontsize=9, color=RED if c < 0 else DGREY)
    ax.axvline(0, color=NAVY, lw=0.9)
    ax.set_yticks(range(len(rows))); ax.set_yticklabels([labels[f] for f in rows.index])
    ax.set_xlabel("Headroom over the view's own threshold, % of available capital")
    ax.set_xlim(-25, 66)
    handles = [Patch(color=NAVY, label="base, year-end 2025"),
               Patch(color=LIGHT, label="combined stress: catastrophe + spreads + reserves"),
               Patch(color=RED, label="threshold breached")]
    ax.legend(handles=handles, frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.45, -0.2),
              ncol=3)
    ax.set_title(HEADROOM_TITLE, fontsize=11, color=NAVY, loc="left")
    _style(ax)
    fig.tight_layout()
    return _save(fig, "headroom")


def bridge_chart(rec: pd.DataFrame, attr: pd.DataFrame):
    """Left: disclosed ratio walk. Right: the model's split of the growth in required capital."""
    d = disclosed_bridge(rec)
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.3), gridspec_kw={"width_ratios": [1, 1.25]})

    steps = [("year-end\n2024", d["open"], None), ("available\ncapital", d["available_pts"], BLUE),
             ("required\ncapital", d["required_pts"], RED), ("year-end\n2025", d["close"], None)]
    level = 0.0
    for k, (_, v, c) in enumerate(steps):
        if c is None:
            a.bar(k, v, color=NAVY, width=0.6)
            a.text(k, v + 2, f"{v:.0f}%", ha="center", fontsize=10, color=NAVY)
            level = v
        else:
            a.bar(k, v, bottom=level, color=c, width=0.6)
            a.text(k, max(level, level + v) + 2, f"{v:+.0f} pts", ha="center", fontsize=10, color=c)
            level += v
    a.set_xticks(range(4)); a.set_xticklabels([s[0] for s in steps])
    a.set_ylim(180, 290); a.set_ylabel("Group ECR ratio, % (axis starts at 180)")
    a.set_title("Disclosed: capital grew faster than the requirement", fontsize=10.5, color=NAVY, loc="left")
    _style(a)

    rows = attr[attr["driver"].isin(DRIVER_NAMES)].copy()
    rows = rows.sort_values("ecr_shapley", ascending=False)
    cols = [RED if v >= 0 else BLUE for v in rows["ecr_shapley"]]
    b.bar([DRIVER_NAMES[x] for x in rows["driver"]], rows["ecr_shapley"], color=cols, width=0.6)
    for k, v in enumerate(rows["ecr_shapley"]):
        b.text(k, v + (3 if v >= 0 else -9), f"{v:+.0f}", ha="center", fontsize=10,
               color=RED if v >= 0 else BLUE)
    b.axhline(0, color=NAVY, lw=0.9)
    b.set_ylim(-20, 85); b.set_ylabel("Change in model required capital, USD m")
    b.set_title(f"Model: what raised the requirement (model {d['model_required_change']:+,.0f}, "
                f"disclosed {d['required_change']:+,.0f})", fontsize=10.5, color=NAVY, loc="left")
    _style(b)
    fig.tight_layout()
    return _save(fig, "ratio_bridge")


def build() -> dict:
    rec = pd.read_csv(REPORTS / "bscr_reconciliation.csv")
    attr = pd.read_csv(REPORTS / "ratio_attribution.csv")
    ev = pd.read_csv(REPORTS / "framework_summary.csv")
    stress = pd.read_csv(REPORTS / "integrated_stress.csv")
    bridge = disclosed_bridge(rec)
    pd.DataFrame([bridge]).to_csv(REPORTS / "disclosed_ratio_bridge.csv", index=False, float_format="%.4f")
    return {"headroom": headroom_chart(ev, stress), "ratio_bridge": bridge_chart(rec, attr), "bridge": bridge}
