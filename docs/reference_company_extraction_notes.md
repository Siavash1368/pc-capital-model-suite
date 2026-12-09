# Reference company extraction notes — SiriusPoint Ltd.

Companion to `config/reference_company.yaml`. Page references are PDF pages (page index + 1).
All figures USD millions unless stated.

## Sources

| Short name | File (`data/raw/docs/`) | Used for |
|---|---|---|
| Group FCR 2025 | `spnt_group_fcr_2025.pdf` | BMA capital (ECR, MSM, tiers, EBS technical provisions), investment mix, entity-level data; has 2025 and 2024 columns |
| 10-K FY2025 | `spnt_10k_fy2025.pdf` | Premiums, reserves, investments, reinsurance, PMLs, balance sheet, Item 7A; 2024 comparatives |
| 10-K FY2024 | `spnt_10k_fy2024.pdf` | 2024 items not repeated in FY2025: net reserves by line, Item 7A tables, ratings, duration, BSCR estimate |
| SINT solo SFCR 2025 | `sint_solo_sfcr_2025.pdf` | SiriusPoint International (Sweden): QRTs S.02.01, S.05.01, S.17.01, S.23.01, S.25.01, S.28.01 |

## What was found where

- **Regulatory capital** — FCR p.5 (available capital, ECR, ratio for Group, SiriusPoint Bermuda, Alstead), p.48–50 (tiers; capital applied to ECR/MSM), p.52 (MSM), p.45 (EBS technical provisions: best estimate loss, best estimate premium, risk margin), p.51 (GAAP equity to statutory capital reconciliation). Standard BSCR model, no internal model (p.5, p.52). US subsidiaries' statutory surplus and authorized-control-level RBC: 10-K FY2025 p.170.
- **Premiums** — segment table 10-K FY2025 p.71 (2025) and p.72 (2024); GWP and NEP by line 10-K p.7 (same GWP table in FCR p.12); direct/assumed/ceded p.148; NWP by underwriting location p.117.
- **Reserves** — roll-forward 10-K FY2025 p.136; case/IBNR/ULAE p.134; net reserves and recoverables by segment and line p.147 (2025) and 10-K FY2024 p.151 (2024); payout percentages by line p.148; expected payout of gross reserves by time bucket p.81.
- **Investments** — asset mix FCR p.18; bond ratings 10-K FY2025 p.127; structured products investment grade vs non-investment grade (incl. CLO, agency/non-agency) p.68; maturity ladder p.126; duration and average rating p.67; Item 7A rate and FX sensitivities p.87 (2025) and 10-K FY2024 p.90–91 (2024).
- **Reinsurance** — recoverables by rating with collateral and five largest counterparties 10-K FY2025 p.149–150; LPT details p.135; funds withheld payable p.81.
- **Catastrophe** — PML tables at 1 Jan 2026 and 1 Jan 2025, 10-K FY2025 p.11.
- **Balance sheet / income** — 10-K FY2025 p.99, p.100, p.102–103; common shareholders' equity p.65; tax p.155 and p.157.
- **SINT solo** — QRT appendix p.55–64 (SEK thousands); narrative p.4, p.14, p.50–52 (SEK millions).

## Checks on candidate values

All candidate values were confirmed on the cited pages. Clarifications only:

1. **Investment mix percentages** (corporate 39.2%, RMBS 17.2%, ABS 16.5%, US government 14.9%, CMBS 4.1%) are the *available-for-sale* rows as a % of total investments (FCR p.18). Trading debt securities are listed separately (90.3 in total). Including trading, the amounts are: corporate 2,201.9, RMBS 1,008.1, ABS 927.0, US government 839.5, CMBS 263.8 (derived sums, not printed as such).
2. **PMLs** (108/132, 87/110, 71/116, 36/48) are the *net after-tax* column, on a *per occurrence* basis, for the four largest zones. The table also gives gross loss and net after reinsurance and reinstatements (pre-tax); e.g. Southeast US wind 1-in-100: gross 289, net pre-tax 126, net after-tax 108. Percentages are of total capital and of common shareholders' equity at the preceding 31 December.
3. **Recoverables net of collateral by rating** (AA 364.2, A 275.7, not rated 448.7) are year-end 2025; the total net is 1,088.6 and "BBB or lower" is nil net (0.5 gross, 0.5 collateral). 2024: AA 173.2, A 634.9, BBB or lower 7.6, not rated 153.3, total 969.0.
4. **Group ECR ratio** — the filed ratios are 256% (2025) and 228% (2024). The 10-Ks give earlier estimates of 247% (FY2025 10-K p.77) and 223% (FY2024 10-K p.80).

## Not disclosed (must be assumptions)

