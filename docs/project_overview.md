# Project overview: pc-capital-model-suite

Architecture, formulas, results, findings and limitations in one document. All figures are USD
millions at year-end 2025 unless stated, and come from `python -m pccap run-all`. "Model" figures
are this project's; "disclosed" figures are the company's public filings. For the short reading of
the results, see `docs/SiriusPoint_capital_summary.md`.

---

## 1. Executive description

A public-data capital model for a stylised Bermuda specialty (re)insurer calibrated to SiriusPoint
Ltd.'s disclosures. One set of inputs (premium and reserves by book, investments, reinsurance
recoverables, catastrophe exposure, available capital) drives five capital frameworks (Bermuda BSCR,
Solvency II, US NAIC P&C RBC, AM Best BCAR, an S&P-style proxy) and an internal economic capital
model. On top sit the routines a capital team runs: reconciliation to disclosed figures, driver
attribution, stress tests, capital actions, a three-year projection and identification of the
binding constraint. Results are delivered as tables, charts, an Excel workbook, a dashboard, Power
BI-ready tables and a board-style deck.

In one sentence: *this project rebuilds the five regulatory and rating-agency capital views of a Bermuda
(re)insurer from its public filings and the published rules, reconciled them to what the company
discloses, and uses them to show which constraint binds and what each capital action buys.*

What it is not: the company's model; a replication of AM Best's or S&P's proprietary models; a
production submission.

## 2. Architecture

```
public sources ──► pccap/io ──► config/reference_company.yaml (disclosures, page-referenced)
(filings, Schedule P,          config/assumptions*.yaml       (undisclosed inputs, with rationale)
 BMA/EU/NAIC/AM Best,                 │
 FRED)                                ▼
                          pccap/inputs.py: CompanyInputs (one set of inputs)
                                      │
         ┌──────────────┬─────────────┼──────────────┬───────────────┬──────────────┐
         ▼              ▼             ▼              ▼               ▼              ▼
   engines/reserve  frameworks/   frameworks/    frameworks/    frameworks/   engines/
   premium, cat     bscr          solvency2      naic_rbc       bcar, sp      economic_capital
         │              └─────────────┴──────┬───────┴───────────────┘              │
         │                                   ▼                                       │
         │              analysis/: reconcile, gap, stress, actions, attribution,    │
         │                         projection, integrated (all frameworks), economic ◄┘
         ▼                                   ▼
   analysis/reserve_study,        report/: charts, excel, deck, exports, registers; app.py
   undercoverage
```

Every framework implements `compute(CompanyInputs) -> CapitalResult` (required, available, ratio,
stand-alone charges by module, detail, parameters used and their status). Stresses and actions are
functions that return changed inputs, so every framework sees the same scenario.

## 3. Business purpose of each module

