# Limitations register

Each item says what is limited, the likely direction of the effect on the model ECR, and where the
choice is recorded.

## Inputs that are assumptions, not disclosures (`config/assumptions.yaml`)

| # | Item | Effect on model ECR | Note |
|---|---|---|---|
| 1 | Split of ten reported books across the 24 BSCR statutory lines | Either direction | Casualty factors (43-56%) are far above health (12.5-15%), so the mapping matters most for casualty and accident and health |
| 2 | Net written premium by line (segment NWP spread by earned premium mix) | Small | |
| 3 | Reserve exposure: disclosed EBS total spread by US GAAP net reserves by line | Small | The EBS total itself is disclosed |
| 4 | No geographic diversification credit | Overstates | The rule's printed expression is also ambiguous (see `bscr_formula_notes.md`) |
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

22. The BMA rules documents from which the factor tables were read are watermarked as drafts with
    a blank making date. The Class 4/3B and group tables agree with each other. Factors should be
    confirmed against the gazetted rules or the BSCR model workbook.
23. One printed factor looks inconsistent in the source (reinsurance credit factor for rating 7 is
    17%, below rating 6 at 20%); it is recorded as printed and is not used in the results.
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