- Breakdown of the BSCR/ECR by risk module, and any quantitative statement of which risks dominate. The FCR risk section is qualitative only.
- Full economic balance sheet (EBS total assets and liabilities). Only EBS technical provisions and the equity reconciliation are given.
- Net written premium by line of business (only GWP and NEP by line; NWP by segment and by underwriting location).
- Loss ratios / combined ratios by line (segment level only).
- Liability duration (text says asset duration is matched to economic liabilities). Asset duration is 3.2 years (2024: 3.1).
- Book yield.
- Equity price sensitivity (Item 7A covers interest rates and FX only).
- Net exposure by currency (only a 10% sensitivity of net assets for SEK, EUR, GBP, CAD, AUD, net of hedges, plus FX forward notional).
- Aggregate (annual) PMLs, return periods other than 1-in-100 and 1-in-250, and zones beyond the four largest.
- Bond ratings finer than AAA / AA / A / BBB / "Other"; "Other" combines below-BBB and unrated.
- Equities and municipal bonds are not shown as separate asset classes.
- Goodwill: no goodwill line; intangibles are identifiable intangibles only (121.2).
- 2024 effective tax rate is not printed as a percentage (13.2% derived from 30.7 / 233.1; marked `derived`). 2025 is printed: 15.1%.
- SINT: 2024 SCR by module (chart only); reinsurer rating distribution (referred to the annual report); no financial strength rating stated.

## Discrepancies and points to note

- **Ratings**: FCR p.5 says "A (Positive)" from AM Best, Fitch and S&P; the 10-K FY2025 (p.4 and ratings table p.15) says "A-" with Positive outlook. The FCR appears to have dropped the minus sign. Moody's A3 (Stable) agrees. The 10-K FY2024 shows A- with Stable outlook.
- **Capital applied to ECR, 2024**: only 79.0 of the 400.0 Tier 3 is shown as applied to the ECR, giving 2,514.8 eligible (FCR p.49), yet the 228% ratio corresponds to total available capital 2,835.8 / 1,243.7. For 2025 the two bases are almost the same (3,415.8 vs 3,419.3).
- **EBS technical provisions**: the Group and SiriusPoint Bermuda tables on FCR p.45 are identical in both years (3,441.8 and 3,275.1), as are the technical provision and fair value adjustments in the reconciliations on p.51.
- **SiriusPoint Bermuda vs Group, 2024**: Bermuda available capital (3,131.0) exceeds Group (2,835.8).
- **Reserve tables**: the by-line net reserves (3,557.1 in 2025) exclude unallocated LAE (52.9) and other items (70.2); together they give net reserves of 3,680.2. Corporate (run-off) holds 476.8 net and 935.9 of recoverables. Loss development triangles exclude business subject to the 2023 and 2024 LPTs.
- **Line naming**: FY2024 10-K uses "Specialty"; FY2025 uses "Other Specialties".
- **PML zone naming**: FY2024 10-K labels the fourth zone "Europe"; FY2025 labels it "U.K. & Europe". The 1 Jan 2025 figures are the same in both. The FY2024 10-K footnote states net after-tax reflects the 15% Bermuda corporate income tax rate; the FY2025 table has no such footnote.
- **Segment totals**: the consolidated total column includes eliminations (2025: losses -7.2, acquisition costs -109.7), so segments plus Corporate do not add to the total for those lines.
- **Share repurchases**: 2025 cash outflow of 490.8 includes 483.0 paid in February 2025 for the CM Bermuda repurchase recorded in 2024 (a 483.0 liability at year-end 2024). Shares actually repurchased in 2025: 500,000.
- **LPT recoverables**: 667.1 (Pallas, 2021 and 2023 LPTs combined) and 202.4 (Clarendon, 2024 LPT) sit in "not rated" and are 93.8% and 104.1% collateralised. The 2023 LPT alone: recoverable 375.8, funds held payable 369.8.
- **SINT units**: narrative is in SEK millions, QRTs in SEK thousands. S.02.01 shows non-life technical provisions of 13,434,523 and S.17.01 shows 13,434,521 (rounding). SINT's SCR includes a life underwriting risk module (730,890) and a life technical provision (319,465). Holdings in related undertakings (5,587,041) are about half of SINT's investments.

## Verification

- The YAML loads with `yaml.safe_load`; 1,154 leaves (1,143 verified, 1 derived, 10 not disclosed).
- Every verified numeric value was matched programmatically against the text of its cited page.
- 38 values were additionally re-read from the PDFs next to their row labels (capital, premiums, reserves by line, bond ratings, duration, sensitivities, recoverables, PMLs, balance sheet, tax, SINT SCR/MCR/own funds); all agreed.
- Arithmetic cross-checks pass: balance sheet liabilities sum to 10,098.7; by-line net reserves sum to 3,557.1; SINT SCR modules reconcile to 4,237,264; S.17.01 and S.05.01 lines sum to their totals; S.02.01 assets and liabilities sum to their totals.
