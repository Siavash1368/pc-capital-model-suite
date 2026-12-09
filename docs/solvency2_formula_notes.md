# Solvency II standard formula (SCR) - calculation notes

Code: `pccap/frameworks/solvency2.py`. Parameters: `config/frameworks/solvency2.yaml`.
Undisclosed inputs: `config/assumptions_solvency2.yaml`. Tests: `tests/test_solvency2.py`.

## 0. Sources

| Short name | Document | Local file | Used for |
|---|---|---|---|
| DR | Commission Delegated Regulation (EU) 2015/35, consolidated version 02015R0035-20241114 (EU Publications Office, English XHTML) | `data/raw/docs/eu_delegated_regulation_2015_35_consolidated_20241114.xhtml` | all sub-module formulas, factor tables, correlation matrices |
| Directive | Directive 2009/138/EC, consolidated version 02009L0138-20250117 (EUR-Lex HTML) | `data/raw/docs/eu_directive_2009_138_ec_consolidated_20250117.html` | SCR structure (Art. 103), BSCR correlation matrix (Annex IV point 1), 99.5 % calibration (Art. 101(3)) |
| SFCR | SiriusPoint International Insurance Corporation, solo SFCR 2025 | `data/raw/docs/sint_solo_sfcr_2025.pdf` | reconciliation inputs and the disclosed S.25.01 |

Both legal texts are recorded in `data/raw/MANIFEST.csv`. The 14 November 2024 consolidation is the
version in force at 31 December 2025; EUR-Lex also lists a consolidation dated 30 January 2027, which is
not yet applicable and was not used.

How the parameters were read: tables (Annex II, IV, XI, XII, XIV, XV, Art. 114, 144, 164, 166, 167, 176,
178, 180, 185, 186, 199) are text in the file and were transcribed from it. Formulas are embedded
images in the EUR-Lex file; the images of every formula used here were extracted from the same file
and read (Art. 114-117, 119-121, 127, 128, 133-135, 144-148, 160, 164, 168, 172, 175, 180, 183, 184, 189,
192, 200-204, 206, Annex III). Parameter status: **82 leaves verified, 2 to_verify** (both are market
data, not regulation text: the EIOPA risk-free curve and the EIOPA symmetric adjustment at the
valuation date, value `null`).

Note on the module correlation matrix: it is in Annex IV of the **Directive**. Annex IV of the DR is
the correlation matrix between non-life segments.

## 1. Structure

```
SCR  = BSCR + SCR_operational + Adj                                  Directive Art. 103
BSCR = sqrt( sum_ij Corr_ij SCR_i SCR_j ),  i,j in {market, default, life, health, non-life}
                                                                     Directive Annex IV point 1
ratio = eligible own funds / SCR
```

|  | Market | Default | Life | Health | Non-life |
|---|---|---|---|---|---|
| Market | 1 | 0.25 | 0.25 | 0.25 | 0.25 |
| Default | 0.25 | 1 | 0.25 | 0.25 | 0.5 |
| Life | 0.25 | 0.25 | 1 | 0.25 | 0 |
| Health | 0.25 | 0.25 | 0.25 | 1 | 0 |
| Non-life | 0.25 | 0.5 | 0 | 0 | 1 |

The intangible asset module (DR Art. 203, 0.8 x intangibles) is zero for both applications. The
adjustment for the loss-absorbing capacity of technical provisions (DR Art. 206) is zero: no future
discretionary benefits.

## 2. Non-life underwriting risk (DR Art. 114-135)

```
SCR_non-life = sqrt( sum CorrNL_ij SCR_i SCR_j ),  i,j in {premium & reserve, catastrophe, lapse}    Art. 114(2)
               CorrNL: premium&reserve / catastrophe 0.25; lapse uncorrelated                          Art. 114(3)
SCR_nl prem res = 3 x sigma_nl x V_nl                                                                Art. 115
V_s      = (V_prem,s + V_res,s) x (0.75 + 0.25 DIV_s)                                                Art. 116(2)
V_prem,s = max[P_s; P_last,s] + FP_existing,s + FP_future,s          (net of reinsurance)            Art. 116(3),(5)
V_res,s  = net best estimate of claims outstanding, not negative                                     Art. 116(6)
sigma_nl = (1 / V_nl) x sqrt( sum_st CorrS_st sigma_s V_s sigma_t V_t )                              Art. 117(1), Annex IV
sigma_s  = sqrt( (s_p V_p)^2 + s_p V_p s_r V_r + (s_r V_r)^2 ) / (V_p + V_r)                          Art. 117(2)
s_p      = gross premium sigma (Annex II) x NP factor (80 % for segments 1, 4, 5; else 100 %)        Art. 117(3)
```

