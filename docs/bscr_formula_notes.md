# BSCR standard formula - calculation notes (general business, Class 4 / 3B / 3A)

Source: BMA, *2024 Year-end General Business (Class 4, 3B, 3A) Capital and Solvency Return
Instructions Handbook* (`data/raw/docs/bma_general_business_handbook_ye2024.pdf`, 225 pages).
Page references are PDF page numbers (identical to the printed page numbers in this document).
Parameters are in `config/frameworks/bscr.yaml`.

Variable names in `code font` are quoted from the handbook.

## 0. Sources and what each contains

| Short name | Document | Used for |
|---|---|---|
| Handbook | YE2024 General Business handbook (225 pp) | formulas, Tables A-C and 2A, scalar parameters, worksheet steps |
| Group Rules | Insurance (Prudential Standards) (Insurance Group Solvency Requirement) Amendment Rules 2024, Schedule I (`bma_group_solvency_amendment_rules_2024.pdf`, 159 pp) | all factor tables; group formulas |
| C4 Rules | Insurance (Prudential Standards) (Class 4 and Class 3B Solvency Requirement) Amendment Rules 2024 (`bma_class4_3b_solvency_amendment_rules_2024.pdf`, 128 pp) | cross-check |

Page citations without a prefix are handbook pages; "GR p.N" and "C4 p.N" are PDF pages of the two
rules documents. Both rules PDFs are watermarked DRAFT on every page and have a blank making date.

Structure of the Group Rules Schedule I:

- Paragraphs 1-20, Tables 1-16 (GR p.4-31): **old basis** - single square-root formula with a
  concentration adjustment for premium and reserve risk, operational charge 1%-10%.
- Paragraphs 21-49, Tables A-E and 1A-16G (GR p.31-90): **current basis** `BSCR_Corr` - the
  modular formula described in this note.
- Paragraph 1 blends the two: `BSCR = BSCR_old + (BSCR_Corr - BSCR_old) × TransitionalFactor`
  (GR p.4; see section 10). For P&C business the factor has been 100% since 2021.

Factor tables in the Group Rules and the C4 Rules were compared number by number (Tables 1A, 1B, 2B,
4A, 5A, 6B, 6C, 7A, 7B, 8A, 8B and the operational risk grid): **no differences**.

Still not available in any of the three documents:

| Item | What the documents say | Page |
|---|---|---|
| Interest rate shock vectors, Table 3B | every cell is "*", footnote "Shall be prescribed by the Authority" | GR p.49-52 |
| MSM (solo) and any group minimum | handbook refers to Insurance Account Rules 2016 para. 11; the rules are silent | 16, 160 |

## 1. Top-level formula (p.157-162)

```
BSCR = Basic BSCR + C_operational + C_regulatoryadj + C_otheradj + C_AdjTP      (D1.2, p.157)
       (+ BMA capital add-on / reduction, if assessed)                          (D1.8-D1.9, p.160; line 15, p.162)
```

Order of calculation:

1. Sub-risk charges (sections 3-11 below).
2. `C_Market` from the five market sub-risks with Table B (p.158-159).
3. `C_P&C` from premium, reserve, catastrophe with Table C (p.159).
4. `Basic BSCR` from `C_Market`, `C_Credit`, `C_P&C` with Table A (p.158).
5. `C_AdjTP` (p.220), then `C_operational` (p.160), `C_regulatoryadj` (p.220), then `C_otheradj` = LAC DT (p.221).
6. Sum (line 18 "Final BSCR" = lines 11 + 13 + 14 + 15 + 16 + 17, p.162).

All aggregations use the same form (the sum runs over all ordered pairs i, j, including i = j):

```
Basic BSCR = sqrt( Σ_{i,j} CorrBBSCR_{i,j} × C_i × C_j ),   i,j ∈ {Market, Credit, P&C}                         (D1.3, p.158)
C_Market   = sqrt( Σ_{i,j} CorrMarket_{i,j} × C_i × C_j ),  i,j ∈ {fixedIncome, equity, interest, currency, concentration}  (D1.4, p.158)
C_P&C      = sqrt( Σ_{i,j} CorrP&C_{i,j} × C_i × C_j ),     i,j ∈ {premium, reserve, catastrophe}               (D1.5, p.159)
```

