# Crop Yield Volatility & MSP Risk Baseline — India (Rainfall Layer: Data Pending)

🔗 **[Live Dashboard](dashboard/index.html)** · 📄 **[Case Study PDF](docs/India_Agricultural_Risk_Case_Study.pdf)** · 📊 **[Excel Workbook](excel/State_Yield_Summary.xlsx)**

## Business question

Which state-crop combinations have the greatest yield volatility, and does MSP growth provide meaningful protection against that risk?

This portfolio project turns Government of India agricultural data into a decision-ready risk view. The current release establishes a reproducible crop-production and MSP pipeline for 2010-2015. The rainfall join is intentionally supplied as an ingestion-ready template: the IMD district-normal download was not accessible from this execution environment, so no rainfall correlations or claims have been fabricated.

## Executive summary

The analysis identifies yield volatility at state-crop level, tracks production concentration, and benchmarks MSP growth for supported crops. It is designed for state agriculture departments, agri-insurers and policy teams deciding where to investigate production risk first. Once the IMD district rainfall file is added, the same pipeline produces rainfall deviations, correlation, deficit flags and the final composite risk score.

## Data Quality & Scope Decisions

- Analysis is restricted to eight MSP-tracked crops because the full production source mixes units across categories (for example, coconut can be reported in nut count rather than tonnes).
- Multiple season records for the same state, district, crop and year are aggregated with `SUM` before yield is calculated, eliminating duplicate analytical grain.
- This scope aligns yield volatility and MSP analysis into one coherent, unit-consistent risk narrative.
- Headline volatility rankings require at least five years and five districts. Smaller states and UTs remain in the full CSV as indicative observations, but do not enter the dashboard or case study headline queue.

## Deliverables

| Location | Purpose |
|---|---|
| `data/clean/crop_production_clean.csv` | Clean, analysis-ready crop records (2010-2015) |
| `data/clean/msp_clean.csv` | MSP series for rice, wheat, maize, cotton and pulses |
| `data/clean/rainfall_template.csv` | Required schema for the official IMD extract |
| `sql/analysis_queries.sql` | 12 documented PostgreSQL business queries |
| `excel/State_Yield_Summary.xlsx` | Pivot-style summary, lookup formulas and charts |
| `dashboard/index.html` | Interactive browser dashboard (no BI license required) |
| `powerbi/README.md` | Power BI Desktop handoff: data sources, three visuals, slicers, and eligibility rules |
| `docs/India_Agricultural_Risk_Case_Study.pdf` | Recruiter-facing case study |

Note: `crop_production_source.csv` retains the full unfiltered government dataset; `crop_production_clean.csv` reflects the unit-consistent MSP-aligned scope used for all analysis.

## Dashboard preview

The interactive browser dashboard is available in [`dashboard/index.html`](dashboard/index.html). It presents the major-state volatility queue, coverage rules, and MSP trends without overstating the pending rainfall layer.

### Major-state yield volatility

![Major-state yield volatility](dashboard/yield_volatility.png)

The headline list applies the five-year and five-district eligibility floor described above.

### MSP trends for the scoped crop set

![MSP growth by crop](dashboard/msp_growth.png)

The line chart provides policy-price context only; MSP is not interpreted as realized farmer income.

## Power BI deliverable

The report build specification is in [`powerbi/README.md`](powerbi/README.md). It uses the same cleaned CSVs and requires exactly three report elements: a state-crop yield-volatility bar chart, an MSP trend line, and crop/state slicers. After building it in Power BI Desktop, save `crop_yield_dashboard.pbix` and an exported PNG or PDF in `powerbi/`.

## Data sources and scope

- Crop production: [Government of India OGD crop-production catalogue](https://www.data.gov.in/catalog/district-wise-season-wise-crop-production-statistics-0), Ministry of Agriculture & Farmers Welfare. The downloaded source in this project covers 1997-2015; the analysis subset is 2010-2015.
- Rainfall: [IMD district rainfall normals catalogue](https://www.data.gov.in/catalog/district-rainfall-normal-mm-monthly-seasonal-and-annual-data-period-1951-2000). Add its annual actual and normal observations to `data/raw/rainfall_source.csv`, then re-run the build.
- MSP: [Government of India MSP catalogue](https://www.data.gov.in/resource/commodity-wise-details-minimum-support-prices-msp-kharif-rabi-and-others-crops-2013-14). Values are Rs/quintal.

The crop source is retained only as the reproducible input to the cleaning script. The README does not represent rainfall as joined or statistically tested until the official extract is present.

## Reproduce

```bash
python3 scripts/build_project.py
```

The script cleans data, runs the SQLite validation/export pipeline, builds the Excel workbook, dashboard data and the PDF case study. For the rainfall layer, place a CSV with `state,district,year,actual_rainfall,normal_rainfall` at `data/raw/rainfall_source.csv` and run the command again.

## Recommendation

Prioritize field validation and resilience interventions for state-crop combinations in the highest volatility decile; use the rainfall-enabled risk score to distinguish weather-sensitive areas from operational or agronomic risks. Do not interpret an MSP increase as crop-income protection without district-level rainfall and cost data.

## Limitations

- Production data ends in 2015 and is not a current-production forecast.
- Yield is calculated as production divided by area; it does not account for soil, input costs, irrigation or insurance uptake.
- MSP is an announced support price, not a measure of realized farmer price or procurement coverage.
- Rainfall conclusions are withheld until the IMD district extract is loaded and name matching is audited.
