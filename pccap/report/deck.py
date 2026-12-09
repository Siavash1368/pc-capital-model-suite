"""Board deck (PowerPoint) generated from the model results.

Every figure on a slide is computed when the deck is built: `collect()` runs the
model functions, the slide functions format what it returns. Nothing numeric is
typed in, apart from one quoted company statement that is shown as a comparison
and labelled as such. Charts are written to reports/deck_assets/.
"""
from __future__ import annotations

import math
import textwrap
from pathlib import Path
from types import SimpleNamespace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.oxml.xmlchemy import OxmlElement  # noqa: E402
from pptx.util import Emu, Inches, Pt  # noqa: E402

from ..io.manifest import ROOT  # noqa: E402

REPORTS = ROOT / "reports"
ASSETS = REPORTS / "deck_assets"

NAVY, BLUE, LIGHT, GREY, DGREY, RED = "#1b2a49", "#2a6f97", "#a9cce3", "#8d99ae", "#4a5568", "#c1121f"
TINT, RULE = "#e8f1f8", "#d0d5dd"
FW_COLOR = {"BSCR": NAVY, "Solvency II": GREY, "US RBC": LIGHT, "BCAR": BLUE, "S&P proxy": DGREY}
FONT = "Calibri"
SLIDE_W, SLIDE_H = 13.333, 7.5
LEFT, WIDTH, TOP, BOTTOM = 0.5, 12.333, 1.6, 6.9
DPI = 220
CHAR_W = 0.0072          # estimated average character width in inches per point of font size, table cells
TEXT_CHAR_W = 0.0064     # the same for running text (regular weight)
FOOTER = ("Public-data approximation. Not SiriusPoint's model. Sources: company filings, BMA, NAIC, AM Best, "
          "EUR-Lex; see docs/.")
# The company's own public statement on its announced run-off transfer: a comparison, not a model result.
COMPANY_LPT_STATEMENT = "expected to unlock over $200 million of capital"
COMPANY_LPT_SOURCE = "company third-quarter 2026 results release"

MEASURE = {
    "BSCR": "99% TVaR over one year (BMA standard formula)",
    "Solvency II": "99.5% VaR over one year (EU standard formula)",
    "US RBC": "Factor-based; no single stated confidence level",
}
CAPITAL_DEFINITION = {
    "BSCR": "Statutory economic capital and surplus, as disclosed",
    "Solvency II": "The Bermuda figure reused; own-funds valuation and tiering not modelled",
    "US RBC": "Statutory surplus of the US entity (total adjusted capital), anchored to the disclosure",
    "BCAR": "US GAAP equity less intangibles plus after-tax reserve discount",
    "S&P proxy": "US GAAP equity less intangibles",
}
MODULE_NAMES = {"non_life": "non-life underwriting", "R4": "R4 reserve", "R5": "R5 premium", "reserve": "reserve",
                "premium": "premium", "fixed_income": "fixed income", "interest_rate": "interest rate",
                "counterparty_default": "counterparty default", "bond_credit": "bond credit",
                "reinsurer_credit": "reinsurer credit"}
DRIVER_NAMES = {"premium_volume": "premium volume", "reserve_volume": "reserve volume",
                "catastrophe_exposure": "catastrophe exposure", "investments": "investments",
                "reinsurance_and_receivables": "reinsurance and receivables", "other": "other",
                "available_capital": "available capital"}
CHART_DRIVER_NAMES = {"premium_volume": "premium\nvolume", "reserve_volume": "reserve\nvolume",
                      "catastrophe_exposure": "cat\nexposure", "investments": "invest-\nments",
                      "reinsurance_and_receivables": "reinsurance,\nreceivables", "available_capital": "available\ncapital"}
LINE_NAMES = {"comauto": "Commercial auto", "medmal": "Medical malpractice", "othliab": "Other liability",
              "ppauto": "Private passenger auto", "prodliab": "Products liability", "wkcomp": "Workers' compensation"}
AUDIT_NAMES = {"bscr": "BSCR", "solvency2": "Solvency II", "naic_rbc_pc": "US RBC", "am_best_bcar": "BCAR",
               "sp_capital": "S&P proxy"}


# ---------------------------------------------------------------------------------------------- formatting
def fmt_m(x: float) -> str:
    """USD millions, no decimals."""
    return f"{x:,.0f}"


def fmt_chg(x: float) -> str:
    return "0" if round(x) == 0 else f"{x:+,.0f}"


def fmt_pct(x: float, digits: int = 0) -> str:
    """A share (0.1031) as a percentage."""
    return f"{x * 100:.{digits}f}%"


def fmt_metric(value: float, definition: str) -> str:
    """Each framework's headline metric: a percentage ratio, or a BCAR score."""
    return f"{value:.0f}%" if definition.strip().endswith("%") else f"{value:.1f}"


def fmt_metric_change(value: float, definition: str) -> str:
    if definition.strip().endswith("%"):
        return "0 pts" if round(value) == 0 else f"{value:+.0f} pts"
    return "0.0" if round(value, 1) == 0 else f"{value:+.1f}"


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


def _join(items: list[str]) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _pretty(label: str, books: list[str]) -> str:
    """Replace internal book keys in a scenario label with readable names."""
    for b in sorted(books, key=len, reverse=True):
        name = "insurance " + b[4:] if b.startswith("ins_") else ("reinsurance " + b[3:] if b.startswith("re_") else b)
        label = label.replace(b, name.replace("runoff", "run-off").replace("_", " "))
    return label


def _stress_names(cfg: dict) -> dict[str, str]:
    out = {"base": "base"}
    for name, p in cfg.items():
        if "return_period" in p:
            out[name] = f"1-in-{p['return_period']} catastrophe"
        elif name.startswith("reserve"):
            out[name] = f"reserves +{p['pct']:.0%}"
        elif "bp" in p:
            out[name] = f"{name.split('_')[0]} {p['bp']:+d} bp"
        elif name.startswith("equit"):
            out[name] = f"equities -{p['pct']:.0%}"
        elif "notches" in p:
            out[name] = f"reinsurers down {p['notches']} classes"
        else:
            out[name] = name.replace("_", " ")
    for name, p in cfg.items():
        if "components" in p:
            out[name] = "combined: " + " + ".join(out[c] for c in p["components"])
    return out


# ---------------------------------------------------------------------------------------------- model data
def collect() -> SimpleNamespace:
    """Run the model and return everything the slides use."""
    from ..analysis import economic, gap, reconcile, undercoverage
    from ..analysis import integrated as G
    from ..frameworks import naic_rbc, solvency2
    from ..frameworks.base import audit
    from ..inputs import build, load_yaml

    cur, prev = build("ye2025"), build("ye2024")
    d = SimpleNamespace(cur=cur, prev=prev, year=cur.year[2:], prev_year=prev.year[2:])
    d.scenarios = load_yaml("scenarios.yaml")
    d.ev, d.ev_prev = G.evaluate(cur), G.evaluate(prev)
    d.results = {name: spec["compute"](cur) for name, spec in G.FRAMEWORKS.items()}
    d.stress = G.stress_all(cur)
    d.stress_bind = G.binding(d.stress)
    d.actions = G.actions_all(cur)
    d.actions_bind = G.binding(d.actions)
    d.attr = G.attribution_all(prev, cur)
    d.proj = G.projection_all(cur)
    d.eff = G.capital_efficiency(cur)
    d.econ = economic.run(cur)
    d.rec = reconcile.run()
    d.modules = reconcile.modules(cur.year)
    d.gap = gap.run(cur.year)
    d.under = undercoverage.analyse()
    d.sint = solvency2.reconcile_sint()
    d.rbc = naic_rbc.reconcile()
    d.audit = pd.concat([pd.DataFrame(audit(n)) for n in AUDIT_NAMES], ignore_index=True)
    d.books = list(cur.premium_by_book)
    d.stress_names = _stress_names(d.scenarios["stresses"])
    return d


# ---------------------------------------------------------------------------------------------- charts
def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GREY)
    ax.tick_params(colors=DGREY, labelsize=9)
    ax.yaxis.label.set_color(DGREY); ax.xaxis.label.set_color(DGREY)


def _save(fig, name: str) -> Path:
    ASSETS.mkdir(parents=True, exist_ok=True)
    path = ASSETS / f"{name}.png"
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    return path


