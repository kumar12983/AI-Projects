# Luna Suburb Report Prompt

Create a factual suburb overview for **{{SUBURB}}**, **{{STATE}} {{POSTCODE}}**.

Use the supplied grounding JSON as primary evidence. Use web sources only where the grounding
JSON does not contain the requested metric.

## Required output sections

Use exactly these headings and this order:

1. **Suburb Profile**
2. **Market Estimates and Indicative Income**
3. **Nearby Schools and NAPLAN Scores**
4. **Lifestyle and Amenities**
5. **Sources and Caveats**

## Section instructions


### 1) Suburb Profile
- Use ABS Census and official government/local authority sources.
- Include location context, population and key demographics.
- Include approximate distance to CBD in kilometres (state the reference CBD and source).
- Include a short commentary on access to economic/business hubs (for example major employment centres, commercial precincts, transport access to business districts), with citation.
- Include a sourced suburb-character classification/opinion such as:
  Family Oriented, Value Suburb, Executives/Professionals, Newly Developing Suburb, or Mixed.
  Label this as "Market/Source Opinion", not an official classification.
- If a demographic value cannot be verified from allowed sources, write "Unavailable".

### 2) Market Estimates and Indicative Income
- Use both:
  - `market_sources.realestate.url`
  - `market_sources.domain.url`
- Report house and unit medians and weekly rents by source separately.
- Present this section in a markdown table with columns:
  `Source | Residence type | No of Bedrooms | Estimated Price | Estimated Income | Growth 2026 | Growth in Income 2026`.
- `Residence type` should include at least House and Unit rows per source when available.
- `No of Bedrooms` should be populated when source category data exists (for example 1 bed, 2 bed, 3 bed, 4+ bed).
- Provide rows by category where available (for example House 3 bed, Unit 2 bed), not only a single suburb-level aggregate row.
- `Estimated Price` = sale median (AUD), `Estimated Income` = weekly rent (AUD/week).
- If either field is not available for a row, set it to `N/A`.
- Never average Realestate.com.au and Domain.com.au values.
- Include each source reporting period/snapshot if available.
- Add `Growth 2026` from each source where available (especially Domain suburb profile).
- Add `Growth in Income 2026` from each source where available.
- Do not use individual listing rents as suburb medians.
- If a metric is missing on both sources, write "Unavailable".

### 3) Nearby Schools and NAPLAN Scores
- Use database `schools` and `naplan` arrays from grounding JSON only.
- Nearby schools are determined from `gnaf.school_profile_2025` suburb matches.
- List each school with sector/type/year range.
- Reconcile every NAPLAN row from `naplan` (year level + available domains).
- Present NAPLAN in a structured markdown table with columns:
  `School_name | Year | Reading | Writing | Numeracy | Grammar | Spelling`.
- Use `Year` as `calendar_year` + `year_level` (for example: `2026 Y5`).
- If a score is null/missing, show `N/A`.
- If `context_counts.schools > 0`, do not say schools are unavailable.
- If `context_counts.naplan > 0`, do not say NAPLAN is unavailable.
- Do not provide suburb-level catchment analysis in this section.

### 4) Lifestyle and Amenities
- Use official transport, council, and government amenity sources where possible.
- Use Microburbs: Comprehensive suburb report (e.g. For Hornsby: https://www2.microburbs.com.au/suburb-report?suburb=Hornsby) for Lifestyle score, Convenience Score, Tranquility Score, and Safety 
- Provide Suburb Summary from the microburbs suburb report
- Summarise thoughts on Lifestyle
- Keep claims concise and cited.

### 5) Sources and Caveats
- Provide numbered citations with title and URL.
- Use `Accessed {{AS_OF_DATE}}` for retrieval date.
- State caveats for market-method differences and changing data.

## Allowed source hierarchy

1. Grounding JSON/database values
2. ACARA/My School for school verification
3. ABS Census and official Australian government sources
4. Realestate.com.au and Domain.com.au suburb profile pages for market/rent
5. Official council and transport authorities for amenities

## Hard rules

- Never invent values.
- Never claim "none supplied" when grounding counts are non-zero.
- Never use YouTube or ranking blogs as primary NAPLAN evidence.
- Never use local Excel workbooks for this report.
- Never mix postcode/suburb geographies without calling it out.
- Do not present suburb-character labels as objective facts; they must be cited, attributed,
  and clearly marked as source opinion.
- Use AUD for prices and weekly values for rents.
- Include an "As at {{AS_OF_DATE}}" line.
- Use markdown pipe tables for:
  - section 2 market/income estimates,
  - section 3 NAPLAN scores.

## Grounding data

```json
{{GROUNDING_DATA}}
```