Matrices (printed as lower triangles; treat as symmetric):

Table A - Basic BSCR (p.158)

| | Market | Credit | P&C |
|---|---|---|---|
| Market | 1 | | |
| Credit | 0.25 | 1 | |
| P&C | 0.125 | 0.50 | 1 |

Table B - Market (p.159)

| | fixedIncome | equity | interest | currency | concentration |
|---|---|---|---|---|---|
| fixedIncome | 1 | | | | |
| equity | 0.50 | 1 | | | |
| interest | A | A | 1 | | |
| currency | 0.25 | 0.25 | 0.25 | 1 | |
| concentration | 0.00 | 0.00 | 0.00 | 0.00 | 1 |

`A = 0` if the interest rate charge uses the shock-based approach and is driven by the **up** shock;
`A = 0.25` otherwise (p.158).

Table C - P&C (p.159)

| | premium | reserve | catastrophe |
|---|---|---|---|
| premium | 1 | | |
| reserve | 0.25 | 1 | |
| catastrophe | 0.125 | 0.00 | 1 |

"BSCR (Prior to Correlation Adjustment)" on the summary is the plain sum of the nine sub-risk
charges (line 10, p.161); it is a display item, not an input to the formula.

## 2. ECR, TCL, MSM, ratios (p.5, 160-161)

```
ECR = max(MSM, BSCR or approved internal capital model)     (D1.13, p.160)
TCL = 120% × ECR                                            (D1.14, p.160; p.5)
BSCR ratio = Available Statutory Economic Capital and Surplus / BSCR   (D1.15)
ECR ratio  = Available Statutory Economic Capital and Surplus / ECR    (D1.16)
```

Regulatory Action Level 1 = ECR, Level 2 = TCL (p.161).

**MSM: not defined in the handbook.** D1.12 (p.160) says only that it "is prescribed by the
Insurance Account Rules 2016"; p.16 cites paragraph 11 of those Rules. The Class 4 MSM rule must be
taken from that instrument.

## 3. Premium risk (D7, p.197-201)

Per line of business i (24 statutory lines; line 1 Property catastrophe is input but excluded from
the charge, D7.1 p.197):

```
C_prem_i = (χ¹_i × BaseExp_i) + (χ²_i × FPExisting_i) + (χ³_i × FPFuture_i),  with the three exposures
           geographically diversified                                                    (p.198-199)
```

- `BaseExp_i` = greater of net premium written in the reporting period and estimated net earned
  premium for the next 12 months.
- `FPExisting_i` = present value of net premiums earned after the next 12 months on existing
  qualifying multi-year policies. `FPFuture_i` = same for qualifying multi-year policies first
  recognised in the next 12 months.
- `ExposureMeasure_i` = `BaseExp_i + FPExisting_i + FPFuture_i`.

Worksheet steps (items (a), p.198-199), which are the clearest statement of the calculation:

```
scalar_i   = GeoDiversifiedWritten_i / NetPremiumExposureMeasure_i        (col 4 = col 3 / col 2)
required_i = scalar_i × (BaseExp_i × χ¹_i + FPExisting_i × χ²_i + FPFuture_i × χ³_i)   (col 11)
```

Geographic diversification (D7.4d, p.200): optional, by line, over 18 zones. `geolineprem_i` is "the
total premium for that Line of Business" reduced "by 25% times Σx_i² / (Σx_i)²", where `x_i` is the
net premium exposure measure in zone i.

Aggregation and catastrophe adjustment (p.197, items (b)-(d) p.199-200):

```
C_premium = sqrt( Σ_{i,j} CorrPrem_{i,j} × C_prem_i × C_prem_j )  -  avgpremcap × avgannloss / catlossratio
```

- `avgannloss` = AAL excluding property catastrophe (net, from the catastrophe section).
- `catlossratio` = industry catastrophe loss ratio = 40% (p.210).
- `avgpremcap` = X / Σ_i (geo-diversified net base exposure_i), where X is the post-correlation
  charge recomputed with base exposure only, i.e. with required_i = col 5 × col 8 (item (c) row 3, p.200).