Segment standard deviations (Annex II): motor liability 10 % / 9 %; other motor 8 % / 8 %; MAT 15 % /
11 %; fire and property 8 % / 10 %; general liability 14 % / 11 %; credit and suretyship 19 % / 17.2 %;
legal expenses 8.3 % / 5.5 %; assistance 6.4 % / 22 %; miscellaneous 13 % / 20 %; the three
non-proportional segments 17 % / 20 %.

Catastrophe risk:

```
SCR_nlCAT  = sqrt( (SCR_natCAT + SCR_npproperty)^2 + SCR_mmCAT^2 + SCR_CATother^2 )                  Art. 119(2)
SCR_natCAT = sqrt( sum over perils SCR_i^2 )                                                         Art. 120(2)
L_(peril, regions outside Annex XIII) = f x (0.5 DIV + 0.5) x P_peril
             f = 1.75 windstorm, 1.2 earthquake, 1.1 flood, 0.3 hail; gross premium                  Art. 121(9), 122(6), 123(9), 124(9)
L_npproperty = 2.5 x (0.5 DIV_npproperty + 0.5) x P_property          (line of business 28, gross)    Art. 127(2)
SCR_mmCAT  = sqrt( sum SCR_i^2 ), i in {motor, marine, aviation, fire, liability, credit}            Art. 128(2)
SCR_liability = sqrt( sum Corr_ij L_i L_j ),  L_i = f_i x P_i  (Annex XI: 100 / 160 / 160 / 100 / 210 %)  Art. 133
SCR_credit = sqrt( SCR_default^2 + SCR_recession^2 ),  recession = 100 % of premium, LoB 9 and 21     Art. 134
L_other    = sqrt( (c1 P1 + c2 P2)^2 + (c3 P3)^2 + (c4 P4)^2 + (c5 P5)^2 )  (Annex XII)               Art. 135
```

Lapse risk (Art. 118): loss from the discontinuance of 40 % of the policies for which discontinuance
increases technical provisions.

### What is simplified

* **Catastrophe - approach implemented.** Only the premium-based formulas above are calculated; any
  other component is an input "taken as given". Each premium-based formula gives a gross loss; it is
  multiplied by a net-to-gross factor supplied as an input (the regulation asks for the loss in own
  funds after the actual reinsurance programme). EEA natural catastrophe scenarios (Art. 121-125
  with Annexes V-X, XXII-XXVI) and the motor, marine, aviation and fire scenarios need sums insured by
  zone or by risk and are not calculated. A given natural catastrophe amount is combined with the
  premium-based perils as one more independent term under the square root of Art. 120(2).
* **Lapse.** Proxy: 40 % x sum of negative net best-estimate premium provisions.
* **Volumes.** FP_existing and FP_future are zero; DIV_s = 1.

## 3. Health underwriting risk (DR Art. 144-150, 160)

```
SCR_health = sqrt( sum CorrH_ij SCR_i SCR_j ), i,j in {NSLT, SLT, catastrophe}; NSLT/SLT 0.5, others 0.25   Art. 144
SCR_NSLTh  = sqrt( SCR_(NSLTh,pr)^2 + SCR_(NSLTh,lapse)^2 )                                               Art. 145(2)
SCR_(NSLT,pr) = 3 x sigma_NSLTh x V_NSLTh, same construction as non-life                                  Art. 146-148
```

Annex XIV: medical expense 5 % / 5.7 %; income protection 8.5 % / 14 %; workers' compensation 9.6 % /
11 %; non-proportional health 17 % / 17 %; NP factor 100 % (Art. 148(3)); all correlations 0.5 (Annex XV).
SLT health and health catastrophe (Art. 160: mass accident, accident concentration, pandemic) are
inputs; both are zero in the two applications, which understates the module.

## 4. Market risk (DR Art. 164-188)

```
SCR_market = sqrt( sum Corr_ij SCR_i SCR_j )                                                         Art. 164(2)
```

|  | Interest | Equity | Property | Spread | Concentration | Currency |
|---|---|---|---|---|---|---|
| Interest | 1 | A | A | A | 0 | 0.25 |
| Equity | A | 1 | 0.75 | 0.75 | 0 | 0.25 |
| Property | A | 0.75 | 1 | 0.5 | 0 | 0.25 |
| Spread | A | 0.75 | 0.5 | 1 | 0 | 0.25 |
| Concentration | 0 | 0 | 0 | 0 | 1 | 0 |
| Currency | 0.25 | 0.25 | 0.25 | 0.25 | 0 | 1 |

