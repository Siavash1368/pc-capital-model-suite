# pc-capital-model-suite

A P&C (re)insurance capital model on public data. The reference company is a stylised Bermuda
specialty (re)insurer built from SiriusPoint Ltd.'s public disclosures. One set of inputs drives
five capital frameworks, an internal economic capital model, and the analysis a capital team runs
on top: reconciliation to disclosed figures, driver attribution, stress tests, capital actions and
a three-year projection. Outputs include an Excel workbook, a Streamlit dashboard, Power BI-ready
tables and a board-style deck.

**What this is not.** Built from public data and published methodologies. It is not SiriusPoint's
internal model, uses no non-public information, and will not match the company's filings. It does
not replicate any rating agency's proprietary model. Every framework parameter carries its source
and a status (`verified`, `approximated` or `to_verify`); every input the company does not disclose
is an assumption with a rationale (`docs/assumptions_register.md`).

## Status

| Component | State | How far it is verified |
|---|---|---|
| Schedule P reserve and premium risk, back-test | Built, tested | Mack (1993) and `chainladder` reproduced |
| Bermuda BSCR / ECR (group) | Built, tested | 109 parameters verified; factor tables identical to the rules as made (BR 17/2024, BR 20/2024) |
| Solvency II SCR: Swedish entity and a group lens | Built, tested | 82 of 84 parameters verified against EUR-Lex texts |
| US NAIC P&C RBC: constructed US legal entity | Built, tested | 86 of 90 parameters verified against the 2022 NAIC instructions |
| AM Best BCAR | Built, tested; approximation | 47 parameters verified from public AM Best criteria; company-specific factors not public |
| S&P capital adequacy | Built, tested; **public-data proxy** | **No S&P parameter verified** (criteria not accessible) |
| Internal economic capital model (Monte Carlo, copulas, Euler) | Built, tested | Convergence and allocation identities tested |
| Integrated stresses, actions, attribution, projection, binding constraint | Built, tested | |
| Excel workbook and VBA module | Built | Workbook recalculated in Excel and compared with Python; **VBA not executed** (`docs/excel_notes.md`) |
| Streamlit dashboard | Built, tested headlessly and run live | |
| Power BI star schema and DAX measures | Built, tested | DAX references checked; **no .pbix** (Power BI Desktop not available) |
| Board-style deck (`reports/capital_deck.pptx`) | Built, tested | |

## Headline results, year-end 2025 (USD m)

| Framework | Scope | Required | Available | Metric | Threshold used | Headroom over threshold |
|---|---|---|---|---|---|---|
| BSCR | group | 1,474.5 | 3,419.3 | ratio 232% | 120% of ECR | 1,650 (48% of available) |
| Solvency II | group, **hypothetical lens** | 2,896.2 | 3,419.3 | ratio 118% | 100% of SCR | 523 (15%) |
| US RBC | US legal entity, constructed | 226.3 (ACL) | 777.8 | TAC/ACL 344% | 200% of ACL | 325 (42%) |
| AM Best BCAR | group, approximation | 1,538.6 (NRC 99.6) | 2,706.7 | BCAR 43.2, "Strongest" | BCAR 25 at 99.6 | 655 (24%) |
| S&P proxy | group, public-data proxy | 1,752.7 (99.99%) | 2,349.7 | 99.99% level met | 99.95% (illustrative) | 916 (39%) |

**Binding constraint: the rating-agency view (BCAR).** Among frameworks that apply to the company,
BCAR has the least headroom relative to available capital, in the base case and under every stress.
The group is not subject to Solvency II; that view is shown for comparison only.

Economic capital (internal model, 200,000 paths): 1,373 at 99% TVaR, the BSCR's calibration measure
(model BSCR 1,474); 1,318 at 99.5% VaR. Diversification benefit 41%. A Student-t copula raises the
99% TVaR by 16%.

## Reconciliation to disclosed figures

| Test | Model | Disclosed | Gap |
|---|---|---|---|
| Group ECR, YE2025 (Group FCR) | 1,474.5 | 1,336.6 | +10.3% |
| Group ECR, YE2024 | 1,335.1 | 1,243.7 | +7.3% |
| Swedish entity Solvency II SCR, YE2025 (SFCR, SEK thousands) | 4,816,194 | 4,237,264 | +13.7% |
| SiriusPoint America ACL, YE2025 (10-K) | 226.3 | 263.4 | -14.1% |
| SiriusPoint America ACL, YE2024 | 193.4 | 192.0 | +0.7% |
| BCAR assessment, YE2025 (AM Best release, 16 Apr 2026) | Strongest | Strongest | category only |

Nothing is tuned to close a gap. The BSCR gap was investigated by changing one assumption at a
time: several single undisclosed inputs move the ECR by as much as the whole gap, in both
directions (a geographic diversification credit alone: -178). See `docs/validation.md`.

## Stress resilience (headroom over each threshold, USD m)

| Scenario | BSCR | US RBC | BCAR | S&P proxy | Solvency II lens |
|---|---|---|---|---|---|
| Base | 1,650 | 325 | 655 | 916 | 523 |
| 1-in-250 catastrophe year | 1,283 | 230 | 354 | 599 | 157 |
| Reserves +10% | 1,269 | 224 | 286 | 584 | 174 |
| Spreads +200 bp | 1,413 | 271 | 416 | 678 | 340 |
| Combined: catastrophe + spreads + reserves | 627 | 64 | **-286** | **-3** | **-418** |

In the combined scenario the BSCR stays above the BMA target capital level (ratio 158%) and the US
entity stays above the company action level, but the BCAR falls to 13.9 at 99.6, below the 25 that
"Strongest" needs.