def chart_risk(d, size) -> Path:
    mod = d.modules.set_index("item")["amount"]
    risks = pd.Series(d.results["BSCR"].by_module)
    risks = risks[risks > 0].sort_values()
    cat = d.econ["by_category"]
    cat = cat[cat["level"] == 0.99].sort_values("standalone_tvar")
    s = d.econ["summary"].set_index("item")["amount"]
    fig, (a, b) = plt.subplots(1, 2, figsize=size)
    a.barh([MODULE_NAMES.get(k, k) for k in risks.index], risks.values, color=NAVY)
    for y, v in enumerate(risks.values):
        a.text(v + risks.max() * 0.015, y, fmt_m(v), va="center", fontsize=9, color=DGREY)
    a.set_xlim(0, risks.max() * 1.12)
    a.set_title(f"BSCR stand-alone charges: sum {fmt_m(mod['sum of stand-alone charges'])}, diversification "
                f"{fmt_m(mod['diversification'])}, BSCR {fmt_m(mod['BSCR'])}", fontsize=10.5, color=NAVY, loc="left")
    a.set_xlabel("USD m, before diversification", fontsize=9)
    y = range(len(cat))
    b.barh([i + 0.2 for i in y], cat["standalone_tvar"], height=0.4, color=GREY, label="stand-alone")
    b.barh([i - 0.2 for i in y], cat["euler_tvar"], height=0.4, color=BLUE, label="allocated after diversification")
    b.set_yticks(list(y)); b.set_yticklabels(cat["category"])
    for i, (sa, eu) in enumerate(zip(cat["standalone_tvar"], cat["euler_tvar"])):
        b.text(sa + cat["standalone_tvar"].max() * 0.015, i + 0.2, fmt_m(sa), va="center", fontsize=8.5, color=DGREY)
        b.text(eu + cat["standalone_tvar"].max() * 0.015, i - 0.2, fmt_m(eu), va="center", fontsize=8.5, color=BLUE)
    b.set_xlim(0, cat["standalone_tvar"].max() * 1.12)
    b.set_title(f"Economic capital, 99% TVaR: stand-alone {fmt_m(s['stand-alone sum, 99% TVaR'])}, "
                f"diversified {fmt_m(s['economic capital, 99% TVaR (BSCR calibration measure)'])}",
                fontsize=10.5, color=NAVY, loc="left")
    b.set_xlabel("USD m", fontsize=9)
    b.legend(frameon=False, fontsize=9, loc="lower right")
    for ax in (a, b):
        _style(ax)
    fig.tight_layout(w_pad=3)
    return _save(fig, "risk_modules")


def chart_attribution(d, size) -> Path:
    at = d.attr[(d.attr["framework"] == "BSCR") & (d.attr["ratio_pts_shapley"].abs() > 1e-9)]
    e0 = d.ev_prev.set_index("framework").loc["BSCR", "metric"]
    e1 = d.ev.set_index("framework").loc["BSCR", "metric"]
    fig, ax = plt.subplots(figsize=size)
    labels, level = [f"Year-end\n{d.prev_year}"], e0
    ax.bar(0, e0, color=NAVY, width=0.6)
    ax.text(0, e0 + 2, f"{e0:.0f}%", ha="center", fontsize=10, color=NAVY)
    for k, row in enumerate(at.itertuples(), start=1):
        v = row.ratio_pts_shapley
        ax.bar(k, v, bottom=level, color=BLUE if v >= 0 else RED, width=0.6)
        ax.text(k, max(level, level + v) + 2, f"{v:+.1f}", ha="center", fontsize=10, color=BLUE if v >= 0 else RED)
        level += v
        labels.append(CHART_DRIVER_NAMES.get(row.driver, row.driver.replace("_", "\n")))
    n = len(at) + 1
    ax.bar(n, e1, color=NAVY, width=0.6)
    ax.text(n, e1 + 2, f"{e1:.0f}%", ha="center", fontsize=10, color=NAVY)
    labels.append(f"Year-end\n{d.year}")
    ax.set_xticks(range(n + 1)); ax.set_xticklabels(labels, fontsize=8.5)
    lo = min(e0, e1, level) - 60
    ax.set_ylim(max(lo, 0), max(e0, e1) + at["ratio_pts_shapley"].clip(lower=0).sum() + 12)
    ax.set_ylabel("Model BSCR ratio, % (axis does not start at zero)", fontsize=9)
    ax.set_title("Model BSCR ratio: contribution of each driver, points (Shapley)", fontsize=10.5, color=NAVY, loc="left")
    _style(ax)
    fig.tight_layout()
    return _save(fig, "attribution")


def chart_stress(d, size) -> Path:
    piv = d.stress.pivot(index="scenario", columns="framework", values="headroom_pct_of_available") * 100
    piv = piv.loc[list(d.stress["scenario"].unique()), list(FW_COLOR)]
    fig, ax = plt.subplots(figsize=size)
    w = 0.16
    for k, name in enumerate(piv.columns):
        x = [i + (k - 2) * w for i in range(len(piv))]
        ax.bar(x, piv[name], width=w, label=name, color=FW_COLOR[name])
        breached = [(xi, v) for xi, v in zip(x, piv[name]) if v < 0]
        ax.bar([b[0] for b in breached], [b[1] for b in breached], width=w, color="none", edgecolor=RED, lw=1.8)
    ax.axhline(0, color=NAVY, lw=0.9)
    ax.set_xticks(range(len(piv)))
    ticks = [d.stress_names.get(s, s).split(":")[0].split(" ", 1) for s in piv.index]
    ax.set_xticklabels(["\n".join([t[0]] + ([textwrap.fill(t[1], 11)] if len(t) > 1 else [])) for t in ticks], fontsize=8.5)
    ax.set_ylim(min(piv.min().min() - 5, 0), piv.max().max() + 9)
    ax.set_ylabel("Headroom over threshold, % of available capital", fontsize=9)
    ax.set_title("Headroom over each framework's own threshold; red outline = threshold breached",
                 fontsize=10.5, color=NAVY, loc="left")
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=FW_COLOR[n]) for n in piv.columns], list(piv.columns),
              frameon=False, fontsize=9, ncol=5, loc="upper center")
    _style(ax)
    fig.tight_layout()
    return _save(fig, "stress_headroom")


def chart_projection(d, size) -> Path:
    styles = [(NAVY, "-"), (BLUE, "-"), (GREY, "--")]
    plans = list(d.proj["plan"].unique())
    fig, axes = plt.subplots(1, len(FW_COLOR), figsize=size, sharey=True)
    for ax, name in zip(axes, FW_COLOR):
        g = d.proj[d.proj["framework"] == name]
        for plan, (c, ls) in zip(plans, styles):
            p = g[g["plan"] == plan]
            ax.plot(p["year"], p["headroom_pct_of_available"] * 100, color=c, ls=ls, marker="o", ms=4, lw=1.8, label=plan)
        ax.axhline(0, color=RED, lw=0.9)
        ax.set_title(name, fontsize=10.5, color=NAVY, loc="left")
        ax.set_xticks(sorted(g["year"].unique()))
        ax.set_xlabel("Plan year", fontsize=9)
        _style(ax)
    axes[0].set_ylabel("Headroom over threshold,\n% of available capital", fontsize=9)
    axes[0].legend(frameon=False, fontsize=9, loc="lower left", title="plan", title_fontsize=9)
    fig.tight_layout()
    return _save(fig, "projection")


def chart_returns(d, size) -> Path:
    seg = d.econ["by_segment"].sort_values("euler_tvar_99")
    eff = d.eff[~d.eff["basis"].str.contains("capital at threshold")].iloc[::-1]
    fig, (a, b) = plt.subplots(1, 2, figsize=size)
    a.barh(seg["segment"].str.replace(", credit and", ",\ncredit and"), seg["euler_tvar_99"], color=BLUE, height=0.55)
    top = seg["euler_tvar_99"].max()
    for y, row in enumerate(seg.itertuples()):
        r = row.return_on_allocated_capital
        if pd.notna(r):
            text = (f"capital {fmt_m(row.euler_tvar_99)}; underwriting income {fmt_m(row.underwriting_income_disclosed)}; "
                    f"return {fmt_pct(r)}")
        else:
            text = f"capital {fmt_m(row.euler_tvar_99)}; no income assigned"
        a.text(row.euler_tvar_99 + top * 0.02, y, text, va="center", fontsize=9,
               color=RED if pd.notna(r) and r < 0 else DGREY)
    a.set_xlim(0, top * 2.15)
    a.set_title("Allocated economic capital (99% TVaR) and return, by segment", fontsize=10.5, color=NAVY, loc="left")
    a.set_xlabel("USD m", fontsize=9)
    labels = [x.replace(": required capital", " required capital").replace(" (disclosed)", "")
              .replace(" at the illustrative ", "\nat the illustrative ") for x in eff["basis"]]
    colors = [GREY if "hypothetical" in s else NAVY for s in eff["scope"]]
    b.barh(labels, eff["return"] * 100, color=colors, height=0.55)
    for y, (ret, cap) in enumerate(zip(eff["return"], eff["capital"])):
        b.text(ret * 100 + 0.5, y, f"{fmt_pct(ret)} on {fmt_m(cap)}", va="center", fontsize=9, color=DGREY)
    b.set_xlim(0, eff["return"].max() * 100 * 1.4)
    b.set_title(f"Net income to common ({fmt_m(eff['net_income_to_common_disclosed'].iloc[0])}) over capital",
                fontsize=10.5, color=NAVY, loc="left")
    b.set_xlabel("Return, %", fontsize=9)
    for ax in (a, b):
        _style(ax)
    fig.tight_layout(w_pad=2)
    return _save(fig, "returns")