| Module | What it answers |
|---|---|
| `io/` | Where did every number come from? (download manifest with URL, date, hash) |
| `engines/reserve.py` | How uncertain are reserves, over the ultimate and one-year horizons? |
| `analysis/reserve_study.py`, `undercoverage.py` | Do those uncertainty estimates hold up against what actually happened? |
| `engines/premium.py` | How volatile are loss ratios by line? |
| `engines/cat.py` | What does the catastrophe loss distribution look like given the disclosed PMLs? |
| `frameworks/bscr.py` | What is the Bermuda regulatory requirement (the group supervisor's view)? |
| `frameworks/solvency2.py` | What is the requirement for the Swedish entity, and what would the group look like under Solvency II? |
| `frameworks/naic_rbc.py` | What is the US entity's RBC position and action level? |
| `frameworks/bcar.py` | Where does the group sit against AM Best's "strongest" threshold? |
| `frameworks/sp.py` | An indicative rating-agency view at higher confidence levels (proxy only) |
| `engines/economic_capital.py` | What is the company's own view of risk, how much diversification, which risks and segments consume capital? |
| `analysis/reconcile.py`, `gap.py` | How close is the model to disclosed figures, and what could explain the difference? |
| `analysis/attribution.py` | What moved capital between year-ends? |
| `analysis/stress.py`, `integrated.py` | Does capital survive adverse scenarios, and which constraint binds? |
| `analysis/actions.py` | What does a reinsurance deal, dividend, raise or acquisition do to each ratio? |
| `analysis/projection.py`, `integrated.projection_all` | Where are the ratios in three years under the business plan? |
| `report/` and `app.py` | Board, Excel and dashboard outputs |

## 4. Input data and sources

| Data | Source | Use |
|---|---|---|
| Loss triangles, 6 lines, AY 1988-2007, with lower triangles | CAS loss reserving database (NAIC Schedule P) | Reserve and premium risk calibration, back-test |
| Group available capital, ECR, ratio, MSM, tiers, EBS technical provisions | SiriusPoint Group Financial Condition Report 2025 | BSCR reconciliation and inputs |
| Premiums and reserves by line, investments, ratings, recoverables, PMLs, balance sheet | Forms 10-K FY2025 and FY2024 | Exposure inputs |
| US entity statutory surplus and Authorized Control Level | 10-K FY2025, Note 22 | RBC reconciliation |
| Swedish entity SCR by module, technical provisions, premiums, own funds | SiriusPoint International SFCR 2025 | Solvency II reconciliation |
| Run-off LPT statement, BSCR estimate 232%, equity and debt at 30 Sept 2026 | Q3 2026 earnings release | Comparison points |
| BSCR formulas; factor tables | BMA 2024 handbook; Amendment Rules 2024 (BR 17/2024, BR 20/2024) | BSCR |
| Solvency II standard formula | Delegated Regulation (EU) 2015/35 and Directive 2009/138/EC, EUR-Lex consolidated | Solvency II |
| P&C RBC | NAIC P&C RBC instructions, 2022 edition | RBC |
| BCAR | Five public AM Best criteria documents; AM Best release reproduced by two news sites | BCAR |
| Treasury yields, spreads, S&P 500, FX | FRED | Economic capital calibration |

Not obtained: S&P's criteria (access error on one ordinary request; nothing circumvented).

## 5. Formulas and where they are implemented

| Item | Formula | Code |
|---|---|---|
| Chain-ladder | `f_j = Σ C(i,j+1) / Σ C(i,j)` | `engines/reserve.py: development_factors` |
| Mack standard error | `σ_j² = Σ C(i,j)(C(i,j+1)/C(i,j) − f_j)² / (n−j−2)`; MSE with covariance across accident years | `mack` |
| One-year view | Merz-Wüthrich (2008) process + parameter terms | `merz_wuthrich` |
| ODP bootstrap | Pearson residuals, refit, gamma process noise | `bootstrap_odp` |
| Back-test z | `(ln actual − ln predicted + s²/2) / s`, `s² = ln(1+CoV²)` | `analysis/undercoverage.py` |
| Correlation aggregation | `√(cᵀ R c)` | `engines/aggregation.py` |
| BSCR | `Basic = √(cᵀRc)` over market, credit, P&C; `BSCR = Basic × (1 + op%)`; `ECR = max(MSM, BSCR)`; TCL = 120% ECR | `frameworks/bscr.py` |
| BSCR premium / reserve | factor by statutory line × exposure, 24×24 correlation; premium less `avgpremcap × AAL/40%` | `premium_risk`, `reserve_risk` |
| BSCR natural cat | `Net PML − (cat premium + AAL/40%) + 10% × (Gross − Net PML)`, PML = 99% TVaR aggregate | `catastrophe_risk` |
| Geographic diversification (BMA intent) | `total × (0.75 + 0.25 H)`, `H = Σ zone share²` | `analysis/gap.py: geographic_factor` |
| Solvency II non-life | `3 σ V`, σ combined from premium and reserve sigmas, LoB correlation | `frameworks/solvency2.py` |
| Solvency II SCR | `BSCR + op − LAC DT`, `op = min(30% BSCR, …)` | same |
| RBC | `[R0 + √(R1²+R2²+R3²+R4²+R5²+Rcat²)] × 1.03`; half of reinsurance R3 can move to R4; `ACL = 50%` | `frameworks/naic_rbc.py` |
| BCAR | `(AC − NRC)/AC × 100`; `NRC = √(B1²+B2²+B3²+(½B4)²+(½B4+B5)²+B6²+B8²) + B7` | `frameworks/bcar.py` |
| Cat event set | Poisson × lognormal; `F(q_p) = 1 + ln(p)/λ` solved through two PMLs | `engines/cat.py` |
| Economic capital | Gaussian / t copula over 26 drivers; capital = VaR or TVaR − mean | `engines/economic_capital.py` |
| Euler allocation | `E[L_k │ L ≥ VaR] − E[L_k]` | `measure` |
| Shapley attribution | average of each driver's marginal effect over all 7! orders | `analysis/attribution.py` |
| Headroom | `available − capital needed at threshold`; BCAR threshold `NRC / (1 − 25%)` | `analysis/integrated.py` |

## 6. Numerical results

**Frameworks, year-end 2025**

| Framework | Required | Available | Metric | Headroom over threshold |
|---|---|---|---|---|
| BSCR (group) | 1,474.5 | 3,419.3 | 232% | 1,650 |
| Solvency II (group lens, hypothetical) | 2,896.2 | 3,419.3 | 118% | 523 |
| US RBC (US entity, constructed) | 226.3 ACL | 777.8 TAC | 344% | 325 |
| BCAR (approximation) | 1,538.6 NRC at 99.6 | 2,706.7 | 67.3 / 51.5 / 45.2 / 43.2 at 95 / 99 / 99.5 / 99.6: Strongest | 655 |
| S&P proxy | 1,040 / 1,197 / 1,434 / 1,753 at 99.5 / 99.8 / 99.95 / 99.99% | 2,349.7 | all four levels met | 916 |

Year-end 2024: BSCR 212%, BCAR 34.4 at 99.6 (Strongest), US RBC 331%, S&P proxy deficit of 13.7 at
99.99%.

**BSCR modules, YE2025:** reserve 924.9, premium 606.3, catastrophe 230.5, credit 144.8, equity
116.2, interest rate 105.2, currency 93.3, fixed income 77.2, operational 70.2; stand-alone sum
2,368.7; diversification -894.2.

**Economic capital:** 99% TVaR 1,373; 99.5% VaR 1,318; 99.6% VaR 1,362; t-copula 99% TVaR 1,590
(+16%). Diversification benefit 41%. Allocation of 99% TVaR: reserve 626 (46%), premium 294 (21%),
spread 189 (14%), rate 91, equity 67, catastrophe 64, operational 36, credit 7. By segment:
Reinsurance 567, Insurance & Services 362, investments/credit/operational 389, run-off 56. Return
on allocated capital (disclosed underwriting income): Insurance & Services 34%, Reinsurance 16%,
run-off -51%. Monte Carlo standard error of the 99.5% VaR: 4.5.

**Attribution YE2024 → YE2025 (BSCR ratio, Shapley, points):** available capital +41.6, premium
volume -10.6, reserve volume -10.8, reinsurance -1.7, catastrophe +1.2, investments -0.2;
total +19.5 (212% → 232%).

**Stress (headroom):** combined catastrophe + spreads + reserves leaves BSCR 627 and US RBC 64 of
headroom but BCAR -286 (BCAR 13.9 at 99.6) and S&P proxy -3.

**Actions (BSCR ratio change):** LPT of run-off +21.9 pts, debt or hybrid 300 +20.3, quota share
+3.9, growth -2.5, dividend 200 -13.6, acquisition -24.4.

**Projection, year 3:** BSCR 252% (base), 247% (downside), 244% (upside); BCAR 50.5 / 48.1 / 49.3.

**Reserve back-test:** Mack 95% coverage 76% over 490 companies; RMS of standardised error 2.37.

## 7. Key findings and management implications

1. **Rating-agency capital binds, not regulatory capital.** BSCR headroom is about 1.65bn; BCAR
   headroom over "Strongest" is about 0.66bn. Capital decisions should be tested first against the
   BCAR 99.6 level. (Hedge: BCAR company-specific factors are not public.)
2. **The combined stress costs "Strongest" but not regulatory adequacy.** After a 1-in-250
   catastrophe year with spread widening and a 10% reserve deterioration, BSCR is 158% (above the
   120% target level) but BCAR is 13.9 ("Very Strong").
3. **The run-off LPT is the most capital-efficient action modelled.** It removes 160 of
   stand-alone reserve charge for 2 of new credit charge and lifts every ratio; the company's own
   figure is "over $200 million" released.
4. **Growth uses capital faster than weaker earnings do.** In the projection, the higher-growth
   plan ends with a lower BSCR ratio than the low-growth, weak-underwriting plan.
5. **Reserve risk dominates** every framework and the internal model (46% of allocated economic
   capital), and the back-test says triangle-based reserve volatility understates the error
   actually observed by a factor of about two.
6. **Distributions and the preference redemption weigh equally:** 200 of cash out costs 13.6 BSCR
   points and 4.5 BCAR points whatever its form.

## 8. Comparison of the five frameworks

| | BSCR | Solvency II | US RBC | AM Best BCAR | S&P |
|---|---|---|---|---|---|
| Who | BMA, group supervisor | EU; Swedish entity | US state regulators | Rating agency | Rating agency |
| Calibration | 99% TVaR, one year | 99.5% VaR, one year | factor-based | VaR 95 to 99.6 | 99.5% to 99.99% |
| Aggregation | correlation matrices, 3 levels | correlation matrices | covariance, R0 outside | covariance, B7 outside, half-credit split | correlations (proxy) |
| Available capital | statutory economic capital | eligible own funds | total adjusted capital | equity + loss reserve equity − intangibles | TAC (proxy: equity − intangibles) |
| Threshold | ECR, TCL = 120% | SCR 100% | CAL 200% of ACL | BCAR > 25 at 99.6 for Strongest | level met → assessment |
| Here | verified, group | verified; Swedish entity real, group hypothetical | verified 2022 factors; entity constructed | public criteria, company factors neutral | proxy only |

Why ratios differ for the same balance sheet: different confidence levels and risk measures,
different available-capital definitions (BCAR adds loss reserve equity; S&P deducts more), and
different treatment of catastrophe and structured securities (Solvency II's securitisation charge
dominates the group lens).

## 9. Reconciliation and validation findings

| Test | Model | Disclosed | Gap |
|---|---|---|---|
| Group ECR YE2025 / YE2024 | 1,474.5 / 1,335.1 | 1,336.6 / 1,243.7 | +10.3% / +7.3% |
| Swedish SCR (SEK k) | 4,816,194 | 4,237,264 | +13.7%; operational module exact |
| US entity ACL YE2025 / YE2024 | 226.3 / 193.4 | 263.4 / 192.0 | -14.1% / +0.7% |
| BCAR category YE2025 | Strongest | Strongest | category only |
| BMA factor tables | draft PDFs | rules as made | identical |
| Mack (1993) example | 18,680,856; s.e. 2,447,095 | published | exact |
| AM Best worked example | NRC and BCAR at 4 levels | criteria Exhibit B.2 | exact |

The BSCR gap is inside the uncertainty of undisclosed inputs: a geographic diversification credit
alone moves the ECR by -178 (gap +138), treating run-off as structured / finite reinsurance by -97,
mapping A&H to personal accident by +98. The model was not tuned. Details: `docs/validation.md`.

## 10. Known limitations and unresolved issues

- Undisclosed inputs: line split across 24 BSCR lines, zones, currency positions, CIRA score, bond
  ratings by class. These move the ECR by as much as the gap.
- Catastrophe: synthetic event set through two disclosed points for four zones, plus a 20% load.
- Concentration and man-made catastrophe charges not modelled in the BSCR.
- US RBC entity built from assumptions; 2022 factors applied to 2024-25.
- Solvency II group view is hypothetical; EIOPA curve not used.
- BCAR company-specific factors neutral; S&P module verifies nothing.
- Schedule P: US primary lines, 1988-2007, paid to lag 10, no tail.
- Unresolved: BMA Table 1B and text formulas not re-read in the made rules; any post-March-2024
  amendments not checked; S&P criteria not accessed; VBA not executed; no .pbix.

Full register: `docs/limitations.md`.

## 11. Completed versus incomplete

| Completed and tested | Partly / caveated | Not done |
|---|---|---|
| Reserve engine, back-test, undercoverage study | S&P: proxy only, nothing verified | Native Power BI report (.pbix) |
| BSCR, Solvency II, US RBC, BCAR | BCAR: company-specific factors neutral | VBA execution test |
| Economic capital model | US RBC: entity constructed | Concentration and man-made cat in BSCR |
| Integrated stresses, actions, attribution, projection, binding constraint | Solvency II group lens hypothetical | EIOPA curve, health cat in Solvency II |
| Excel workbook (recalculated in Excel), dashboard, exports, DAX references, deck | | Liability-side duration from disclosures |

## 12. Reproducing the results

```
git clone https://github.com/Siavash1368/pc-capital-model-suite
cd pc-capital-model-suite
pip install -e ".[dev,app]"
python -m pccap fetch       # ~70 MB of public documents and data; manifest with SHA-256
python -m pccap run-all     # every result, chart, workbook, deck, export and register
pytest -q
streamlit run app.py
```

Individual steps: `reserve`, `bscr`, `analysis`, `frameworks`, `economic`, `integrated`, `excel`,
`deck`, `export`, `audit`. Seeds are fixed in the configuration files.

## 13. Final test results and repository structure

Latest run, 10 December 2026: `ruff check .` clean; `pytest`: **264 passed, 0 failed**. Without the
raw downloads, as in continuous integration, the 27 Schedule P file tests skip.

Excel checked separately in Microsoft Excel 16 through automation (`scripts/verify_excel_with_excel.py`):
150 comparisons with Python, largest relative difference 7e-16. Deck rendered through PowerPoint
and checked slide by slide. Dashboard run live (health check `ok`, all nine pages rendered).

```
config/            reference_company.yaml, assumptions*.yaml, scenarios.yaml, frameworks/*.yaml
pccap/io/          manifest.py, sources.py, cas_lrdb.py
pccap/engines/     reserve, premium, cat, aggregation, economic_capital
pccap/frameworks/  base, bscr, solvency2, naic_rbc, bcar, sp
pccap/analysis/    reserve_study, undercoverage, reconcile, gap, attribution, stress, actions,
                   projection, economic, integrated
pccap/report/      charts, briefing, excel, deck, exports, registers
app.py             Streamlit dashboard
excel/             CapitalModel.xlsx, CapitalModel.bas
reports/           result tables, charts, capital_deck.pptx
exports/           Power BI star schema (CSV, Parquet)
docs/              methodology, validation, limitations, data sources, registers, formula notes
powerbi/  scripts/  tests/  .github/workflows/ci.yml
```
