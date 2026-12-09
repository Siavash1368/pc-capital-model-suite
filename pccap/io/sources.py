# ruff: noqa: E501  (long source URLs and notes)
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
    "docs/spnt_10k_fy2024.pdf": (
        "https://s27.q4cdn.com/660241321/files/doc_financials/2024/q4/SiriusPoint-2024-12-31-10-K.pdf",
        "SiriusPoint Form 10-K FY2024"),
    "docs/bma_general_business_handbook_ye2024.pdf": (
        "https://www.bma.bm/viewPDF/documents/2024-12-02-12-54-52-2024-Year-end-General-Business-Handbook.pdf",
        "BMA 2024 Year-end General Business Capital and Solvency Return Instructions Handbook"),
    "docs/naic_pc_rbc_instructions_2022.pdf": (
        "https://secure.in.gov/idoi/files/INRBCP-22.pdf",
        "NAIC P&C RBC Report with Forecasting and Instructions, 2022 edition (state mirror)"),
    "docs/ambest_available_capital_and_holding_company.pdf": (
        "https://www3.ambest.com/ambv/ratingmethodology/OpenPDF.aspx?rc=266915",
        "AM Best criteria: Available Capital and Insurance Holding Company Analysis"),
    "docs/ambest_bcrm.pdf": (
        "https://www3.ambest.com/ambv/ratingmethodology/OpenPDF.aspx?rc=250950",
        "AM Best, Best's Credit Rating Methodology (BCRM)"),
    "docs/ambest_catastrophe_analysis.pdf": (
        "https://www3.ambest.com/ambv/ratingmethodology/OpenPDF.aspx?rc=190784",
        "AM Best criteria: Catastrophe Analysis in Best's Credit Ratings"),
    "docs/ambest_siriuspoint_rating_action_2026-04-16_bernews.html": (
        "https://bernews.com/2026/04/am-best-upgrades-ratings-of-siriuspoint/",
        "Reproduction of AM Best press release of 16 Apr 2026 on SiriusPoint (BCAR assessment category at YE2025); secondary source, businesswire original returns HTTP 403 to scripts"),
    "docs/ambest_siriuspoint_rating_action_2026-04-16_reinsurancenews.html": (
        "https://www.reinsurancene.ws/am-best-upgrades-siriuspoints-credit-ratings/",
        "Reproduction of AM Best press release of 16 Apr 2026 on SiriusPoint (BCAR assessment category at YE2025); secondary source, businesswire original returns HTTP 403 to scripts"),
    "docs/ambest_understanding_bcar_us_pc.pdf": (
        "https://www3.ambest.com/ambv/ratingmethodology/OpenPDF.aspx?rc=197686",
        "AM Best criteria: Understanding BCAR for US Property/Casualty Insurers"),
    "docs/ambest_understanding_global_bcar.pdf": (
        "https://www3.ambest.com/ambv/ratingmethodology/OpenPDF.aspx?rc=197667",
        "AM Best criteria: Understanding Global BCAR (successor title to Understanding Universal BCAR)"),
    "docs/bermudalaws_br17_2024_group_solvency_amendment_rules.pdf": (
        "https://www.bermudalaws.bm/Document/%7B487312dc-a5b0-451e-9fd8-134458096241%7D",
        "BR 17/2024 gazetted instrument on bermudalaws.bm (6 pages; Schedules published on bma.bm under s.6A(8))"),
    "docs/bermudalaws_br20_2024_class4_3b_solvency_amendment_rules.pdf": (
        "https://www.bermudalaws.bm/Document/%7B02f22459-e08a-4f0b-ac73-267f46816eb1%7D",
        "BR 20/2024 gazetted instrument on bermudalaws.bm (5 pages; Schedules published on bma.bm under s.6A(8))"),
    "docs/bma_class4_3b_solvency_amendment_rules_2024.pdf": (
        "https://cdn.bma.bm/documents/2026-01-09-10-55-51-2023-09-22-16-25-47-Amendment-Rules-2024.-Insurance-Prudential-Standards-Class-4-and-Class-3B-Solvency-Requirement-Rules.pdf",
        "BMA Insurance (Prudential Standards) (Class 4 and Class 3B Solvency Requirement) Amendment Rules 2024 - replaces Schedule I (BSCR)"),
    "docs/bma_class4_3b_solvency_amendment_rules_2024_made_br20.pdf": (
        "https://www.bma.bm/viewPDF/documents/2024-03-28-13-20-54-Insurance-Prudential-Standards-Class-4-and-Class-3B-Solvency-Requirement-Amendment-Rules-2024.pdf",
        "BR 20/2024 as made 12 Mar 2024, operative 31 Mar 2024; BMA-published version with Schedules (no DRAFT watermark); used to verify bscr.yaml"),
    "docs/bma_consultation_paper_bscr_changes_2015_04.pdf": (
        "https://cdn.bma.bm/documents/2018-12-31-05-25-28-CONSULTATION-PAPER---BSCR-CHANGES.pdf",
        "BMA Consultation Paper BSCR Changes (April 2015); section IV para 25 gives the geographic diversification factor 0.75 + 0.25*H (Herfindahl index)"),
    "docs/bma_group_solvency_amendment_rules_2024.pdf": (
        "https://cdn.bma.bm/documents/2026-01-09-10-54-12-2023-09-22-14-28-02-Amendment-Rules-2024.-Insurance-Prudential-Standards-Group-Solvency-Requirement-Rules.pdf",
        "BMA Insurance (Prudential Standards) (Insurance Group Solvency Requirement) Amendment Rules 2024 - replaces Schedule I (Group BSCR)"),
    "docs/bma_group_solvency_amendment_rules_2024_made_br17.pdf": (
        "https://www.bma.bm/viewPDF/documents/2024-03-28-13-20-55-Insurance-Prudential-Standards-Group-Solvency-Requirement-Amendment-Rules-2024.pdf",
        "BR 17/2024 as made 12 Mar 2024, operative 31 Mar 2024; BMA-published version with Schedules (no DRAFT watermark); used to verify bscr.yaml"),
    "docs/eu_delegated_regulation_2015_35_consolidated_20241114.xhtml": (
        "http://publications.europa.eu/resource/cellar/d4117d51-ac28-11ef-acb1-01aa75ed71a1.0001.02/DOC_1",
        "Commission Delegated Regulation (EU) 2015/35 (Solvency II), consolidated version 02015R0035-20241114, English XHTML from the EU Publications Office (cellar); linked from the EUR-Lex page for CELEX:02015R0035-20241114"),
    "docs/eu_directive_2009_138_ec_consolidated_20250117.html": (
        "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:02009L0138-20250117",
        "Directive 2009/138/EC (Solvency II), EUR-Lex consolidated version 02009L0138-20250117, English HTML"),
    "docs/spnt_10k_fy2025.pdf": (
        "https://s27.q4cdn.com/660241321/files/doc_financials/2025/q4/SiriusPoint-2025-12-31-10-K_FINAL.pdf",
        "SiriusPoint Form 10-K FY2025 (investor site PDF)"),
    "docs/spnt_q3_2026_release.html": (
        "https://investors.siriuspt.com/press-releases/news-details/2026/SiriusPoint-Reports-Third-Quarter-2026-Results-and-Announces-LPT-on-Remaining-Run-Off-Reserves/default.aspx",
        "SiriusPoint Q3 2026 earnings press release (5 Nov 2026), investor-site HTML page; no PDF version was found on the investor site or q4cdn"),
    "sec/companyfacts_CIK0001576018.json": (
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0001576018.json",
        "SEC XBRL company facts, SiriusPoint Ltd."),
}

FRED_SERIES = ["DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "BAMLC0A0CM", "BAMLC0A1CAAA",
               "BAMLC0A2CAA", "BAMLC0A3CA", "BAMLC0A4CBBB", "BAMLH0A0HYM2", "SP500",
               "DEXUSUK", "DEXUSEU", "DEXSDUS"]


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