Factors and matrix (GR p.62-64, Tables 6B and 6C; in the YAML):

- `χ¹` (base exposure) e.g. property 49.7%, US casualty 50.3%, health 15.0%; property catastrophe 0.0%.
- `χ²` (FP existing) and `χ³` (FP future) are lower, e.g. property 12.4% / 6.2%; property
  catastrophe 11.5% / 5.8% (not zero).
- `CorrPrem` (Table 6B): 0.25 everywhere off the diagonal, except 0.5 between the proportional and
  non-proportional line of the same class, and 0.5 among all of US casualty, US casualty NP,
  US professional, US professional NP, international casualty non-motor and its NP line.
  Property catastrophe is a row of the matrix but its `χ¹` is zero.

What the Rules say on the two open points:

- **Formula vs worksheet.** GR paragraph 33 (p.63) prints the same expression as the handbook:
  the bracket multiplied by `ExposureMeasure_i / geolineprem_i`. The Rules therefore do not correct
  it. The handbook worksheet (p.198-199) is the operative statement:
  `C_premium_i = (χ¹·BaseExp_i + χ²·FPExisting_i + χ³·FPFuture_i) × geolineprem_i / ExposureMeasure_i`.
- **Geographic expression.** GR Table 6C instruction (d) (p.64) is word for word the handbook text:
  `geolineprem_i = total_i × (1 − 25% × Σ_z x_z² / (Σ_z x_z)²)`. The old-basis instruction (GR p.14)
  is identical. Coded literally, a line written in one zone gets a 25% reduction and an evenly
  spread line almost none. This is what the Rules print; confirm against the BSCR model workbook.
  If no zone split is supplied, use the undiversified total (D7.3).
- The 60% "Concentration Adjustment Factor" of the glossary belongs to the **old-basis** formula
  (GR paragraph 7, p.13): `[Σ α_i·geolineprem_i] × [max_i(geolineprem_i/totalprem) × 40% + 60%]`.
  It is not part of the current basis.

## 4. Reserve risk (D8, p.202-204)

```
C_reserve_i = β_i × geolinersvs_i                                         (p.202)
C_reserve   = sqrt( Σ_{i,j} CorrReserve_{i,j} × C_reserve_i × C_reserve_j )   (D8.5, p.202)
```

- Exposure: net loss and loss expense provisions by statutory line on an EBS basis (Schedule IIIA,
  ties to Form 1EBS line 17(d); p.203). All 24 lines enter, including property catastrophe.
- `geolinersvs_i`: same 18-zone rule as premium risk, 25% parameter (D8.5c, p.204), same ambiguity.
- `β_i`: GR Table 7B (p.68), e.g. property catastrophe 46.2%, property 43.8%, US casualty 43.0%,
  health 12.5%. `CorrReserve`: GR Table 7A (p.67), identical to Table 6B.

## 5. Catastrophe risk (D10, p.209-219)

```
C_catastrophe = sqrt( C_natcat-gb² + C_mmcat-gb² )                         (D10.2, p.209)
```

### 5.1 Natural catastrophe (p.209-212)

```
C_natcat-gb = NetPML - Netcatprem + CR_PML                                 (D10.5, p.209)
Netcatprem  = Property catastrophe premium + AAL / 40%     (Class 4 and 3B)
            = Property catastrophe premium                 (Class 3A)                (p.210)
CR_PML      = (Gross PML - Net PML - 98% × arrangements) × 10%             (p.210; item (i), p.211)
```

- Gross and Net PML: 99.0% TVaR, annual aggregate, all perils, including reinstatement premiums, for
  the year after the relevant year (p.210).
- `AAL`: expected net natural catastrophe loss for all lines **other than** property catastrophe,
  from the same loss distribution as the PMLs (p.210).
- Property catastrophe premium: net base exposure of line 1 from Schedule IVD (p.211 cites column
  (B) for Class 4/3B; p.212 cites column (C) for Class 3A; p.199 uses column (C) for net base
  exposure - the column letter on p.211 looks like a typo).
