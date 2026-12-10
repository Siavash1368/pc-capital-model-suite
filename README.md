# P&C (re)insurance capital model on public data

This project rebuilds the regulatory and rating-agency capital views of a Bermuda specialty
(re)insurer from SiriusPoint Ltd.'s public filings and the published rules, and compares each view
with what the company discloses. One set of inputs drives Bermuda BSCR, Solvency II, US RBC, an AM
Best BCAR approximation, an S&P-style proxy and a Monte Carlo economic capital model, with stress
tests and capital actions on top. The main result: on this model the rating-agency view, not the
regulatory one, is the constraint that leaves least room, and a severe combined year would put the
"strongest" BCAR assessment at risk while the Bermuda ratio stays well above target.

**Status: research prototype.** Built by one person from public, aggregated data. It is not
SiriusPoint's model, uses no non-public information and is not a production system. Checks are
the author's own. It does not replicate any rating agency's proprietary model.

**Two-minute read:** the [management summary](docs/SiriusPoint_capital_summary.md).

All amounts are USD millions unless stated. Headroom is rounded to the nearest million.

## Model against disclosed figures

| Capital view | Entity, date | Measure | Disclosed | Model | Gap | Source of the disclosed figure |
|---|---|---|---|---|---|---|
| Bermuda BSCR | Group, YE2025 | Required capital (ECR) | 1,336.6 | 1,474.5 | +10.3% | Group FCR 2025, p.5 |
| | | ECR ratio | 256% | 232% | -24 pts | Group FCR 2025, p.5 |
| | Group, YE2024 | Required capital (ECR) | 1,243.7 | 1,335.1 | +7.3% | Group FCR 2025, p.5 |
| | | ECR ratio | 228% | 212% | -16 pts | Group FCR 2025, p.5 |
| Solvency II | SiriusPoint International (Sweden), YE2025 | SCR, SEK millions | 4,237.3 | 4,816.2 | +13.7% | SFCR 2025, S.25.01, p.63 |
| | | Own funds / SCR | 230% | 203% | -27 pts | SFCR 2025, S.23.01, p.62 |
| US RBC | SiriusPoint America, YE2025 | Authorized control level | 263.4 | 226.3 | -14.1% | Form 10-K FY2025, Note 22, p.170 |
| | SiriusPoint America, YE2024 | Authorized control level | 192.0 | 193.4 | +0.7% | Form 10-K FY2025, Note 22, p.170 |
| AM Best BCAR | Group, YE2025 | Assessment | "strongest" | Strongest (43.2 at 99.6%) | category only | AM Best release, 16 Apr 2026 |
| S&P-style proxy | Group, YE2025 | none published | n/a | **in progress** | not comparable | n/a |
| Economic capital | Group, YE2025 | none published | n/a | 1,373.2 (99% TVaR) | not comparable | n/a |

How to read this table:

- **Available capital is taken as disclosed** for the Bermuda view (3,419.3 at YE2025; 2,835.8 at
  YE2024), so the ratio gap comes entirely from the requirement.
- **Nothing is tuned to close a gap.** The model is more conservative than the company's Bermuda
  figure in both years and moves in the same direction.
- **AM Best does not publish the company's BCAR score**, so only the assessment category can be
  compared. The AM Best release is held as reproduced by two news sites. The model's BCAR uses AM Best's public criteria with neutral company-specific factors.
- **The S&P-style view is in progress.** S&P's criteria could not be accessed, so no parameter is
  verified and its results are shown only in the technical section, as a proxy.
- The model's 232% at year-end 2025 happens to equal the company's own estimate for 30 September
  2026 (third-quarter 2026 results release). The dates differ; the match is a coincidence.

FCR = Financial Condition Report (Bermuda Monetary Authority filing). SFCR = Solvency and Financial
Condition Report of SiriusPoint International Insurance Corporation (publ).

## Key findings

1. **Rating-agency capital leaves less room than regulatory capital.** The model shows headroom of
   1,650 above the Bermuda target capital level, but 655 above the level the "strongest" BCAR
   assessment needs. On this model, the BCAR measure is the first one a capital action would reach.
2. **A severe combined year threatens the rating assessment before the regulatory ratio.** After a
   1-in-250 catastrophe year, spreads 200 bp wider and reserves strengthened by 10%, the model's
   Bermuda ratio is 158% (target capital level: 120%), but its BCAR falls to 13.9 against the 25
   that "strongest" requires.
3. **The disclosed ratio rose from 228% to 256% because capital grew almost three times as fast as
   the requirement.** Available capital rose 21% and the requirement 7%. The model attributes the
   higher requirement to more reserves and more premium, with slightly lower catastrophe exposure.
4. **The reconciliation gap is within the range of what the company does not disclose.** Single
   undisclosed inputs move the model's Bermuda requirement by as much as the whole gap of 138: a
   geographic diversification credit alone is worth -178. The gap is reported, not explained away.