def chart_backtest(d, size) -> Path:
    bl = d.under["by_line"].sort_values("coverage_95")
    fig, ax = plt.subplots(figsize=size)
    ax.barh([f"{LINE_NAMES.get(x, x)} ({n})" for x, n in zip(bl["line"], bl["used"])], bl["coverage_95"] * 100, color=BLUE)
    for y, v in enumerate(bl["coverage_95"] * 100):
        ax.text(v - 2, y, f"{v:.0f}%", va="center", ha="right", fontsize=9, color="white")
    ax.axvline(95, color=RED, lw=1.2)
    ax.text(94, len(bl) - 0.35, "nominal 95%", color=RED, fontsize=9, ha="right")
    ax.set_xlim(0, 100); ax.set_ylim(-0.6, len(bl) + 0.1)
    ax.set_xlabel("Coverage, %", fontsize=9)
    fig.suptitle("Reserve back-test: companies inside the 95%\ninterval, by line (number of companies)",
                 fontsize=10.5, color=NAVY, x=0.02, ha="left")
    _style(ax)
    fig.tight_layout()
    return _save(fig, "backtest_coverage")


# ---------------------------------------------------------------------------------------------- slide parts
def _lines(text: str, width: float, size: float, char_w: float = CHAR_W) -> int:
    per_line = max(int(width / (size * char_w)), 1)
    return sum(max(math.ceil(len(part) / per_line), 1) for part in str(text).split("\n"))


def _run(par, text: str, size: float, color: str = DGREY, bold: bool = False, italic: bool = False) -> None:
    r = par.add_run()
    r.text = text
    r.font.name, r.font.size, r.font.bold, r.font.italic = FONT, Pt(size), bold, italic
    r.font.color.rgb = _rgb(color)


def _box(slide, x, y, w, h):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    return tf


def _text(slide, x, y, w, items, size=12.0, color=DGREY, bullets=False, gap=4.0) -> float:
    """Paragraphs in a text box sized to the text. An item is a string or a
    (string, options) pair with options bold / color / size. Returns the bottom edge."""
    norm = [(it, {}) if isinstance(it, str) else it for it in items]
    indent = 0.2 if bullets else 0.0
    height = sum(_lines(t, w - indent, o.get("size", size), TEXT_CHAR_W) * o.get("size", size) * 1.2 / 72 + gap / 72
                 for t, o in norm)
    tf = _box(slide, x, y, w, height)
    for k, (t, o) in enumerate(norm):
        par = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        par.space_after = Pt(gap)
        if bullets and not o.get("plain"):
            ppr = par._p.get_or_add_pPr()
            ppr.set("marL", str(Inches(indent))); ppr.set("indent", str(-Inches(indent)))
            bu = OxmlElement("a:buChar"); bu.set("char", "\u2022"); ppr.append(bu)
        _run(par, t, o.get("size", size), o.get("color", color), o.get("bold", False), o.get("italic", False))
    return y + height


def _cell_borders(cell, bottom: str = RULE) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for i, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = OxmlElement(tag)
        if tag == "a:lnB":
            ln.set("w", "9525")
            fill = OxmlElement("a:solidFill"); clr = OxmlElement("a:srgbClr")
            clr.set("val", bottom.lstrip("#").upper()); fill.append(clr); ln.append(fill)
        else:
            ln.set("w", "0"); ln.append(OxmlElement("a:noFill"))
        tc_pr.insert(i, ln)


def _table(slide, x, y, widths, rows, size=10.0, align=None, highlight=(), red=None, bold_first_col=False) -> float:
    """A plain table: navy header, hairline rules, optional tinted rows.
    `red(r, c, text)` marks cells to print in red. Returns the bottom edge."""
    align = align or ["l"] * len(widths)
    heights = [max(_lines(t, w - 0.16, size) for t, w in zip(row, widths)) * size * 1.2 / 72 + 0.12 for row in rows]
    frame = slide.shapes.add_table(len(rows), len(widths), Inches(x), Inches(y), Inches(sum(widths)), Inches(sum(heights)))
    table = frame.table
    tbl_pr = table._tbl.tblPr
    for attr in ("firstRow", "bandRow"):
        tbl_pr.set(attr, "0")
    style = tbl_pr.find(qn("a:tableStyleId"))
    if style is not None:
        style.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"       # no style, no grid
    for c, w in enumerate(widths):
        table.columns[c].width = Inches(w)
    for r, row in enumerate(rows):
        table.rows[r].height = Inches(heights[r])
        for c, text in enumerate(row):
            cell = table.cell(r, c)
            _cell_borders(cell, NAVY if r == 0 else RULE)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(NAVY if r == 0 else (TINT if r in highlight else "#ffffff"))
            cell.margin_left = cell.margin_right = Inches(0.07)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            for k, part in enumerate(str(text).split("\n")):
                par = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
                par.alignment = {"l": PP_ALIGN.LEFT, "r": PP_ALIGN.RIGHT, "c": PP_ALIGN.CENTER}[align[c]]
                if r == 0:
                    _run(par, part, size, "#ffffff", bold=True)
                else:
                    is_red = bool(red and red(r, c, str(text)))
                    bold = r in highlight or (bold_first_col and c == 0)
                    _run(par, part, size, RED if is_red else (NAVY if bold else DGREY), bold=bold)
    return y + sum(heights)


def _picture(slide, path: Path, x, y, size) -> float:
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(size[0]), Inches(size[1]))
    return y + size[1]


def _slide(prs, title: str, notes: str, title_slide: bool = False):
    slide = prs.slides.add_slide(prs.slide_layouts[5])          # title only
    n = len(prs.slides)
    t = slide.shapes.title
    t.left, t.width = Inches(LEFT), Inches(WIDTH)
    t.top, t.height = (Inches(1.2), Inches(1.5)) if title_slide else (Inches(0.38), Inches(1.0))
    tf = t.text_frame
    tf.word_wrap, tf.auto_size = True, MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = MSO_ANCHOR.BOTTOM if title_slide else MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    par = tf.paragraphs[0]
    par.alignment = PP_ALIGN.LEFT
    size = 34 if title_slide else (24 if _lines(title, WIDTH, 24 * 0.98) <= 2 else 21)
    _run(par, title, size, NAVY, bold=True)
    rule = slide.shapes.add_connector(1, Inches(LEFT), Inches(2.85 if title_slide else 1.45),
                                      Inches(LEFT + (3.0 if title_slide else WIDTH)), Inches(2.85 if title_slide else 1.45))
    rule.line.color.rgb = _rgb(BLUE)
    rule.line.width = Pt(2.25 if title_slide else 1.0)
    foot = _box(slide, LEFT, 7.03, 11.3, 0.25)
    _run(foot.paragraphs[0], FOOTER, 9, GREY)
    num = _box(slide, SLIDE_W - LEFT - 0.6, 7.03, 0.6, 0.25)
    num.paragraphs[0].alignment = PP_ALIGN.RIGHT
    _run(num.paragraphs[0], str(n), 9, GREY)
    slide.notes_slide.notes_text_frame.text = notes
    return slide