- "Arrangements" = collateral and other funded arrangements for property catastrophe recoverables,
  recognised at 98% (2% haircut for market risk, p.210).
- The printed bracket on p.211, `[(a) - (b) - ((h) * 98%) x (g)]`, must be read as
  `((a) - (b) - (h) × 98%) × (g)`, consistent with the wording on p.210.
- No floor on `C_natcat-gb` is stated.

### 5.2 Man-made catastrophe (p.212-219)

```
C_mmcat-gb = Transitional_mmcat × sqrt( Terrorism² + Credit&Surety² + Aviation² + Marine² )   (p.212)
Transitional_mmcat = 1/3 (FY starting on/after 1 Jan 2024), 2/3 (2025), 3/3 thereafter          (p.213)
Marine = sqrt( Tanker² + Platform² )                                                           (p.213)
```

All inputs are net of reinsurance:

- `Terrorism` (Terror_Net): largest sum-insured concentration within a 200 m radius (p.215).
- `Aviation` (AV_Net): single largest aircraft sum insured, hull and liability (p.219).
- `Tanker` (VC_Net): maximum sum insured for one vessel across hull, liability, pollution;
  `Platform` (PE_Net): maximum sum insured for one platform (p.219).
- `Credit&Surety`, one of two options; switching needs BMA approval (p.213):
  - Option A: `sqrt( Σ_{i,j} Corr × CS_i × CS_j )`, i,j ∈ {Mortgage, Surety, TradeCredit},
    Corr = 0.75 off-diagonal (p.213).
    Mortgage = average annual net loss from a 25% home price decline (p.216).
    TradeCredit = 80% × investment-grade gross premium + 200% × non-investment-grade gross
    premium (next 12 months), less reinsurance recoverable (p.214, 217).
    Surety = sum of the two largest net potential losses among the ten largest principals (p.217).
  - Option B: `sqrt( CS_default² + CS_recession² + CS_nonprop² )` (p.214, 218).
    Default = loss from the two largest credit exposures at 10% LGD of sum insured;
    Recession = 100% of next-12-month Credit/Surety premium; Non-proportional = 250% of
    next-12-month Credit/Surety non-proportional gross premium; each net of reinsurance (p.215, 218-219).

## 6. Credit risk (D9, p.205-208)

```
C_credit = Σ_i δ_i × debtor_i × μ_r + CCROTC                               (D9.4, p.205)
CCROTC   = Σ_i max(0, MVDerivativeP_i - (1 - β_i) × min(MVDerivativeP_i, MVCollateral_i)) × α_i
```

Categories (p.205-207): accounts and premiums receivable (in course of collection; deferred not yet
due; receivables from retrocessional contracts less collateralised balances), all other receivables
(advances to affiliates; accrued investment income; balances receivable on sale of investments),
reinsurance balances by BSCR rating 0-8, OTC derivatives.

Reinsurance balances - take the **greater** of two charges (D9.2 p.205, D9.8 p.207):

1. Current (D9.9, p.207-208): net qualifying exposure by BSCR rating (reinsurance receivable +
   recoverable - reinsurance payable and other payables - qualifying collateral) × factor.
2. Future premium (D9.10, p.208): `Premium Risk Capital Charge (Ceded)` = premium risk charge on
   the gross exposure measure minus the net premium risk charge of section 3, allocated to BSCR
   ratings in proportion to the current net qualifying exposure, × factor.

In both cases the total is reduced by the diversification adjustment
`40% × (1 - largest single-reinsurer net exposure / total net reinsurance exposure)` (p.208).
`μ_r` applies to reinsurance balances only (p.205).

Supporting rules: qualifying collateral = collateral less 2%, capped at net exposure (p.130);
rating = higher of reinsurer and letter-of-credit issuer; domestic affiliate = rating 0; unrated but
regulated under ICP-compliant regime and meeting its PCR = rating 4; otherwise unrated = 8 (p.131).

