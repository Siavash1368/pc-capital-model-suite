# S&P insurer risk-based capital adequacy (2023 criteria) - notes on the public-data proxy

Code: `pccap/frameworks/sp.py`. Parameters: `config/frameworks/sp_capital.yaml`. Assumptions:
`config/assumptions_sp.yaml`. Tests: `tests/test_sp.py`. Amounts are USD millions, before tax.

**This is not S&P's capital model.** No charge, correlation, capital definition or threshold in it
was taken from S&P's text. It is a proxy assembled from data already in this repository, laid out
in the general shape the criteria are understood to have (a capital requirement at several
confidence levels compared with one measure of available capital). Its results say nothing
reliable about S&P's own assessment of the reference company.

## 1. Source access

Criteria: "Insurer Risk-Based Capital Adequacy - Methodology And Assumptions", S&P Global Ratings,
15 November 2023,
<https://www.spglobal.com/ratings/en/research/articles/231115-criteria-insurance-general-insurer-risk-based-capital-adequacy-methodology-and-assumptions-12862217>.

One ordinary request for that page was made on 2026-12-09. The server answered **HTTP 403
Forbidden**. No second attempt, altered request, mirror, cached copy or sign-in was used, and no
other S&P page was requested. The criteria text was therefore not read.

## 2. What is verified from S&P's own text

Nothing. `sp_capital.yaml` has 27 parameter leaves: 0 `verified`, 18 `approximated`, 9 `to_verify`.

## 3. What is unconfirmed (`to_verify`)

| Item | Value held | Why unconfirmed |
|---|---|---|
| Confidence levels | 99.5%, 99.8%, 99.95%, 99.99% | Given in the specification for this module; not read in the criteria. How the levels relate to rating categories is not recorded at all. |
| Premium risk charges | none | Table not available |
| Reserve risk charges | none | Table not available |
| Natural catastrophe charge | none | Not available |
| Bond credit charges | none | Table not available |
| Equity charges | none | Table not available |
| Reinsurer counterparty charges | none | Table not available |
| Diversification and correlations | none | Not available |
| Definition of total adjusted capital | none | Not available |

The eight "none" rows are null placeholders in the parameter file so that the gap is visible in the
parameter audit.

## 4. What is approximated, and how

For each confidence level `q` with normal quantile `z = Phi^-1(q)`:

```
reserve_g     = reserve_g x (exp(sigma_g z - sigma_g^2 / 2) - 1),   sigma_g^2 = ln(1 + CoV_g^2)
premium_g     = NWP_g x mean loss ratio_g x (exp(s_g z - s_g^2 / 2) - 1),   s_g^2 = ln(1 + (sd_g / mean_g)^2)
C_reserve     = sqrt(c' R c) over line groups, R = 0.5 off the diagonal;  C_premium likewise
C_catastrophe = max(annual aggregate net loss at return period 1/(1-q) - average annual loss, 0)
scale(q)      = z / (phi(z_0.99) / 0.01)                 = 0.966, 1.080, 1.235, 1.395
C_bond        = sum of market value x min(BMA factor(class, rating) x scale, 100%)      (cash included)
C_equity      = sum of market value x min(BMA shock(class) x scale, 100%)
C_reinsurer   = sum of recoverable net of collateral x min(BMA factor(rating) x scale, 100%)
C_market      = sqrt over (bond, equity), correlation 0.5
C_P&C         = sqrt over (premium, reserve, catastrophe), correlations 0.25 / 0.125 / 0
requirement   = sqrt over (market, reinsurer, P&C), correlations 0.25 / 0.125 / 0.50
```

| Component | Proxy | Source in this repository |
|---|---|---|
| Reserve risk | Lognormal; Mack ultimate CoV of the Schedule P industry triangle by line (default). Alternatives: Merz-Wuthrich one-year CoV; median single-company CoV | `data/processed/reserve_risk_params.csv` |
| Premium risk | Lognormal loss ratio; mean and standard deviation of the Schedule P industry accident-year loss ratio by line (default); alternative: median company standard deviation | `data/processed/premium_risk_params.csv` |
| Catastrophe | Synthetic event set fitted to the disclosed 1-in-100 and 1-in-250 net PMLs, with the 20% load for undisclosed zones; aggregate exceedance loss at 1-in-200, 500, 2,000 and 10,000 | `pccap/engines/cat.py`, `bscr.cat_metrics` |
| Bond credit, equity, reinsurer credit | BMA BSCR factors (Tables 1A, 2B, 8A) rescaled from the BSCR's stated 99% TVaR calibration to each level by a ratio of normal quantiles | `config/frameworks/bscr.yaml` (verified there as BMA values) |
| Diversification | BMA BSCR correlation matrices (Tables A, B, C) | `config/frameworks/bscr.yaml` |

The BMA values are verified as BMA values. As stand-ins for S&P's charges they are approximations
and carry the status `approximated`. The normal-quantile rescaling is crude: default and equity
losses are not normal, and nothing published by the BMA says its factors scale this way.

**Line groups.** The volatility study covers six US Schedule P lines. The ten books are mapped to
them by judgement (`line_group_mapping`): accident and health to private passenger auto; property
books to commercial auto; casualty books to other liability and medical malpractice; specialty and
run-off to other liability. Property catastrophe premium carries no premium charge. Workers'
compensation and products liability are not used. There is no public calibration here for
property, specialty, accident and health or reinsurance business; the borrowed lines are a
placeholder, not evidence.

**Volatility basis.** Industry-level volatility is the default because the reference company's
reserves per line group (about 350 to 2,200) are of the same order as the whole filtered Schedule P
sample per line and far above the median single company. It is a floor: the repository's back-test
shows industry Mack intervals are too narrow. The median-company basis is an upper bound that
describes very small insurers; it produces reserve charges larger than the reserves and is shown
only to make the sensitivity plain.