# ---------------------------------------------------------------------------------------------- slides
def _s1_title(prs, d) -> None:
    ev = d.ev.set_index("framework")
    bind = d.ev[d.ev["binding"]].iloc[0]
    s = _slide(prs, "Capital adequacy review: a public-data capital model of a SiriusPoint-like Bermuda specialty "
               "(re)insurer",
               "Title slide. Figures in the three tiles: pccap.analysis.integrated.evaluate (reports/framework_summary.csv) "
               "and integrated.binding(stress_all) (reports/integrated_stress_binding.csv).", title_slide=True)
    _text(s, LEFT, 3.05, WIDTH, [(f"Position at year-end {d.year}. Amounts in USD millions unless stated.",
                                  {"size": 16, "color": BLUE})])
    combined = d.stress_bind.iloc[-1]
    tiles = [(fmt_metric(ev.loc["BSCR", "metric"], ev.loc["BSCR", "metric_definition"]),
              f"model BSCR ratio (available {fmt_m(ev.loc['BSCR', 'available'])} over required "
              f"{fmt_m(ev.loc['BSCR', 'required'])})"),
             (fmt_m(bind["headroom"]),
              f"headroom over the tightest threshold that applies ({bind['framework']})"),
             (fmt_m(combined["headroom"]),
              f"{combined['binding_framework']} headroom in the combined stress; thresholds breached: "
              f"{combined['thresholds_breached']}")]
    for k, (big, small) in enumerate(tiles):
        x = LEFT + k * 4.15
        _text(s, x, 3.85, 3.9, [(big, {"size": 30, "bold": True, "color": RED if big.startswith("-") else NAVY})])
        _text(s, x, 4.5, 3.8, [small], size=12)
    _text(s, LEFT, 5.5, WIDTH, [
        "What this is: an independent model built from public filings and published regulatory and rating-agency methods.",
        "What this is not: the company's internal model, its regulatory filing or any agency's result. No non-public "
        "information is used; undisclosed inputs are assumptions."], size=12, bullets=True)


def _s2_adequacy(prs, d) -> None:
    ev = d.ev
    bind = ev[ev["binding"]].iloc[0]
    short = ev[ev["headroom"] < 0]
    kind = "rating-agency" if bind["framework"] in ("BCAR", "S&P proxy") else "regulatory"
    if short.empty:
        title = (f"Capital is above every framework's threshold on this model; the {kind} view ({bind['framework']}) "
                 "is the tightest that applies")
    else:
        title = (f"Capital is below the threshold under {_join(list(short['framework']))}; the {kind} view "
                 f"({bind['framework']}) is the tightest that applies")
    s = _slide(prs, title,
               "Source: pccap.analysis.integrated.evaluate(build('ye2025')); saved as reports/framework_summary.csv. "
               "Thresholds: config/scenarios.yaml. Headroom = available capital less capital needed at the threshold. "
               "Binding = smallest headroom as a share of available capital among frameworks that apply to the company.")
    rows = [["Framework", "Scope", "Required", "Available", "Headline metric", "Threshold", "Headroom",
             "Headroom, % of available", "Basis and caveat"]]
    for r in ev.itertuples():
        n = r.unverified_parameters_used
        caveat = f"{_cap(r.basis)}; {n} unverified parameter{'' if n == 1 else 's'} used"
        rows.append([r.framework + (" (binding)" if r.binding else ""), r.scope, fmt_m(r.required), fmt_m(r.available),
                     f"{fmt_metric(r.metric, r.metric_definition)}\n{r.metric_definition.removesuffix(', %')}",
                     _cap(r.threshold), fmt_m(r.headroom), fmt_pct(r.headroom_pct_of_available), caveat])
    hi = [i + 1 for i, b in enumerate(ev["binding"]) if b]
    y = _table(s, LEFT, TOP, [1.05, 1.4, 0.85, 0.85, 1.7, 2.2, 0.85, 0.9, 2.533], rows,
               align=["l", "l", "r", "r", "l", "l", "r", "r", "l"], highlight=hi,
               red=lambda r, c, t: c in (6, 7) and t.startswith("-"), bold_first_col=True)
    lens = ev[~ev["applies_to_the_company"]]
    notes = [f"Binding constraint: {bind['framework']}, with headroom of {fmt_m(bind['headroom'])} "
             f"({fmt_pct(bind['headroom_pct_of_available'])} of its available capital). Each framework is measured against "
             "its own threshold and its own definition of capital, so the amounts in different rows are not additive."]
    for r in lens.itertuples():
        notes.append(f"{r.framework} is a hypothetical lens: the group is supervised in Bermuda. Its headroom "
                     f"({fmt_pct(r.headroom_pct_of_available)} of available) is shown but is not eligible as the "
                     f"binding constraint.")
    weak = ev[ev["unverified_parameters_used"] > 0]
    if not weak.empty:
        notes.append("Results that rest on parameters not verified against a source: "
                     + _join([f"{r.framework} ({r.unverified_parameters_used})" for r in weak.itertuples()])
                     + ". The US RBC row is a constructed US entity, not the group.")
    _text(s, LEFT, y + 0.2, WIDTH, notes, size=12, bullets=True)


def _s3_risk(prs, d) -> None:
    res = d.results["BSCR"]
    mods = pd.Series(res.by_module)
    top, second = mods.sort_values(ascending=False).index[:2]
    summ = d.econ["summary"].set_index("item")["amount"]
    ec = summ["economic capital, 99% TVaR (BSCR calibration measure)"]
    bscr = summ["model BSCR (standard formula) for comparison"]
    title = (f"{_cap(MODULE_NAMES.get(top, top))} and {MODULE_NAMES.get(second, second)} risk make up "
             f"{fmt_pct((mods[top] + mods[second]) / mods.sum())} of stand-alone BSCR charges; the economic capital "
             f"model gives {fmt_m(ec)} against a BSCR of {fmt_m(bscr)}")
    s = _slide(prs, title,
               "Left: pccap.frameworks.bscr.compute / pccap.analysis.reconcile.modules('ye2025') "
               "(reports/bscr_modules_ye2025.csv). Right and text: pccap.analysis.economic.run "
               "(reports/economic_capital_summary.csv, economic_capital_by_category.csv). Chart: "
               "reports/deck_assets/risk_modules.png.")
    size = (WIDTH, 3.75)
    y = _picture(s, chart_risk(d, size), LEFT, TOP, size)
    tcop = summ["t-copula (5 df) economic capital, 99% TVaR"]
    _text(s, LEFT, y + 0.15, WIDTH, [
        f"Diversification removes {fmt_pct(-res.detail['diversification'] / res.undiversified)} of the stand-alone "
        f"sum in the "
        f"BSCR and {fmt_pct(-summ['diversification benefit %, 99% TVaR'])} in the economic capital model. Available "
        f"capital is "
        f"{summ['available capital (disclosed) / economic capital 99% TVaR']:.1f} times economic capital at 99% TVaR.",
        f"The economic capital figure depends on the dependence assumption: with a t-copula (5 degrees of freedom) it is "
        f"{fmt_m(tcop)}, {fmt_pct(tcop / ec - 1)} higher than with the Gaussian copula used for the base figure.",
        "Limitations: the catastrophe charge comes from a synthetic event set, not a vendor model; concentration and "
        "man-made catastrophe risk are not modelled; the split of business across statutory lines is assumed.",
    ], size=12, bullets=True)


def _s4_frameworks(prs, d) -> None:
    ev = d.ev.set_index("framework")
    group = d.ev[d.ev["scope"].str.startswith("group")]
    lo, hi = group.loc[group["required"].idxmin()], group.loc[group["required"].idxmax()]
    title = (f"The same group balance sheet needs between {fmt_m(lo['required'])} ({lo['framework']}) and "
             f"{fmt_m(hi['required'])} ({hi['framework']}) of capital, depending on the framework")
    s = _slide(prs, title,
               "Source: CapitalResult objects from pccap.frameworks.{bscr, solvency2, naic_rbc, bcar, sp}.compute "
               "(required, available, by_module, detail['diversification']); reports/framework_summary.csv and "
               "framework_modules.csv. Economic capital at three measures: pccap.analysis.economic.run "
               "(reports/economic_capital_measures.csv). Calibration descriptions: docs/*_formula_notes.md.")
    measure = dict(MEASURE)
    measure["BCAR"] = ("VaR at " + " / ".join(f"{k:g}" for k in d.results["BCAR"].detail["bcar"])
                       + "%; assessed at the highest")
    sp_level = d.scenarios["thresholds"]["S&P proxy"]["level"]
    measure["S&P proxy"] = ("Levels " + " / ".join(f"{k:g}" for k in d.results["S&P proxy"].detail["requirement"])
                            + f"%; required shown at the highest, threshold at {sp_level:g}%")
    rows = [["Framework", "Type", "Risk measure", "What counts as available capital", "Available", "Required",
             "Largest stand-alone charge", "Diversification credit"]]
    for name, r in d.results.items():
        big = max(r.by_module, key=r.by_module.get)
        div = r.detail["diversification"]
        div = div[max(div)] if isinstance(div, dict) else div        # by confidence level: the level `required` uses
        rows.append([name, "Rating agency" if name in ("BCAR", "S&P proxy") else "Regulatory", measure[name],
                     CAPITAL_DEFINITION[name], fmt_m(ev.loc[name, "available"]), fmt_m(ev.loc[name, "required"]),
                     f"{_cap(MODULE_NAMES.get(big, big))}: {fmt_m(r.by_module[big])}",
                     fmt_pct(-div / r.undiversified) + " of stand-alone"])
    y = _table(s, LEFT, TOP, [1.05, 1.0, 2.6, 3.0, 0.85, 0.85, 1.75, 1.233], rows,
               align=["l", "l", "l", "l", "r", "r", "l", "l"], bold_first_col=True)
    m = d.econ["measures"].set_index("confidence_level")
    vals = {"99% TVaR": m.loc[0.99, "tvar_gaussian"], "99.5% VaR": m.loc[0.995, "var_gaussian"],
            "99.6% VaR": m.loc[0.996, "var_gaussian"]}
    spread = max(vals.values()) / min(vals.values()) - 1
    agencies = d.ev[d.ev["framework"].isin(["BCAR", "S&P proxy"])]
    _text(s, LEFT, y + 0.2, WIDTH, [
        "The risk measure alone explains little: on the economic capital model's single loss distribution, "
        + ", ".join(f"{k} is {fmt_m(v)}" for k, v in vals.items())
        + f", a spread of {fmt_pct(spread)}. Required capital across the group-level frameworks differs by "
        f"{fmt_pct(hi['required'] / lo['required'] - 1)}; that comes from the factors, the treatment of market and "
        "catastrophe risk and the diversification each framework allows.",
        f"Available capital differs as much as required capital: {fmt_m(ev.loc['BSCR', 'available'])} on the Bermuda "
        f"economic "
        f"balance sheet against {_join([f'{fmt_m(r.available)} for {r.framework}' for r in agencies.itertuples()])}, "
        "because the agency views start from US GAAP equity and deduct intangibles.",
        "The US RBC row is a constructed US legal entity and is not comparable in size with the group rows. "
        "The BCAR and S&P rows are approximations of the agencies' methods, not their results.",
    ], size=12, bullets=True)


