# Data sources

Every raw file is downloaded by `python -m pccap fetch` into `data/raw/` and recorded in
`data/raw/MANIFEST.csv` (file, URL, retrieval time in UTC, SHA-256, size). Raw files are not
committed; the manifest is.

## 1. CAS Loss Reserving Database (NAIC Schedule P)

Source page: https://www.casact.org/publications-research/research/research-resources/loss-reserving-data-pulled-naic-schedule-p
Cite as: Casualty Actuarial Society, loss reserving data pulled from NAIC Schedule P.

Two releases are used, six lines each: accident years 1988-1997 and 1998-2007, ten development
lags, with the lower triangle included for validation. Amounts are USD thousands, net of
reinsurance.

| Line | Key | Files |
|---|---|---|
| Private passenger auto | `ppauto` | `ppauto_pos.csv`, `ppauto_pos98-07 (1).csv` |
| Workers' compensation | `wkcomp` | `wkcomp_pos.csv`, `wkcomp_pos_98-07.csv` |
| Commercial auto | `comauto` | `comauto_pos.csv`, `comauto_pos_98-07.csv` |
| Medical malpractice, claims made | `medmal` | `medmal_pos.csv`, `medmal_pos_98-07.csv` |
| Products liability, occurrence | `prodliab` | `prodliab_pos.csv`, `prodliab_pos_98-07.csv` |
| Other liability, occurrence | `othliab` | `othliab_pos.csv`, `othliab_pos_98-07.csv` |

### What was checked on the files

- **Headers differ between releases.** The 1988-97 files carry a line suffix (`IncurLoss_D`,
  `PostedReserve97_D`; the other-liability file uses a lower-case `_h1`). The 1998-07 files have no
  suffix and use `IncurredLosses` and `PostedReserves2007`. The loader asserts the exact header of
  each file before use.
- **Incurred loss includes bulk and IBNR reserves.** Reported (case-incurred) loss is
  `incurred - bulk`. The reserve engine uses cumulative paid loss, which avoids the question.
- **No duplicate (company, accident year, lag) rows**, and `DevelopmentYear = AccidentYear + lag - 1`
  in every file (tested).
- **Workers' compensation, accident year 2001, 1998-07 release:** earned premium for the retained
  single entities is about one fifth of the adjacent years while losses are in line, which gives an
  industry loss ratio above 300%. Net premium still equals direct minus ceded, so the cause is in
  the source premium field. That accident year is excluded from loss-ratio statistics
  (`pccap/engines/premium.py`, `EXCLUDED_ACCIDENT_YEARS`); a test asserts both the anomaly and the
  exclusion. Paid triangles are not affected.

### Filters (counts in `data/processed/cas_filter_log.csv`)

1. Single entities only (`Single == 1`); groups can be included with an option.
2. Complete 10 x 10 square.
3. Positive net earned premium in every accident year.
4. Usable paid triangle: no negative cumulative paid amount in the upper triangle and a positive
   latest-diagonal paid amount for every accident year.

Products liability keeps only a handful of companies after these filters; its statistics are shown
but should not be relied on.

## 2. Reference company disclosures (SiriusPoint Ltd., SEC CIK 1576018)

| Document | File | Use |
|---|---|---|
| Group Financial Condition Report 2025 (BMA) | `docs/spnt_group_fcr_2025.pdf` | Available capital, ECR, ECR ratio, risk profile |
| Form 10-K FY2025 | `docs/spnt_10k_fy2025.pdf` | Balance sheet, investments, reserves, recoverables, PMLs |
| Form 10-K FY2024 | `docs/spnt_10k_fy2024.pdf` | Prior-year comparatives |
| SiriusPoint International solo SFCR 2025 | `docs/sint_solo_sfcr_2025.pdf` | Solvency II templates for the Swedish entity |
| SEC XBRL company facts | `sec/companyfacts_CIK0001576018.json` | Tagged financial statement facts |

Each figure used by the model is in `config/reference_company.yaml` with its document, page and
status. SEC asks automated clients to identify themselves: set the `PCCAP_USER_AGENT` environment
variable to a name and contact before fetching from sec.gov.

