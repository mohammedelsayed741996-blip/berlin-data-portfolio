-- Commercial effectiveness KPIs. Sales are brick-level (no HCP-level prescriptions); activity is HCP-level, pseudonymous.

DROP VIEW IF EXISTS v_territory_month;
CREATE VIEW v_territory_month AS
SELECT b.territory_id, b.region, s.month,
       SUM(s.market_units)                                   AS market_units,
       SUM(s.velorin_units)                                  AS velorin_units,
       ROUND(1.0 * SUM(s.velorin_units) / SUM(s.market_units), 4) AS share
FROM brick_sales s JOIN bricks b USING (brick_id)
GROUP BY b.territory_id, b.region, s.month;

-- Last 12 months against the 12 months before, per territory
DROP VIEW IF EXISTS v_territory_growth;
CREATE VIEW v_territory_growth AS
WITH m AS (SELECT MAX(month) AS last FROM brick_sales),
t AS (
  SELECT v.territory_id, v.region,
         SUM(CASE WHEN v.month >  date((SELECT last FROM m) || '-01', '-12 months') THEN v.velorin_units END) AS units_l12m,
         SUM(CASE WHEN v.month <= date((SELECT last FROM m) || '-01', '-12 months') THEN v.velorin_units END) AS units_p12m,
         SUM(CASE WHEN v.month >  date((SELECT last FROM m) || '-01', '-12 months') THEN v.market_units END) AS market_l12m
  FROM v_territory_month v GROUP BY v.territory_id, v.region
)
SELECT territory_id, region, units_l12m, units_p12m, ROUND(1.0 * units_l12m / units_p12m - 1, 4) AS growth,
       ROUND(1.0 * units_l12m / market_l12m, 4) AS share_l12m,
       RANK() OVER (PARTITION BY region ORDER BY 1.0 * units_l12m / units_p12m DESC) AS growth_rank_in_region
FROM t;

-- Field activity per territory, last 12 months: calls, reach and frequency on A/B targets, face-to-face share
DROP VIEW IF EXISTS v_territory_activity;
CREATE VIEW v_territory_activity AS
WITH last AS (SELECT MAX(day) AS d FROM calls),
c AS (SELECT * FROM calls WHERE day > date((SELECT d FROM last), '-12 months')),
per_hcp AS (SELECT hcp_id, COUNT(*) AS n, SUM(channel = 'face_to_face') AS f2f FROM c GROUP BY hcp_id)
SELECT b.territory_id,
       COUNT(h.hcp_id)                                                              AS hcps,
       SUM(COALESCE(p.n, 0))                                                        AS calls,
       ROUND(1.0 * SUM(COALESCE(p.f2f, 0)) / NULLIF(SUM(COALESCE(p.n, 0)), 0), 3)   AS f2f_share,
       SUM(h.segment IN ('A', 'B'))                                                 AS ab_targets,
       ROUND(1.0 * SUM(h.segment IN ('A', 'B') AND p.n > 0) / NULLIF(SUM(h.segment IN ('A', 'B')), 0), 3) AS ab_reach,
       ROUND(1.0 * SUM(CASE WHEN h.segment IN ('A', 'B') THEN COALESCE(p.n, 0) END) / NULLIF(SUM(h.segment IN ('A', 'B')), 0), 2) AS ab_frequency,
       ROUND(1.0 * SUM(CASE WHEN h.segment = 'D' THEN COALESCE(p.n, 0) END) / NULLIF(SUM(COALESCE(p.n, 0)), 0), 3) AS share_of_calls_on_d,
       ROUND(1.0 * SUM(COALESCE(p.n, 0)) / SUM(h.planned_calls_year), 3)            AS calls_vs_plan
FROM hcp_segmented h JOIN bricks b USING (brick_id) LEFT JOIN per_hcp p USING (hcp_id)
GROUP BY b.territory_id;