def _s5_attribution(prs, d) -> None:
    at = d.attr[d.attr["framework"] == "BSCR"].set_index("driver")["ratio_pts_shapley"]
    e0, e1 = d.ev_prev.set_index("framework"), d.ev.set_index("framework")
    change = e1.loc["BSCR", "metric"] - e0.loc["BSCR", "metric"]
    growth = at.get("premium_volume", 0.0) + at.get("reserve_volume", 0.0)
    lead = at.abs().idxmax()
    title = (f"The model BSCR ratio {'rose' if change >= 0 else 'fell'} {abs(change):.0f} points to "
             f"{e1.loc['BSCR', 'metric']:.0f}%: {DRIVER_NAMES.get(lead, lead)} contributed {at[lead]:+.0f} points, "
             f"growth in premium and reserves {growth:+.0f}")
    s = _slide(prs, title,
               "Source: pccap.analysis.integrated.attribution_all(build('ye2024'), build('ye2025')) "
               "(reports/integrated_attribution.csv), Shapley columns; opening and closing metrics from "
               "integrated.evaluate for each year (reports/framework_summary.csv). Chart: "
               "reports/deck_assets/attribution.png.")
    size = (7.1, 4.6)
    _picture(s, chart_attribution(d, size), LEFT, TOP, size)
    rows = [["Framework", f"Metric {d.prev_year}", f"Metric {d.year}", "Required capital",
             "Largest driver of required capital"]]
    for name in e1.index:
        a = d.attr[d.attr["framework"] == name].set_index("driver")["required_shapley"]
        k = a.abs().idxmax()
        dr = e1.loc[name, "required"] - e0.loc[name, "required"]
        mdef = e1.loc[name, "metric_definition"]
        rows.append([name, fmt_metric(e0.loc[name, "metric"], mdef), fmt_metric(e1.loc[name, "metric"], mdef),
                     f"{fmt_chg(dr)} ({fmt_pct(dr / e0.loc[name, 'required'], 1)})",
                     f"{_cap(DRIVER_NAMES.get(k, k))} {fmt_chg(a[k])}"])
    x = LEFT + size[0] + 0.25
    w = WIDTH - size[0] - 0.25
    y = _table(s, x, TOP + 0.05, [1.05, 0.8, 0.8, 1.15, w - 3.8], rows, align=["l", "r", "r", "r", "l"],
               bold_first_col=True)
    improved = [n for n in e1.index if e1.loc[n, "metric"] > e0.loc[n, "metric"]]
    used = -growth / at["available_capital"] if at.get("available_capital", 0.0) > 0 else float("nan")
    items = [f"The headline metric improved under {len(improved)} of {len(e1)} frameworks."]
    if pd.notna(used):
        items.append(f"On the BSCR, growth in premium and reserves used {fmt_pct(used)} of the benefit of the capital added "
                     "in the year.")
    below = (d.rec["ratio_gap_pts"] < 0).all()
    items.append("Attribution is by Shapley value: each driver's effect averaged over every order of change, so the "
                 "bars sum "
                 "to the total. Both years are model figures"
                 + ("; the model ratio is below the disclosed ratio in both (slide 10)." if below else " (slide 10)."))
    _text(s, x, y + 0.2, w, items, size=12, bullets=True)


def _s6_stress(prs, d) -> None:
    sb = d.stress_bind
    names = d.stress_names
    single = sb[(sb["scenario"] != "base") & ~sb["scenario"].isin(
        [k for k, v in d.scenarios["stresses"].items() if "components" in v])]
    comb = sb[sb["scenario"].isin([k for k, v in d.scenarios["stresses"].items() if "components" in v])].iloc[-1]
    binders = list(sb["binding_framework"].unique())
    first = ("Each single stress leaves every threshold intact" if (single["thresholds_breached"] == "none").all()
             else f"{(single['thresholds_breached'] != 'none').sum()} of {len(single)} single stresses breach a threshold")
    second = ("the combined scenario is absorbed too" if comb["thresholds_breached"] == "none" else
              f"the combined scenario breaches the {_join(comb['thresholds_breached'].split(', '))} "
              f"threshold{'s' if ',' in comb['thresholds_breached'] else ''}")
    third = f"{binders[0]} binds throughout" if len(binders) == 1 else "the binding framework changes with the stress"
    s = _slide(prs, f"{first}; {second}, and {third}",
               "Source: pccap.analysis.integrated.stress_all(build('ye2025')) and integrated.binding "
               "(reports/integrated_stress.csv, integrated_stress_binding.csv). Stress sizes: config/scenarios.yaml. "
               "Chart: reports/deck_assets/stress_headroom.png.")
    size = (7.5, 4.2)
    y_chart = _picture(s, chart_stress(d, size), LEFT, TOP, size)
    rows = [["Scenario", "Binding", "Headroom", "Thresholds breached"]]
    for r in sb.itertuples():
        rows.append([_cap(names.get(r.scenario, r.scenario).split(":")[0]), r.binding_framework, fmt_m(r.headroom),
                     r.thresholds_breached])
    x = LEFT + size[0] + 0.25
    w = WIDTH - size[0] - 0.25
    _table(s, x, TOP + 0.05, [1.75, 0.8, 0.85, w - 3.4], rows, align=["l", "l", "r", "l"],
           highlight=[len(rows) - 1], red=lambda r, c, t: (c == 2 and t.startswith("-")) or (c == 3 and t != "none"))
    worst = single.loc[single["headroom"].idxmin()]
    lens = d.ev[~d.ev["applies_to_the_company"]]["framework"].tolist()
    items = [f"The largest single stress for the binding framework is {names.get(worst['scenario'], worst['scenario'])}, "
             f"which leaves {worst['binding_framework']} headroom of {fmt_m(worst['headroom'])}. In the combined scenario "
             f"({names.get(comb['scenario'], comb['scenario']).split(': ')[-1]}) {comb['binding_framework']} headroom is "
             f"{fmt_m(comb['headroom'])} and its metric is {fmt_metric(comb['metric'], comb['metric_definition'])}."]
    reg = d.stress[(d.stress["scenario"] == comb["scenario"]) & (d.stress["framework"] == "BSCR")].iloc[0]
    holds = (d.stress[d.stress["framework"] == "BSCR"]["headroom"] > 0).all()
    verdict = "stays above its threshold in every scenario" if holds else "does not hold in every scenario"
    items.append(f"The BSCR {verdict}: "
                 f"{fmt_metric(reg['metric'], reg['metric_definition'])} in the combined scenario. Stress sizes are "
                 f"illustrative, instantaneous and after tax with no limit on tax "
                 f"recoverability" + (f"; {_join(lens)} is a hypothetical lens." if lens else "."))
    _text(s, LEFT, y_chart + 0.15, WIDTH, items, size=12, bullets=True)