## 3. Framework documents

| Document | File | Use |
|---|---|---|
| BMA, 2024 Year-end General Business Capital and Solvency Return Instructions Handbook | `docs/bma_general_business_handbook_ye2024.pdf` | BSCR formulas, upper-level correlation matrices |
| BMA, Insurance (Prudential Standards) (Insurance Group Solvency Requirement) Amendment Rules 2024 | `docs/bma_group_solvency_amendment_rules_2024.pdf` | Group BSCR factor tables (Schedule I) |
| BMA, Insurance (Prudential Standards) (Class 4 and Class 3B Solvency Requirement) Amendment Rules 2024 | `docs/bma_class4_3b_solvency_amendment_rules_2024.pdf` | Class 4 / 3B BSCR factor tables |
| NAIC, P&C RBC Report with Forecasting and Instructions, 2022 edition (state mirror) | `docs/naic_pc_rbc_instructions_2022.pdf` | RBC formula and factors |

The handbook prints the formulas but not the factor tables; those come from the Rules. Parameters
are in `config/frameworks/*.yaml`, each with source, page and status (`verified` or `to_verify`).

## 4. Market data (FRED)

Treasury yields `DGS1, DGS2, DGS5, DGS10, DGS30`; ICE BofA option-adjusted spreads `BAMLC0A0CM,
BAMLC0A1CAAA, BAMLC0A2CAA, BAMLC0A3CA, BAMLC0A4CBBB, BAMLH0A0HYM2`; `SP500`; `DEXUSUK`, `DEXUSEU`.
The ICE BofA series on FRED expose only recent history, so they cannot be used on their own to
calibrate a 2008-style spread shock.

## 5. Documents added for the other frameworks and for verification

| Document | File in `data/raw/docs/` | Use |
|---|---|---|
| BMA, Insurance Group Solvency Requirement Amendment Rules 2024, as made (BR 17/2024) | `bma_group_solvency_amendment_rules_2024_made_br17.pdf` | Verification of the BSCR factor tables |
| BMA, Class 4 and Class 3B Solvency Requirement Amendment Rules 2024, as made (BR 20/2024) | `bma_class4_3b_solvency_amendment_rules_2024_made_br20.pdf` | Same |
| Gazetted instruments BR 17/2024 and BR 20/2024 (bermudalaws.bm) | `bermudalaws_br17_2024_...pdf`, `bermudalaws_br20_2024_...pdf` | Making and operative dates |
| BMA Consultation Paper, BSCR Changes, April 2015 | `bma_consultation_paper_bscr_changes_2015_04.pdf` | Intended geographic diversification formula |
| Commission Delegated Regulation (EU) 2015/35, consolidated 14 Nov 2024 | `eu_delegated_regulation_2015_35_consolidated_20241114.xhtml` | Solvency II standard formula |
| Directive 2009/138/EC, consolidated 17 Jan 2025 | `eu_directive_2009_138_ec_consolidated_20250117.html` | Module correlation matrix (Annex IV) |
| AM Best, Understanding Global BCAR; Understanding BCAR for US P/C Insurers; Best's Credit Rating Methodology; Catastrophe Analysis; Available Capital and Insurance Holding Company Analysis | `ambest_*.pdf` | BCAR formula, factor tables, assessment thresholds |
| Two news-site reproductions of AM Best's 16 April 2026 release on SiriusPoint | `ambest_siriuspoint_rating_action_2026-04-16_*.html` | Published BCAR assessment category (secondary sources; the original release was not downloadable by script) |
| SiriusPoint third-quarter 2026 earnings release (investor site) | `spnt_q3_2026_release.html` | Run-off loss portfolio transfer statement, BSCR estimate of 232%, equity and debt at 30 Sept 2026 |

Not obtained: S&P Global Ratings' insurer capital criteria (the public page returned an access
error to a single ordinary request; no further attempt was made), and the original SEC-hosted
filings (sec.gov requires a contact in the request header; the investor-site copies are used).

FRED series added: `DEXSDUS` (SEK per USD).