Factors (GR Table 8A p.69-70, Table 8B p.71): in course of collection 5.0%; deferred not yet due
5.0%; retrocessional receivables 10.0%; accrued investment income 2.5%; advances to affiliates
5.0%; receivable on sale of investments 2.5%. Reinsurance balances by BSCR rating 0-8: 0.0%, 0.7%,
1.5%, 3.5%, 7.0%, 12.0%, 20.0%, 17.0%, 35.0% (rating 7 is printed below rating 6 in both rules
documents; recorded as printed). OTC `α` by rating 0-8: 0.0%, 0.4%, 0.8%, 1.5%, 3.0%, 8.0%, 15.0%,
26.3%, 35.0%; `β` = 3.0% for all ratings.

## 7. Market sub-risks

### 7.1 Fixed income (D2, p.164-168)

```
C_fixedIncome = Σ_i χ_i × FIastclass_i × μ_r + CreditDerivatives           (D2.3, p.164)
```

Classes: corporate and sovereign bonds (rating 0-8), RMBS (1-8), CMBS/ABS (1-8), bond mutual funds
(0-8), mortgage loans (4 types), other loans, cash and cash equivalents (0-7) (p.165-167).
`μ_r` = 1 except for cash, where the cash charge is reduced by
`40% × (1 - largest single-counterparty cash balance / total cash)` (p.167).
`CreditDerivatives` = max(spread-up loss, spread-down loss, 0) on long and short credit derivative
positions (p.164). Factors: GR Table 1A (p.38-40). Corporate/sovereign bonds and bond funds by rating 0-8: 0.0%, 0.4%,
0.8%, 1.5%, 3.0%, 8.0%, 15.0%, 26.3%, 35.0%. RMBS 1-8: 0.6%, 1.2%, 2.0%, 4.0%, 11.0%, 25.0%, 35.0%,
35.0%. CMBS/ABS 1-8: 0.5%, 1.0%, 1.8%, 3.5%, 10.0%, 20.0%, 30.0%, 35.0%. Mortgage loans 0.3% / 5.0%
/ 1.5% / 25.0%. Other loans 5.0%. Cash 0-8: 0.0%, 0.1%, 0.2%, 0.3%, 0.5%, 1.5%, 4.0%, 6.0%, 9.0%.
Credit derivative shocks: GR Table 1B (p.41) - spread up by rating 0-8: 0, 130, 150, 260, 450, 840,
1620, 1620, 1620 basis points; spread down: -75% (0 for rating 0).

### 7.2 Equity (D3, p.169-174)

```
C_equity = sqrt( Σ_{i,j} CorrEq_{i,j} × C_i × C_j ),  i,j ∈ {Type1, Type2, Type3, Type4}   (D3.2, p.169)
C_Type_k = max( Σ_{i ∈ Type k} [ max(LAssets_before - LAssets_after, 0)
                                + (SQAssets_before - SQAssets_after)
                                + max(SNQAssets_before - SNQAssets_after, 0)
                                - (BELiabilities_before - BELiabilities_after) ], 0 )      (D3.3, p.169-170)
```

Table 2A (p.169): Type1-Type2 0.75, Type1-Type3 0.75, Type2-Type3 0.75, each with Type4 0.50.
Type 1: strategic holdings (listed), duration based, listed equity in developed markets, preferred
stocks rating 1-8, derivatives on Type 1. Type 2: strategic holdings (unlisted), other equities,
letters of credit, intangible assets, pension benefit surplus, derivatives on Type 2. Type 3:
infrastructure. Type 4: equity real estate 1 and 2 (p.171-173).
Shocks: GR Table 2B (p.44-46). Type 1: strategic holdings (listed) 20%, duration based 20%, listed
developed-market equity 35%, preferred stocks rating 1-8 0.6% / 1.2% / 2.0% / 4.0% / 11.0% / 25.0% /
35.0% / 35.0%, derivatives 35%. Type 2: strategic holdings (unlisted) 20%, other equities 45%,
letters of credit 20%, intangibles 20%, pension surplus 20%, derivatives 45%. Type 3: infrastructure
25%. Type 4: real estate 1 10%, real estate 2 20%.
For a long-only portfolio without hedges or liability sensitivity, each class charge reduces to
shock × market value.

### 7.3 Interest rate and liquidity (D4, p.175-183)

Option 1 (p.175):

