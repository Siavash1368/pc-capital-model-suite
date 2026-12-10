# Capital briefing: what the model says about the reference company's capital position

One page, written the way a capital team would brief management. Amounts are USD millions.
**Disclosed** means taken from SiriusPoint Ltd.'s public documents (source in brackets).
**Model** means this project's public-data approximation, which is not the company's model and does
not match its filings exactly (the model's Bermuda requirement is 10% above the disclosed one; see
section 5). Nothing here uses non-public information.

## 1. Bottom line

1. **The group ratio rose from 228% to 256% in 2025 because capital grew almost three times as fast
   as the requirement.** Available capital rose 21%, the requirement 7%.
2. **The constraint that matters is the rating-agency one, not the regulatory one.** In the model the
   group holds about 1,650 above the Bermuda target capital level but only about 655 above the
   level AM Best's "strongest" assessment needs.
3. **A severe combined year would cost the "strongest" assessment long before it troubled the
   regulator.** Capital actions should be tested against the BCAR measure first.
4. **The run-off loss portfolio transfer is the most efficient action available**, and on the
   rating-agency measure it roughly pays for one 200 return of capital.

## 2. Why the ratio rose from 228% to 256%

![Disclosed ratio walk and the model's split of the requirement](../reports/briefing/ratio_bridge.png)

| Disclosed (Group Financial Condition Report 2025, p.5) | YE2024 | YE2025 | Change |
|---|---|---|---|
| Available statutory economic capital and surplus | 2,835.8 | 3,419.3 | +583.5 (+21%) |
| Enhanced capital requirement (ECR) | 1,243.7 | 1,336.6 | +92.9 (+7%) |
| ECR ratio | 228% | 256% | +28 points |

- **Available capital added about 45 points.** Almost all of the increase is Tier 1 capital
  (1,508.6 to 2,049.1, Group FCR p.48), in a year with 443.6 of net income to common shareholders
  (Form 10-K FY2025, p.100). AM Best describes the same thing: capital grown "organically through
  full earnings retention" (release of 16 April 2026).
- **A higher requirement took back about 17 points.** The company does not disclose the requirement
  by risk, so this is where the model is useful: it attributes the growth almost entirely to
  **more reserves (+68) and more premium (+67)**, with a small offset from lower catastrophe
  exposure (-8). The business grew; its risk profile did not get worse.
- **Caveat.** The model's requirement grew by 139 against the disclosed 93, so it overstates the
  drag from growth. The direction and ranking of the drivers are the finding, not the exact points.

## 3. What happened after year-end, and what the run-off transfer is worth

The company's third-quarter 2026 release gives an estimated BSCR ratio of **232%** at 30 September
2026. (The model's year-end 2025 ratio is also 232%. That is a coincidence: different dates, and
the model sits below the disclosed 256% at year-end.)

Disclosed movements in shareholders' equity over the nine months (third-quarter 2026 release,
balance sheet): equity attributable to shareholders fell from 2,469.8 to 2,228.3 despite 255.0 of
net income to common, because the 200.0 of Series B preference shares was redeemed, additional
paid-in capital fell by 98.5 as the share count fell by about 2.0 million, and accumulated other
comprehensive income moved by -197.8.

| Check | Result | Basis |
|---|---|---|
| Redeeming 200 of preference shares | -13.6 points of BSCR ratio; -4.5 BCAR points | Model |
| Same 200 on the disclosed year-end base (200 / 1,336.6) | about -15 points | Arithmetic on disclosed figures |
| Run-off loss portfolio transfer, assumed terms | +21.9 points of BSCR ratio; +4.0 BCAR points; BCAR headroom 655 to 775 | Model |
| Company statement on the announced transfer | "expected to unlock over $200 million of capital", subject to regulatory approval | Disclosed (Q3 2026 release) |

Reading: if the preference shares counted in full towards available capital, their redemption
alone explains more than half of the fall from 256% to 232%.
The announced transfer of the run-off reserves then works in the other direction. In the model it
removes 160 of stand-alone reserve charge for 2 of new counterparty charge, which lowers the
Bermuda requirement by 135 and lifts every framework. The model's figure for capital released
(293 at the model's ratio) is higher than the company's "over 200" because the model's terms are
assumed and its reserve charge for the run-off book is probably too heavy (section 5).

## 4. What the 2026 rating upgrades mean for capital management

AM Best upgraded the operating subsidiaries to A in April 2026, with risk-adjusted capitalisation
"at the strongest level at year-end 2025, as measured by BCAR", and the company's third-quarter
release reports A ratings from AM Best, S&P and Fitch. The model agrees on direction: its BCAR at
the 99.6% level rises from 34.4 at year-end 2024 to 43.2 at year-end 2025, against the 25 that
"strongest" requires.

![Headroom over each framework's threshold, base and combined stress](../reports/briefing/headroom.png)

Three implications:

- **The job changes from earning the rating to defending it.** After a combined 1-in-250 catastrophe
  year, 200 bp of spread widening and a 10% reserve strengthening, the model's Bermuda ratio is
  still 158% (target capital level 120%), but its BCAR falls to 13.9, below the "strongest"
  threshold. Reserve deterioration is the single most damaging stress, because reserve risk is the
  largest charge in every framework.
- **Returning capital and growing compete for the same rating-agency headroom.** In the model a 200
  dividend or buyback costs 4.5 BCAR points and 25% growth in accident and health costs 1.5. The
  run-off transfer earns 4.0. On the binding measure, the transfer roughly funds one 200 return of
  capital or about two and a half such growth steps, not both.
- **Where capital sits matters as well as how much there is.** AM Best names the limited fungibility
  of capital held as a safety reserve in the Swedish subsidiary as an offsetting factor. The model
  measures that entity separately under Solvency II (model requirement 13.7% above the entity's
  disclosed figure) but does not model movement of capital between entities.

## 5. How far to trust these numbers

| Test | Model | Disclosed | Gap |
|---|---|---|---|
| Group ECR, year-end 2025 | 1,474.5 | 1,336.6 | +10.3% |
| Group ECR ratio, year-end 2025 | 232% | 256% | -24 points |
| Group ECR, year-end 2024 | 1,335.1 | 1,243.7 | +7.3% |
| AM Best assessment, year-end 2025 | Strongest | Strongest | category only |

- The model was not tuned to close any gap. Single inputs the company does not disclose move the
  requirement by as much as the whole gap: a geographic diversification credit alone is worth -178,
  and treating the run-off reserves as structured reinsurance -97 (`docs/validation.md`, section 5).
- The BCAR is an approximation from AM Best's public criteria with neutral company-specific
  factors. Its level could differ from AM Best's own; the conclusion that it has less room than
  the regulatory measure rests on the size of the difference (655 against 1,650).
- The S&P view is a proxy with no parameter verified, and the Solvency II group view is a
  hypothetical lens. Neither supports a conclusion on its own.

Sources: Group Financial Condition Report 2025; Forms 10-K FY2025 and FY2024; third-quarter 2026
results release; AM Best release of 16 April 2026. Tables behind every model figure are in
`reports/`; the full list of documents is in `docs/data_sources.md`.
