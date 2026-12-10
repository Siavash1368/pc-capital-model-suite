# P&C (re)insurance capital model suite

A capital model for a Bermuda specialty (re)insurer, built only from public information. The
reference company is constructed from SiriusPoint Ltd.'s public disclosures. One set of inputs drives
five capital views (Bermuda BSCR, Solvency II, US RBC, AM Best BCAR and an S&P-style proxy) and an
internal economic capital model. On top sit the analyses a capital team runs: reconciliation to
disclosed figures, attribution of the year's change, stress tests, capital actions and a three-year
projection.

**What this is not.** It is not SiriusPoint's internal model, uses no non-public information and
does not replicate any rating agency's proprietary model. It will not match the company's filings
exactly; the gaps are shown below and are not tuned away.

**Short on time?** Read the one-page [capital briefing](docs/capital_briefing.md), then the
[board-style deck](reports/capital_deck.pptx).

## The findings in one minute

1. **Rating-agency capital is the binding constraint, not regulatory capital.** The model shows
   about 1,650m of room above the Bermuda target capital level but about 655m above the level AM
   Best's "strongest" assessment needs.
2. **The group ratio rose from 228% to 256% in 2025 because capital grew almost three times as
   fast as the requirement.** The requirement rose because the business grew (more premium, more
   reserves), not because its risk profile worsened.
3. **A severe combined year would cost the "strongest" assessment long before it troubled the
   regulator.** After a 1-in-250 catastrophe year, wider spreads and a 10% reserve strengthening
   the Bermuda ratio is still 158%, but the BCAR falls to 13.9 against the 25 that "strongest" needs.
4. **The run-off loss portfolio transfer is the most capital-efficient action modelled.** It lifts
   every framework, and on the binding measure it roughly pays for one 200m return of capital.

![Headroom over each framework's threshold, base and combined stress](reports/briefing/headroom.png)

## The model against the company's published figures

| Group, Bermuda basis (USD m) | Disclosed | Model | Gap |
|---|---|---|---|
| Required capital (ECR), year-end 2025 | 1,336.6 | 1,474.5 | +10.3% |
| Available capital, year-end 2025 | 3,419.3 | 3,419.3 | taken as disclosed |
| **ECR ratio, year-end 2025** | **256%** | **232%** | -24 points |
| Required capital (ECR), year-end 2024 | 1,243.7 | 1,335.1 | +7.3% |
| ECR ratio, year-end 2024 | 228% | 212% | -16 points |

Disclosed figures: SiriusPoint Group Financial Condition Report 2025, p.5. The model is more
conservative than the company's own calculation in both years and moves in the same direction.
Nothing is tuned to close the gap. It was investigated one assumption at a time: single inputs the
company does not disclose move the requirement by as much as the whole gap, in both directions (a
geographic diversification credit alone: -178). See [docs/validation.md](docs/validation.md).

| Other entities and views | Disclosed | Model | Gap |
|---|---|---|---|
| Swedish entity Solvency II SCR, YE2025 (SFCR, SEK thousands) | 4,237,264 | 4,816,194 | +13.7% |
| SiriusPoint America Authorized Control Level, YE2025 (10-K) | 263.4 | 226.3 | -14.1% |
| SiriusPoint America Authorized Control Level, YE2024 | 192.0 | 193.4 | +0.7% |
| AM Best BCAR assessment, YE2025 (release of 16 Apr 2026) | Strongest | Strongest | category only |

## Why the ratio rose from 228% to 256%

![Disclosed ratio walk and the model's split of the requirement](reports/briefing/ratio_bridge.png)

Left: the company's disclosed figures. Available capital rose 583.5 (+21%) and the requirement 92.9
(+7%). Right: the company does not disclose its requirement by risk, so the model supplies the
split. Reserve and premium volume account for almost all of the increase; lower catastrophe
exposure offsets a little. The model's requirement grows more than the disclosed one (139 against
93), so it overstates the drag from growth. More in the [capital briefing](docs/capital_briefing.md).

## Five frameworks from one set of inputs, year-end 2025 (USD m)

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

<img src="reports/deck_assets/backtest_coverage.png" alt="Share of companies inside the Mack 95% interval, by line" width="460">

On 490 Schedule P company triangles the Mack 95% interval covers 76% of outcomes. The shortfall is
dispersion, not bias: actual errors are 2.4 times wider than Mack's standard error implies, and the
ratio grows with company size (1.6 for the smallest third, 3.1 for the largest), the signature of
calendar-year effects the chain-ladder does not model. The economic capital model scales the
Schedule P volatilities by this factor. See `docs/validation.md`, section 3.

## What is built, and how far each part is verified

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

## Where to look

| If you have | Open | What it is |
|---|---|---|
| 5 minutes | [docs/capital_briefing.md](docs/capital_briefing.md) | What the results mean for the capital position: the 228% to 256% move, the run-off transfer, the 2026 rating upgrades |
| 10 minutes | [reports/capital_deck.pptx](reports/capital_deck.pptx) | Board-style deck generated from the model |
| 20 minutes | [docs/validation.md](docs/validation.md), [docs/limitations.md](docs/limitations.md) | Every check, what it was checked against, what it found; limitations register |
| Longer | [docs/project_overview.md](docs/project_overview.md), [docs/methodology.md](docs/methodology.md) | Architecture, formulas and where each is implemented; methods for every engine and framework |
| Excel | [excel/CapitalModel.xlsx](excel/CapitalModel.xlsx), [reports/financial_statement_inputs.xlsx](reports/financial_statement_inputs.xlsx) | Live-formula BSCR workbook; every financial-statement figure used, with document and page |

Also: `docs/data_sources.md` (every source document), `docs/assumptions_register.md` and
`docs/parameter_audit.md` (generated registers), `docs/*_formula_notes.md` (formulas with page or
article references), `docs/bscr_source_verification.md` (BMA factor tables against the rules as
made), `docs/excel_notes.md`, `powerbi/README.md`, `docs/powerbi_measures.dax`.

## How to run

```
pip install -e ".[dev,app]"
python -m pccap fetch        # downloads public sources; writes data/raw/MANIFEST.csv
python -m pccap run-all      # every analysis, chart, workbook, deck, exports and registers
pytest -q
streamlit run app.py         # dashboard
```

Outputs: `reports/` (tables, charts, `capital_deck.pptx`), `excel/CapitalModel.xlsx` and
`excel/CapitalModel.bas`, `exports/` (Power BI star schema), `docs/assumptions_register.md`,
`docs/parameter_audit.md`. All random draws are seeded. `run-all` stops if the BSCR headline uses a
parameter still marked `to_verify` (`--allow-draft` overrides).

## Validation

264 automated tests, all passing locally (in continuous integration the 27 Schedule P file tests skip
because raw downloads are not committed): published reserving results, hand-calculated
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
pccap/report/      charts, briefing, excel, deck, exports, registers
app.py             Streamlit dashboard
excel/             CapitalModel.xlsx, CapitalModel.bas
docs/  reports/  exports/  powerbi/  scripts/  tests/
```