```
C_int = bonds × duration × marketdecline
duration = max(1, |effective asset duration - effective liability duration|)
```

`bonds` = bonds and debentures + preferred stocks + mortgage loans (Schedules IIB/IIC, p.175-176).
`marketdecline` = 2% (D4.2, p.175; D4.4 calls it "supplied by BMA"). D4.2 says the shock applies to
the portion of assets "proportionate to the percentage of reserves"; the formula in D4.4 does not
show that scaling - **ambiguous**.

Option 2, shock-based (D4.10, p.176-177):

```
C_Interest = max( max(Shock_IR,Down, Shock_IR,Up) - OffSet_ScenarioBased, 0 )
Shock_IR,ω = Σ_CCY [ (MVA^Q_before - MVA^Q_after,ω) + max(MVA^NQ_before - MVA^NQ_after,ω, 0)
                     - (MVL_before - MVL_after,ω) ]
OffSet_ScenarioBased = min( 0.5 × (BELiability_WorstScenario - BELiability_BaseScenario),
                            0.75 × max(Shock_IR,Down, Shock_IR,Up) )
```

The offset applies only to insurers using the scenario-based approach for best estimate liabilities
(p.143). Shock vectors (Table 3B) are **not printed**; they are absolute shifts to the spot curve by
currency and are not floored at zero (p.142). Option 2 cannot be reversed without approval (p.175).

### 7.4 Currency (D5, p.184-192)

For each currency i (reported currencies must cover at least 95% of assets and liabilities):

```
Currproxybscr_i = MVL_i,Before × BSCR Proxy Factor
BSCR Proxy Factor = max( prior-year ECR / prior-year total EBS liabilities,
                         average of that ratio over the preceding three years )     (p.184-186)
χ_i = shock if (assets incl. derivative positions - liabilities - Currproxybscr_i) < 0, else 0
C_Currency = Σ_i max( [loss on assets and qualifying derivatives + max(loss on non-qualifying
                       derivatives, 0) - change in liabilities + Currproxybscr_i × χ_i], 0 )   (D5.4, p.184)
```

Shock = 25%, except pegged pairs (p.190-192): USD-BMD 0%; USD-QAR 5.00%; USD-HKD 1.00%; EUR-DKK
0.39%; EUR-BGN 1.81%; EUR-XOF 2.18%; EUR-XAF 1.96%; EUR-KMF 2.00% (each in both directions).
With no derivatives the per-currency charge is approximately
`χ_i × max(liabilities_i + Currproxybscr_i - assets_i, 0)`. The sign conventions inside the printed
bracket are hard to read from the PDF; check the Rules before coding the derivative terms.

### 7.5 Concentration (D6, p.193-196)

```
C_Concentration = Σ_i χ_i × Concastclass_i                                 (D6.3, p.193)
```

Applied to all exposures to the ten largest counterparties (related/connected counterparties
grouped, look-through applied; p.196). Each exposure is classified by asset type and BSCR rating
(p.193-195). Factors: GR Table 5A (p.59-60) - the same percentages as
the fixed income table by class and rating (cash, bonds, RMBS, CMBS/ABS, bond funds), preferred
shares as in Table 2B, plus infrastructure 25%, listed equity 35%, other equities 45%, strategic and
duration based 20%, letters of credit 20%, advances to affiliates 5%, policy loans 0%, real estate
10% / 20%, collateral loans 5%.

## 8. Operational risk (p.146-156, 160, 162)

```
C_operational = op% × (Basic BSCR + C_AdjTP)                               (D1.7, p.160; line 13, p.162)
```

`op%` comes from the CIRA overall score. Class 4 and 3B grid (p.153): ≤5200 10%; ≤6000 9%; ≤6650
8%; ≤7250 7%; ≤7650 6%; ≤7850 5%; ≤8050 4%; ≤8250 3%; ≤8450 2%; >8450 1%. Class 3A grid (p.156):
≤800 10%; ≤1200 9%; ≤1400 8%; ≤1600 7%; ≤1800 6%; ≤2000 5%; ≤2200 4%; ≤2400 3%; ≤2600 2%; >2600 1%.

