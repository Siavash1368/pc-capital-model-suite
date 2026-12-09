# AM Best BCAR - calculation notes for the approximation

Calculator: `pccap/frameworks/bcar.py`. Parameters: `config/frameworks/am_best_bcar.yaml`.
Judgement inputs: `config/assumptions_bcar.yaml`. Tests: `tests/test_bcar.py`.

**What this is.** An approximation of Best's Capital Adequacy Ratio for the reference company,
built from public disclosures and the factor tables AM Best prints in its criteria. It shows
roughly where the company sits against AM Best's assessment guide and which way a stress or a
capital action moves it. **It is not AM Best's model and does not reproduce AM Best's score**
(section 6).

Page references are PDF page numbers (page index + 1). In the criteria procedures the printed
page number is the PDF page minus 1.

## 0. Sources

All five documents were downloaded without login from AM Best's public methodology page
(`https://www3.ambest.com/ambv/ratingmethodology/`) on 2026-12-09 and are recorded in
`data/raw/MANIFEST.csv`.

| Short name | Document (date) | File in `data/raw/docs/` | Used for |
|---|---|---|---|
| Global | Understanding Global BCAR (16 Jul 2026), 34 pp | `ambest_understanding_global_bcar.pdf` | formula, components, assessment guide, bond and reinsurer credit tables, equity factors, interest rate shocks, catastrophe |
| US P/C | Understanding BCAR for US Property/Casualty Insurers (25 Jun 2026), 46 pp | `ambest_understanding_bcar_us_pc.pdf` | worked sample, reserve and premium baseline factors, line correlations, available capital |
| BCRM | Best's Credit Rating Methodology (29 Aug 2024), 100 pp | `ambest_bcrm.pdf` | formula, assessment guide, role of BCAR |
| Cat | Catastrophe Analysis in Best's Credit Ratings (27 Feb 2026), 11 pp | `ambest_catastrophe_analysis.pdf` | catastrophe stress test, stressed tolerance |
| ACH | Available Capital and Insurance Holding Company Analysis (18 Sep 2025), 35 pp | `ambest_available_capital_and_holding_company.pdf` | available capital adjustments, hybrid limit |

"Understanding Universal BCAR" is no longer listed; "Understanding Global BCAR" is the current
criteria for rating units outside the US and Canada. The reference company is a Bermuda group, so
the Global criteria are the applicable ones. They describe the non-life reserve and premium method
but print no factor table; the US P/C criteria print the tables.

The rating action: AM Best press release of 16 Apr 2026. The Business Wire original refuses
scripted downloads (HTTP 403); two news-site reproductions are held
(`ambest_siriuspoint_rating_action_2026-04-16_bernews.html`, `..._reinsurancenews.html`).

Tables were parsed from the PDF text layer by position and spot-checked against rendered pages
(bond table p.30 Global, credit table p.32 Global, reserve factors p.44 US P/C). The bond table in
the two criteria is identical cell for cell. The US P/C copy of the reinsurer credit table (p.41-42)
is an image and was not compared.

## 1. What is verified in the documents

Status `verified` in the parameter file means the value is printed on the cited page. It does not
mean AM Best applies that value to the reference company.

### 1.1 Formula, levels, guide

| Item | Value | Where |
|---|---|---|
| BCAR | (Available Capital - Net Required Capital) / Available Capital x 100 | Global Exh. B.1 p.3; US P/C Exh. B.1 p.3; BCRM Exh. B.3 p.35 |
| Confidence levels | VaR 95, 99, 99.5, 99.6 (99.8 also calculated, for the ERM discussion only) | Global p.8; US P/C p.9 |
| Components | B1 fixed income, B2 equity, B3 interest rate, B4 credit, B5 reserves, B6 premiums, B7 business risk, B8 potential catastrophe losses | Global Exh. B.2 p.4 |
| Net required capital | sqrt(B1^2 + B2^2 + B3^2 + (0.5 B4)^2 + (0.5 B4 + B5)^2 + B6^2 + B8^2) + B7 | Global Exh. B.3 p.4; US P/C Exh. B.4 p.5 |
| Outside the square root | B7 only | Global p.5 |
| Catastrophe | B8 is in required capital at every level, inside the root; available capital is the same at every level | Global p.5, p.26 |

