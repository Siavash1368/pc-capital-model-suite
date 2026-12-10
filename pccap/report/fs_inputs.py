# ruff: noqa: E501  (table of labels, paths and source URLs)
"""Workbook of the financial-statement figures the model uses.

Sheets
  Summary          key figures, YE2025 and YE2024 side by side
  Group_detail     every disclosed leaf of config/reference_company.yaml for the group, both years
  Swedish_entity   SiriusPoint International (Solvency II) figures, SEK thousands
  Model_inputs     how the disclosures are aggregated / allocated into the model's input set
  Sources          documents and status definitions
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..inputs import BOOKS, build, load_yaml
from ..io.manifest import ROOT

SECTIONS = {
    "regulatory_capital": "Regulatory capital (BMA FCR, 10-K)",
    "balance_sheet": "Balance sheet",
    "income_statement": "Income statement",
    "premiums": "Premiums and underwriting",
    "reserves": "Loss reserves",
    "investments": "Investments",
    "reinsurance": "Reinsurance",
    "catastrophe": "Catastrophe exposure (PMLs)",
    "fx": "Foreign exchange",
    "ratings": "Ratings",
}


def _leaves(node, path):
    if isinstance(node, dict) and "value" in node and ("source" in node or "status" in node):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _leaves(v, path + [str(k)])


def _fmt(v):
    if isinstance(v, (list, dict)):
        return str(v)
    return v


def group_detail() -> pd.DataFrame:
    ref = load_yaml("reference_company.yaml")
    rows: dict[tuple, dict] = {}
    for year in ("ye2025", "ye2024"):
        for section in ref.get(year, {}):
            for path, leaf in _leaves(ref[year][section], []):
                key = (section, ".".join(path))
                r = rows.setdefault(key, {"section": SECTIONS.get(section, section), "item": key[1].replace("_", " ")})
                r[f"{year[2:]}"] = _fmt(leaf["value"])
                r.setdefault("unit", leaf.get("unit", ""))
                r[f"source_{year[2:]}"] = leaf.get("source", "")
                r[f"status_{year[2:]}"] = leaf.get("status", "")
    order = list(SECTIONS.values())
    df = pd.DataFrame(rows.values())
    df["_o"] = df["section"].map(lambda s: order.index(s) if s in order else 99)
    df = df.sort_values("_o", kind="stable").drop(columns="_o")
    cols = ["section", "item", "2025", "2024", "unit", "source_2025", "status_2025", "source_2024", "status_2024"]
    return df.reindex(columns=cols)


def swedish_entity() -> pd.DataFrame:
    ref = load_yaml("reference_company.yaml")["sint_solo_2025"]
    rows = []
    for section, node in ref.items():
        for path, leaf in _leaves(node, []):
            rows.append({"section": section.replace("_", " "), "item": ".".join(path).replace("_", " "),
                         "value": _fmt(leaf["value"]), "unit": leaf.get("unit", ""),
                         "source": leaf.get("source", ""), "status": leaf.get("status", "")})
    return pd.DataFrame(rows)


def summary() -> pd.DataFrame:
    ref = load_yaml("reference_company.yaml")

    def get(year, *path):
        node = ref[year]
        try:
            for p in path:
                node = node[p]
            return node["value"]
        except (KeyError, TypeError):
            return None

    items = [
        ("Regulatory capital", "Available statutory economic capital and surplus (group)", ("regulatory_capital", "group", "available_statutory_economic_capital_and_surplus")),
        ("Regulatory capital", "Enhanced capital requirement, ECR (group)", ("regulatory_capital", "group", "ecr")),
        ("Regulatory capital", "ECR ratio, % (group)", ("regulatory_capital", "group", "ecr_ratio")),
        ("Regulatory capital", "Minimum solvency margin (group)", ("regulatory_capital", "group", "msm")),
        ("Regulatory capital", "EBS best-estimate net loss provision", ("regulatory_capital", "group", "ebs_technical_provisions", "best_estimate_net_loss_and_loss_expense_provision")),
        ("Regulatory capital", "EBS risk margin", ("regulatory_capital", "group", "ebs_technical_provisions", "risk_margin")),
        ("Balance sheet", "Total assets", ("balance_sheet", "total_assets")),
        ("Balance sheet", "Total liabilities", ("balance_sheet", "total_liabilities")),
        ("Balance sheet", "Total shareholders' equity", ("balance_sheet", "total_shareholders_equity")),
        ("Balance sheet", "Common shareholders' equity", ("balance_sheet", "common_shareholders_equity")),
        ("Balance sheet", "Series B preference shares", ("balance_sheet", "series_b_preference_shares")),
        ("Balance sheet", "Debt (carrying value)", ("balance_sheet", "debt_carrying_value")),
        ("Balance sheet", "Intangible assets", ("balance_sheet", "intangible_assets")),
        ("Balance sheet", "Insurance and reinsurance balances receivable", ("balance_sheet", "insurance_and_reinsurance_balances_receivable_net")),
        ("Income", "Net income available to common shareholders", ("income_statement", "net_income_available_to_common_shareholders")),
        ("Income", "Effective tax rate, %", ("income_statement", "effective_tax_rate")),
        ("Underwriting", "Gross written premium", ("premiums", "gross_written_premium", "total")),
        ("Underwriting", "Net written premium", ("premiums", "net_written_premium", "total")),
        ("Underwriting", "  of which Insurance & Services", ("premiums", "net_written_premium", "insurance_and_services")),
        ("Underwriting", "  of which Reinsurance", ("premiums", "net_written_premium", "reinsurance")),
        ("Underwriting", "Net earned premium", ("premiums", "net_earned_premium", "total")),
        ("Underwriting", "Net losses and LAE incurred", ("premiums", "loss_and_lae_incurred_net", "total")),
        ("Underwriting", "Prior-year reserve development", ("premiums", "prior_year_loss_reserve_development", "total")),
        ("Underwriting", "Catastrophe losses", ("premiums", "catastrophe_losses", "total")),
        ("Reserves", "Gross loss and LAE reserves", ("reserves", "gross_loss_and_lae_reserves")),
        ("Reserves", "Reinsurance recoverable on unpaid losses", ("reserves", "loss_and_lae_recoverable")),
        ("Reserves", "Net loss and LAE reserves", ("reserves", "net_loss_and_lae_reserves")),
        ("Investments", "Total investments", ("investments", "total_investments")),
        ("Investments", "Cash and cash equivalents", ("investments", "cash_and_cash_equivalents")),
        ("Investments", "Total debt securities", ("investments", "total_debt_securities")),
        ("Investments", "Fixed income duration, years", ("investments", "fixed_income_duration")),
        ("Reinsurance", "Recoverables, gross", ("reinsurance", "recoverable_by_rating", "total", "gross")),
        ("Reinsurance", "Collateral held", ("reinsurance", "recoverable_by_rating", "total", "collateral")),
        ("Reinsurance", "Recoverables, net of collateral", ("reinsurance", "recoverable_by_rating", "total", "net_of_collateral")),
    ]
    out = [{"area": a, "item": label, "YE2025": get("ye2025", *p), "YE2024": get("ye2024", *p)} for a, label, p in items]
    df = pd.DataFrame(out)
    num = pd.to_numeric(df["YE2025"], errors="coerce"), pd.to_numeric(df["YE2024"], errors="coerce")
    df["change"] = num[0] - num[1]
    return df


def model_inputs() -> pd.DataFrame:
    rows = []
    for year in ("ye2025", "ye2024"):
        inp = build(year)
        y = year[2:]

        def add(group, item, value, basis):
            rows.append({"year_end": y, "group": group, "item": item, "value": value, "basis": basis})

        add("Capital", "available capital (BSCR)", inp.available_capital, "disclosed")
        add("Capital", "minimum solvency margin", inp.disclosed_msm, "disclosed")
        for b, (seg, line) in BOOKS.items():
            add("Net written premium by book", f"{seg} / {line or 'run-off'}", inp.premium_by_book.get(b, 0.0),
                "segment NWP disclosed; split across lines by disclosed NEP mix (assumption)")
        for b, (seg, line) in BOOKS.items():
            add("Best-estimate net reserves by book", f"{seg} / {line or 'run-off'}", inp.reserve_by_book[b],
                "EBS total disclosed; split by disclosed GAAP net reserves by line (assumption)")
        for line, v in sorted(inp.premium_by_line.items()):
            add("Net premium by BSCR statutory line", line, v, "books mapped to BSCR lines with assumed weights")
        for line, v in sorted(inp.reserve_by_line.items()):
            add("Net reserves by BSCR statutory line", line, v, "books mapped to BSCR lines with assumed weights")
        for cls, buckets in inp.bonds.items():
            for r, v in sorted(buckets.items()):
                add("Bonds by class and BSCR rating", f"{cls}, rating {r}", v,
                    "class totals and rating totals disclosed separately; cross-allocated (assumption)")
        add("Other assets", "cash and short-term investments", inp.cash, "disclosed")
        for k, v in inp.equities.items():
            add("Other assets", f"equity-type holdings: {k}", v, "disclosed other long-term investments, mapped to BSCR classes")
        add("Other assets", "receivables due", inp.receivables_due, "disclosed total; due / deferred split assumed")
        add("Other assets", "receivables deferred", inp.receivables_deferred, "disclosed total; due / deferred split assumed")
        for r, v in sorted(inp.reinsurance_net.items()):
            add("Reinsurance recoverables net of collateral", f"BSCR rating {r}", v,
                "disclosed by AA / A / BBB / not rated; not rated mapped to BSCR 4 (assumption)")
        for z, (a, b) in inp.pml_net.items():
            add("Catastrophe PML, net of reinsurance, pre-tax", f"{z}: 1-in-100", a, "disclosed")
            add("Catastrophe PML, net of reinsurance, pre-tax", f"{z}: 1-in-250", b, "disclosed")
        add("Durations", "asset duration, years", inp.asset_duration, "disclosed")
        add("Durations", "liability duration, years", inp.liability_duration, "assumed equal to asset duration")
    df = pd.DataFrame(rows)
    wide = df.pivot_table(index=["group", "item", "basis"], columns="year_end", values="value", sort=False).reset_index()
    return wide.reindex(columns=["group", "item", "2025", "2024", "basis"])


SOURCES = pd.DataFrame([
    {"document": "SiriusPoint Group Financial Condition Report 2025 (BMA)", "used_for": "regulatory capital, EBS technical provisions, capital tiers",
     "url": "https://s27.q4cdn.com/660241321/files/doc_downloads/2026/05/Group-FCR-2025-SiriusPoint-Ltd-Final.pdf"},
    {"document": "SiriusPoint Form 10-K FY2025", "used_for": "balance sheet, income, premiums, reserves, investments, reinsurance, PMLs, US entities",
     "url": "https://s27.q4cdn.com/660241321/files/doc_financials/2025/q4/SiriusPoint-2025-12-31-10-K_FINAL.pdf"},
    {"document": "SiriusPoint Form 10-K FY2024", "used_for": "YE2024 comparatives",
     "url": "https://s27.q4cdn.com/660241321/files/doc_financials/2024/q4/SiriusPoint-2024-12-31-10-K.pdf"},
    {"document": "SiriusPoint International solo SFCR 2025", "used_for": "Swedish entity (Solvency II)",
     "url": "https://s27.q4cdn.com/660241321/files/doc_downloads/2026/04/SINT-Solo-SFCR-2025-Final.pdf"},
    {"document": "Status 'verified'", "used_for": "read on the cited page of the document", "url": ""},
    {"document": "Status 'derived'", "used_for": "computed from disclosed figures", "url": ""},
    {"document": "Status 'not_disclosed'", "used_for": "searched for and not found; value column holds the explanation", "url": ""},
    {"document": "Units", "used_for": "USD millions unless stated; Swedish entity in SEK thousands (templates) or SEK millions (narrative)", "url": ""},
])


def build_workbook(path: Path | None = None) -> Path:
    path = path or ROOT / "reports" / "financial_statement_inputs.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    sheets = {"Summary": summary(), "Group_detail": group_detail(), "Swedish_entity": swedish_entity(),
              "Model_inputs": model_inputs(), "Sources": SOURCES}
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False, startrow=2)
            ws = xw.sheets[name]
            ws["A1"] = {"Summary": "SiriusPoint: key financial-statement figures used by the model (USD m)",
                        "Group_detail": "Every disclosed figure used for the group, with document and page",
                        "Swedish_entity": "SiriusPoint International (Sweden), Solvency II disclosures",
                        "Model_inputs": "How the disclosures become the model's inputs (USD m)",
                        "Sources": "Documents, statuses and units"}[name]
            ws["A1"].font = Font(bold=True, size=12, color="1F3864")
            ws["A2"] = "Public disclosures only. Model inputs marked as allocated or assumed are not company figures."
            ws["A2"].font = Font(italic=True, size=9, color="666666")
            for c in ws[3]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F3864")
                c.alignment = Alignment(wrap_text=True, vertical="top")
            for i, col in enumerate(df.columns, start=1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(400)])
                ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 70)
                if df[col].dtype.kind == "f":
                    for row in ws.iter_rows(min_row=4, min_col=i, max_col=i):
                        row[0].number_format = "#,##0.0"
            ws.freeze_panes = "A4"
        xw.book.properties.creator = "pccap"
    return path