A = 0 when the interest rate requirement comes from the increase scenario, 0.5 otherwise (Art. 164(3)).

* **Interest rate (Art. 165-167).** Larger of the losses under a relative increase (70 % at 1 year to
  26 % at 20 years, 20 % at 90 years; at least +1 percentage point) and a relative decrease (75 % to
  29 %, 20 % at 90 years; nil for negative rates). *Simplified:* the model does not revalue cash flows
  on the EIOPA curve. It uses value x modified duration x (flat rate x relative shock at that
  duration), for assets and for net best-estimate liabilities.
* **Equity (Art. 168-172).** Type 1: 39 % + SA; type 2: 49 % + SA; strategic participations and
  long-term equity: 22 %; qualifying infrastructure 30 % + 77 % SA; infrastructure corporate 36 % + 92 % SA.
  `SCR_equity = sqrt(E1^2 + 2 x 0.75 x E1 x E2 + E2^2)` with E2 = type 2 + infrastructure (Art. 168(4)).
  `SA = 1/2 x ((CI - AI)/AI - 8 %)`, limited to +/-10 % (Art. 172). The symmetric adjustment is an
  input; zero is used.
* **Property (Art. 174).** 25 %.
* **Spread (Art. 175-180).** `SCR_spread = SCR_bonds + SCR_securitisation + SCR_cd`. Stress by credit
  quality step and duration band, `a + b x (dur - lower bound)`, duration at least 1 year:
  rated bonds Art. 176(3) (up to 5 years: 0.9 / 1.1 / 1.4 / 2.5 / 4.5 / 7.5 % per year for steps 0-5/6);
  unrated bonds Art. 176(4) (3 % per year); EEA central governments 0 % (Art. 180(2)); other central
  governments in domestic currency Art. 180(3) (0 % for steps 0-1); covered bonds Art. 180(1);
  senior and non-senior STS securitisations Art. 178(3)-(4); other rated securitisations
  `min(b x dur; 1)` with b = 12.5 / 13.4 / 16.6 / 19.7 / 82 / 100 / 100 % (Art. 178(8)); unrated other
  securitisations 100 % (Art. 178(9)). Not implemented: unrated STS positions (Art. 178(5)-(6)),
  re-securitisations (Art. 178(7)), credit derivatives (Art. 179), collateralised unrated loans
  (Art. 176(5)), unrated insurers by solvency ratio (Art. 180(4)).
* **Currency (Art. 188).** 25 % up or down per foreign currency, summed over currencies; the model
  takes 25 % of the absolute net position per currency.
* **Concentration (Art. 182-186).** `sqrt(sum Conc_i^2)`, `Conc_i = max(0; E_i - CT_i x Assets) x g_i`,
  thresholds 3 % (steps 0-2) / 1.5 %, factors 12 / 12 / 21 / 27 / 73 / 73 / 73 %. Calculated only if
  single-name exposures are supplied; none are disclosed.
* No look-through of funds or related undertakings (Art. 84).

## 5. Counterparty default risk (DR Art. 189-202)

```
SCR_def   = sqrt( SCR_def,1^2 + 1.5 x SCR_def,1 x SCR_def,2 + SCR_def,2^2 )                           Art. 189(1)
SCR_def,1 = 3 sigma if sigma <= 7 % of total LGD; 5 sigma if <= 20 %; otherwise total LGD            Art. 200
V_inter   = sum_(j,k) PD_k(1-PD_k) PD_j(1-PD_j) / (1.25 (PD_k + PD_j) - PD_k PD_j) x TLGD_j TLGD_k    Art. 201(2)
V_intra   = sum_j 1.5 PD_j (1-PD_j) / (2.5 - PD_j) x sum_(PD_j) LGD_i^2                               Art. 201(3)
LGD_reinsurance = max[ 50 % x (Recoverables + 50 % x RM_re) - F x Collateral; 0 ]                    Art. 192(2)
SCR_def,2 = 90 % x intermediary receivables due > 3 months + 15 % x other type 2 exposures           Art. 202
```