Assessment guide (Global Exh. B.7 p.9; US P/C Exh. B.8 p.9; BCRM Exh. B.4 p.36):

| BCAR | Assessment |
|---|---|
| > 25 at 99.6 | Strongest |
| > 10 at 99.6 and <= 25 at 99.6 | Very Strong |
| > 0 at 99.5 and <= 10 at 99.6 | Strong |
| > 0 at 99 and <= 0 at 99.5 | Adequate |
| > 0 at 95 and <= 0 at 99 | Weak |
| <= 0 at 95 | Very Weak |

The criteria call the table "a reasonable guide"; the analyst's assessment can differ, and BCRM
p.35 says two BCARs are typically run (rating unit and consolidated).

Worked sample (US P/C Exh. B.2 p.4), reproduced exactly by `net_required_capital` and tested:

| | VaR 95 | VaR 99 | VaR 99.5 | VaR 99.6 |
|---|---|---|---|---|
| B1 / B2 / B3 / B4 | 24,760 / 58,950 / 9,495 / 10,012 | 27,721 / 77,400 / 13,405 / 11,846 | 28,671 / 84,450 / 15,080 / 13,842 | 29,216 / 85,980 / 15,639 / 14,926 |
| B5 / B6 / B7 / B8 | 69,886 / 61,779 / 3,080 / 62,000 | 105,551 / 93,674 / 3,080 / 77,000 | 119,715 / 106,278 / 3,080 / 115,000 | 124,175 / 110,233 / 3,080 / 140,000 |
| Net required capital | 135,265 | 187,753 | 223,955 | 243,135 |
| BCAR (available capital 227,083) | 40.4 | 17.3 | 1.4 | -7.1 |

### 1.2 Factor tables and scalars

| Component | Verified content | Where |
|---|---|---|
| B1 | Baseline bond charges, 17 rating rows x maturity 1-10 years x 4 levels. No charge for AAA sovereigns. Cash 0.3%, short-term 1% (US P/C only; Global gives no number). No spread-of-risk surcharge above USD 500m invested assets | Global App. 1 p.30-31, p.11, p.14; US P/C p.12 |
| B2 | Common stock baseline 25 / 39 / 45 / 46% (Global, MSCI basis; US 25 / 38 / 43 / 44%). Other investments = common stock x 1.10. Affiliates 100% baseline | Global Exh. C.1 p.11, p.12-13; US P/C Exh. C.2 p.12 |
| B3 | Rate rise 170 / 240 / 270 / 280 bp. Charge = fixed income market value x duration x rise x exposure %, exposure % = gross 1-in-100 per-occurrence PML / liquid assets, minimum 10% | Global p.15; US P/C Exh. C.4 p.18 |
| B4 | Reinsurer credit charges, 18 ICR rows x collection year 1-10 x 4 levels; 49% for reinsurers not rated by AM Best. Receivables 5%. Collateral offsets at most 90% of the factor. Ceded leverage 5x / 7x / 10x gives 15 / 20 / 25% | Global App. 2 p.32-33, p.16-18 |
| B5 | Baseline reserve factors, 21 Schedule P lines x 4 sizes x 4 levels; Large size thresholds; industry reserve correlation matrix; 4% discount rate; stability factor range 0.70-1.30 | US P/C App. 4 p.44, App. 3 p.43, Exh. C.7 p.26, p.24, p.26 |
| B6 | Baseline premium factors (same shape); industry premium correlation matrix; profitability factor range 0.80-1.20 | US P/C App. 5 p.45, Exh. C.10 p.32, p.29 |
| B7 | 1% of off-balance-sheet items | Global p.25 |
| B8 | Net PML, per occurrence, all perils combined, pre-tax, including reinstatement premiums; return periods 20 / 100 / 200 / 250 years for VaR 95 / 99 / 99.5 / 99.6 | Global p.26, Exh. C.3 p.27 |