def _s7_outlook(prs, d) -> None:
    proj = d.proj
    last = int(proj["year"].max())
    binding = proj[proj["binding"]]
    end = binding[binding["year"] == last]
    now = binding[binding["year"] == 0].iloc[0]
    names = list(binding["framework"].unique())
    grows = end["headroom"].min() > now["headroom"]
    who = names[0] if len(names) == 1 else "the binding framework"
    title = (f"On all {proj['plan'].nunique()} plans the buffer over the binding {who} threshold grows: from "
             f"{fmt_m(now['headroom'])} today to between {fmt_m(end['headroom'].min())} and "
             f"{fmt_m(end['headroom'].max())} in year {last}")
    if not grows:
        title = (f"The buffer over the binding {who} threshold does not grow on every plan: {fmt_m(now['headroom'])} today, "
                 f"between {fmt_m(end['headroom'].min())} and {fmt_m(end['headroom'].max())} in year {last}")
    s = _slide(prs, title,
               "Source: pccap.analysis.integrated.projection_all(build('ye2025')) (reports/integrated_projection.csv). "
               "Plan assumptions: config/scenarios.yaml, section projection. Chart: reports/deck_assets/projection.png.")
    size = (WIDTH, 3.1)
    y = _picture(s, chart_projection(d, size), LEFT, TOP, size)
    plans = list(proj["plan"].unique())
    rows = [["Headroom over threshold", "Today"] + [f"Year {last}, {p}" for p in plans]]
    for name in FW_COLOR:
        g = proj[proj["framework"] == name]
        rows.append([name, fmt_m(g[g["year"] == 0]["headroom"].iloc[0])]
                    + [fmt_m(g[(g["year"] == last) & (g["plan"] == p)]["headroom"].iloc[0]) for p in plans])
    hi = [i + 1 for i, n in enumerate(FW_COLOR) if n in names]
    _table(s, LEFT, y + 0.15, [2.1, 0.9] + [1.3] * len(plans), rows, align=["l"] + ["r"] * (len(plans) + 1),
           highlight=hi, red=lambda r, c, t: c > 0 and t.startswith("-"), bold_first_col=True)
    cfg = d.scenarios["projection"]["plans"]
    x = LEFT + 3.0 + 1.3 * len(plans) + 0.3
    plan_text = "; ".join(f"{k}: growth {v['nwp_growth']:.0%}, combined ratio {v['combined_ratio']:.1%}, "
                          f"yield {v['investment_yield']:.1%}" for k, v in cfg.items())
    payout = {v["payout_ratio"] for v in cfg.values()}
    _text(s, x, y + 0.15, LEFT + WIDTH - x, [
        f"Plans ({plan_text}). Payout {_join([f'{p:.0%}' for p in sorted(payout)])} of net income.",
        f"{_join(names)} remains the binding constraint in every plan year." if len(names) == 1 else
        f"The binding constraint moves between {_join(names)}.",
        "A simple plan model: premium, reserves and retained earnings are rolled forward and every framework is "
        "recomputed. No catastrophe year, reserve charge or capital action is included.",
    ], size=12, bullets=True)


def _s8_actions(prs, d) -> None:
    ac, ab = d.actions, d.actions_bind
    base = ac[ac["scenario"] == "base"].set_index("framework")
    bind_name = ab.iloc[0]["binding_framework"]
    cases = [sc for sc in ac["scenario"].unique() if sc != "base"]
    delta = {sc: ac[(ac["scenario"] == sc) & (ac["framework"] == bind_name)]["headroom"].iloc[0]
             - base.loc[bind_name, "headroom"] for sc in cases}
    ranked = sorted(delta, key=delta.get, reverse=True)
    p = lambda label: _pretty(label, d.books)  # noqa: E731
    title = (f"{_cap(p(ranked[0]))} and {p(ranked[1])} add the most {bind_name} headroom; "
             f"{p(ranked[-1])} uses the most")
    s = _slide(prs, title,
               "Source: pccap.analysis.integrated.actions_all(build('ye2025')) and integrated.binding "
               "(reports/integrated_actions.csv, integrated_actions_binding.csv). Terms: config/scenarios.yaml, section "
               "actions. The quoted company statement is from its third-quarter 2026 results release and is not a "
               "model output.")
    fws = list(base.index)
    rows = [["Action", "Terms"] + [f"{f}\n{'score' if not base.loc[f, 'metric_definition'].endswith('%') else 'ratio'}"
                                   for f in fws] + [f"{bind_name} headroom after", "Change in headroom"]]
    for sc in cases:
        g = ac[ac["scenario"] == sc].set_index("framework")
        rows.append([_cap(p(sc)), _cap(g["terms"].iloc[0])]
                    + [fmt_metric_change(g.loc[f, "change_in_metric"], g.loc[f, "metric_definition"]) for f in fws]
                    + [fmt_m(g.loc[bind_name, "headroom"]), fmt_chg(delta[sc])])
    nf = len(fws)
    y = _table(s, LEFT, TOP, [3.3, 2.0] + [0.95] * nf + [1.2, 1.083], rows, align=["l", "l"] + ["r"] * (nf + 2),
               red=lambda r, c, t: c >= 2 and t.startswith("-"), bold_first_col=True)
    lpt_cfg = d.scenarios["actions"]["lpt"]
    lpt = ac[ac["scenario"] == cases[0]].set_index("framework")
    ceded = d.cur.reserve_by_book[lpt_cfg["book"]] * lpt_cfg["share"]
    half = (WIDTH - 0.3) / 2
    _text(s, LEFT, y + 0.2, half, [
        ("Reading the table", {"bold": True, "color": NAVY}),
        f"Changes are in each framework's own metric (points of ratio; BCAR score). Base {bind_name} headroom is "
        f"{fmt_m(base.loc[bind_name, 'headroom'])}; {bind_name} stays binding after "
        f"{'every action' if (ab['binding_framework'] == bind_name).all() else 'most actions'}.",
        "Terms marked hypothetical are illustrative choices, not transaction terms. The preference share redemption is a "
        "disclosed event; its effect here is modelled.",
    ], size=12)
    _text(s, LEFT + half + 0.3, y + 0.2, half, [
        ("Run-off reserve transfer: model against the company's statement", {"bold": True, "color": NAVY}),
        f"Model, on assumed terms ({fmt_m(ceded)} of reserves ceded at {lpt_cfg['premium_over_reserves']:.0%} above best "
        f"estimate, {lpt_cfg['collateral_share']:.0%} collateralised): BSCR required capital "
        f"{fmt_chg(lpt.loc['BSCR', 'change_in_required'])}, BSCR headroom "
        f"{fmt_chg(lpt.loc['BSCR', 'headroom'] - base.loc['BSCR', 'headroom'])}, {bind_name} headroom "
        f"{fmt_chg(delta[cases[0]])}.",
        f"Company statement, for comparison only: the announced transfer is \"{COMPANY_LPT_STATEMENT}\" "
        f"({COMPANY_LPT_SOURCE}). The basis of that figure is not disclosed and the terms modelled here are not the "
        "transaction's, so the two are not like for like.",
    ], size=12)


def _s9_returns(prs, d) -> None:
    seg = d.econ["by_segment"].dropna(subset=["return_on_allocated_capital"]).sort_values(
        "return_on_allocated_capital", ascending=False)
    eff = d.eff.set_index("basis")
    r_bscr = eff.loc["BSCR: required capital", "return"]
    best, nxt = seg.iloc[0], seg.iloc[1]
    title = (f"{best['segment']} returns {fmt_pct(best['return_on_allocated_capital'])} on allocated economic capital, "
             f"{nxt['segment']} {fmt_pct(nxt['return_on_allocated_capital'])}; the group return on BSCR required capital "
             f"is {fmt_pct(r_bscr)}")
    s = _slide(prs, title,
               "Left: pccap.analysis.economic.run(build('ye2025'))['by_segment'] (reports/economic_capital_by_segment.csv): "
               "Euler allocation of 99% TVaR and disclosed segment underwriting income. Right: "
               "pccap.analysis.integrated.capital_efficiency (reports/capital_efficiency.csv): disclosed net income to "
               "common over each capital base. Chart: reports/deck_assets/returns.png.")
    size = (WIDTH, 3.6)
    y = _picture(s, chart_returns(d, size), LEFT, TOP, size)
    gaap = [b for b in eff.index if "GAAP" in b][0]
    target = [b for b in eff.index if "management target" in b][0]
    bind = d.ev[d.ev["binding"]].iloc[0]["framework"]
    neg = d.econ["by_segment"]
    neg = neg[neg["return_on_allocated_capital"] < 0]
    items = [f"Return on the capital the binding framework needs at its threshold ({bind}) is "
             f"{fmt_pct(eff.loc[f'{bind}: capital at threshold', 'return'])}, against "
             f"{fmt_pct(eff.loc[gaap, 'return'])} on US "
             f"GAAP common equity and {fmt_pct(eff.loc[target, 'return'])} on "
             f"{target.split(' at ')[0]} capital held at {target.split(' at ')[1]}."]
    if not neg.empty:
        items.append(_join([f"{r.segment} ties up {fmt_m(r.euler_tvar_99)} of economic capital with underwriting income of "
                            f"{fmt_m(r.underwriting_income_disclosed)}" for r in neg.itertuples()])
                     + ": capital that earns no underwriting return.")
    items.append("Limitations: segment returns use one year of disclosed underwriting income, with no investment income "
                 "allocated; the allocation depends on the economic capital model's volatility and dependence assumptions.")
    _text(s, LEFT, y + 0.15, WIDTH, items, size=12, bullets=True)


