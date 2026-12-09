# BSCR factor tables: verification against the rules as made

Date of check: 2026-12-09. Scope: the factor tables and correlation matrices in
`config/frameworks/bscr.yaml`, which were first read from two BMA PDFs watermarked DRAFT.
`bscr.yaml` was not changed by this check; proposed edits are listed in section 4.

## 1. Final documents found

| Document | BR number | Made | Operative | Pages | URL | Local file (`data/raw/docs/`) |
|---|---|---|---|---|---|---|
| Insurance (Prudential Standards) (Insurance Group Solvency Requirement) Amendment Rules 2024, gazetted instrument | BR 17 / 2024 | 12 March 2024 | 31 March 2024 | 6 | https://www.bermudalaws.bm/Document/%7B487312dc-a5b0-451e-9fd8-134458096241%7D | `bermudalaws_br17_2024_group_solvency_amendment_rules.pdf` |
| Same Rules with the Schedules, as published by the BMA | BR 17 / 2024 | - | 31 March 2024 (para 18) | 181 | https://www.bma.bm/viewPDF/documents/2024-03-28-13-20-55-Insurance-Prudential-Standards-Group-Solvency-Requirement-Amendment-Rules-2024.pdf | `bma_group_solvency_amendment_rules_2024_made_br17.pdf` |
| Insurance (Prudential Standards) (Class 4 and Class 3B Solvency Requirement) Amendment Rules 2024, gazetted instrument | BR 20 / 2024 | 12 March 2024 | 31 March 2024 | 5 | https://www.bermudalaws.bm/Document/%7B02f22459-e08a-4f0b-ac73-267f46816eb1%7D | `bermudalaws_br20_2024_class4_3b_solvency_amendment_rules.pdf` |
| Same Rules with the Schedules, as published by the BMA | BR 20 / 2024 | - | 31 March 2024 | 118 | https://www.bma.bm/viewPDF/documents/2024-03-28-13-20-54-Insurance-Prudential-Standards-Class-4-and-Class-3B-Solvency-Requirement-Amendment-Rules-2024.pdf | `bma_class4_3b_solvency_amendment_rules_2024_made_br20.pdf` |

Notes on status.

- The gazetted instruments on bermudalaws.bm carry the BR number, "Made this 12th day of March 2024"
  and "[Operative Date: 31 March 2024]". They do not contain the tables: their Schedule states that
  the Schedules "are published on the Authority's website (www.bma.bm) in accordance with section
  6A(8) of the Insurance Act 1978".
- The BMA-published versions (PDF created 28 March 2024) carry the BR number on page 1, have no
  DRAFT watermark on any page, and contain Schedule I in full. These are the documents the tables
  were compared against. They carry an "INTERNAL" classification label in the page margins.
- The draft PDFs used originally (159 and 128 pages, created 22 September 2023, DRAFT on every page)
  remain in `data/raw/docs/` for reference.
