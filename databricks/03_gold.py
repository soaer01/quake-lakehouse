# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 03 Gold: tables shaped for questions
# MAGIC
# MAGIC Gold tables are rebuilt in full from Silver on every run (`CREATE OR REPLACE TABLE ... AS`).
# MAGIC That is the simplest correct choice at this data size: a revised event can move between
# MAGIC magnitude bands or change a day's maximum, and a full rebuild cannot get that wrong.
# MAGIC On large data you would rebuild only the affected dates instead.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
silver_table = f"{catalog}.{schema}.silver_earthquakes"

# COMMAND ----------

# MAGIC %md
# MAGIC ## Daily activity by region

# COMMAND ----------

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_daily_region_activity AS
    SELECT
        CAST(event_time AS DATE)                              AS event_date,
        region,
        COUNT(*)                                              AS events,
        ROUND(MAX(magnitude), 1)                              AS max_magnitude,
        ROUND(AVG(magnitude), 2)                              AS avg_magnitude,
        SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END)       AS events_m5_plus,
        SUM(CASE WHEN tsunami_flag THEN 1 ELSE 0 END)         AS tsunami_flagged_events
    FROM {silver_table}
    WHERE event_type = 'earthquake'
    GROUP BY CAST(event_time AS DATE), region
""")
display(spark.sql(f"SELECT * FROM {catalog}.{schema}.gold_daily_region_activity ORDER BY event_date DESC, events DESC LIMIT 20"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Events by magnitude band

# COMMAND ----------

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_magnitude_bands AS
    SELECT
        CASE
            WHEN magnitude IS NULL THEN 'unknown'
            WHEN magnitude < 3 THEN '1: below 3'
            WHEN magnitude < 4 THEN '2: 3 to 3.9'
            WHEN magnitude < 5 THEN '3: 4 to 4.9'
            WHEN magnitude < 6 THEN '4: 5 to 5.9'
            WHEN magnitude < 7 THEN '5: 6 to 6.9'
            ELSE '6: 7 and above'
        END                              AS magnitude_band,
        COUNT(*)                         AS events,
        MIN(CAST(event_time AS DATE))    AS first_event_date,
        MAX(CAST(event_time AS DATE))    AS last_event_date
    FROM {silver_table}
    WHERE event_type = 'earthquake'
    GROUP BY 1
""")
display(spark.sql(f"SELECT * FROM {catalog}.{schema}.gold_magnitude_bands ORDER BY magnitude_band"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Event revisions
# MAGIC Silver keeps only the latest version of each event, so revision history is rebuilt from Bronze:
# MAGIC one row per event with the number of distinct versions, first and latest magnitude, and whether
# MAGIC it was revised. Versions are counted as distinct `updated` values because the extractor's overlap
# MAGIC window loads identical copies on purpose. Only events present in Silver are included.

# COMMAND ----------

bronze_table = f"{catalog}.{schema}.bronze_usgs_events"

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_event_revisions AS
    WITH versions AS (
        -- One row per (event, published version). The overlap window loads identical
        -- copies of the same version, so DISTINCT collapses them.
        SELECT DISTINCT
            get_json_object(raw_json, '$.id')                                   AS event_id,
            CAST(get_json_object(raw_json, '$.properties.updated') AS BIGINT)   AS updated_ms,
            CAST(get_json_object(raw_json, '$.properties.mag') AS DOUBLE)       AS magnitude,
            get_json_object(raw_json, '$.properties.status')                    AS review_status
        FROM {bronze_table}
    ),
    clean AS (
        -- Keep only events that made it into Silver, so quarantined junk is not counted.
        SELECT v.*
        FROM versions v
        WHERE v.event_id IS NOT NULL
          AND v.updated_ms IS NOT NULL
          AND v.event_id IN (SELECT event_id FROM {silver_table})
    )
    SELECT
        event_id,
        COUNT(DISTINCT updated_ms)                                  AS versions_seen,
        CAST(MIN(updated_ms) / 1000 AS TIMESTAMP)                   AS first_updated_at,
        CAST(MAX(updated_ms) / 1000 AS TIMESTAMP)                   AS last_updated_at,
        min_by(magnitude, updated_ms)                               AS first_magnitude,
        max_by(magnitude, updated_ms)                               AS latest_magnitude,
        ROUND(max_by(magnitude, updated_ms) - min_by(magnitude, updated_ms), 2) AS magnitude_change,
        min_by(review_status, updated_ms)                           AS first_status,
        max_by(review_status, updated_ms)                           AS latest_status,
        COUNT(DISTINCT updated_ms) > 1                              AS was_revised
    FROM clean
    GROUP BY event_id
""")

display(spark.sql(f"""
    SELECT
        COUNT(*)                                               AS events,
        SUM(CASE WHEN was_revised THEN 1 ELSE 0 END)           AS revised_events,
        ROUND(100 * AVG(CASE WHEN was_revised THEN 1 ELSE 0 END), 1) AS pct_revised,
        SUM(CASE WHEN magnitude_change <> 0 THEN 1 ELSE 0 END) AS magnitude_changed,
        MAX(versions_seen)                                     AS max_versions_seen
    FROM {catalog}.{schema}.gold_event_revisions
"""))

# COMMAND ----------

display(spark.sql(f"""
    SELECT * FROM {catalog}.{schema}.gold_event_revisions
    WHERE was_revised
    ORDER BY ABS(magnitude_change) DESC NULLS LAST, versions_seen DESC
    LIMIT 20
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Region summary
# MAGIC One row per region over the whole history: how active, how strong, and the strongest event.

# COMMAND ----------

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_region_summary AS
    SELECT
        region,
        COUNT(*)                                              AS events,
        COUNT(DISTINCT CAST(event_time AS DATE))              AS active_days,
        ROUND(AVG(magnitude), 2)                              AS avg_magnitude,
        ROUND(MAX(magnitude), 1)                              AS max_magnitude,
        max_by(event_id, magnitude)                           AS strongest_event_id,
        max_by(place, magnitude)                              AS strongest_event_place,
        max_by(event_time, magnitude)                         AS strongest_event_time,
        ROUND(AVG(depth_km), 1)                               AS avg_depth_km,
        SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END)       AS events_m5_plus,
        SUM(CASE WHEN tsunami_flag THEN 1 ELSE 0 END)         AS tsunami_flagged_events,
        SUM(COALESCE(felt_reports, 0))                        AS felt_reports,
        MIN(event_time)                                       AS first_event_time,
        MAX(event_time)                                       AS last_event_time
    FROM {silver_table}
    WHERE event_type = 'earthquake'
    GROUP BY region
""")
display(spark.sql(f"SELECT * FROM {catalog}.{schema}.gold_region_summary ORDER BY events DESC LIMIT 25"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Depth classes
# MAGIC Seismology convention: shallow below 70 km, intermediate 70 to 300 km, deep beyond 300 km.

# COMMAND ----------

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_depth_classes AS
    SELECT
        CASE
            WHEN depth_km IS NULL THEN '0: unknown'
            WHEN depth_km < 70    THEN '1: shallow (<70 km)'
            WHEN depth_km < 300   THEN '2: intermediate (70-300 km)'
            ELSE                       '3: deep (>=300 km)'
        END                                                   AS depth_class,
        COUNT(*)                                              AS events,
        ROUND(AVG(magnitude), 2)                              AS avg_magnitude,
        ROUND(MAX(magnitude), 1)                              AS max_magnitude,
        ROUND(AVG(felt_reports), 1)                           AS avg_felt_reports,
        SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END)       AS events_m5_plus
    FROM {silver_table}
    WHERE event_type = 'earthquake'
    GROUP BY 1
""")
display(spark.sql(f"SELECT * FROM {catalog}.{schema}.gold_depth_classes ORDER BY depth_class"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Significant events
# MAGIC Events of magnitude 5 or more, or with a PAGER alert, or a tsunami flag.

# COMMAND ----------

spark.sql(f"""
    CREATE OR REPLACE TABLE {catalog}.{schema}.gold_significant_events AS
    SELECT
        event_id, event_time, magnitude, magnitude_type, place, region,
        latitude, longitude, depth_km, significance, felt_reports,
        alert_level, tsunami_flag, review_status, detail_url
    FROM {silver_table}
    WHERE event_type = 'earthquake'
      AND (magnitude >= 5 OR alert_level IS NOT NULL OR tsunami_flag)
""")
display(spark.sql(f"SELECT * FROM {catalog}.{schema}.gold_significant_events ORDER BY magnitude DESC, event_time DESC LIMIT 25"))