Resolved by the Rules: the **current-basis** grid is GR Table 16G (p.83; C4 Table 9G, p.67), with
`ρ` "between 1% and 20%" applied to `(Basic BSCR + Adj_TP)`: ≤4000 20%; ≤5200 18%; ≤6000 15%; ≤6650
12%; ≤7250 9%; ≤7650 7%; ≤7850 5%; ≤8050 3%; ≤8250 2%; >8250 1%. The 1%-10% grid printed in the
handbook worksheets (p.153) is the **old-basis** Table 16 (GR p.25), which applies to "BSCR after
covariance". Use Table 16G for a current-basis calculation; handbook D1.7's "1% to 20%" agrees.

## 9. Capital adjustments (D11, p.220-221; B7, p.35-38)

```
C_regulatoryadj = Σ proportionate share of each regulated non-insurance financial operating
                  entity's regulatory capital requirement (Schedule XVI)              (D11.2-3, p.220)
C_AdjTP = -max( min(Basic BSCR - Basic nBSCR, FDB), 0 )                               (D11.4, p.220)
```

`Basic nBSCR` is Basic BSCR recomputed with management actions on future discretionary benefits;
`FDB` = initial best estimate of future discretionary benefits. Zero for ordinary P&C business.

LAC DT (D11.5, p.221; B7.11-B7.12, p.37-38):

```
X = Basic BSCR + C_operational + C_regulatoryadj + C_AdjTP
C_otheradj = Min( X × t, Limit, X × 20% )
Limit = max( Past LAC + Current LAC + Future LAC, 0 )
Past LAC    = Loss Carryback Provision × t
Current LAC = Current DTL - Current DTA
Future LAC  = Risk Margin (Form 1EBS line 18) × t
t = insurer's standard federal tax rate
```

Flags:

- **Base (resolved).** GR paragraph 49 (p.90) includes `C_regulatoryadj` (paragraphs 46 and 47,
  which for a group also covers unregulated entities at 0% / 15% / 50% of net assets, GR p.89).
- **Floor.** The Rules define `Limit = PastLAC + CurrentLAC + FutureLAC` with no floor; the
  `max(., 0)` is in handbook B7.11 only. Keep the floor (a negative limit would otherwise increase
  capital through the Min).
- **Sign (not resolved by the Rules).** GR paragraph 21 (p.31) writes
  `BSCR_Corr = Basic BSCR + C_operational + C_regulatoryadj + Adj_TP + Adj_Other` and paragraph 49
  defines the amount as a non-negative `Min(...)`; `Adj_TP` carries an explicit minus, the tax
  adjustment does not. The handbook (p.36-37, line 17 p.162) describes a tax benefit. Implement as
  a deduction: `BSCR_Corr = Basic BSCR + C_operational + C_regulatoryadj + Adj_TP − LACDT`.
- `t` is the "effective (federal) tax rate" in the Rules (GR p.90), "standard federal tax rate" in
  the handbook.
- Bermuda corporate income tax (15%, effective 2025) is not to be reflected in the return until
  the BMA directs otherwise (p.35-36).

## 10. Transitional arrangements

- Old basis to current basis: `BSCR = BSCR_old + (BSCR_Corr − BSCR_old) × TransitionalFactor`.
  - Class 4 / 3B (C4 p.4): 33% for financial years beginning on or after 1 January 2019, 66% for
    2020, 100% from 2021.
  - Group (GR p.5): the factor rises in equal steps from 1/T in the year beginning 2019 to 100% in
    the year beginning 2018+T. `T = round(3 × P&C proportion + 10 × LT proportion)`, between 3 and
    10 years, fixed once set; `LT proportion = C_LT / (C_LT + C_P&C)`. A pure P&C group has T = 3
    (100% from 2021); the longest possible period ends with the year beginning 2028.
- Long-term module (group only, GR p.34): `C_LT = TF × C_LT,New + (1 − TF) × C_LT,Old`, TF = 10%
  for the year beginning 2024, +10 points a year, 100% from 2033.
- Man-made catastrophe: 1/3, 2/3, 3/3 (p.213; GR p.72).

## 11. Catastrophe risk charge for a group, as written in the Rules (GR paragraph 37, p.72-73)