- Not found or not used: a consolidated version of the 2011 group Rules or the 2008 Class 4 Rules
  that includes Schedule I (bermudalaws.bm consolidations refer to the BMA website for the
  Schedules). A copy of the 2018 Class 4 and 3B Amendment Rules on the BMA site
  (https://cdn.bma.bm/documents/2018-12-31-02-56-47-Insurance-Prudential-Standards-Class-4-and-3B-Solvency-Requirement-Amendment-Rules-2019.pdf)
  is unsigned ("BR / 2018", "Made this day of 2018") and was used only as a cross-reference for one
  number (section 2, Table 8A). No check was made for amendment rules made after March 2024.

## 2. Table-by-table result

Method: (1) the text layer of each table was extracted from the draft and from the made PDF, page
headers removed, and every numeric token compared in order; (2) the values in `bscr.yaml` were
compared directly with the made text for Tables 6C, 7B, 6B, 7A, 8A and the operational grid by
script, and by reading the extracted text for Tables 1A, 2A, 2B, 5A, 8B; (3) page images of the made
PDFs were checked for Table C (text layer out of order) and for Table 8A. "G" = group Rules BR 17,
"C4" = Class 4 and 3B Rules BR 20; page numbers are PDF pages of the made versions.

| Table | Made-version page (G / C4) | Draft vs made | `bscr.yaml` vs made |
|---|---|---|---|
| Table A, Basic BSCR correlation | G p.37 / C4 p.27 | identical | identical (G: 0.25, 0.125, 0.50, LT row 0.125, 0.25, 0.00; C4: 3 x 3 without LT) |
| Table B, market risk correlation | G p.37-38 / C4 p.28 | identical | identical (0.50; A, A; 0.25 x 3; concentration row 0.00) |
| Table C, P&C correlation | G p.38 / C4 p.29 | identical | identical (0.25, 0.125, 0.00); page image checked |
| Table 1A, fixed income factors | G p.42-44 / C4 p.30-32 | factors identical | identical, all 48 factors |
| Table 1B, credit derivative spread shocks | G p.45 / C4 p.32 | identical | not re-keyed; draft and made text are token-for-token identical |
| Table 2A, equity correlation | G p.47 / C4 p.34 | identical | identical |
| Table 2B, equity shocks | G p.49-52 / C4 p.36-39 | identical | identical, all 22 shocks |
| Table 5A, concentration factors | G p.65-66 / C4 p.52-53 | identical | identical |
| Table 6B, premium risk correlation (24 x 24) | G p.68 / C4 p.55 | identical | identical, 300 lower-triangle entries |
| Table 6C, premium risk factors | G p.69-70 / C4 p.56-57 | identical | identical, 72 factors (24 lines x 3 columns) |
| Table 7A, reserve risk correlation (24 x 24) | G p.73 / C4 p.60 | identical | identical, 300 lower-triangle entries |
| Table 7B, reserve risk factors | G p.74 / C4 p.61 | identical | identical, 24 factors |
| Table 8A, credit risk factors | G p.75-76 / C4 p.62-63 | identical | identical, including rating 7 = 17.0% and rating 6 = 20.0% in both blocks (i) and (ii); page image checked |
| Table 8B, OTC derivative factors | G p.77 / C4 p.64 | identical | identical |
| Table 16G (G) / 9G (C4), operational risk grid | G p.91-92 / C4 p.67 | identical | identical, 10 bands and 10 charges (20.0% to 1.0%) |

Differences found between draft and made text (none is a factor):

- Table 1A, group Rules, "Other loans" statement source: draft "Form 4EBS, Line 8"; made
  "Form 1EBS, Line 8". Factor 5.0% in both.
- Table 1A, group Rules, mortgage rows: a duplicated "Line 12," / "Line 13," in the draft statement
  source is removed in the made version.
- Table 2B, group Rules, listed equity in developed markets is printed "35%" in the group Rules and
  "35.0%" in the Class 4 Rules (same value; same in draft and made).
- The Long-Term module correlation matrices that follow Table C in the group Rules (not used by this
  model) print "0" and "-0.5" in the made version where the draft prints "0.00" and "-0.50".
- Page numbers shift (the group tables sit 5 to 9 pages later in the made version than in the draft;
  the Class 4 tables 0 to 2 pages later).

Rating-7 reinsurance factor. The made Rules print 17.0% for BSCR rating 7 against 20.0% for rating 6,
in both blocks of Table 8A, in both the group and the Class 4 Rules. The unsigned 2018 Class 4
Amendment Rules copy prints the same (p.39). The value in `bscr.yaml` (0.17) is therefore the value
in the Rules as made; the non-monotonic step is in the source.

## 3. What remains verified only against the draft, or not verified

- Nothing in the table list above remains draft-only.
- Text formulas and paragraph wording taken from the group Rules outside these tables (paragraphs
  21, 37, 45-49: net catastrophe premium bracket, LAC DT base and sign, unregulated entities charge,
  transitional paragraphs 1 and 25) and Table 4A (currency) were not re-read in the made version in
  this check. Table 1B values were compared draft-to-made only.
- Items sourced from the YE2024 handbook are unaffected (the handbook is a final BMA publication).
- Table 3B interest rate shock vectors and the MSM remain unavailable, as before.

## 4. Proposed corrections to `bscr.yaml` (not applied)

No numeric value needs to change. Proposed housekeeping:

1. Header comment and `meta.additional_sources`: replace the two draft PDFs with the made versions
   (BR 17 / 2024 and BR 20 / 2024, made 12 March 2024, operative 31 March 2024, URLs and local files
   as in section 1) and remove the caveats "every page is watermarked DRAFT; making date left blank"
   and "confirm against the gazetted version before production use".
2. Re-base the `source` page citations to the made versions, for example: Table 6C group p.63-64 ->
   p.69-70; Table 7B p.68 -> p.74; Table 6B p.62 -> p.68; Table 7A p.67 -> p.73; Table 1A p.38-40 ->
   p.42-44; Table 2B p.44-46 -> p.49-52; Table 5A p.59-60 -> p.65-66; Table 8A p.69-70 -> p.75-76;
   Table 8B p.71 -> p.77; Table 16G p.83 -> p.91-92; Table A p.31-32 -> p.37.
3. `credit_risk.capital_factors_reinsurance_by_bscr_rating.note`: replace "looks like a drafting
   anomaly" with "printed as 17.0% in the Rules as made (BR 17 / 2024 p.75-76, BR 20 / 2024
   p.62-63)".
4. `premium_risk.geographic_diversification_reduction.note` and the reserve risk equivalent: see
   section 5; replace "Still to be confirmed against the BSCR model workbook" with the reading
   below and its source.

## 5. Geographic diversification formula

### Printed expression

The same sentence and the same fraction are printed in every source read (page images checked for
the first four):

| Source | Location | Printed text |
|---|---|---|
| Group Rules BR 17 / 2024 (made) | Table 6C instruction (d), p.70; Table 7B instruction (c), p.74; old basis Table 6 instruction (c), p.17 | "geolineprem_i is then derived from the total premium for that Line of Business by reducing the total by 25% times Σx_i² / (Σx_i)² where x_i = the net premium exposure measure in the Line of Business for Zone_i; and where the summation covers all zones" (reserves: "best estimate net loss and loss expense provisions") |
| Class 4 and 3B Rules BR 20 / 2024 (made) | Table 6C instruction (d), p.57; Table 7B instruction (c), p.61 | same |
| Draft group Rules | p.64, p.68 | same |
| BMA YE2024 General Business handbook | D7.4d, p.200; D8.5c, p.204 | same |
| BMA 2018 General Business handbook | D7.6c p.150, D8.6c p.153, D18.4d p.205, D19.5c p.209 | same |
| BMA YE2024 Insurance Group handbook (March 2024 edition) | p.198, 201, 269, 273 | same |

Numerator is the sum of squared zone amounts, denominator is the square of the sum; the ratio is the
Herfindahl index H of the zone split (H = 1 for one zone, H = 1/18 for 18 equal zones). Read
literally, the printed sentence gives

    geolineprem_i = total_i x (1 - 25% x H)

that is, a 25% reduction for a single-zone line and a 1.4% reduction for a line spread evenly over
18 zones.

### Evidence of the intended calculation

BMA Consultation Paper "BSCR Changes", April 2015, section IV "Geographic Diversification",
paragraph 25 (p.7)
(https://cdn.bma.bm/documents/2018-12-31-05-25-28-CONSULTATION-PAPER---BSCR-CHANGES.pdf, saved as
`data/raw/docs/bma_consultation_paper_bscr_changes_2015_04.pdf`):

> "Premiums and technical provisions for each line of business would be adjusted by first
> determining its Herfindahl index, H. The original amount for each line of business would be
> multiplied by a factor equal to 0.75 + 0.25*H. Thus a widely-spread line of business would attract
> a reduction in charge of up to 25%, while a highly concentrated line of business would attract a
> smaller reduction in charge."

Paragraph 23 of the same paper says the approach follows the one "currently being considered in
Europe for Solvency II SCR standard formula purposes", and paragraph 25 adopts the same 18 regions.
The handbooks describe the step as "a sum squared diversification credit based on 18 geographic
zones" (YE2024 handbook D7.3 p.197 and D8.3 p.202). The BMA's March 2017 BSCR update paper states
that these changes "were ultimately adopted by the Authority and came into force for year-end
filings for the financial year beginning on or after 1st January 2016".

### Reading

Intended formula:

    geolineprem_i = total_i x (0.75 + 0.25 x H_i) = total_i x (1 - 25% x (1 - H_i)),
    H_i = Σ_z x_z² / (Σ_z x_z)²

and the same for geolinersvs_i. A single-zone line gets no reduction (factor 1.0); a line spread
evenly over 18 zones gets the factor 0.764 (23.6% reduction); the reduction is bounded by 25%.

The sentence printed in the Rules and handbooks ("reducing the total by 25% times H") drops the
"1 -" and is the opposite of the consultation paper's stated design, in which the widely spread line
receives the larger reduction. The consultation paper is the only source found that states the
factor explicitly. `pccap/analysis/gap.py::geographic_factor` already uses the intended form.

Not found: the BMA BSCR model workbook (Excel) or a numerical worked example of this adjustment. The
intended reading therefore rests on the 2015 consultation paper and the handbook description, not
on the model cells.
