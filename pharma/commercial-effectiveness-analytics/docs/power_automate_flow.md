# Design: monthly KPI distribution with Power Automate

A design, not an implementation: this repository has no Microsoft 365 tenant.

1. Trigger: on the 3rd working day of each month, after the market data refresh.
2. Refresh the Power BI dataset and wait for completion.
3. For each regional manager (from a SharePoint list of roles, not names in the flow): export the territory scorecard page filtered to the region as PDF.
4. Generate a short commentary with the prompt in `prompts/kpi_commentary_de.md`, using only the aggregated territory table. Run the compliance check before sending; if it flags anything, send the report without the commentary and notify the analyst.
5. Post to the region's Teams channel and file the PDF in SharePoint.
6. If reach on A/B targets drops below 80% or calls on D exceed 15% for a territory, create a task for the regional manager.

No HCP-level data leaves the dataset; reports show territory aggregates only.
