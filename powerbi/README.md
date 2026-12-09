# Power BI report: build instructions

**No `.pbix` file was produced or tested.** Power BI Desktop was not installed on the machine where
this repository was built, and a `.pbix` cannot be generated or opened without it. What exists and is
tested is the data model the report needs:

- `exports/` — star-schema tables as CSV and Parquet, written by `python -m pccap export`
  (tested in `tests/test_exports.py`: schema, unique keys, referential integrity, totals against the
  Python results).
- `docs/powerbi_measures.dax` — the measures. A test checks that every `table[column]` and every
  `[measure]` they reference exists; the DAX itself has **not** been evaluated by a DAX engine.

The steps below are therefore instructions, not a description of a finished report. Public-data
approximation; not the company's model.

## 1. Load the data

1. Run `python -m pccap export` (about one minute). It writes seven tables to `exports/`.
2. Power BI Desktop > Get data > Parquet (or Text/CSV) and load all seven:
   `fact_capital`, `fact_allocation`, `fact_attribution`, `dim_framework`, `dim_module`,
   `dim_scenario`, `dim_year`.
3. With CSV, check the types in Power Query: `*_key` whole number; `amount`, `*_amount`,
   `required_*`, `ratio_points_*`, `confidence_level`, `underwriting_income` decimal number;
   `applies_to_the_company`, `is_total`, `is_projected` True/False. Parquet carries the types.
4. File > Options > Current file > Data load: turn off auto date/time.

## 2. Relationships

All many-to-one, single cross-filter direction (dimension filters fact).

| Many side | One side | Active |
|---|---|---|
| `fact_capital[scenario_key]` | `dim_scenario[scenario_key]` | yes |
| `fact_capital[framework_key]` | `dim_framework[framework_key]` | yes |
| `fact_capital[module_key]` | `dim_module[module_key]` | yes |
| `fact_capital[year_key]` | `dim_year[year_key]` | yes |
| `fact_allocation[year_key]` | `dim_year[year_key]` | yes |
| `fact_attribution[framework_key]` | `dim_framework[framework_key]` | yes |
| `fact_attribution[to_year_key]` | `dim_year[year_key]` | yes |
| `fact_attribution[from_year_key]` | `dim_year[year_key]` | no (optional) |

## 3. Measures

Create an empty table `Measures` (Enter data) and add each measure from
`docs/powerbi_measures.dax` (New measure, paste one definition at a time). Format `Capital Ratio`,
`Headroom %`, `Change vs Base Ratio`, `Allocation Share`, `Return on Allocated Capital` and
`Binding Headroom %` as percentages; the rest as whole numbers or one decimal (USD millions).

Sort `dim_framework[framework]` by `framework_key`, `dim_scenario[scenario_label]` by `scenario_key`
and `dim_year[year_end]` by `year` (Column tools > Sort by column).

## 4. Pages and visuals

Put a text box on every page: "Public-data approximation; not the company's model."

**Page 1 — Overview.** Page filters: `dim_scenario[scenario_type]` = base; slicer on
`dim_year[year_end]` (YE2025 default).
- Table: `dim_framework[framework]`, `[scope]`, `[Required Capital]`, `[Available Capital]`,
  `[Framework Metric]`, `dim_framework[metric_definition]`, `dim_framework[threshold_label]`,
  `[Threshold Capital]`, `[Headroom]`, `[Headroom %]`.
- Cards: `[Binding Framework]`, `[Binding Headroom %]`.
- Clustered column chart: axis `dim_framework[framework]`; values `[Required Capital]`,
  `[Threshold Capital]`, `[Available Capital]`.
- Table of caveats: `dim_framework[framework]`, `[applies_to_the_company]`, `[basis]`,
  `[verification_note]`.

**Page 2 — Modules.** Slicers: `dim_framework[framework]` (single select), `dim_scenario[scenario_label]`
(base, stresses and actions only; plans have no module rows), `dim_year[year_end]`.
- Bar chart: axis `dim_module[module]`, value `[Standalone Charge]`.
- Matrix: rows `dim_module[risk_group]` then `[module]`, columns `dim_framework[framework]`,
  value `[Standalone Charge]`.

**Page 3 — Stress.** Page filters: `scenario_type` in (base, stress); `dim_year[year]` = 2025.
- Matrix: rows `dim_scenario[scenario_label]`, columns `dim_framework[framework]`, value `[Headroom %]`.
- Clustered column chart: axis `scenario_label`, legend `framework`, value `[Headroom %]`.
- Table: `scenario_label`, `[Binding Framework]`, `[Binding Headroom %]`.
- Table with a framework slicer: `scenario_label`, `[Change vs Base Required]`,
  `[Change vs Base Available]`, `[Change vs Base Ratio]`.

**Page 4 — Actions.** As page 3 with `scenario_type` in (base, action); add `dim_scenario[terms]` and
`[terms_detail]` to the table so disclosed and hypothetical terms are told apart.

**Page 5 — Projection.** Page filter: `scenario_type` = plan.
- Line chart: axis `dim_year[year_end]`, legend `dim_scenario[scenario]`, value `[Headroom %]`,
  small multiples by `dim_framework[framework]`.
- Matrix: rows `scenario` then `framework`, columns `year_end`, value `[Framework Metric]`.
- Table: `scenario`, `year_end`, `[Binding Framework]`.

**Page 6 — Economic capital.** Slicer: `fact_allocation[confidence_label]` (single select).
- Clustered bar chart, visual filter `allocation_basis` = risk_category: axis `fact_allocation[item]`,
  values `[Standalone Capital]`, `[Allocated Capital]`.
- Table, same filter: `item`, `[Allocated Capital]`, `[Allocation Share]`, `[Diversification Benefit]`.
- Table, visual filter `allocation_basis` = segment: `item`, `[Allocated Capital]`,
  `[Allocation Share]`, `[Return on Allocated Capital]`.

**Page 7 — Attribution.** Slicer: `dim_framework[framework]` (single select).
- Waterfall chart: category `fact_attribution[driver]`, value `[Attribution Required Shapley]`.
- Table: `driver`, `[Attribution Required Shapley]`, `[Attribution Required Sequential]`,
  `[Attribution Ratio Points Shapley]`, `[Attribution Ratio Points Sequential]`.

## 5. Checks after building

Compare with `reports/framework_summary.csv` (year-end 2025, base): BSCR required 1,474.5 and
available 3,419.3; the binding framework on page 1 should be BCAR. In `fact_capital` the amounts are
not additive across frameworks or across measure types; every visual above keeps one framework per
row, column or slicer.

The interactive sliders (custom stress and action sizes) exist only in the Streamlit app
(`python -m streamlit run app.py`), which calls the Python model; the Power BI model holds the
configured scenarios only.
