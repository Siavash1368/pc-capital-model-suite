# pc-capital-model-suite

A P&C (re)insurance capital model on public data. The reference company is a stylised Bermuda
specialty (re)insurer built from SiriusPoint Ltd.'s public disclosures.

**What this is.** Reserve risk from NAIC Schedule P triangles with a back-test, a Bermuda BSCR / ECR
calculation from the published BMA formula, a reconciliation of that calculation to the group ECR the
company discloses, and the analysis a capital team runs on top: year-on-year driver attribution, stress
tests, capital actions (loss portfolio transfer, quota share, dividend, acquisition) and a three-year
projection.

**What this is not.** Built from public data and published methodologies. It is not SiriusPoint's
internal model, it does not use any non-public information, and it will not match the company's
regulatory filing. Every framework parameter carries its source document, page and a status
(`verified` or `to_verify`); every input the company does not disclose is an assumption listed in
[`config/assumptions.yaml`](config/assumptions.yaml) with its rationale.

## Status

| Component | State |
|---|---|
| Schedule P data pipeline (12 files, manifest, data tests) | Built |
| Reserve risk: chain-ladder, Mack, ODP bootstrap, one-year view, back-test | Built |
| Premium risk (loss-ratio volatility), catastrophe event set | Built |
| Bermuda BSCR / ECR calculator and reconciliation | Built |
| Attribution, stress tests, capital actions, three-year projection | Built |
| Solvency II SCR (with reconciliation to the Swedish entity's SFCR) | In progress: SFCR figures extracted, calculator not written |
| US RBC, AM Best BCAR, S&P capital adequacy | Not built yet |
| Economic capital model, Excel front end, dashboard, board deck | Not built yet |

## Headline results

### 1. BSCR reconciliation to the disclosed group figures (USD m)

| Year-end | Available capital (disclosed) | Model ECR | Disclosed ECR | Gap | Model ratio | Disclosed ratio |
|---|---|---|---|---|---|---|
| 2025 | 3,419.3 | 1,474.5 | 1,336.6 | +10.3% | 232% | 256% |
| 2024 | 2,835.8 | 1,335.1 | 1,243.7 | +7.3% | 212% | 228% |

The model ECR is 7-10% above the filed figure in both years and moves in the same direction
(+10.4% modelled against +7.5% disclosed). The gap is reported as one unexplained line and is not
tuned away. The main known differences: the split of premium and reserves across the 24 BSCR lines
is assumed, no geographic diversification credit is taken, and the catastrophe charge comes from a
synthetic event set. Disclosed figures: Group Financial Condition Report 2025, p.5.

Model BSCR by module, year-end 2025: reserve 924.9, premium 606.3, catastrophe 230.5, credit 144.8,
equity 116.2, interest rate 105.2, currency 93.3, fixed income 77.2, operational 70.2. Stand-alone
sum 2,368.7, diversification -894.2, BSCR 1,474.5.

![BSCR by module](reports/bscr_modules.png)

### 2. What moved the ratio, year-end 2024 to 2025

Model ratio 212% to 232% (+19.5 points). Shapley attribution, in points: available capital +41.6,
premium volume -10.6, reserve volume -10.8, reinsurance and receivables -1.7, catastrophe exposure
+1.2, investments -0.2. Growth in the business used about half of the capital that was added.

![Ratio waterfall](reports/ratio_waterfall.png)

### 3. Stress tests, year-end 2025 (model ratio, base 232%)

| Stress | Available | ECR | Ratio | Change |
|---|---|---|---|---|
| 1-in-250 annual catastrophe loss | 3,131 | 1,540 | 203% | -29 pts |
| Reserves +10% | 3,136 | 1,556 | 202% | -30 pts |
| Credit spreads +200 bp | 3,180 | 1,472 | 216% | -16 pts |
| Equities and funds -30% | 3,339 | 1,466 | 228% | -4 pts |
| Rates +100 bp / -100 bp | 3,367 / 3,472 | 1,447 / 1,502 | 233% / 231% | +1 / -1 pt |
| Reinsurers rated A and below, two classes down | 3,419 | 1,510 | 226% | -6 pts |
| Combined: catastrophe + spreads + reserves | 2,580 | 1,628 | 158% | -73 pts |

The combined scenario stays above the BMA target capital level of 120% of ECR.

![Stress ratios](reports/stress_ratios.png)

### 4. Capital actions (illustrative terms, see `config/scenarios.yaml`)

| Action | Change in ECR | Change in available | Ratio after | Capital released at the base ratio |
|---|---|---|---|---|
| Loss portfolio transfer of the run-off reserves (446 of best-estimate reserves) | -134.5 | -19.0 | 254% | 293 |
| 20% quota share of casualty reinsurance | -24.3 | 0 | 236% | 56 |
| Dividend or buyback of 200 | 0 | -200 | 218% | -200 |
| Acquisition of a casualty book (premium 200, reserves 300) | +144.5 | -60 | 208% | -395 |

The modelled transfer removes 159.8 of stand-alone reserve charge and adds 2.1 of counterparty
credit charge. For comparison, the company said in its third-quarter 2026 release that its
announced transfer of run-off reserves is "expected to unlock over $200 million of capital"; the
terms assumed here are mine, not the transaction's.

### 5. Reserve back-test on Schedule P (490 company triangles)

Chain-ladder with Mack standard errors is fitted on the upper paid triangle and compared with the
actual paid run-off to development lag 10 in the lower triangle.

| Line | Companies | Inside Mack 95% interval | Aggregate error (actual / predicted - 1) | Industry CoV, ultimate | Industry CoV, one-year |
|---|---|---|---|---|---|
| Commercial auto | 119 | 84% | -0.1% | 5.3% | 3.9% |
| Other liability | 154 | 73% | -12.2% | 6.6% | 5.0% |
| Private passenger auto | 134 | 74% | -11.5% | 4.9% | 4.5% |
| Workers' compensation | 58 | 60% | -11.0% | 3.8% | 3.1% |
| Medical malpractice | 18 | 67% | -23.8% | 10.6% | 8.3% |
| Products liability | 7 | 71% | -55.6% | 29.4% | 23.1% |

The Mack 95% interval covers well under 95% of companies in every line, and paid chain-ladder
over-predicted the run-off in five of six lines. A reserve risk model calibrated only on triangle
variability understates the error actually observed. Products liability and medical malpractice
have too few companies to rely on.

![Reserve back-test](reports/reserve_backtest.png)

### 6. Three-year projection

Model ratio after three years: base plan 252%, higher-growth plan 244%, low-growth and
weak-underwriting plan 247%. Growth consumes capital faster than weaker earnings do in these plans.

## How to run

```
pip install -e ".[dev]"
python -m pccap fetch       # downloads public sources, writes data/raw/MANIFEST.csv
python -m pccap run-all     # reserve study, BSCR, reconciliation, analysis, parameter audit
pytest -q
```

Outputs are written to `reports/` (CSV tables and charts) and `data/processed/`. All random draws
are seeded. `run-all` stops if a headline result uses a parameter still marked `to_verify`
(`--allow-draft` overrides).

## Methods in brief

- **Reserve risk.** Volume-weighted chain-ladder; Mack (1993) standard errors; England and Verrall
  ODP bootstrap (10,000 simulations); Merz and Wuthrich (2008) one-year claims development result.
  Checked against Mack's published results, the `chainladder` package and a simulation.
- **Catastrophe.** Poisson frequency and lognormal severity per zone, solved in closed form to pass
  through the disclosed 1-in-100 and 1-in-250 occurrence losses; 200,000 simulated years. A synthetic
  event set, not a vendor catastrophe model.
- **BSCR.** Premium and reserve charges by statutory line with the line correlation matrix,
  natural catastrophe charge from the 99% TVaR aggregate net loss, market and credit modules,
  operational risk, ECR = max(MSM, BSCR). Formulas: BMA 2024 year-end handbook, Part D. Factors:
  Schedule I of the Insurance Group Solvency Requirement Amendment Rules 2024.
- **Attribution.** One-at-a-time replacement of driver groups and an order-independent Shapley version.

Details: [`docs/methodology.md`](docs/methodology.md), [`docs/bscr_formula_notes.md`](docs/bscr_formula_notes.md),
[`docs/data_sources.md`](docs/data_sources.md), [`docs/limitations.md`](docs/limitations.md).

## Validation

59 automated tests: published Mack results, hand-calculated BSCR cases, correlation matrices
symmetric and positive semidefinite, every parameter with a source and status, inputs tied to
disclosed totals, stress monotonicity, attribution summing to the total change, data checks on the
Schedule P files. Parameter audit: 108 verified, 2 to verify (neither is used in the results).

## Limitations (short list; full register in `docs/limitations.md`)

1. The line-of-business split, currency positions, operational risk percentage and several
   investment details are assumptions.
2. The catastrophe charge rests on two disclosed points for four zones plus a judgemental load.
3. Concentration risk and man-made catastrophe risk are not modelled.
4. The BSCR factor tables were read from BMA rules documents watermarked as drafts.
5. Schedule P covers US primary lines for accident years 1988-2007; property, accident and health
   and reinsurance business are not in it.

## Repository map

```
config/      reference_company.yaml (disclosures with page references), assumptions.yaml,
             scenarios.yaml, frameworks/bscr.yaml (parameters with source and status)
pccap/io/    download manifest, source catalogue, Schedule P loader
pccap/engines/     reserve, premium, cat, aggregation
pccap/frameworks/  bscr
pccap/analysis/    reserve_study, reconcile, attribution, stress, actions, projection
pccap/report/      charts
docs/        methodology, BSCR formula notes, data sources, limitations, extraction notes
reports/     generated tables and charts
tests/
```