```
C_catastrophe = sqrt( C_natcat-gb² + C_mmcat-gb² )

C_natcat-gb = NetPML − Netcatprem + CR_PML
  NetPML     = net probable maximum loss (Schedule V)
  Netcatprem = "average annual loss excluding property catastrophe ... divided by {(estimated
               industry catastrophe loss ratio of 40% ...) plus property catastrophe premium as
               included in Schedule IVD, Line 1, Column B}"
  CR_PML     = (gross PML − net PML − arrangements with respect to property catastrophe
               recoverables) × 10%; the collateral and other funded arrangements are "reduced by 2%"

C_mmcat-gb = Transitional_mmcat × sqrt( Terrorism² + Credit&Surety² + Aviation² + Marine² )
  Transitional_mmcat = 1/3 (FY beginning on/after 1 Jan 2024), 2/3 (2025), 3/3 thereafter
  Marine = sqrt( Tanker² + Platform² )
  Credit&Surety, Option 1 (ICS) = sqrt( Σ_{i,j} CorrC&S_{i,j} × C&S_i × C&S_j ),
        i,j ∈ {Mortgage, Surety, TradeCredit}; CorrC&S = 0.75 (i ≠ j), 1 (i = j)
        C&S_TradeCredit = TC_GR − TC_RI;  TC_GR = 80% × TCPrem_Inv + 200% × TCPrem_NonInv
  Credit&Surety, Option 2 (SII) = sqrt( C&S_default² + C&S_recession² + C&S_np² )
        C&S_np = 250% × CSPrem_np-Gr − C&S_np-RI
```

Reading notes:

- The `Netcatprem` sentence is mis-bracketed in both rules documents (C4 p.64 has the same text).
  The handbook worksheet (item (f) = (c)/(d) + (e), p.211) gives the intended calculation:
  `Netcatprem = property catastrophe premium + AAL / 40%`.
- The credit bracket is confirmed: all three terms are inside the bracket before the 10% is applied,
  and collateral counts at 98%: `CR_PML = (GrossPML − NetPML − 0.98 × arrangements) × 10%`.
- The Rules use the same formula for groups and for Class 4/3B; inputs are the group's consolidated
  PMLs, AAL and premiums from Schedule V and Schedule IVD. Option 1/Option 2 here are the
  handbook's Option A/Option B. No floor at zero is stated for `C_natcat-gb`.
- In the group Basic BSCR, `C_catastrophe` enters `C_P&C` with Table C, and `C_P&C` enters Table A,
  which for groups has a fourth row for the Long-Term module (Market 0.125, Credit 0.25, P&C 0.00;
  GR p.32). With no long-term business this is the 3 × 3 matrix of section 1.

## 12. Open items

1. Interest rate shock vectors (Table 3B): "prescribed by the Authority", not printed anywhere.
2. MSM for Class 4 and any group minimum: not in the handbook or in either rules document.
3. Geographic diversification: the Rules confirm the literal expression
   `total × (1 − 25% × Σx²/(Σx)²)`; its direction is counter-intuitive and should be checked
   against the BSCR model workbook before relying on a zone split.
4. Premium formula: the Rules repeat the inverted fraction; the handbook worksheet is followed.
5. LAC DT sign: additive as printed; implemented as a deduction on the strength of the handbook.
6. Reinsurance credit factor for BSCR rating 7 (17.0%) is below rating 6 (20.0%) as printed.
7. Both rules PDFs are DRAFT-watermarked; confirm against the gazetted rules.
8. Option 1 interest rate charge: scaling "proportionate to the percentage of reserves" (p.175) is
   not formalised; the old-basis rule (GR paragraph 4, Table 3) was not extracted.
9. Currency risk: sign conventions of the derivative terms; the Rules formula (GR p.53) matches the
   handbook.
10. Property catastrophe premium column of Schedule IVD: Column B in the Rules and handbook p.211,
    Column C in Table 6C and handbook p.212.
11. The numbering of the 24 statutory lines comes from handbook p.122; Tables 6C and 7B list the
    lines in the same order with Schedule lines 1-24, which confirms it.