The two printed correlation matrices are symmetric but not positive semidefinite (smallest
eigenvalues about -0.03). They are used as printed: with non-negative charges the quadratic form
stays positive.

### 1.3 Available capital

| Item | Verified content | Where |
|---|---|---|
| Typical components | reported capital; asset, reserve and unearned premium equity; reinsurance; hybrid debt; future operating losses; intangibles; goodwill | Global Exh. B.4 p.6 |
| Goodwill and intangibles | excluded | ACH p.22 |
| Unearned premium equity | adds a deferred acquisition cost asset where the accounting regime has none, "similar to that reflected in US GAAP financials"; less a risk charge on unearned premium | ACH p.20; US P/C p.35 |
| Loss reserve equity | carried reserves less AM Best's ultimate discounted at 4%, after tax. Sample: (362,000 - 342,709) x (1 - 20%) = 15,433 | ACH p.21; US P/C p.35, Exh. B.2 p.4, Exh. C.6 p.25 |
| Fixed income equity | market value adjustment, pre-tax limited to +10% / -15% of reported capital (US statutory) | US P/C p.36 |
| Hybrids | equity credit up to 20% of available capital; none for senior debt | Global p.27; ACH p.3-5 |
| Surplus notes | deducted, then up to 90% / 95% equity credit (US statutory) | US P/C p.36 |
| Tax | three-year average effective rate | Global p.27; US P/C p.35 |

### 1.4 Catastrophe stress test

Separate from B8. AM Best also runs a stressed BCAR (Global p.28; US P/C p.37; Cat p.5): reported
surplus less the post-tax 1-in-100 net PML; recoverables up by at least 40% of (gross - net)
1-in-100 PML; reserves up by 40% of the net 1-in-100 PML; B8 kept. The standard assessment is kept
if the stressed BCAR stays above a tolerance (Cat Exh. C.2 p.6): > 10 at 99.6 for Strongest, > 0 at
99.5 for Very Strong, > 0 at 99 for Strong, > 0 at 95 for Adequate. `detail["cat_stress"]` holds this.

## 2. What is approximated, and how

Two parameters carry status `approximated`:

| Parameter | Stand-in | Why |
|---|---|---|
| `fixed_income.government_bucket_factor` | 0.1 / 0.3 / 0.4 / 0.4%, the US government row of the sample rating unit (US P/C Exh. C.3 p.16) | The inputs hold all government bonds in one bucket without ratings |
| `reserve.discount_factor_by_line` | By-line discount factors of the sample rating unit (US P/C Exh. C.6 p.25), 0.82 (workers compensation) to 0.98 | AM Best discounts at 4% over payout patterns it does not publish |

The second one matters: it sets adjusted reserves (the B5 exposure) and loss reserve equity, the
largest adjustment to available capital (USD 357m after tax at YE2025).

The larger approximations are in how published baseline factors are applied. They are judgement
inputs in `assumptions_bcar.yaml`, not parameters:

| Input | Treatment |
|---|---|
| Lines of business | Ten 10-K books mapped by judgement to nine of the 21 Schedule P lines. US industry factors are applied to a book that is largely non-US and partly reinsurance |
| Size category | "Large" for every line (every mapped line exceeds the published thresholds at YE2025; at YE2024 fidelity and surety premium does not, and the calculator notes it) |
| Reserves | BSCR reserve input restated to carried US GAAP reserves by the disclosed ratio; deficiency factor 1.00 |
| Company-specific factors | stability 1.00, profitability 1.00, growth 1.00 |
| Bonds | BSCR rating class mapped to the mid-notch row; one maturity = duration + 0.5 years, interpolated |
| Recoverables | BSCR rating class mapped to the mid-notch ICR row; one collection year = liability duration; net of all collateral |
| Catastrophe | All-zones occurrence PML at four return periods from the synthetic event set calibrated to the disclosed 1-in-100 and 1-in-250 zone PMLs, with the other-zones load. The 1-in-20 and 1-in-200 points are model output |
| Available capital | US GAAP total shareholders' equity, less intangibles, plus after-tax loss reserve equity; plus any change in `inp.available_capital` from the disclosed BSCR figure (stress and action code) |

