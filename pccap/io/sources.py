"""Catalogue of public sources and a fetch-all routine."""
from __future__ import annotations

from .manifest import download

CAS_BASE_NEW = "https://www.casact.org/sites/default/files/2026-03/"
CAS_BASE_OLD = "https://www.casact.org/sites/default/files/2021-04/"

# line key -> (column suffix, 1998-2007 file name, 1988-1997 file name)
CAS_LINES = {
    "ppauto": ("B", "ppauto_pos98-07%20%281%29.csv", "ppauto_pos.csv"),
    "wkcomp": ("D", "wkcomp_pos_98-07.csv", "wkcomp_pos.csv"),
    "comauto": ("C", "comauto_pos_98-07.csv", "comauto_pos.csv"),
    "medmal": ("F2", "medmal_pos_98-07.csv", "medmal_pos.csv"),
    "prodliab": ("R1", "prodliab_pos_98-07.csv", "prodliab_pos.csv"),
    "othliab": ("H1", "othliab_pos_98-07.csv", "othliab_pos.csv"),
}

DOCS = {
    "docs/spnt_group_fcr_2025.pdf": (
        "https://s27.q4cdn.com/660241321/files/doc_downloads/2026/05/Group-FCR-2025-SiriusPoint-Ltd-Final.pdf",
        "SiriusPoint Group Financial Condition Report 2025 (BMA)"),
    "docs/sint_solo_sfcr_2025.pdf": (
        "https://s27.q4cdn.com/660241321/files/doc_downloads/2026/04/SINT-Solo-SFCR-2025-Final.pdf",
        "SiriusPoint International solo SFCR 2025 (Solvency II)"),
    "docs/spnt_10k_fy2025.htm": (
        "https://www.sec.gov/Archives/edgar/data/1576018/000157601826000032/spnt-20251231.htm",
        "SiriusPoint Form 10-K FY2025"),
    "docs/spnt_10k_fy2024.pdf": (
        "https://s27.q4cdn.com/660241321/files/doc_financials/2024/q4/SiriusPoint-2024-12-31-10-K.pdf",
        "SiriusPoint Form 10-K FY2024"),
    "docs/spnt_q3_2026_release.htm": (
        "https://www.sec.gov/Archives/edgar/data/0001576018/000157601826000101/exhibit991-earningspressre.htm",
        "SiriusPoint Q3 2026 earnings release"),
    "docs/bma_general_business_handbook_ye2024.pdf": (
        "https://www.bma.bm/viewPDF/documents/2024-12-02-12-54-52-2024-Year-end-General-Business-Handbook.pdf",
        "BMA 2024 Year-end General Business Capital and Solvency Return Instructions Handbook"),
    "docs/bma_group_handbook_ye2024.pdf": (
        "https://www.bma.bm/viewPDF/documents/2024-03-28-13-16-50-2024-Year-End-Insurance-Group-Instructions-Handbook.pdf",
        "BMA 2024 Year-end Insurance Group Instructions Handbook"),
    "docs/naic_pc_rbc_instructions_2022.pdf": (
        "https://secure.in.gov/idoi/files/INRBCP-22.pdf",
        "NAIC P&C RBC Report with Forecasting and Instructions, 2022 edition (state mirror)"),
    "sec/companyfacts_CIK0001576018.json": (
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0001576018.json",
        "SEC XBRL company facts, SiriusPoint Ltd."),
}

FRED_SERIES = ["DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "BAMLC0A0CM", "BAMLC0A1CAAA",
               "BAMLC0A2CAA", "BAMLC0A3CA", "BAMLC0A4CBBB", "BAMLH0A0HYM2", "SP500",
               "DEXUSUK", "DEXUSEU"]


def fetch_cas(force: bool = False) -> None:
    for line, (_, new, old) in CAS_LINES.items():
        download(CAS_BASE_NEW + new, f"cas/{line}_pos_1998_2007.csv",
                 "CAS loss reserving database, AY 1998-2007", force)
        download(CAS_BASE_OLD + old, f"cas/{line}_pos_1988_1997.csv",
                 "CAS loss reserving database, AY 1988-1997", force)


def fetch_docs(force: bool = False) -> list[str]:
    failed = []
    for rel, (url, notes) in DOCS.items():
        try:
            download(url, rel, notes, force)
        except Exception as exc:  # keep going; report at the end
            failed.append(f"{rel}: {exc}")
    return failed


def fetch_fred(force: bool = False) -> list[str]:
    failed = []
    for s in FRED_SERIES:
        try:
            download(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}",
                     f"fred/{s}.csv", f"FRED series {s}", force)
        except Exception as exc:
            failed.append(f"{s}: {exc}")
    return failed


def fetch_all(force: bool = False) -> list[str]:
    fetch_cas(force)
    return fetch_docs(force) + fetch_fred(force)