def _s10_reconciliation(prs, d) -> None:
    rec, gp = d.rec, d.gap
    lo, hi = rec["ecr_gap_pct"].min(), rec["ecr_gap_pct"].max()
    alts = gp[gp["alternative"] != "base model"]
    gap_amt = gp.attrs["gap"]
    bigger = alts[alts["change_in_ecr"].abs() > abs(gap_amt)]
    side = "above" if lo > 0 else ("below" if hi < 0 else "within reach of")
    title = (f"The model ECR is {fmt_pct(abs(lo))} to {fmt_pct(abs(hi))} {side} the disclosed figure; "
             + ("a single assumption can move it by more than the gap, so the gap is left unexplained" if len(bigger)
                else "no single assumption tested closes the gap, which is left unexplained"))
    s = _slide(prs, title,
               "BSCR: pccap.analysis.reconcile.run() (reports/bscr_reconciliation.csv); disclosed figures from the Group "
               "Financial Condition Report. Gap analysis: pccap.analysis.gap.run('ye2025') "
               "(reports/bscr_gap_analysis_ye2025.csv). "
               "Solvency II: pccap.frameworks.solvency2.reconcile_sint() (reports/solvency2_sint_reconciliation.csv). "
               "US RBC: pccap.frameworks.naic_rbc.reconcile() (reports/naic_rbc_reconciliation.csv).")
    wl, wm, wr, g = 5.3, 3.5, 3.033, 0.25
    head = {"bold": True, "color": NAVY}
    y0 = _text(s, LEFT, TOP, wl, [("BSCR: model against the disclosed group ECR", head)], size=12)
    rows = [["Year-end", "Model ECR", "Disclosed ECR", "Gap", "Gap, %", "Model ratio", "Disclosed ratio"]]
    for r in rec.itertuples():
        rows.append([r.year_end, fmt_m(r.model_ecr), fmt_m(r.disclosed_ecr), fmt_chg(r.ecr_gap),
                     f"{r.ecr_gap_pct * 100:+.1f}%",
                     fmt_pct(r.model_ratio), fmt_pct(r.disclosed_ratio)])
    y = _table(s, LEFT, y0, [0.75, 0.8, 0.85, 0.6, 0.65, 0.75, 0.9], rows, align=["l"] + ["r"] * 6)
    y = _text(s, LEFT, y + 0.18, wl, [(f"Single-assumption tests, year-end {d.year} (gap {fmt_chg(gap_amt)})", head)],
              size=12)
    top = alts.reindex(alts["change_in_ecr"].abs().sort_values(ascending=False).index).head(5)
    rows = [["Assumption changed", "Change in ECR", "Gap after"]]
    for r in top.itertuples():
        rows.append([_cap(r.alternative), fmt_chg(r.change_in_ecr), fmt_chg(r.gap_to_disclosed_after)])
    y_left = _table(s, LEFT, y, [3.3, 1.0, 1.0], rows, align=["l", "r", "r"])

    xm = LEFT + wl + g
    sint = d.sint
    y = _text(s, xm, TOP, wm, [("Solvency II: Swedish entity SCR, SEK m", head)], size=12)
    rows = [["Module", "Model", "Disclosed", "Gap, %"]]
    for item in ("market", "counterparty_default", "health", "non_life", "scr"):
        r = sint.loc[item]
        rows.append([_cap(MODULE_NAMES.get(item, item)).replace("Scr", "SCR"), fmt_m(r["model"] / 1000),
                     fmt_m(r["disclosed"] / 1000), f"{r['gap_pct']:+.0f}%"])
    r = sint.loc["ratio_pct"]
    rows.append(["Coverage ratio", f"{r['model']:.0f}%", f"{r['disclosed']:.0f}%", f"{r['gap']:+.0f} pts"])
    _table(s, xm, y, [1.5, 0.65, 0.75, 0.6], rows, align=["l", "r", "r", "r"], highlight=[5])

    xr = xm + wm + g
    y = _text(s, xr, TOP, wr, [("US RBC: authorised control level", head)], size=12)
    acl = d.rbc[d.rbc["item"] == "authorized_control_level"]
    rows = [["Year-end", "Model", "Disclosed", "Gap, %"]]
    for r in acl.itertuples():
        rows.append([r.year[2:], fmt_m(r.modelled), fmt_m(r.disclosed), f"{r.difference_pct:+.1f}%"])
    y = _table(s, xr, y, [0.8, 0.7, 0.8, 0.733], rows, align=["l", "r", "r", "r"])
    _text(s, xr, y + 0.15, wr, ["Entity capital is anchored to the disclosure; only the requirement is a model "
                                "output. Entity inputs are built from group data."], size=12)

    half = alts[alts["change_in_ecr"].abs() > abs(gap_amt) / 2]
    worst = alts.loc[alts["change_in_ecr"].abs().idxmax()]
    mods = sint.loc[["market", "counterparty_default", "health", "non_life"], "gap_pct"]
    _text(s, LEFT, max(y_left, 5.35) + 0.2, WIDTH, [
        f"{len(half)} of {len(alts)} single-assumption changes move the model ECR by more than half the gap and "
        f"{len(bigger)} by more than all of it (largest: {worst['alternative']}, {fmt_chg(worst['change_in_ecr'])}). The "
        "tests show the size of the uncertainty; they do not identify the cause, and nothing is tuned to close the gap.",
        f"Swedish entity: the total SCR is {sint.loc['scr', 'gap_pct']:+.0f}% from the disclosure but the modules are "
        f"{mods.min():+.0f}% to {mods.max():+.0f}% apart, so the total is closer than the parts.",
    ], size=12, bullets=True)