This repo's own Schedule P volatility study (`data/processed/reserve_risk_params.csv`,
`premium_risk_params.csv`) is not used for B5 and B6. It was the fallback had AM Best not printed
factors; the printed baselines are closer to what AM Best uses, and the study covers six lines.

## 3. What is omitted

Each omission is zero or neutral by assumption. Most understate required capital.

- Growth charges on B5 and B6 (thresholds not published; 2025 net written premium grew about 18%).
- AM Best's reserve deficiency view; asbestos and environmental analysis.
- Underwriting cycle factor; adjustments for loss-sensitive, retroactive and finite reinsurance.
- Size adjustment to the line correlation matrices (lowers correlations for smaller units).
- Country investment class relativities; asset concentration charge; preferred stock, real estate
  and mortgage loan factors (no such holdings in the inputs); cash and short-term investments are
  one amount, charged at the cash factor.
- Reinsurance dependence charge; 90% cap on collateral credit; recoverables from reinsurers that
  AM Best does not rate are charged as "bbb", following the BSCR input mapping, not at 49%.
- B7 business risk (off-balance-sheet items not in the inputs).
- Terrorism and casualty catastrophe.
- Unearned premium risk charge; removal of loss portfolio transfer gains; equity credit for the
  subordinated notes; any haircut to the preference shares; deferred tax asset treatment; future
  operating losses; holding company and rating-unit views.
- All analyst adjustments.

## 4. What is unknown (`to_verify`, value null, not used)

