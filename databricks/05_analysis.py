# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 05 Analysis
# MAGIC
# MAGIC Read-only queries over Silver and Gold; each cell answers one question. Not part of the
# MAGIC scheduled pipeline.
# MAGIC
# MAGIC Times are UTC. The catalogue is extracted from magnitude 2.5 upwards, so smaller events are
# MAGIC under-represented.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")
dbutils.widgets.text("completeness_magnitude", "4.5")
dbutils.widgets.text("aftershock_radius_km", "100")
dbutils.widgets.text("aftershock_window_days", "7")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
mc = float(dbutils.widgets.get("completeness_magnitude"))
radius_km = float(dbutils.widgets.get("aftershock_radius_km"))
window_days = int(dbutils.widgets.get("aftershock_window_days"))

db = f"{catalog}.{schema}"
silver = f"{db}.silver_earthquakes"

# Earthquakes only; every query below reads this view.
spark.sql(f"CREATE OR REPLACE TEMP VIEW quakes AS SELECT * FROM {silver} WHERE event_type = 'earthquake'")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Overview

# COMMAND ----------

display(spark.sql("""
    SELECT
        COUNT(*)                                        AS earthquakes,
        COUNT(DISTINCT region)                          AS regions,
        MIN(event_time)                                 AS first_event,
        MAX(event_time)                                 AS last_event,
        ROUND(AVG(magnitude), 2)                        AS avg_magnitude,
        ROUND(percentile_approx(magnitude, 0.5), 1)     AS median_magnitude,
        MAX(magnitude)                                  AS max_magnitude,
        SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END) AS m5_plus,
        SUM(CASE WHEN magnitude >= 6 THEN 1 ELSE 0 END) AS m6_plus,
        ROUND(100 * AVG(CASE WHEN review_status = 'reviewed' THEN 1 ELSE 0 END), 1) AS pct_reviewed
    FROM quakes
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Event types in the feed

# COMMAND ----------

display(spark.sql(f"""
    SELECT event_type, COUNT(*) AS events, ROUND(AVG(magnitude), 2) AS avg_magnitude
    FROM {silver}
    GROUP BY event_type
    ORDER BY events DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Most active regions and their strongest events

# COMMAND ----------

display(spark.sql(f"""
    SELECT region, events, events_m5_plus, avg_magnitude, max_magnitude,
           strongest_event_place, strongest_event_time,
           ROUND(100 * events / SUM(events) OVER (), 1) AS pct_of_all_events
    FROM {db}.gold_region_summary
    ORDER BY events DESC
    LIMIT 15
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Daily activity with a 7-day moving average

# COMMAND ----------

display(spark.sql(f"""
    WITH daily AS (
        SELECT event_date, SUM(events) AS events, MAX(max_magnitude) AS max_magnitude,
               SUM(events_m5_plus) AS events_m5_plus
        FROM {db}.gold_daily_region_activity
        GROUP BY event_date
    )
    SELECT event_date, events, events_m5_plus, max_magnitude,
           ROUND(AVG(events) OVER (ORDER BY event_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1)
               AS events_7d_avg
    FROM daily
    ORDER BY event_date
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Weekly activity of the five most active regions

# COMMAND ----------

display(spark.sql("""
    WITH top_regions AS (
        SELECT region FROM quakes GROUP BY region ORDER BY COUNT(*) DESC LIMIT 5
    )
    SELECT CAST(date_trunc('WEEK', q.event_time) AS DATE) AS week_start,
           COALESCE(t.region, 'other')                     AS region_group,
           COUNT(*)                                        AS events
    FROM quakes q
    LEFT JOIN top_regions t ON q.region = t.region
    GROUP BY 1, 2
    ORDER BY week_start, events DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Magnitude distribution in 0.5 steps

# COMMAND ----------

display(spark.sql("""
    SELECT FLOOR(magnitude * 2) / 2 AS magnitude_bin, COUNT(*) AS events
    FROM quakes
    WHERE magnitude IS NOT NULL
    GROUP BY 1
    ORDER BY 1
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Gutenberg-Richter: frequency vs magnitude
# MAGIC The number of earthquakes at or above magnitude M falls roughly tenfold per unit of M:
# MAGIC `log10 N(>=M) = a - b*M`, with `b` close to 1 worldwide. Below the completeness magnitude
# MAGIC the catalogue misses events, so the curve flattens. This catalogue is global only from about
# MAGIC M4.5: smaller events are reported mainly by US regional networks (`ml`, `md`), while the
# MAGIC global `us` network reports `mb` from about M3.5 upwards. Hence the default `Mc = 4.5`.

# COMMAND ----------

display(spark.sql(f"""
    WITH bins AS (
        SELECT ROUND(magnitude, 1) AS m, COUNT(*) AS n
        FROM quakes WHERE magnitude IS NOT NULL
        GROUP BY 1
    )
    SELECT m AS magnitude,
           n AS events_in_bin,
           SUM(n) OVER (ORDER BY m DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS events_at_or_above,
           ROUND(LOG10(SUM(n) OVER (ORDER BY m DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)), 3)
               AS log10_events_at_or_above
    FROM bins
    ORDER BY m
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ### b-value (Aki maximum-likelihood estimate)
# MAGIC `b = log10(e) / (mean(M) - (Mc - dM/2))` over events with `M >= Mc`, with bin width
# MAGIC `dM = 0.1`. Standard error is `b / sqrt(n)`. Indicative only: magnitude types
# MAGIC (`ml`, `mb`, `mww`...) are mixed and the time window is short.

# COMMAND ----------

display(spark.sql(f"""
    SELECT
        {mc}                                                         AS completeness_magnitude,
        COUNT(*)                                                     AS events_used,
        ROUND(AVG(magnitude), 3)                                     AS mean_magnitude,
        ROUND(LOG10(EXP(1)) / (AVG(magnitude) - ({mc} - 0.05)), 3)   AS b_value,
        ROUND(LOG10(EXP(1)) / (AVG(magnitude) - ({mc} - 0.05)) / SQRT(COUNT(*)), 3) AS b_value_std_error
    FROM quakes
    WHERE magnitude >= {mc}
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Depth vs magnitude, and depth classes

# COMMAND ----------

display(spark.sql("""
    SELECT depth_km, magnitude, region, place
    FROM quakes
    WHERE depth_km IS NOT NULL AND magnitude IS NOT NULL
"""))

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {db}.gold_depth_classes ORDER BY depth_class"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9. Hotspots on a 5-degree grid

# COMMAND ----------

display(spark.sql("""
    SELECT
        FLOOR(latitude / 5) * 5 + 2.5   AS center_lat,
        FLOOR(longitude / 5) * 5 + 2.5  AS center_lon,
        COUNT(*)                        AS events,
        ROUND(MAX(magnitude), 1)        AS max_magnitude,
        max_by(region, magnitude)       AS main_region
    FROM quakes
    GROUP BY 1, 2
    ORDER BY events DESC
    LIMIT 50
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 10. Time of day
# MAGIC Natural earthquakes have no preferred hour; man-made events (quarry blasts, explosions) cluster in working hours.

# COMMAND ----------

display(spark.sql(f"""
    SELECT HOUR(event_time) AS hour_utc,
           SUM(CASE WHEN event_type = 'earthquake' THEN 1 ELSE 0 END)  AS earthquakes,
           SUM(CASE WHEN event_type <> 'earthquake' THEN 1 ELSE 0 END) AS other_events
    FROM {silver}
    GROUP BY 1
    ORDER BY 1
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 11. Waiting time between M5+ earthquakes worldwide

# COMMAND ----------

display(spark.sql("""
    WITH m5 AS (
        SELECT event_id, event_time, magnitude, place,
               LAG(event_time) OVER (ORDER BY event_time) AS previous_m5_time
        FROM quakes
        WHERE magnitude >= 5
    )
    SELECT
        COUNT(*)                                                                    AS m5_events,
        ROUND(AVG((unix_timestamp(event_time) - unix_timestamp(previous_m5_time)) / 3600), 1) AS avg_gap_hours,
        ROUND(percentile_approx((unix_timestamp(event_time) - unix_timestamp(previous_m5_time)) / 3600, 0.5), 1)
                                                                                    AS median_gap_hours,
        ROUND(MAX((unix_timestamp(event_time) - unix_timestamp(previous_m5_time)) / 3600), 1) AS longest_gap_hours
    FROM m5
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 12. Aftershock candidates after each M6+
# MAGIC Later events within `aftershock_radius_km` and `aftershock_window_days` of each M6+ main shock,
# MAGIC by haversine distance. A simple space-time window, not a declustering algorithm, so unrelated
# MAGIC nearby events are included. Bath's law expects the largest aftershock about 1.2 units below the main shock.

# COMMAND ----------

display(spark.sql(f"""
    WITH main AS (
        SELECT event_id, event_time, magnitude, place, latitude, longitude
        FROM quakes WHERE magnitude >= 6
    ),
    pairs AS (
        SELECT m.event_id AS main_id, a.magnitude AS after_magnitude, a.event_time AS after_time,
               2 * 6371 * ASIN(SQRT(
                   POW(SIN(RADIANS(a.latitude - m.latitude) / 2), 2)
                   + COS(RADIANS(m.latitude)) * COS(RADIANS(a.latitude))
                     * POW(SIN(RADIANS(a.longitude - m.longitude) / 2), 2)
               )) AS distance_km
        FROM main m
        JOIN quakes a
          ON a.event_time > m.event_time
         AND a.event_time <= m.event_time + INTERVAL {window_days} DAYS
         AND a.event_id <> m.event_id
         AND ABS(a.latitude - m.latitude) <= {radius_km} / 111.0   -- cheap pre-filter before haversine
    )
    SELECT m.event_id, m.event_time, m.magnitude, m.place,
           COUNT(p.main_id)                    AS aftershock_candidates,
           ROUND(MAX(p.after_magnitude), 1)    AS largest_aftershock,
           ROUND(m.magnitude - MAX(p.after_magnitude), 1) AS bath_gap,
           MAX(p.after_time)                   AS last_candidate_time
    FROM main m
    LEFT JOIN pairs p ON p.main_id = m.event_id AND p.distance_km <= {radius_km}
    GROUP BY m.event_id, m.event_time, m.magnitude, m.place
    ORDER BY m.magnitude DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 13. Revisions: how much do magnitudes move?
# MAGIC Positive change means the latest magnitude is higher than first published.

# COMMAND ----------

display(spark.sql(f"""
    SELECT
        CASE
            WHEN NOT was_revised          THEN '0: never revised'
            WHEN magnitude_change IS NULL THEN '1: revised, magnitude missing'
            WHEN magnitude_change = 0     THEN '2: revised, same magnitude'
            WHEN ABS(magnitude_change) <= 0.2 THEN '3: changed by 0.2 or less'
            WHEN ABS(magnitude_change) <= 0.5 THEN '4: changed by 0.3 to 0.5'
            ELSE                               '5: changed by more than 0.5'
        END                                     AS revision_class,
        COUNT(*)                                AS events,
        ROUND(AVG(magnitude_change), 3)         AS avg_signed_change,
        ROUND(AVG(versions_seen), 2)            AS avg_versions_seen
    FROM {db}.gold_event_revisions
    GROUP BY 1
    ORDER BY 1
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 14. Revisions by network, and time to last revision

# COMMAND ----------

display(spark.sql(f"""
    SELECT
        s.source_network,
        COUNT(*)                                                               AS events,
        ROUND(100 * AVG(CASE WHEN r.was_revised THEN 1 ELSE 0 END), 1)         AS pct_revised,
        ROUND(AVG(CASE WHEN r.was_revised
                  THEN (unix_timestamp(r.last_updated_at) - unix_timestamp(s.event_time)) / 3600 END), 1)
                                                                               AS avg_hours_to_last_revision,
        ROUND(100 * AVG(CASE WHEN s.review_status = 'reviewed' THEN 1 ELSE 0 END), 1) AS pct_reviewed_now
    FROM {silver} s
    JOIN {db}.gold_event_revisions r USING (event_id)
    GROUP BY s.source_network
    ORDER BY events DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 15. Review lag
# MAGIC Events still `automatic` are the review backlog.

# COMMAND ----------

display(spark.sql("""
    SELECT
        CASE
            WHEN age_hours < 24  THEN '1: < 1 day'
            WHEN age_hours < 72  THEN '2: 1-3 days'
            WHEN age_hours < 168 THEN '3: 3-7 days'
            ELSE                      '4: > 7 days'
        END                                                                     AS event_age,
        COUNT(*)                                                                AS events,
        SUM(CASE WHEN review_status = 'automatic' THEN 1 ELSE 0 END)            AS still_automatic,
        ROUND(100 * AVG(CASE WHEN review_status = 'reviewed' THEN 1 ELSE 0 END), 1) AS pct_reviewed
    FROM (SELECT *, (unix_timestamp(current_timestamp()) - unix_timestamp(event_time)) / 3600 AS age_hours FROM quakes) aged
    GROUP BY 1
    ORDER BY 1
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 16. Felt reports and alerts vs magnitude
# MAGIC Felt reports come from the public "Did You Feel It?" survey, so they depend on population
# MAGIC nearby as much as on magnitude.

# COMMAND ----------

display(spark.sql("""
    SELECT
        FLOOR(magnitude)                                         AS magnitude_floor,
        COUNT(*)                                                 AS events,
        SUM(CASE WHEN felt_reports > 0 THEN 1 ELSE 0 END)        AS events_with_felt_reports,
        ROUND(AVG(felt_reports), 1)                              AS avg_felt_reports_when_reported,
        MAX(felt_reports)                                        AS max_felt_reports,
        SUM(CASE WHEN alert_level IS NOT NULL THEN 1 ELSE 0 END) AS pager_alerts,
        SUM(CASE WHEN tsunami_flag THEN 1 ELSE 0 END)            AS tsunami_flagged,
        ROUND(AVG(significance))                                 AS avg_significance
    FROM quakes
    WHERE magnitude IS NOT NULL
    GROUP BY 1
    ORDER BY 1
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 17. Magnitude types in use
# MAGIC Networks and event sizes use different magnitude scales; the analyses above treat them as comparable.

# COMMAND ----------

display(spark.sql("""
    SELECT magnitude_type, COUNT(*) AS events,
           ROUND(MIN(magnitude), 1) AS min_magnitude, ROUND(MAX(magnitude), 1) AS max_magnitude,
           COLLECT_SET(source_network) AS networks
    FROM quakes
    GROUP BY magnitude_type
    ORDER BY events DESC
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 18. Pipeline health: rows per layer and per file

# COMMAND ----------

display(spark.sql(f"""
    SELECT 'bronze rows' AS metric, COUNT(*) AS value FROM {db}.bronze_usgs_events
    UNION ALL SELECT 'bronze files', COUNT(DISTINCT _source_file) FROM {db}.bronze_usgs_events
    UNION ALL SELECT 'silver events', COUNT(*) FROM {silver}
    UNION ALL SELECT 'quarantined rows', COUNT(*) FROM {db}.silver_earthquakes_quarantine
    UNION ALL SELECT 'revised events', SUM(CASE WHEN was_revised THEN 1 ELSE 0 END) FROM {db}.gold_event_revisions
"""))

# COMMAND ----------

display(spark.sql(f"""
    WITH q AS (
        SELECT _source_file, COUNT(*) AS quarantined_rows
        FROM {db}.silver_earthquakes_quarantine
        GROUP BY _source_file
    )
    SELECT b._source_file,
           MIN(b._ingested_at)                                  AS ingested_at,
           COUNT(*)                                             AS bronze_rows,
           COUNT(DISTINCT get_json_object(b.raw_json, '$.id'))  AS distinct_ids,
           COALESCE(MAX(q.quarantined_rows), 0)                 AS quarantined_rows
    FROM {db}.bronze_usgs_events b
    LEFT JOIN q ON q._source_file = b._source_file
    GROUP BY b._source_file
    ORDER BY ingested_at DESC
"""))
