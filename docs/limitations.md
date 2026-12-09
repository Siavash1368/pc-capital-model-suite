# Limitations register

Each item says what is limited, the likely direction of the effect on the model ECR, and where the
choice is recorded.

## Inputs that are assumptions, not disclosures (`config/assumptions.yaml`)

| # | Item | Effect on model ECR | Note |
|---|---|---|---|
| 1 | Split of ten reported books across the 24 BSCR statutory lines | Either direction | Casualty factors (43-56%) are far above health (12.5-15%), so the mapping matters most for casualty and accident and health |
| 2 | Net written premium by line (segment NWP spread by earned premium mix) | Small | |
| 3 | Reserve exposure: disclosed EBS total spread by US GAAP net reserves by line | Small | The EBS total itself is disclosed |
| 4 | No geographic diversification credit | Overstates | Zone split not disclosed; with the three disclosed regions as zones the credit would lower the ECR by about 178 (see `validation.md`) |
| 5 | No multi-year premium exposure | Understates slightly | |
| 6 | Rating of bonds by asset class (only totals by rating and by class are disclosed) | Small | |
| 7 | Liability duration set equal to asset duration; interest rate option 1 | Unknown | The shock-based option needs BMA-prescribed vectors that are not published in the rules |
| 8 | Currency: 30% of liabilities non-USD and matched; EBS liabilities assumed | Unknown | Only the proxy-BSCR term of the currency charge is produced |
| 9 | Not-rated reinsurers treated as BSCR rating 4 | Understates if they do not qualify | Rating 8 would add materially to the credit charge |
| 10 | Receivables split between due and deferred; accrued investment income left out | Small | |
| 11 | Operational risk charge of 5% | Either direction | The grid runs from 1% to 20% on a confidential score |
| 12 | Loss-absorbing capacity of deferred taxes set to zero | Overstates if a credit is taken | |

## Catastrophe

13. The event set is synthetic: Poisson frequency (assumed rate) and lognormal severity through two
    disclosed occurrence points per zone. It is not a vendor model.
14. Only the four largest zones are disclosed. A 20% load stands in for all other zones and perils.
15. Zones are independent in the base run.
16. The share of expected catastrophe loss outside the property catastrophe line (35%) and
    collateral for catastrophe recoverables (zero) are assumptions.
17. Man-made catastrophe (terrorism, aviation, marine, credit and surety accumulations) is not
    modelled. Understates.

## Not modelled

18. Concentration risk (the ten largest counterparties are not disclosed). Understates.
19. The reinsurance credit charge uses current exposure only; the alternative charge on ceded
    premium risk is not computed.
20. Capital add-ons, regulatory capital of non-insurance entities, and eligible capital tiering
    limits. Available capital is taken as disclosed.
21. Entity-level constraints (Swedish safety reserve, US statutory dividend limits) and fungibility.

## Sources

22. The BSCR factor tables were first read from BMA documents watermarked as drafts and then
    compared with the rules as made (BR 17/2024 and BR 20/2024); every table compared is identical.
    Table 1B, Table 4A and the text formulas were not re-read in the made version, and amendment
    rules made after March 2024 were not searched for. See `bscr_source_verification.md`.
23. One printed factor looks inconsistent (reinsurance credit factor for rating 7 is 17%, below
    rating 6 at 20%); the made rules print the same value, it is recorded as printed, and it is not
    used in the results.
24. The 10-K's own estimate of the BSCR ratio (247% for 2025) differs from the ratio filed in the
    FCR (256%). The FCR figure is the reconciliation target.

## Reserve and premium study

25. Schedule P covers US primary lines, accident years 1988-2007. Property, accident and health,
    specialty and reinsurance business are not in the data.
26. Ten development lags and no tail factor: "ultimate" means lag 10.
27. Single entities only; many are small. Products liability (7 companies) and medical malpractice
    (18) are thin.
28. Workers' compensation accident year 2001 (1998-2007 release) has a faulty premium field and is
    excluded from loss-ratio statistics.
29. The volatility parameters from this study are shown for comparison with the BSCR factors. They
    do not feed the BSCR calculation, which uses the prescribed factors.

## Stresses, actions and projection

30. Stress sizes and transaction terms are illustrative. The loss portfolio transfer example uses
    assumed pricing and collateral, not the terms of any real transaction.
31. Stresses are instantaneous and apply the tax rate to losses with no limit on tax recoverability.
32. The projection is a simple plan model (growth, combined ratio, yield, payout). It does not
    project the balance sheet line by line.

## Frameworks added after the BSCR

33. **Scope differs by framework.** BSCR, BCAR and the S&P proxy are group views. The Solvency II
    group result is a hypothetical lens: the group is not subject to Solvency II. The US RBC result
    is for a US entity built from assumptions. Ratios across frameworks are not like for like.
34. **Solvency II.** Interest rate risk uses a duration approximation on a flat rate, not the EIOPA
    curve; the symmetric equity adjustment is zero; catastrophe sub-modules that need sums insured
    are not calculated; health catastrophe is not modelled; the life module of the Swedish entity
    and its LAC DT are taken as disclosed. In the group view, treating all structured securities
    (including US agency paper) as non-STS securitisations adds about 1,000 to the spread charge;
    treated as corporate bonds the group SCR is 2,391 instead of 2,896.
35. **US RBC.** The US entity's statutory inputs are not public. It is assumed to retain all
    business underwritten in the United States and Canada with no affiliate reinsurance; company
    experience adjustments are neutral; R0, asset concentration and other receivables are zero;
    2022 factors are applied to 2024 and 2025 data; total adjusted capital is anchored to the
    disclosed surplus.
36. **BCAR.** Published baseline factors with all company-specific adjustments neutral; US
    Schedule P line factors applied to a global book mapped by judgement; business risk (B7) zero;
    not-rated recoverables charged as "bbb"; loss reserve equity rests on approximated discount
    factors and is the largest adjustment to available capital. AM Best's score is not public.
37. **S&P proxy.** No S&P parameter verified. Confidence levels, charges, diversification and the
    definition of total adjusted capital are stand-ins. The result changes by a factor of five to
    six with the volatility basis. The two highest confidence levels extrapolate the catastrophe
    curve far beyond the disclosed 1-in-250 point.
38. **Binding constraint.** The comparison uses relative headroom over thresholds chosen in
    `config/scenarios.yaml`. The S&P threshold level is illustrative. A company's real binding
    constraint also depends on rating-agency judgement and entity-level restrictions not modelled.

## Economic capital model

39. Volatilities for lines outside Schedule P, operational risk, default probabilities, loss given
    default and the number of counterparties are judgement.
40. Spread volatility is backed out of the BMA shock table, not estimated from history.
41. The correlation matrix is a benchmark taken from the BSCR, adjusted (largest change 0.039) to
    be valid. A Gaussian copula has no tail dependence; the Student-t sensitivity raises the 99%
    TVaR by 16%.
42. One-year horizon, no management actions, no tax, no new-business profit offset.
43. Return on allocated capital uses disclosed underwriting income by segment; investment income is
    not allocated.

## Reporting

44. The Excel VBA module was not executed in the build environment (see `docs/excel_notes.md`).
45. No native Power BI report file is provided unless stated in `powerbi/README.md`; the star
    schema and DAX measures are provided for building one.
