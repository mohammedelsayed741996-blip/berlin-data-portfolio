# Power BI model

Load `data/raw/brick_sales.csv`, `data/model/bricks_aligned.csv`, `data/model/hcp_segmented.csv` and `data/raw/crm_calls.csv.gz` (unzip first, or use the Power Query in `load_calls.pq`). Add a month table, create the relationships listed at the top of `measures.dax` and paste the measures.

Pages that match the SQL views in `sql/views.sql`:
1. Territory scorecard: share, growth, reach and frequency on A/B targets, calls on D, calls vs plan, one row per territory, conditional formatting.
2. Segments: potential x adoption matrix with call counts against plan.
3. Alignment: bricks on a map coloured by `territory_id_new`, workload per territory before and after.

The measures follow the definitions in the SQL views, which the tests check. They have not been run in Power BI Desktop because this repository was built on Linux, so there is no .pbix file.