## Capital actions (change in each framework's metric)

| Action (terms) | BSCR ratio | US RBC % | BCAR | S&P proxy % |
|---|---|---|---|---|
| Loss portfolio transfer of run-off reserves (hypothetical) | +21.9 pts | +54.7 | +4.0 | +6.3 |
| 20% quota share of casualty reinsurance (hypothetical) | +3.9 | +1.0 | +0.8 | +3.6 |
| Debt or hybrid issuance of 300 (hypothetical) | +20.3 | +30.2 | +5.7 | +20.9 |
| Dividend or buyback of 200 (hypothetical) | -13.6 | -20.1 | -4.5 | -13.9 |
| Redemption of 200 of preference shares (disclosed 2026 event) | -13.6 | -20.1 | -4.5 | -13.9 |
| 25% growth in accident and health (hypothetical) | -2.5 | -4.4 | -1.5 | -4.8 |
| Acquisition of a casualty book (hypothetical) | -24.4 | -37.1 | -6.1 | -16.5 |

For comparison only: the company said its announced loss portfolio transfer of substantially all
remaining run-off reserves "is expected to unlock over $200 million of capital" (third-quarter 2026
release). The model's transfer uses assumed terms and releases 293 at the base BSCR ratio.

## Reserve back-test

On 490 Schedule P company triangles the Mack 95% interval covers 76% of outcomes. The shortfall is
dispersion, not bias: actual errors are 2.4 times wider than Mack's standard error implies, and the
ratio grows with company size (1.6 for the smallest third, 3.1 for the largest), the signature of
calendar-year effects the chain-ladder does not model. The economic capital model scales the
Schedule P volatilities by this factor. See `docs/validation.md`, section 3.

## How to run

```
pip install -e ".[dev,app]"
python -m pccap fetch        # downloads public sources; writes data/raw/MANIFEST.csv
python -m pccap run-all      # every analysis, workbook, deck, exports and registers
pytest -q
streamlit run app.py         # dashboard
```

Outputs: `reports/` (tables, charts, `capital_deck.pptx`), `excel/CapitalModel.xlsx` and
`excel/CapitalModel.bas`, `exports/` (Power BI star schema), `docs/assumptions_register.md`,
`docs/parameter_audit.md`. All random draws are seeded. `run-all` stops if the BSCR headline uses a
parameter still marked `to_verify` (`--allow-draft` overrides).

## Documentation

| Document | Content |
|---|---|
| `docs/methodology.md` | Methods for every engine, framework and analysis |
| `docs/validation.md` | Every check, what it was checked against, and what it found |
| `docs/limitations.md` | Limitations register |
| `docs/data_sources.md` | Every source document and data set, with retrieval notes |
| `docs/assumptions_register.md`, `docs/parameter_audit.md` | Generated registers |
| `docs/*_formula_notes.md` | Framework formulas with page or article references |
| `docs/bscr_source_verification.md` | BMA factor tables against the rules as made |
| `docs/excel_notes.md`, `powerbi/README.md`, `docs/powerbi_measures.dax` | Workbook, Power BI |
| `reports/financial_statement_inputs.xlsx` | Every financial-statement figure used, YE2025 and YE2024, with document and page, and how each becomes a model input (`python -m pccap fs-inputs`) |

## Validation

260 automated tests (all passing locally; in continuous integration the 27 Schedule P file tests skip because raw downloads are not committed): published reserving results, hand-calculated
framework cases, AM Best's own worked BCAR example, correlation matrices, parameter source and
status on every leaf, inputs tied to disclosed totals, stress monotonicity, attribution identities,
Monte Carlo convergence and Euler allocation, Excel against Python, export integrity, dashboard
rendering, deck content. Parameter audit:

| Framework file | Verified | Approximated | To verify |
|---|---|---|---|
| BSCR | 109 | 0 | 2 (neither used) |
| Solvency II | 82 | 0 | 2 (EIOPA curve and symmetric adjustment; not used) |
| US RBC | 86 | 0 | 4 (one used: letter rating to NAIC designation mapping) |
| AM Best BCAR | 47 | 2 | 12 (not used) |
| S&P proxy | 0 | 18 | 9 |

## Main limitations

1. Undisclosed inputs (line-of-business split, currency positions, operational risk score,
   investment detail) are assumptions; they move results by as much as the reconciliation gaps.
2. The catastrophe charge rests on a synthetic event set fitted to two disclosed points for four
   zones, plus a judgemental load for other zones.
3. The US RBC entity is constructed from assumptions; the Solvency II group view is hypothetical.
4. BCAR company-specific factors are not public; the S&P module is a proxy with nothing verified.
5. Schedule P covers US primary lines for accident years 1988-2007 only.

Full register: `docs/limitations.md`.

## Repository map

```
config/            reference_company.yaml (disclosures with page references); assumptions*.yaml;
                   scenarios.yaml; frameworks/*.yaml (parameters with source and status)
pccap/io/          download manifest, source catalogue, Schedule P loader
pccap/engines/     reserve, premium, cat, aggregation, economic_capital
pccap/frameworks/  bscr, solvency2, naic_rbc, bcar, sp
pccap/analysis/    reserve_study, undercoverage, reconcile, gap, attribution, stress, actions,
                   projection, economic, integrated
pccap/report/      charts, excel, deck, exports, registers
app.py             Streamlit dashboard
excel/             CapitalModel.xlsx, CapitalModel.bas
docs/  reports/  exports/  powerbi/  scripts/  tests/
```