![Headroom over each framework's threshold, base and combined stress](reports/briefing/headroom.png)

![Disclosed ratio walk and the model's split of the requirement](reports/briefing/ratio_bridge.png)

## Data, assumptions and limitations

- **Public, aggregated data only.** Company filings (Forms 10-K, Group FCR, SFCR, results
  releases), published rules (BMA, EU, NAIC, AM Best public criteria), the CAS Schedule P loss
  triangles and FRED market data. Every disclosed input carries its document and page in
  `config/reference_company.yaml`.
- **Undisclosed inputs are assumptions.** The split of premium and reserves across regulatory
  lines, currency positions, the operational risk score and investment detail are not public.
  Each assumption has a stated rationale (`docs/assumptions_register.md`), and together they move
  results by as much as the reconciliation gaps.
- **Catastrophe risk is a synthetic event set** fitted to the two return periods the company
  discloses for four zones, plus a judgemental load for other zones. It is not a vendor model.
- **The US RBC entity is constructed** from assumptions about the US business, and uses the 2022
  NAIC factors. The Solvency II calculation is reconciled for the Swedish entity only; a group
  Solvency II figure in the technical section is hypothetical, since the group is not subject to it.
- **Reserve risk is calibrated on US primary lines** for accident years 1988 to 2007, which is the
  only public triangle data, and mapped to the company's lines by analogy.
- **Checks are the author's own** (`docs/validation.md`). No third party has reviewed the model.

| Component | State |
|---|---|
| Schedule P reserve and premium risk, with back-test | Built and tested |
| Bermuda BSCR; Solvency II (Swedish entity); US RBC; economic capital model | Built and tested |
| AM Best BCAR | Built and tested as an approximation; company-specific factors are not public |
| Stress tests, capital actions, attribution, three-year projection | Built and tested |
| Excel workbook, dashboard, Power BI tables, board-style deck | Built; the Excel VBA module has not been executed and there is no Power BI report file |
| S&P capital adequacy | **In progress**: public-data proxy, no parameter verified |
| Reconciliation of the Bermuda solo entity; peer benchmarks; stress with management actions | **Not built** |

Full register: [docs/limitations.md](docs/limitations.md).

## Where to look

| If you have | Open | What it is |
|---|---|---|
| 2 minutes | [docs/SiriusPoint_capital_summary.md](docs/SiriusPoint_capital_summary.md) | Management summary: the 228% to 256% move, the 2026 upgrades, the Swedish safety reserve |
| 10 minutes | [reports/capital_deck.pptx](reports/capital_deck.pptx) | Board-style deck generated from the model |
| 20 minutes | [docs/validation.md](docs/validation.md), [docs/limitations.md](docs/limitations.md) | Every check, what it was checked against, what it found; limitations register |
| Longer | [docs/project_overview.md](docs/project_overview.md), [docs/methodology.md](docs/methodology.md) | Architecture, formulas and where each is implemented |
| Excel | [excel/CapitalModel.xlsx](excel/CapitalModel.xlsx), [reports/financial_statement_inputs.xlsx](reports/financial_statement_inputs.xlsx) | Live-formula BSCR workbook; every financial-statement figure used, with document and page |

## How to run

```
pip install -e ".[dev,app]"
python -m pccap fetch        # downloads public sources; writes data/raw/MANIFEST.csv
python -m pccap run-all      # every analysis, chart, workbook, deck, export and register
pytest -q
streamlit run app.py         # dashboard
```

All random draws are seeded. `run-all` stops if the BSCR headline uses a parameter still marked
`to_verify` (`--allow-draft` overrides).

## Repository map

```
config/            reference_company.yaml (disclosures with page references); assumptions*.yaml;
                   scenarios.yaml; frameworks/*.yaml (parameters with source and status)
pccap/io/          download manifest, source catalogue, Schedule P loader
pccap/engines/     reserve, premium, cat, aggregation, economic_capital
pccap/frameworks/  bscr, solvency2, naic_rbc, bcar, sp
pccap/analysis/    reserve_study, undercoverage, reconcile, gap, attribution, stress, actions,
                   projection, economic, integrated
pccap/report/      charts, briefing, excel, deck, exports, registers
app.py             Streamlit dashboard
excel/             CapitalModel.xlsx, CapitalModel.bas
docs/              management summary, methodology, validation, limitations, sources, formula notes
reports/           result tables, charts, capital_deck.pptx
exports/  powerbi/ Power BI tables and measures
scripts/  tests/
```

---

# Technical detail

## All views from one set of inputs, year-end 2025

| View | Scope | Required | Available | Metric | Threshold used | Headroom over threshold |
|---|---|---|---|---|---|---|
| BSCR | Group | 1,474.5 | 3,419.3 | Ratio 232% | 120% of ECR | 1,650 (48% of available) |
| US RBC | US legal entity, constructed | 226.3 (ACL) | 777.8 | TAC / ACL 344% | 200% of ACL | 325 (42%) |
| AM Best BCAR | Group, approximation | 1,538.6 (NRC at 99.6%) | 2,706.7 | BCAR 43.2 | BCAR 25 at 99.6% | 655 (24%) |
| S&P-style proxy | Group, in progress | 1,434.1 (at 99.95%) | 2,349.7 | Unverified | 99.95%, illustrative | 916 (39%) |
| Solvency II | Group, hypothetical | 2,896.2 | 3,419.3 | Ratio 118% | 100% of SCR | 523 (15%) |

Among the views that apply to the company, BCAR has the least headroom relative to available
capital in the base case and under every stress. The group is not subject to Solvency II; that row
is for comparison only.

Economic capital (internal model, 200,000 paths): 1,373 at 99% TVaR, the BSCR's calibration measure
(model BSCR 1,474); 1,318 at 99.5% VaR. Diversification benefit 41%. A Student-t copula raises the
99% TVaR by 16%.

## Stress tests (headroom over each threshold)

| Scenario | BSCR | US RBC | BCAR | S&P-style proxy | Solvency II, hypothetical |
|---|---|---|---|---|---|
| Base | 1,650 | 325 | 655 | 916 | 523 |
| 1-in-250 catastrophe year | 1,283 | 230 | 354 | 599 | 157 |
| Reserves +10% | 1,269 | 224 | 286 | 584 | 174 |
| Spreads +200 bp | 1,413 | 271 | 416 | 678 | 340 |
| Combined: catastrophe + spreads + reserves | 627 | 64 | **-286** | **-3** | **-418** |

No management actions are applied after a stress.

## Capital actions (change in each view's metric)

| Action (terms) | BSCR ratio, pts | US RBC, pts | BCAR, pts | S&P-style proxy, pts |
|---|---|---|---|---|
| Loss portfolio transfer of run-off reserves (hypothetical) | +21.9 | +54.7 | +4.0 | +6.3 |
| 20% quota share of casualty reinsurance (hypothetical) | +3.9 | +1.0 | +0.8 | +3.6 |
| Debt or hybrid issuance of 300 (hypothetical) | +20.3 | +30.2 | +5.7 | +20.9 |
| Dividend or buyback of 200 (hypothetical) | -13.6 | -20.1 | -4.5 | -13.9 |
| Redemption of 200 of preference shares (disclosed 2026 event) | -13.6 | -20.1 | -4.5 | -13.9 |
| 25% growth in accident and health (hypothetical) | -2.5 | -4.4 | -1.5 | -4.8 |
| Acquisition of a casualty book (hypothetical) | -24.4 | -37.1 | -6.1 | -16.5 |

For comparison only: the company said its announced loss portfolio transfer of substantially all
remaining run-off reserves "is expected to unlock over $200 million of capital" (third-quarter 2026
results release). The model's transfer uses assumed terms and releases 293 at the model's BSCR ratio.

## Reserve back-test

<img src="reports/deck_assets/backtest_coverage.png" alt="Share of companies inside the Mack 95% interval, by line" width="460">

On 490 Schedule P company triangles the Mack 95% interval covers 76% of outcomes. The shortfall is
dispersion, not bias: actual errors are 2.4 times wider than Mack's standard error implies, and the
ratio grows with company size (1.6 for the smallest third, 3.1 for the largest), the signature of
calendar-year effects the chain-ladder does not model. The economic capital model scales the
Schedule P volatilities by this factor. See [docs/validation.md](docs/validation.md), section 3.

## Verification and tests

264 automated tests, all passing locally. In continuous integration the 27 Schedule P file tests
skip because raw downloads are not committed. The tests cover published reserving results,
hand-calculated framework cases, AM Best's own worked BCAR example, correlation matrices, a source
and status on every parameter, inputs tied to disclosed totals, stress monotonicity, attribution
identities, Monte Carlo convergence and Euler allocation, Excel against Python, export integrity,
dashboard rendering and deck content.

| Parameter file | Verified against the source | Approximated | Still to verify |
|---|---|---|---|
| BSCR | 109 | 0 | 2 (neither used) |
| Solvency II | 82 | 0 | 2 (not used) |
| US RBC | 86 | 0 | 4 (one used: letter rating to NAIC designation mapping) |
| AM Best BCAR | 47 | 2 | 12 (not used) |
| S&P-style proxy | 0 | 18 | 9 |

BSCR factor tables were compared with the rules as made (BR 17/2024, BR 20/2024) and are identical
(`docs/bscr_source_verification.md`). Other documents: `docs/data_sources.md` (every source),
`docs/assumptions_register.md` and `docs/parameter_audit.md` (generated registers),
`docs/*_formula_notes.md` (formulas with page or article references), `docs/excel_notes.md`,
`powerbi/README.md`, `docs/powerbi_measures.dax`.