PD by credit quality step 0-6: 0.002 %, 0.01 %, 0.05 %, 0.24 %, 1.2 %, 4.2 %, 4.2 % (Art. 199(2)). The sum
in V_inter runs over all ordered pairs including j = k; with one exposure V_inter + V_intra equals
PD(1-PD)LGD^2 (tested). Simplified: RM_re = 0; single names are an assumption (equal shares).

## 6. Operational risk (DR Art. 204) and deferred taxes (DR Art. 207)

```
SCR_op        = min(0.3 x BSCR; Op) + 0.25 x Exp_ul,   Op = max(Op_premiums; Op_provisions)
Op_premiums   = 0.04 x Earn_life + 0.03 x Earn_non-life + growth terms above 1.2 x prior-year premiums   (gross)
Op_provisions = 0.0045 x max(0; TP_life) + 0.03 x max(0; TP_non-life)        (gross best estimate, no risk margin)
```

Adjustment for deferred taxes: the regulation asks for the change in deferred taxes after a loss of
BSCR + Adj_TP + SCR_op, subject to a recoverability test (Art. 207(2a)). *Simplified:* average tax rate
x (BSCR + SCR_op), limited by a cap supplied as an input.

## 7. What could not be verified or obtained

| Item | Status |
|---|---|
| EIOPA risk-free curve at the valuation date | not downloaded; flat 2-year US Treasury yield from FRED used in the duration approximation |
| EIOPA symmetric adjustment at 31 December 2025 / 2024 | not downloaded; zero used |
| DR Art. 176(3), step 4, more than 20 years: a = 46.6 % | entered as printed in the consolidated text; the parallel government table (Art. 180(3)) prints 46.5 % |
| Original Official Journal texts and corrigenda | not compared with the consolidated version |
| EEA natural catastrophe factors, health catastrophe factors, MCR factors (Annexes V-X, XVI, XIX, XXII-XXVI) | present in the downloaded file, not transcribed (not used) |

## 8. Reconciliation to SiriusPoint International, S.25.01 at 31 December 2025

`pccap.frameworks.solvency2.reconcile_sint()`; SEK thousand. Nothing was calibrated to the disclosure.

| Item | Model | Disclosed | Gap | Gap % | Basis |
|---|---:|---:|---:|---:|---|
| Market risk | 1,765,091 | 2,350,211 | -585,120 | -24.9 | modelled |
| Counterparty default risk | 1,766,778 | 735,644 | +1,031,134 | +140.2 | modelled |
| Life underwriting risk | 730,890 | 730,890 | 0 | 0.0 | input (disclosed) |
| Health underwriting risk | 229,309 | 336,985 | -107,676 | -32.0 | modelled |
| Non-life underwriting risk | 2,454,946 | 2,057,550 | +397,396 | +19.3 | modelled |
| Diversification | -2,183,271 | -2,026,467 | -156,804 | -7.7 | modelled |
| Basic SCR | 4,763,743 | 4,184,813 | +578,930 | +13.8 | modelled |
| Operational risk | 393,557 | 393,557 | 0 | 0.0 | modelled |
| LAC of deferred taxes | -341,106 | -341,106 | 0 | 0.0 | average tax rate, capped at the disclosed amount |
| SCR | 4,816,194 | 4,237,264 | +578,930 | +13.7 | modelled |
| Ratio (own funds 9,766,110) | 202.8 % | 230 % | -27.2 pts | | |

Model sub-modules: market = interest 98,277, equity 1,294,518, spread 128,653, currency 763,500,
concentration 0; counterparty = type 1 183,115, type 2 1,625,285; health = premium and reserve
229,145, lapse 8,666; non-life = premium and reserve 1,385,364, catastrophe 1,677,835 (natural
1,305,771, non-proportional property 188,740, man-made 762,431, other 16,361), lapse 360,817.

### Reasons for each gap

The SFCR gives the six module totals only. No sub-module amounts, currency positions, reinsurer
ratings, single-name exposures or catastrophe inputs are public, so the gaps below cannot be
decomposed further; each line lists what is known to differ.

* **Operational risk: reproduced.** 0.03 x gross non-life best estimate 13,083,920 + 0.0045 x life best
  estimate 231,008 = 393,557, equal to the disclosure. This is the one module whose inputs are fully
  disclosed.