Non-life line factors of the Global BCAR; country investment class relativities; current growth
thresholds; correlation size adjustment; reserve deficiency factor for the reference company;
underwriting cycle factor; industry recoverables-to-capital benchmark; deferred tax asset
treatment; equity credit given to the reference company's preference shares and notes; AM Best's
BCAR scores for the reference company (published in Best's Credit Reports, subscription).

Parameter count: 47 verified, 2 approximated, 12 to_verify (`pccap.frameworks.base.audit("am_best_bcar")`).

## 5. Result and comparison with the published assessment

USD millions. Run: `bcar.summary_table(inputs.build("ye2025"))`.

| YE2025 | VaR 95 | VaR 99 | VaR 99.5 | VaR 99.6 |
|---|---|---|---|---|
| B1 fixed income | 54.8 | 77.3 | 86.6 | 89.4 |
| B2 equity | 86.7 | 135.2 | 156.0 | 159.4 |
| B3 interest rate | 28.6 | 40.4 | 45.4 | 47.1 |
| B4 credit | 145.3 | 161.9 | 173.4 | 176.7 |
| B5 reserves | 638.9 | 964.8 | 1,092.1 | 1,134.0 |
| B6 premiums | 496.7 | 749.4 | 848.0 | 880.4 |
| B7 business risk | 0.0 | 0.0 | 0.0 | 0.0 |
| B8 catastrophe | 114.3 | 181.5 | 220.7 | 233.6 |
| Net required capital | 884.7 | 1,311.7 | 1,482.9 | 1,538.6 |
| Available capital | 2,706.7 | 2,706.7 | 2,706.7 | 2,706.7 |
| **BCAR** | **67.3** | **51.5** | **45.2** | **43.2** |
| BCAR after catastrophe stress | 64.9 | 48.0 | 41.2 | 39.0 |

| | YE2025 | YE2024 |
|---|---|---|
| Total shareholders' equity (US GAAP) | 2,470.9 | 1,938.8 |
| Intangible assets | -121.2 | -140.8 |
| Loss reserve equity after 15% tax (pre-tax 420.1 / 391.8) | +357.0 | +333.1 |
| Unearned premium equity, fixed income equity, debt credit | 0 | 0 |
| **Available capital** | **2,706.7** | **2,131.1** |
| Net required capital at 99.6 | 1,538.6 | 1,398.6 |
| BCAR at 95 / 99 / 99.5 / 99.6 | 67.3 / 51.5 / 45.2 / 43.2 | 62.8 / 44.5 / 36.9 / 34.4 |
| Assessment from the guide | Strongest | Strongest |
| After catastrophe stress, 99.6 | 39.0 (within tolerance) | 28.1 (within tolerance) |

**Published check.** AM Best, 16 Apr 2026: the group's "risk-adjusted capitalisation, which was at
the strongest level at year-end 2025, as measured by BCAR". The approximation gives Strongest for
YE2025. That is agreement on a category and nothing more: the published information is one of six
categories, the threshold is BCAR > 25 at 99.6, and many wrong models would also land above it. No
AM Best score was obtained, so the 43.2 cannot be checked. The YE2024 result has no check in the
documents held here.

Sensitivity of the YE2025 result to the neutral assumptions (BCAR at 99.6; base 43.2):

| Change | BCAR at 99.6 | Assessment |
|---|---|---|
| Reserve deficiency factor 1.10 | 32.9 | Strongest |
| Stability 1.30 and profitability 1.20 (top of the published ranges) | 29.4 | Strongest |
| Stability 0.70 and profitability 0.80 (bottom of the ranges) | 56.7 | Strongest |
| Growth factor 1.10 on B5 and B6 | 38.0 | Strongest |
| No loss reserve equity | 34.5 | Strongest |
| Not-rated recoverables (448.7 net of collateral) at 49% | 40.2 | Strongest |
| Strategic investments at 100% | 42.9 | Strongest |
| Deficiency 1.10, stability 1.30, profitability 1.20, not-rated at 49%, strategic at 100%, together | 12.7 | Very Strong |

For YE2024 (base 34.4) the margin is thinner: deficiency 1.10 gives 21.1, the top of the factor
ranges gives 18.6, and no loss reserve equity gives 22.2, each Very Strong.

## 6. Why this indicates direction and does not replicate AM Best's model

1. **Inputs.** AM Best works from the Supplemental Rating Questionnaire: the bond ladder by rating
   and maturity, recoverables by reinsurer and year, reserves and premium by line, the full
   all-perils PML curve. The model has ten books, whole-letter rating buckets, one duration and
   two disclosed PML points per zone.
2. **Factors.** Only baselines are public. Stability, profitability, deficiency, growth, cycle and
   size-of-correlation adjustments are set per rating unit. Within the published ranges alone the
   YE2025 score at 99.6 runs from about 29 to 57.
3. **Line factors.** The printed non-life factors are US industry factors by Schedule P line. The
   applicable Global criteria print none. Applying US baselines to accident and health, London
   market specialty and global reinsurance is a judgement.
4. **Available capital.** The starting point, equity credit for hybrids and the reserve view are
   AM Best's. Loss reserve equity here rests on sample discount factors.
5. **Scope.** This is one consolidated calculation. AM Best assesses rating units and the
   consolidated group, and the assessment also reflects stress tests and analyst judgement.
6. **Check.** One published category for one year-end.

Use it to rank stresses and actions on a BCAR-like measure and to see which components drive the
result (reserves and premiums are about three quarters of gross required capital). Do not quote
the scores as AM Best's.

## 7. Interface

- `compute(inp, params=None, assumptions=None) -> CapitalResult`: `required` = net required
  capital at 99.6; `available` = available capital; `by_module` = B1-B8 at 99.6;
  `detail["bcar"]`, `detail["nrc"]`, `detail["components"]` keyed by level (95.0, 99.0, 99.5, 99.6);
  `detail["assessment"]`; `detail["available_capital_build"]`; `detail["cat_stress"]`.
  `ratio` = available / required is kept for interface consistency and is not an AM Best measure.
- `assessment(bcar_by_level, thresholds=None)`; `stressed_assessment(...)`;
  `net_required_capital(b)`; `summary_table(inp)`.
- Response to changed inputs: `premium_by_book` moves B6; `reserve_by_book` moves B5 and loss
  reserve equity; `bonds` moves B1 and B3; `equities` moves B2; `reinsurance_net` moves B4;
  `pml_net` / `pml_gross` move B8 and B3; a change in `available_capital` from the disclosed BSCR
  figure for the year is added one for one to BCAR available capital.