**Total adjusted capital (TAC).**

```
TAC = US GAAP total shareholders' equity - intangible assets
      + (inp.available_capital - disclosed available statutory capital)
```

Equity includes the Series B preference shares (200.0) and noncontrolling interests. Intangible
assets are deducted in full; the company reports no goodwill. The last term is zero for the base
case. It exists so that stress tests and capital actions, which change `inp.available_capital`,
move TAC by the same amount.

S&P adjustments not made, because the definition was not read or the figures are not disclosed:
treatment of hybrid capital and of the preference shares, any credit for subordinated debt (292.6
at year-end 2025), reserve discounting or reserve surplus/deficiency, deferred acquisition costs,
deferred tax assets (net 194.7), unrealised gains and losses not already in equity, value of
in-force, catastrophe or equalisation reserves, pension items, and any haircut to noncontrolling
interests.

## 5. Conventions

- `CapitalResult.available` = TAC; `required` = requirement at 99.99%; `ratio` = TAC / requirement
  at 99.99%. A ratio below 1 means only that the highest level is not met.
- `by_module` = stand-alone charges at 99.99% before diversification.
- `detail["requirement"]`, `["surplus"]`, `["by_module_by_level"]` are keyed by level in percent.
  `detail["highest_level_met"]` is the highest level with TAC >= requirement (equality counts),
  or `None`.
- All charges are before tax. Negative premium or reserves in a book are floored at zero.

## 6. Not modelled

Interest rate, currency, real estate and concentration risk; premium and other receivables;
operational risk; life and health-specific charges; risk in unpaid catastrophe recoverables;
size or single-name adjustments to credit charges; tax effects; any management or rating-agency
adjustment. Equity classes are summed without diversification. The catastrophe figures at 1-in-2,000
and 1-in-10,000 extrapolate a two-point fit far beyond the disclosed 1-in-250 point and rest on 100
and 20 simulated exceedances; the 2024 curve has the heavier tail (1-in-10,000 aggregate 1,140
against 783 for 2025) although its 1-in-100 loss is lower, which is an artefact of the fit.

## 7. Results (default assumptions)

TAC: year-end 2025 = 2,470.9 - 121.2 = **2,349.7**; year-end 2024 = 1,938.8 - 140.8 = **1,798.0**.

Year-end 2025:

| Level | Reserve | Premium | Catastrophe | Bond credit | Equity | Reinsurer | Undiversified | Requirement | Surplus |
|---|---|---|---|---|---|---|---|---|---|
| 99.5% | 537.7 | 629.5 | 262.1 | 75.3 | 112.3 | 45.0 | 1,661.9 | 1,039.9 | 1,309.8 |
| 99.8% | 608.3 | 723.8 | 330.3 | 84.1 | 125.5 | 50.2 | 1,922.2 | 1,196.7 | 1,153.0 |
| 99.95% | 707.2 | 859.8 | 460.2 | 96.1 | 143.5 | 57.4 | 2,324.4 | 1,434.1 | 915.6 |
| 99.99% | 813.1 | 1,011.0 | 721.4 | 108.7 | 162.2 | 64.9 | 2,881.3 | 1,752.7 | 597.0 |

Highest level met: 99.99%. TAC / requirement at 99.99% = 1.34.

Year-end 2024:

| Level | Reserve | Premium | Catastrophe | Bond credit | Equity | Reinsurer | Undiversified | Requirement | Surplus |
|---|---|---|---|---|---|---|---|---|---|
| 99.5% | 484.0 | 532.8 | 266.2 | 69.1 | 112.3 | 34.9 | 1,499.2 | 920.4 | 877.6 |
| 99.8% | 547.5 | 612.8 | 385.3 | 77.2 | 125.5 | 39.0 | 1,787.2 | 1,082.7 | 715.3 |
| 99.95% | 636.4 | 728.3 | 629.0 | 88.3 | 143.4 | 44.5 | 2,270.0 | 1,359.5 | 438.5 |
| 99.99% | 731.5 | 856.8 | 1,102.4 | 99.7 | 162.1 | 50.3 | 3,003.0 | 1,811.7 | -13.7 |

Highest level met: 99.95%. TAC / requirement at 99.99% = 0.99.

Sensitivity of the requirement to two assumptions (year-end 2025 / year-end 2024):

| Level | Default | One-year reserve view | Median-company volatility |
|---|---|---|---|
| 99.5% | 1,039.9 / 920.4 | 953.2 / 841.5 | 5,741.9 / 5,263.9 |
| 99.8% | 1,196.7 / 1,082.7 | 1,099.3 / 996.3 | 7,024.1 / 6,449.6 |
| 99.95% | 1,434.1 / 1,359.5 | 1,322.9 / 1,266.0 | 9,088.4 / 8,364.6 |
| 99.99% | 1,752.7 / 1,811.7 | 1,631.3 / 1,718.9 | 11,702.0 / 10,805.2 |

The spread between the default and the median-company column is a factor of five to six. The
"highest level met" result therefore depends almost entirely on the volatility basis, which is a
judgement of this repository and not an S&P input. On the median-company basis no level is met in
either year. The proxy should be read as a structure waiting for S&P's actual charges, not as an
estimate of S&P capital adequacy.

## 8. To make this an S&P calculation

Obtain the criteria article through a route the user is entitled to, then replace: the confidence
levels and their rating mapping; the premium and reserve charge tables and S&P's lines of
business (and remap the books); the catastrophe basis; the bond, equity and counterparty charge
tables; the diversification method; and the TAC definition with its adjustments and limits. Each
replaced leaf should cite the paragraph or table and only then be marked `verified`.