* **Market risk (-25 %).** (i) Net currency positions are not disclosed; the model charges only the
  Lloyd's corporate member participation (3,054,000 at 25 %) and assumes the USD position is closed by
  the USD 600m hedge. Without any currency charge the module is 1,397,069. (ii) Holdings in related
  undertakings (5,587,041, 52 % of investments) are assumed strategic (22 %); at 49 % the module would be
  3,188,050 and the SCR 5,834,163. (iii) Market risk concentration is not modelled; treating the
  corporate member as an unrated single name would give a market module of 2,752,505. The disclosed
  2,350,211 lies inside the range spanned by these unknowns. (iv) No look-through of S.I. Holdings
  (USD bonds) or of fund units; flat-rate duration approximation; symmetric adjustment set to zero.
* **Counterparty default risk (+140 %).** Type 2 is 15 % of insurance and intermediary receivables
  4,253,564, deposits to cedants 801,572 and non-insurance receivables 5,780,096. The last item alone
  adds 867,014; its composition (probably intra-group balances) and any set-off against payables
  (reinsurance payables 6,544,283, other payables 2,243,960) are not disclosed. Without it the module
  is 903,759 (+23 %) and the SCR 4,186,925. The type 1 result rests on assumed counterparties (ten
  A-rated reinsurers, four A-rated banks) and RM_re = 0.
* **Health (-32 %).** Health catastrophe risk (mass accident, accident concentration, pandemic) is
  not modelled; P_s is approximated by 2025 written premium.
* **Non-life (+19 %).** The premium-based natural catastrophe charge for business outside the EEA
  (1,305,771) uses DIV = 1, assumes every property contract covers all four perils, and scales the
  gross loss by the net / gross premium ratio of the line (0.34), which ignores excess-of-loss
  protection; without it the module is 1,791,869 (-13 %). In the other direction, EEA natural
  catastrophe scenarios, marine, aviation, fire and the two largest credit exposures are missing.
  Volume measures use 2025 written and earned premium in place of the undertaking's forecast; the
  SFCR also mentions an "improved Reserve LoB allocation" that reduced reserve risk in 2025, which
  cannot be seen in S.17.01.
* **Diversification.** Follows from the module amounts.
* **LAC of deferred taxes.** Uncapped, 20.6 % x (BSCR + operational) would be -1,062,404. The
  undertaking recognised -341,106, justified by probable future taxable profit (S.25.01 R0660). The
  recoverability test cannot be reproduced; the disclosed amount is used as the cap.
* Not charged: property risk on the 12,581 of property, plant and equipment for own use (immovable
  share not disclosed) and any stress on the pension surplus.

## 9. Reference group through a Solvency II lens

`pccap.frameworks.solvency2.compute(inp)` applies the same formula to the group inputs (USD millions).
It is hypothetical: the group is supervised in Bermuda. Available capital is the disclosed Bermuda
statutory economic capital; Solvency II own-funds valuation, tiering and risk margin differences are
not modelled.

| | YE2025 | YE2024 |
|---|---:|---:|
| Market | 1,330.3 | 1,394.8 |
| Counterparty default | 387.9 | 353.6 |
| Health | 187.8 | 149.4 |
| Non-life | 1,798.6 | 1,672.8 |
| BSCR | 2,739.3 | 2,650.8 |
| Operational | 156.9 | 140.3 |
| LAC of deferred taxes | 0.0 | 0.0 |
| SCR | 2,896.2 | 2,791.0 |
| Available capital | 3,419.3 | 2,835.8 |
| Ratio | 118 % | 102 % |
| SCR with structured securities treated as corporate bonds | 2,391.2 | 2,215.1 |
| Ratio on that basis | 143 % | 128 % |

Main choices (all in `config/assumptions_solvency2.yaml`, section `group`):

* Books are mapped to Annex II / XIV segments; volumes are net written premium and the Bermuda
  best-estimate loss provision.
* Structured securities (RMBS, CMBS, ABS, including US agency paper) are treated as non-STS
  securitisations under Art. 178(8): 13.4 % per year of duration at step 1. This produces about
  1,000 of the 1,130 spread charge in 2025 and is the largest single driver of the result.
* Natural catastrophe and non-proportional property are replaced by the net aggregate 1-in-200 annual
  loss of the synthetic event set (`bscr.cat_metrics`, 324.0 in 2025); man-made risk comes from the
  liability and credit premium formulas applied to net premium (no reinsurance relief, no sum-insured
  scenarios).
* Currency: 25 % of an assumed open position equal to 30 % of available capital. Concentration, lapse,
  health catastrophe: zero. No deferred tax adjustment (net deferred tax asset).
* The function reads `premium_by_book`, `reserve_by_book`, `bonds`, `equities`, `reinsurance_net`,
  `cash`, receivables, durations and `available_capital`, so stresses and actions that change these
  flow through (tested).
