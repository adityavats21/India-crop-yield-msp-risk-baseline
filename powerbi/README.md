# Power BI Dashboard Handoff

Build the report in Power BI Desktop using the clean files already in this repository:

- `../data/clean/crop_production_clean.csv`
- `../data/clean/msp_clean.csv`

Save the finished report as `crop_yield_dashboard.pbix` in this folder, then export the report page as `crop_yield_dashboard.png` or `crop_yield_dashboard.pdf`.

## Required report page

Title: **Crop Yield Volatility & MSP Risk - India (2010-2015)**

1. **Bar chart - State-crop yield volatility**
   - Source: `crop_production_clean`
   - Axis: `state`
   - Values: standard deviation of `yield`
   - Visual-level filter: at least five years and five districts per state, matching the headline eligibility rule documented in the README.
2. **Line chart - MSP trend by crop**
   - Source: `msp_clean`
   - X-axis: `year`; Y-axis: `msp_value`; legend: `crop`
3. **Slicers**
   - `crop` and `state`

## Important interpretation note

The report is a yield-volatility and MSP baseline. Rainfall data is pending and must not be presented as analysed or correlated until the IMD extract is loaded and matched.
