# Methodology

Amounts are USD millions unless stated. Schedule P amounts are USD thousands.

## 1. Reserve risk (`pccap/engines/reserve.py`)

**Data.** Cumulative paid loss triangles, net of reinsurance, 10 accident years by 10 development
lags, from the CAS Schedule P database (two releases, six lines). The upper triangle is used for
fitting; the lower triangle only for back-testing.

**Chain-ladder.** Volume-weighted age-to-age factors
`f_j = sum_i C(i,j+1) / sum_i C(i,j)`; ultimate = latest diagonal x remaining factors. No tail.

**Mack (1993).** Variance parameters
`sigma_j^2 = 1/(n-j-2) x sum_i C(i,j) x (C(i,j+1)/C(i,j) - f_j)^2`, with Mack's extrapolation for
the last period. Mean squared error of each accident-year reserve and of the total, including the
covariance term between accident years from shared factor estimates.

**ODP bootstrap (England and Verrall).** Pearson residuals of incremental payments against the
chain-ladder fit, degrees-of-freedom adjusted and re-centred; 10,000 pseudo-triangles; refit;
gamma process noise with mean m and variance phi x m on each future incremental payment. Seeded.

**One-year view (Merz and Wuthrich 2008).** Prediction error of next year's claims development
result, split into process and parameter terms. The process term is checked against a simulation
of next year's diagonal with re-reserving.

**Back-test.** For each company, Mack is fitted on the upper triangle and the predicted reserve is
compared with the actual paid run-off to lag 10. Reported: share of companies whose outcome falls
inside the lognormal 95% interval implied by the Mack standard error, and the aggregate error.

**Validation.** Mack's published example (Taylor and Ashe triangle): reserve 18,680,856, standard
error 2,447,095, accident-year standard errors. Agreement with the `chainladder` package.

**Limitations.** No tail; paid data only; chain-ladder assumptions (independent accident years,
stable development) are known to fail in practice, which the back-test shows.

## 2. Premium risk (`pccap/engines/premium.py`)

Loss ratio = net incurred loss at lag 10 / net earned premium, by company and accident year.
Volatility is measured at industry level (20 accident years) and as the median of company-level
standard deviations. A lognormal with that mean and standard deviation gives an implied 99.5%
excess over the mean. Shown for comparison with framework factors; not an input to the BSCR.

## 3. Catastrophe (`pccap/engines/cat.py`)

For each disclosed zone, annual events are Poisson with an assumed rate and severities are
lognormal. The largest event in a year has distribution `exp(-rate x (1 - F(x)))`, so the two
disclosed occurrence losses give two equations, `F(q_p) = 1 + ln(p)/rate`, which fix the lognormal
parameters in closed form. 200,000 years are simulated per zone, independently. Outputs: average
annual loss, occurrence and aggregate exceedance losses, and TVaR. Net losses use the 10-K column
"net after reinsurance and reinstatements" (before tax); gross losses use the gross column.

Year-end 2025, net, including the 20% load for other zones: average annual loss 61.9; aggregate
1-in-100 281.0; aggregate 1-in-250 338.7; 99% TVaR 357.0.

## 4. BSCR (`pccap/frameworks/bscr.py`)

Formulas and page references are in `bscr_formula_notes.md`; parameters in
`config/frameworks/bscr.yaml`.

```
premium_i   = factor_i x net written premium_i        (property catastrophe line: factor 0)
C_premium   = sqrt(c' R_prem c) - avgpremcap x AAL_non-cat-lines / 40%
C_reserve   = sqrt(c' R_res c),  c_i = factor_i x best-estimate net loss provision_i
C_natcat    = Net PML - (property cat premium + AAL_non-cat-lines / 40%) + 10% x (Gross PML - Net PML - 98% x collateral)
              PML = 99% TVaR of the annual aggregate loss
C_P&C       = sqrt over (premium, reserve, catastrophe), correlations 0.25 / 0.125 / 0
C_fixed     = sum of factor(class, rating) x market value; cash with a counterparty diversification credit
C_equity    = shock(class) x market value, aggregated over equity types
C_interest  = bonds x max(1, |asset duration - liability duration|) x 2%          (option 1)
C_currency  = 25% x proxy BSCR on non-USD liabilities (assets assumed matched)
C_market    = sqrt over the five market charges
C_credit    = 5% x receivables + sum of factor(rating) x reinsurance balances net of collateral
              x (1 - 40% x (1 - largest reinsurer share))
Basic BSCR  = sqrt over (market, credit, P&C), correlations 0.25 / 0.125 / 0.50
BSCR        = Basic BSCR x (1 + operational %)
ECR         = max(MSM, BSCR);   ratio = available statutory economic capital / ECR
```

Available capital and the MSM are taken as disclosed. Target capital level = 120% of ECR.

## 5. Reconciliation (`pccap/analysis/reconcile.py`)

Model ECR and ratio against the Group FCR figures for 2025 and 2024. The difference is carried as a
single unexplained amount; it is not allocated to causes and no parameter is adjusted to reduce it.

## 6. Attribution (`pccap/analysis/attribution.py`)

Inputs are grouped into seven drivers (premium, reserves, catastrophe exposure, investments,
reinsurance and receivables, other, available capital). The sequential version switches drivers
from opening to closing values in a fixed order. The Shapley version averages each driver's
contribution over all orders (128 model runs), so it does not depend on the order and still sums
to the total change.

## 7. Stress tests (`pccap/analysis/stress.py`)

Each stress changes exposures and available capital (loss after tax) and reruns the BSCR.

| Stress | Mechanics |
|---|---|
| 1-in-250 catastrophe | Annual aggregate net loss at the return period; unpaid loss added to property catastrophe reserves |
| Reserve deterioration | Reserves up by the percentage in every book |
| Spreads | Loss = asset duration x shock on all non-government bonds |
| Equities | Fall in equity and fund holdings |
| Rates | Bond loss = duration x shift, offset by the fall in discounted reserves |
| Reinsurer downgrade | Reinsurers at BSCR rating 3 and worse move down two classes |
| Combined | Catastrophe, then spreads, then reserves |

## 8. Capital actions (`pccap/analysis/actions.py`)

- **Quota share:** next year's net premium of the book falls by the ceded share; the recoverable
  expected to build in year one adds credit risk; past reserves are unchanged.
- **Loss portfolio transfer:** the book's reserves are ceded; the uncollateralised recoverable adds
  credit risk; the price above the reserves ceded reduces available capital after tax.
- **Dividend or buyback:** available capital falls; required capital is unchanged.
- **Acquisition:** exposures are added; price less net assets acquired is deducted.

"Capital released at the base ratio" = available capital after the action less base ratio x ECR
after the action.

## 9. Projection (`pccap/analysis/projection.py`)

Premium grows at the plan rate; reserves at 60% of it; earnings = underwriting result + investment
income - interest, after tax; 30% is paid out; investments grow with retained earnings. The BSCR is
recomputed each year.
