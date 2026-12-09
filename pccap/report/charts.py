"""Charts written to reports/."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from ..io.manifest import ROOT  # noqa: E402

REPORTS = ROOT / "reports"
BLUE, RED, GREY, GREEN = "#2a6f97", "#c1121f", "#8d99ae", "#588157"


def modules_chart(mod: pd.DataFrame, year: str) -> None:
    risks = mod.iloc[:10]
    risks = risks[risks["amount"] > 0].sort_values("amount")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh(risks["item"], risks["amount"], color=BLUE)
    for y, v in enumerate(risks["amount"]):
        ax.text(v + 8, y, f"{v:,.0f}", va="center", fontsize=8)
    get = mod.set_index("item")["amount"]
    ax.set_title(f"Model BSCR by risk module, year-end {year} (USD m)\n"
                 f"stand-alone sum {get['sum of stand-alone charges']:,.0f}, diversification "
                 f"{get['diversification']:,.0f}, BSCR {get['BSCR']:,.0f}", fontsize=10)
    ax.set_xlabel("Stand-alone charge before diversification")
    fig.tight_layout(); fig.savefig(REPORTS / "bscr_modules.png", dpi=150); plt.close(fig)


def waterfall_chart(attr: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.5))
    start, end = attr.attrs["ratio_open"] * 100, attr.attrs["ratio_close"] * 100
    labels, level = ["YE2024 (model)"], start
    ax.bar(0, start, color=GREY)
    ax.text(0, start + 2, f"{start:.0f}%", ha="center", fontsize=8)
    for k, row in enumerate(attr.itertuples(), start=1):
        d = row.ratio_pts_shapley
        ax.bar(k, d, bottom=level, color=GREEN if d >= 0 else RED)
        ax.text(k, level + d + (2 if d >= 0 else -8), f"{d:+.1f}", ha="center", fontsize=8)
        level += d
        labels.append(row.driver.replace("_", "\n"))
    ax.bar(len(attr) + 1, end, color=GREY)
    ax.text(len(attr) + 1, end + 2, f"{end:.0f}%", ha="center", fontsize=8)
    labels.append("YE2025 (model)")
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylim(150, max(start, end, level) + 30)
    ax.set_ylabel("ECR ratio, %")
    ax.set_title("What moved the model ECR ratio, YE2024 to YE2025 (Shapley attribution, points)", fontsize=10)
    fig.tight_layout(); fig.savefig(REPORTS / "ratio_waterfall.png", dpi=150); plt.close(fig)


def stress_chart(st: pd.DataFrame) -> None:
    s = st[~st["scenario"].str.contains("pct")].copy()
    fig, ax = plt.subplots(figsize=(9, 4.5))
    colors = [GREY if n == "base" else (RED if n == "combined" else BLUE) for n in s["scenario"]]
    ax.bar(s["scenario"].str.replace("_", "\n"), s["ratio"] * 100, color=colors)
    for x, v in enumerate(s["ratio"] * 100):
        ax.text(x, v + 3, f"{v:.0f}%", ha="center", fontsize=8)
    ax.axhline(120, color="black", ls="--", lw=0.8)
    ax.text(len(s) - 0.5, 123, "BMA target capital level 120%", ha="right", fontsize=8)
    ax.set_ylabel("Model ECR ratio, %")
    ax.set_title("Model ECR ratio under stress, year-end 2025", fontsize=10)
    ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout(); fig.savefig(REPORTS / "stress_ratios.png", dpi=150); plt.close(fig)


def projection_chart(proj: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for (name, g), c in zip(proj.groupby("plan", sort=False), [BLUE, GREEN, RED]):
        ax.plot(g["year"], g["ratio"] * 100, marker="o", color=c, label=name)
    ax.axhline(200, color="black", ls="--", lw=0.8)
    ax.text(0.02, 202, "illustrative management target 200%", fontsize=8)
    ax.set_xticks(sorted(proj["year"].unique()))
    ax.set_xlabel("Projection year"); ax.set_ylabel("Model ECR ratio, %")
    ax.set_title("Three-year projection of the model ECR ratio", fontsize=10)
    ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(REPORTS / "projection.png", dpi=150); plt.close(fig)


def economic_chart(by_cat: pd.DataFrame, summary: pd.DataFrame) -> None:
    t = by_cat[by_cat["level"] == 0.99]
    x = range(len(t))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar([i - 0.2 for i in x], t["standalone_tvar"], width=0.4, color=GREY, label="stand-alone")
    ax.bar([i + 0.2 for i in x], t["euler_tvar"], width=0.4, color=BLUE, label="allocated (Euler)")
    ax.set_xticks(list(x)); ax.set_xticklabels(t["category"], fontsize=8)
    s = summary.set_index("item")["amount"]
    ax.set_title("Economic capital by risk, 99% TVaR (USD m): stand-alone "
                 f"{s['stand-alone sum, 99% TVaR']:,.0f}, diversified "
                 f"{s['economic capital, 99% TVaR (BSCR calibration measure)']:,.0f}", fontsize=10)
    ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(REPORTS / "economic_capital.png", dpi=150); plt.close(fig)


def framework_chart(ev: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.5))
    x = range(len(ev))
    ax.bar([i - 0.27 for i in x], ev["required"], width=0.27, color=RED, label="required")
    ax.bar(list(x), ev["threshold_capital"], width=0.27, color=GREY, label="needed at threshold")
    ax.bar([i + 0.27 for i in x], ev["available"], width=0.27, color=BLUE, label="available")
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{f}\n({s})" for f, s in zip(ev["framework"], ev["scope"])], fontsize=7)
    ax.set_ylabel("USD m")
    ax.set_title("Required, threshold and available capital by framework, year-end 2025", fontsize=10)
    ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(REPORTS / "frameworks.png", dpi=150); plt.close(fig)


def integrated_stress_chart(st: pd.DataFrame) -> None:
    piv = st.pivot(index="scenario", columns="framework", values="headroom_pct_of_available") * 100
    order = [s for s in st["scenario"].unique()]
    piv = piv.loc[order]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    w = 0.16
    for k, (name, c) in enumerate(zip(piv.columns, [BLUE, GREEN, RED, GREY, "#e09f3e"])):
        ax.bar([i + (k - 2) * w for i in range(len(piv))], piv[name], width=w, label=name, color=c)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(range(len(piv))); ax.set_xticklabels([s.replace("_", "\n") for s in piv.index], fontsize=8)
    ax.set_ylabel("Headroom over threshold, % of available capital")
    ax.set_title("Headroom over each framework's threshold under stress, year-end 2025", fontsize=10)
    ax.legend(frameon=False, fontsize=8, ncol=5)
    fig.tight_layout(); fig.savefig(REPORTS / "integrated_stress.png", dpi=150); plt.close(fig)
