# NAIC Property & Casualty RBC - calculation notes (2022 edition)

Source: NAIC, *2022 Property and Casualty Risk-Based Capital Report including Overview and
Instructions for Companies* (`data/raw/docs/naic_pc_rbc_instructions_2022.pdf`, 113 pages; state
mirror https://secure.in.gov/idoi/files/INRBCP-22.pdf, every page watermarked "not for
distribution"). Page references are PDF page numbers of that file ("p.N"). The narrative pages carry
printed numbers 1-53 (= p.17-69); the blank forms carry the form number (PR006, PR017, ...).
Parameters are in `config/frameworks/naic_rbc_pc.yaml`; entity assumptions in
`config/assumptions_naic_rbc.yaml`; code in `pccap/frameworks/naic_rbc.py`.

**Edition.** All factors are for reporting year 2022. The industry factors of PR017 and PR018 are
updated every year and other factors change from time to time (the July 2022 newsletter, p.3-4,
lists that year's changes). The reference company figures are for 2024 and 2025, so applying 2022
factors to them is itself an approximation.

## 0. P&C RBC is not life RBC

| | P&C RBC (this note) | Life RBC (not in this project) |
|---|---|---|
| Who files | US insurers filing the P&C annual statement (p.15) | US life insurers |
| Components | R0, R1, R2, R3, R4, R5, Rcat | C-0 to C-4, with C-1 = asset risk; the preamble (p.11) lists the life categories as asset risk, insurance risk, interest rate risk and all other business risk |
| Focus | asset risk, underwriting risk, credit risk (p.11); underwriting risk (R4, R5) is "approximately 55 percent" of industry RBC before covariance (p.37) | see the life instructions; not covered here |
| Aggregation | `R0 + sqrt(R1^2 + R2^2 + R3^2 + R4^2 + R5^2 + Rcat^2)`, then +3% operational | its own covariance formula over the C components; not in this document |
| Catastrophe | Rcat, modelled 1-in-100 hurricane and earthquake | no Rcat |

The life formula is the one used in the owner's separate `multiyear-credit-engine` project, where
C-1 is asset risk. Nothing here should be read across: "R1" is not "C-1", the bond factors differ,
and the covariance structure differs. The only life items the P&C instructions touch are a P&C
company's own A&H business (health pages PR019-PR026, "based on the life RBC formula", p.37, p.41)
and the C-4a offset of life subsidiaries against the operational add-on (p.66). The preamble (p.11)
states that the life formula was adopted in 1992 and the P&C formula in 1994, with different risk
categories.

## 1. Top level (PR030-PR034)

```
Total RBC before operational risk = R0 + SQRT(R1^2 + R2^2 + R3^2 + R4^2 + R5^2 + Rcat^2)     PR032 line (67), p.107; p.65
Basic operational risk            = 0.030 x that amount                                      PR032 line (68), p.107; p.66
Net basic operational risk        = max(0, basic - C-4a of US life subsidiaries)             PR032 lines (69)-(70), p.107
Total RBC after covariance        = before operational risk + net basic operational risk     PR032 line (71), p.107
Authorized Control Level (ACL)    = 0.5 x total RBC after covariance                         PR032 line (72), p.107; p.66; p.11
RBC ratio                         = Total Adjusted Capital / ACL                             PR033 lines (1)-(3), p.108
```

R0 is outside the square root. The narrative (p.65-66) numbers these lines (68)-(72) and the blank
form (p.107) numbers them (67)-(72); the formulas are the same.

**Reinsurance half credit (R3/R4 split).** PR031 lines (51)-(53), p.106, and PR032 line (56), p.107;
narrative p.65:

```
L(51) other credit RBC          = PR012 total less the two reinsurance lines
L(52) one half                  = 0.5 x reinsurance recoverable RBC                -> always in R3
if  L(57) reserve RBC  >  L(51) + L(52):   the other half goes to R4 (line 56)
otherwise:                                the other half stays in R3 (line 53)
```

`L(57)` is the PR017 reserve RBC alone (before the growth and A&H reserve charges), and health
credit risk (line 54) is in R3 but not in the comparison. On equality the amount stays in R3 ("less
than or equal", p.65). `covariance()` implements exactly this.

**Action levels** (PR034, p.109; described on p.66): Company Action Level 200%, Regulatory Action
Level 150%, Authorized Control Level 100%, Mandatory Control Level 70% of the ACL. The instructions
do not print the inequalities (they are in the RBC for Insurers Model Act #312, not in this
document); the code triggers a level when capital is strictly below its amount, marked `to_verify`.
**Trend test** (PR033, p.108): if TAC/ACL is between 200% and 300% and the combined ratio exceeds
120%, the company is at the Company Action Level.

**Total Adjusted Capital** (PR029, p.104; p.64-65): capital and surplus less non-tabular discount
and tabular discount on medical reserves, plus life-subsidiary AVR and half their dividend
liability, plus a limited credit for capital notes. With no affiliates it is surplus adjusted for
non-tabular discount (p.65).

## 2. Components

### R0 - affiliated insurers and off-balance sheet items (PR030 lines 1-14, p.105)

RBC of affiliated US and alien insurers (PR003-PR005, p.17-22; not transcribed) plus PR014 (p.83):
1% of non-controlled assets (0.2% for conforming securities lending), 1% of guarantees for
affiliates and contingent liabilities, and 1% of admitted deferred tax assets under SSAP 101
par. 11b and 0.5% or 1% under par. 11a (p.34, "placed outside of the covariance adjustment").

### R1 - fixed income assets (PR030 lines 15-26, p.105)

Bond factors by NAIC designation category (PR006, p.75): US government 0; 1.A 0.2%, 1.B 0.4%, 1.C
0.6%, 1.D 0.8%, 1.E 1.0%, 1.F 1.3%, 1.G 1.5%; 2.A 1.8%, 2.B 2.1%, 2.C 2.5%; 3.A 5.5%, 3.B 6.0%, 3.C
6.6%; 4.A 7.1%, 4.B 7.7%, 4.C 8.7%; 5.A 9.8%, 5.B 10.9%, 5.C 12.0%; 6 30%.

Bond size factor (p.23): weighted issuers = first 10 x 7.8, next 90 x 1.75, next 100 x 1.0, next
300 x 0.8, over 500 x 0.75; size factor = weighted issuers / issuers - 1, applied to the RBC of all
bonds except US government. It is zero at 802 issuers and 6.8 when the count is left blank (p.75).

Cash, net cash equivalents and other short-term investments 0.3% (PR009, p.78; p.25). Mortgage
loans 5% (PR008, p.77), collateral loans 5% (PR009).

### R2 - equity assets (PR031 lines 27-50, p.106)

Unaffiliated common stock 15% (PR007, p.76; p.24). Preferred stock by NAIC designation 0.3% to 30%
(p.76). Real estate 10%, Schedule BA assets 20% (PR008, p.77). Receivable for securities 2%,
aggregate write-ins for invested assets 5%, derivatives 5% (PR009, p.78).

Asset concentration (PR011, p.27-28, p.80): the factor of the ten largest issuers is charged a
second time, up to 30% in total; fixed income part to R1, equity part to R2.

### R3 - credit (PR012, p.28-30, p.81; PR031 lines 51-55, p.106)

Reinsurance recoverables (paid and unpaid, less penalty) x 120% stress, less reinsurance payable and
funds held, split into collateralised and uncollateralised amounts, then (p.29):

| Category | A.M. Best | S&P / Fitch | Moody's | Collateralised | Uncollateralised |
|---|---|---|---|---|---|
| Secure 1 | A++ | AAA | Aaa | 1.6% | 1.6% |
| Secure 2 | A+ | AA+, AA, AA- | Aa1-Aa3 | 2.1% | 2.1% |
| Secure 3 | A | A+, A | A1, A2 | 2.8% | 2.8% |
| Secure 4 | A- | A- | A3 | 3.0% | 3.3% |
| Secure 5 | B++, B+ | BBB+, BBB, BBB- | Baa1-Baa3 | 3.0% | 5.1% |
| Vulnerable 6 or unrated | B and below | BB+ and below | Ba1 and below | 3.0% | 12.0% |

Exempt: cessions to state mandated pools, federal programmes and US affiliates; cessions to alien
affiliates are charged (p.28). Other receivables: 5%, or 1% for investment income due and accrued
(p.81). There is no charge on premiums receivable. The embedded 2% operational risk load was removed
from R3 in 2022 (newsletter, p.3).

### R4 - reserves (PR017, p.37-39, p.86-87; PR032 lines 56-60, p.107)

Per Schedule P line (19 lines, p.37):

```
company RBC %  (5) = industry RBC % (4) x [company development / industry development] (3) x 0.5 + (4) x 0.5
base RBC       (9) = max{0, [((5) + 1) x investment income adjustment (8) - 1] x [net unpaid (6) + other discount (7)]}
discount      (12) = (9) x 0.30 x % direct loss-sensitive + (9) x 0.15 x % assumed loss-sensitive
after discount(13) = (9) - (12)
LCF           (14) = 0.700 + 0.300 x largest line reserves / total reserves
reserve RBC   (15) = sum of (13) x LCF
```

Company development is capped at 400% and set to the industry value when Schedule P does not allow
the calculation (p.37-38). R4 adds the excess growth reserve charge (section 3), the A&H claim
reserve charge (5% of claim reserves x LCF, PR024, p.95) and, when it applies, half of the
reinsurance RBC.

### R5 - net written premium (PR018, p.39-40, p.88-89; PR032 lines 61-65, p.107)

```
company RBC loss ratio (5) = industry RBC loss ratio (4) x [company / industry average loss ratio] (3) x 0.5 + (4) x 0.5
base RBC               (9) = max{0, NWP (8) x [(5) x investment income adjustment (7) + company underwriting expense ratio (6) - 1]}
discount, after discount   = as for reserves (lines 10-13)
PCF                   (14) = 0.700 + 0.300 x largest line NWP / total NWP
premium RBC           (15) = sum of (13) x PCF
```

The expense ratio is statutory other underwriting expenses incurred over net written premium,
floored at 0 and capped at 400% (p.40). R5 adds the excess growth premium charge and the health
premium RBC (PR019-PR022; "Other Health" 12% of earned premium, stop loss 35% of the first $25m and
25% above, p.90).

Factors used by the model (all 19 lines are in the parameter file; p.86-89, page images checked):

| Schedule P line | R4 industry RBC % | R4 inv. income adj. | effective R4 factor | R5 industry RBC LR | R5 inv. income adj. |
|---|---|---|---|---|---|
| Commercial auto liability | 0.276 | 0.911 | 16.2% | 1.010 | 0.890 |
| Workers compensation | 0.344 | 0.830 | 11.6% | 1.044 | 0.839 |
| Special liability | 0.304 | 0.890 | 16.1% | 0.922 | 0.898 |
| Other liability | 0.531 | 0.852 | 30.4% | 1.013 | 0.816 |
| Fidelity / surety | 0.371 | 0.940 | 28.9% | 0.854 | 0.904 |
| Special property | 0.246 | 0.966 | 20.4% | 0.863 | 0.949 |
| Other (incl. credit, A&H) | 0.220 | 0.967 | 18.0% | 0.935 | 0.947 |
| Reinsurance - property and financial | 0.415 | 0.901 | 27.5% | 1.170 | 0.893 |
| Reinsurance - liability | 0.656 | 0.838 | 38.8% | 1.322 | 0.777 |

Effective R4 factor = (1 + RBC %) x adjustment - 1 at industry experience.

### Excessive premium growth (PR016, p.36, p.85)

Three-year average of annual growth in gross written premium (direct plus assumed from
non-affiliates), each year capped at 40%; for a group member the group's rate is used. Excess over
10%, capped between 0% and 30%, x 0.45 x net loss and LAE reserves goes to R4 and x 0.225 x net
written premium goes to R5. A missing year is given 40%.

### Rcat - catastrophe (PR027, p.61-63, p.98-101)

```
peril charge = 1.000 x net modelled loss, worst year in 100  +  0.018 x ceded recoverable (less cessions with no credit charge)
Rcat         = SQRT(earthquake^2 + hurricane^2)                                              PR027 line (4), p.101
```

Aggregate exceedance basis preferred, occurrence basis allowed; losses only, no LAE, no tax offset
and no reinstatement premium (p.61-62). **Wildfire** was added in 2022 "for informational purposes
only" (PR027C and PR027 lines 3 and 4a, p.100-101; newsletter p.3) and is not in Rcat in this
edition. **Severe convective storm** does not appear in this edition. Later editions must be read
before assuming either is, or is not, in the charge.

## 3. The US entity

RBC applies to a US legal entity. SiriusPoint Ltd. is a Bermuda group regulated on the BSCR; its US
insurers are SiriusPoint America Insurance Company (New York), SiriusPoint Specialty Insurance
Corporation (New Hampshire) and Oakwood Insurance Company (Tennessee) (10-K FY2025, p.21). The
calculator does not treat the group as a US insurer. `us_entity_inputs(inp)` builds one
"SiriusPoint America-like" entity; each amount is a fixed share of a group amount, so stresses and
actions applied to the group inputs carry over in proportion.

What the 10-K discloses for SiriusPoint America (Note 22, p.170, unless stated):

| | 2025 (estimated) | 2024 (actual) |
|---|---|---|
| Statutory capital and surplus | 777.8 | 639.4 |
| Required statutory capital and surplus | 263.4 | 192.0 |
| Statutory net income | 33.2 | 41.2 |
| Earned surplus | 87.6 | 70.0 |
| Dividend capacity without prior approval | 3.3 | 63.9 |
| Admitted assets (Note 14, p.152) | about 3,200 | about 2,700 |

Footnote 1 to the table: required capital "equals the authorized control level of the NAIC
risk-based capital". So the disclosed requirement is the **ACL**, not the Company Action Level; the
disclosed ratio TAC/ACL is 295% (2025) and 333% (2024), and total RBC after covariance is twice the
ACL: 526.8 and 384.0. A 2025 ratio of 295% is inside the 200%-300% band in which the trend test
applies (it bites only with a combined ratio above 120%).

Construction (all in `config/assumptions_naic_rbc.yaml`, each with a rationale):

| Input | Construction | Status |
|---|---|---|
| Net written premium | group NWP by book x US-and-Canada share of the segment's NWP (Note 4: 51.8% insurance, 43.7% reinsurance in 2025); 100% attributed to the one entity; no affiliate reinsurance | share disclosed by segment only; the rest assumed |
| Schedule P lines | ten 10-K books mapped to Schedule P lines by judgement | assumed |
| Net reserves | group EBS best estimate by book x GAAP/EBS gross-up x the same US share as premium | assumed |
| Company experience | company-to-industry ratios set to 1.000 (the form's own fallback); expense ratio = group (acquisition + other underwriting expenses) / NWP = 27.8% | assumed |
| A&H | health pages: "Other Health" 12% on premium, 5% on claim reserves | assumed |
| Invested assets | 75% of disclosed admitted assets, with the group's asset mix; letter ratings mapped to the middle notch NAIC designation; 802 issuers | admitted assets disclosed; the rest assumed |
| Reinsurance recoverables | group recoverables net of collateral by rating x US premium share; not rated = "Vulnerable 6 or unrated" | assumed |
| Catastrophe | group 1-in-100 occurrence PML of US zones x US share of reinsurance NWP; hurricane = larger wind zone | assumed |
| R0, asset concentration, other receivables | zero | not disclosed |
| Total adjusted capital | disclosed surplus, held as a share of group available capital | anchored |

## 4. Result and reconciliation

USD millions. `python -c "from pccap.frameworks import naic_rbc; print(naic_rbc.reconcile())"`.

| | 2025 | 2024 |
|---|---|---|
| R0 | 0.0 | 0.0 |
| R1 fixed income | 19.9 | 14.9 |
| R2 equity | 23.3 | 19.4 |
| R3 credit | 20.0 | 10.9 |
| R4 reserves | 406.4 | 346.2 |
| R5 premium | 146.0 | 130.6 |
| Rcat | 72.6 | 58.6 |
| Total before operational risk | 439.4 | 375.6 |
| Operational add-on (3%) | 13.2 | 11.3 |
| **Total RBC after covariance** | **452.6** | **386.8** |
| **ACL (50%)** | **226.3** | **193.4** |
| Total adjusted capital (anchored) | 777.8 | 639.4 |
| **Ratio TAC / ACL** | **344%** | **331%** |
| Action level | None | None |
| Disclosed ACL | 263.4 | 192.0 |
| Disclosed ratio | 295% | 333% |
| **Gap in ACL** | **-37.1 (-14.1%)** | **+1.4 (+0.7%)** |

In both years the reserve RBC exceeds other credit plus half the reinsurance RBC, so half of the
reinsurance RBC (20.0 and 10.9) sits in R4. R4 for 2025 = 377.6 reserve RBC + 20.0 + 8.8 A&H claim
reserves; R5 = 91.7 PR018 + 54.3 health premium; no growth charge (average GWP growth 3.1%).

The assumptions were set before the result was seen and were not changed to move it. The model is
14% below the disclosed 2025 ACL and within 1% of the 2024 ACL. The 2024 agreement should be read as
partly coincidental: the same construction misses 2025 by 37, and the disclosed ACL rose 37% in a
year while the modelled one rose 17%.

Reasons the modelled ACL can differ, roughly in order of likely size:

1. **US share of premium and reserves.** R4 dominates (406 of the 439 before operational risk). It
   rests on splitting reserves by the premium share of each segment. Five points more US share on
   every segment raises the ACL by 22. The split of casualty between other liability (30.4%) and
   reinsurance liability (38.8%) matters little (under 1) because the concentration factor offsets it.
2. **Company experience adjustments.** The filed calculation scales each line's factor by the
   company's own nine-year development and ten-year loss ratios relative to the industry (50%
   weight). This is not public. Company ratios of 1.2 on every line would raise the ACL by 37.
3. **Edition.** 2022 factors are applied to 2024 and 2025 data.
4. **Intragroup reinsurance.** Cessions to Bermuda or Swedish affiliates would lower R4/R5 and add R3
   on alien affiliates; assumed none. A check of the constructed balance sheet does not contradict
   that for 2025 (net reserves plus half of NWP 2,414 against admitted assets less surplus 2,422) but
   leaves no room for the 213.6 funds withheld and other liabilities, so some cession is likely.
5. **Items set to zero.** R0 (affiliated insurers, deferred tax assets, pledged assets; added outside
   the square root, so each unit adds a full unit before the 50%), asset concentration,
   collateralised recoverables, other receivables.
6. **A&H.** 12% "Other Health" on 452 of premium; medical stop loss would be 25-35%.
7. **Catastrophe.** Disclosed group occurrence PMLs net of reinstatement premiums, shared by premium;
   the filing uses the entity's own modelled 1-in-100, possibly on an aggregate basis.
8. **2025 growth.** The disclosed ACL rose from 192.0 to 263.4. US-underwritten NWP rose 28%; the
   excess growth charge uses the US group's gross premium (not disclosed). With the consolidated
   proxy the three-year average is 3.1% and no charge arises; a US group average above 10% would add
   to R4 and R5.

Sensitivities of the 2025 ACL (one assumption changed at a time; none is used as the base):

| Change | ACL | Ratio |
|---|---|---|
| Base | 226.3 | 344% |
| A&H on Schedule P line "Other" instead of the health pages | 234.1 | 332% |
| All A&H as medical stop loss | 238.6 | 326% |
| Not-rated reinsurers as Secure 5 (5.1%) instead of unrated (12%) | 221.9 | 351% |
| 15% of premium and reserves ceded to affiliates (no R3 added) | 195.0 | 399% |
| US share of every segment +5 points (premium and reserves) | 248.6 | 313% |
| Company-to-industry development and loss ratios 1.2 on all lines | 263.5 | 295% |
| 40% instead of 20% of casualty reinsurance on the reinsurance liability line | 226.5 | 343% |
| R0 of 10 (off-balance sheet items, deferred tax assets) | 231.4 | 336% |
| 500 / 1,500 bond issuers | 226.4 / 226.2 | 344% |

The experience-ratio row happens to land on the disclosed ACL. That is not evidence for a ratio of
1.2: several other rows move the result by similar amounts, and they cannot be told apart from
public data.

## 5. Simplifications

- One entity; SiriusPoint Specialty and Oakwood are not modelled separately (their disclosed ACLs
  are 2.2 and 0.4).
- Company experience ratios 1.000; no loss-sensitive discount; no non-tabular discount.
- A&H on the health pages with a single factor; managed care, disability, long-term care, health
  credit risk and premium stabilisation reserves not modelled. The Schedule P adjustment that
  removes A&H from PR017/PR018 is in electronic-only pages and was not read; A&H is removed entirely
  from the 19 lines. The premium concentration factor uses total NWP including A&H (p.40); the loss
  concentration factor uses the 19 lines only.
- Health premium factor applied to written, not earned, premium.
- Bonds at fair value, not statutory carrying value; BSCR class 0 (US and non-US government) at the
  zero factor; one NAIC designation per letter grade.
- No asset concentration charge, no replication transactions, no off-balance sheet collateral.
- Reinsurance: net-of-collateral recoverables only, no offset for payables or funds held, no
  recoverables from affiliates.
- Growth risk on consolidated group GWP; for 2024 only two annual rates are available and are
  averaged (the 40% rule for a missing year is available as an option).
- Catastrophe: US zones of the group PML table; hurricane is the larger of the two wind zones.
- Total adjusted capital is not modelled; it is the disclosed surplus.
- Trend test uses the group GAAP combined ratio (88.3%).

## 6. Parameters that could not be verified

| Item | Why | Where |
|---|---|---|
| Rating to NAIC designation mapping | set by the NAIC Investment Analysis Office manual, not in the RBC instructions | `r1.rating_to_naic_designation` (used by the model) |
| Action level inequalities at the boundaries | in Model Act #312, not in the instructions | `action_levels.boundary_convention` |
| RBC of affiliated insurers in R0 | PR003-PR005 (p.17-22) not transcribed; R0 set to zero | `r0.affiliated_insurers_rule` (null) |
| Perils in Rcat after 2022 | not in this edition | `rcat.later_edition_perils` (null) |

All other leaves (86 of 90) are marked `verified` and cite the page they were read on. The PR017 and
PR018 tables were checked against rendered page images as well as the text layer, and agree with
the newsletter's list of updated factors (p.4).

Not verifiable from public documents at all: every statutory input of SiriusPoint America other
than surplus, ACL, net income, earned surplus, dividend capacity and admitted assets.