def _s11_validation(prs, d) -> None:
    ov = d.under["overall"].iloc[0]
    clean = d.ev[d.ev["unverified_parameters_used"] == 0]["framework"].tolist()
    title = (f"Back-tested reserve intervals cover {fmt_pct(ov['coverage_95'])} of outcomes, not 95%; only the "
             f"{_join(clean)} result{'s use' if len(clean) != 1 else ' uses'} no unverified parameter")
    s = _slide(prs, title,
               "Back-test: pccap.analysis.undercoverage.analyse() on data/processed/reserve_backtest_companies.csv "
               "(reports/reserve_undercoverage_overall.csv, reserve_undercoverage_by_line.csv). Parameter counts: "
               "pccap.frameworks.base.audit (reports/parameter_audit.csv); parameters used in the result: "
               "integrated.evaluate, column unverified_parameters_used. Limitations: docs/limitations.md and "
               "docs/bscr_source_verification.md. Chart: reports/deck_assets/backtest_coverage.png.")
    w1, w2, g = 4.2, 3.7, 0.25
    w3 = WIDTH - w1 - w2 - 2 * g
    head = {"bold": True, "color": NAVY}
    size = (w1, 2.9)
    y = _picture(s, chart_backtest(d, size), LEFT, TOP, size)
    _text(s, LEFT, y + 0.1, w1, [
        f"{int(ov['used'])} company triangles: actual run-off fell inside the model's 95% interval in "
        f"{fmt_pct(ov['coverage_95'])} of cases. The standard error would need to be {ov['rms_z']:.1f} times larger for "
        f"the interval to be calibrated; removing the bias alone leaves coverage at "
        f"{fmt_pct(ov['coverage_95_bias_removed'])}.",
        "Implication: reserve risk measured from triangle variability alone is understated.",
    ], size=12, bullets=True)

    x2 = LEFT + w1 + g
    y = _text(s, x2, TOP, w2, [("Parameters by verification status", head)], size=12)
    counts = d.audit.groupby(["framework", "status"]).size().unstack(fill_value=0)
    used = d.ev.set_index("framework")["unverified_parameters_used"]
    rows = [["Framework", "Verified", "Approx.", "To verify", "Unverified used in result"]]
    for key, name in AUDIT_NAMES.items():
        c = counts.loc[key]
        rows.append([name, str(int(c.get("verified", 0))), str(int(c.get("approximated", 0))),
                     str(int(c.get("to_verify", 0))), str(int(used[name]))])
    y = _table(s, x2, y, [1.0, 0.65, 0.6, 0.65, 0.8], rows, align=["l", "r", "r", "r", "r"], bold_first_col=True,
               red=lambda r, c, t: c == 4 and t != "0")
    none_verified = [AUDIT_NAMES[k] for k in AUDIT_NAMES if int(counts.loc[k].get("verified", 0)) == 0]
    items = ["Verified = read from the cited source document and page. BSCR factor tables agree with the Rules as made; "
             "amendments after March 2024 were not checked."]
    if none_verified:
        items.append(f"No {_join(none_verified)} parameter is verified: that result is a proxy and says nothing about the "
                     "agency's own view.")
    _text(s, x2, y + 0.15, w2, items, size=12, bullets=True)

    x3 = x2 + w2 + g
    y = _text(s, x3, TOP, w3, [("Main limitations", head)], size=12)
    load = d.cur.cat.get("other_zones_load")
    _text(s, x3, y, w3, [
        "Public data only. The split of premium and reserves across statutory lines, currency positions and the "
        "operational risk percentage are assumptions.",
        "Catastrophe risk comes from a synthetic event set fitted to four disclosed zones"
        + (f" plus a {load:.0%} load for the rest" if load is not None else "") + "; it is not a vendor model.",
        "Concentration and man-made catastrophe risk are not modelled, which understates required capital.",
        "Entity-level constraints and fungibility of capital are not modelled; the US entity is constructed.",
        "BCAR is an approximation and the S&P view a proxy. Neither is the agency's result.",
        "Back-test data are US primary lines, accident years 1988 to 2007: no reinsurance or specialty business.",
    ], size=12, bullets=True)


def _s12_recommendations(prs, d) -> None:
    ev = d.ev.set_index("framework")
    bind = d.ev[d.ev["binding"]].iloc[0]
    b = bind["framework"]
    sb, ac = d.stress_bind, d.actions
    comb = sb.iloc[-1]
    base = ac[ac["scenario"] == "base"].set_index("framework")
    cases = [sc for sc in ac["scenario"].unique() if sc != "base"]

    def after(sc):
        return ac[(ac["scenario"] == sc) & (ac["framework"] == b)]["headroom"].iloc[0]

    lpt_sc = cases[0]
    lpt_bscr = ac[(ac["scenario"] == lpt_sc) & (ac["framework"] == "BSCR")]["headroom"].iloc[0]
    div_sc = [c for c in cases if c.startswith("dividend")][0]
    acq_sc = [c for c in cases if c.startswith("acquisition")][0]
    at = d.attr[d.attr["framework"] == "BSCR"].set_index("driver")["ratio_pts_shapley"]
    used = -(at["premium_volume"] + at["reserve_volume"]) / at["available_capital"]
    seg = d.econ["by_segment"].dropna(subset=["return_on_allocated_capital"]).sort_values(
        "return_on_allocated_capital", ascending=False)
    mods = pd.Series(d.results["BSCR"].by_module)
    ov = d.under["overall"].iloc[0]
    n_unver = int((d.audit["status"] != "verified").sum())
    title = (f"Recommendations: manage capital to the {b} constraint, hold the buffer against the combined stress and "
             "complete the run-off reserve transfer")
    s = _slide(prs, title,
               "Every figure repeats one from an earlier slide: integrated.evaluate (slide 2), "
               "integrated.binding(stress_all) "
               "(slide 6), integrated.actions_all (slide 8), integrated.attribution_all (slide 5), economic.run by_segment "
               "(slide 9), bscr.compute by_module (slide 3), undercoverage.analyse (slide 11), base.audit (slide 11).")
    breach = comb["thresholds_breached"] != "none"
    holds = (d.stress[d.stress["framework"] == "BSCR"]["headroom"] > 0).all()
    rows = [["", "Recommendation", "Evidence from the model", "Limitation to weigh"],
            ["1", f"Set the capital buffer and risk appetite on the {b} measure, not on the regulatory ratio.",
             f"{b} headroom is {fmt_m(bind['headroom'])} ({fmt_pct(bind['headroom_pct_of_available'])} of available) "
             f"against {fmt_m(ev.loc['BSCR', 'headroom'])} on the BSCR (slide 2).",
             f"{b} here is an approximation using {int(bind['unverified_parameters_used'])} unverified parameters; confirm "
             "against the agency's own model output."],
            ["2", f"Defer further capital returns until the combined stress no longer breaches the {b} threshold." if breach
             else "Size capital returns so that the combined stress stays inside the buffer.",
             f"Combined stress: {comb['binding_framework']} headroom {fmt_m(comb['headroom'])}"
             + (f", thresholds breached: {comb['thresholds_breached']}" if breach else ", no breach")
             + f" (slide 6). A return of {d.scenarios['actions']['dividend']['amount']:.0f} cuts {b} headroom to "
             f"{fmt_m(after(div_sc))} (slide 8).",
             "Stress sizes are illustrative and the combination is severe"
             + ("; the BSCR threshold holds throughout." if holds else ".")],
            ["3", "Complete the transfer of run-off reserves and test further run-off disposals.",
             f"Modelled transfer adds {fmt_chg(after(lpt_sc) - base.loc[b, 'headroom'])} of {b} headroom and "
             f"{fmt_chg(lpt_bscr - base.loc['BSCR', 'headroom'])} "
             "on the BSCR (slide 8).",
             "Price and collateral are assumed, not the transaction's terms; the company's own estimate is on an "
             "undisclosed basis."],
            ["4", "Price growth and acquisitions for the capital they use, and direct growth to the higher-return segment.",
             f"Growth used {fmt_pct(used)} of the capital added in the year (slide 5); the acquisition case takes "
             f"{fmt_chg(after(acq_sc) - base.loc[b, 'headroom'])} of {b} headroom (slide 8); {seg.iloc[0]['segment']} "
             f"returns "
             f"{fmt_pct(seg.iloc[0]['return_on_allocated_capital'])} against "
             f"{fmt_pct(seg.iloc[1]['return_on_allocated_capital'])} "
             f"for {seg.iloc[1]['segment']} (slide 9).",
             "One year of underwriting income; allocation depends on assumed volatilities and dependence."],
            ["5", "Commission an independent review of reserve ranges before relying on reserve-risk diversification.",
             f"{_cap(MODULE_NAMES.get(mods.idxmax(), mods.idxmax()))} risk is the largest BSCR charge ({fmt_m(mods.max())}, "
             f"slide 3); back-tested 95% intervals covered {fmt_pct(ov['coverage_95'])} of outcomes (slide 11).",
             "Back-test data are US primary lines from 1988 to 2007, not this portfolio."]]
    y = _table(s, LEFT, TOP, [0.35, 3.6, 4.9, 3.483], rows, size=10.5, align=["c", "l", "l", "l"], bold_first_col=True)
    _text(s, LEFT, y + 0.2, WIDTH, [
        ("Next steps for the model", {"bold": True, "color": NAVY, "plain": True}),
        "Replace the assumed split by statutory line, zone and currency with internal data, and the synthetic catastrophe "
        "event set with vendor-model output.",
        f"Verify the {n_unver} parameters that are approximated or still to verify, obtain the agencies' own model "
        f"outputs to replace the BCAR "
        "approximation and the S&P proxy, and add entity-level constraints and fungibility.",
    ], size=12, bullets=True)


SLIDES = [_s1_title, _s2_adequacy, _s3_risk, _s4_frameworks, _s5_attribution, _s6_stress, _s7_outlook, _s8_actions,
          _s9_returns, _s10_reconciliation, _s11_validation, _s12_recommendations]


def build_deck(path: Path | str = REPORTS / "capital_deck.pptx", data: SimpleNamespace | None = None) -> Path:
    """Build the deck (16:9) from the model's results and return its path."""
    d = data if data is not None else collect()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(Inches(SLIDE_W)), Emu(Inches(SLIDE_H))
    for make in SLIDES:
        make(prs, d)
    cp = prs.core_properties
    cp.author = cp.last_modified_by = "pccap"
    cp.title = f"Capital adequacy review, year-end {d.year}"
    cp.subject = "Public-data capital model"
    cp.keywords = cp.comments = cp.category = ""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))
    return path
