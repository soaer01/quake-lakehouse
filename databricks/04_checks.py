# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 04 Data-quality checks
# MAGIC
# MAGIC Each check is a query that returns the number of **violations**. Zero means pass.
# MAGIC If any check fails, the notebook raises an error, which fails the job and triggers the
# MAGIC failure email. A pipeline that finishes "successfully" with wrong data is worse than
# MAGIC one that stops.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

# Thresholds for the freshness and quarantine-share checks.
dbutils.widgets.text("max_bronze_age_hours", "48")
dbutils.widgets.text("max_quarantine_pct", "5")
max_bronze_age_hours = int(dbutils.widgets.get("max_bronze_age_hours"))
max_quarantine_pct = float(dbutils.widgets.get("max_quarantine_pct"))

# Set by the job as {{job.run_id}}; empty for interactive runs.
dbutils.widgets.text("job_run_id", "")
job_run_id = dbutils.widgets.get("job_run_id") or None

bronze = f"{catalog}.{schema}.bronze_usgs_events"
silver = f"{catalog}.{schema}.silver_earthquakes"
quarantine = f"{catalog}.{schema}.silver_earthquakes_quarantine"
results_table = f"{catalog}.{schema}.dq_check_results"
manifests_path = f"/Volumes/{catalog}/{schema}/landing/manifests/usgs/"

# COMMAND ----------

# Manifests are small JSON files the extractor writes next to each raw file,
# recording how many events it wrote. Pretty-printed, hence multiLine.
spark.read.option("multiLine", True).json(manifests_path).createOrReplaceTempView("manifests")

checks = {
    "silver is not empty":
        f"SELECT CASE WHEN COUNT(*) = 0 THEN 1 ELSE 0 END FROM {silver}",

    "silver has one row per event_id":
        f"SELECT COUNT(*) FROM (SELECT event_id FROM {silver} GROUP BY event_id HAVING COUNT(*) > 1)",

    "silver has no nulls in required columns":
        f"SELECT COUNT(*) FROM {silver} WHERE event_id IS NULL OR event_time IS NULL OR updated_at IS NULL "
        f"OR latitude IS NULL OR longitude IS NULL",

    "silver coordinates and magnitudes are in range":
        f"SELECT COUNT(*) FROM {silver} WHERE latitude NOT BETWEEN -90 AND 90 "
        f"OR longitude NOT BETWEEN -180 AND 180 OR magnitude NOT BETWEEN -2 AND 10",

    "no event was updated before it happened":
        f"SELECT COUNT(*) FROM {silver} WHERE updated_at < event_time",

    # Reconciliation 1: everything the extractor wrote reached Bronze.
    "bronze row count equals the sum of manifest event counts":
        f"SELECT ABS((SELECT COUNT(*) FROM {bronze}) - (SELECT COALESCE(SUM(event_count), 0) FROM manifests))",

    # Reconciliation 2: every event id in Bronze is accounted for downstream.
    "every bronze event id is in silver or quarantine":
        f"""SELECT COUNT(*) FROM (
                SELECT DISTINCT get_json_object(raw_json, '$.id') AS event_id FROM {bronze}
            ) b
            WHERE b.event_id IS NOT NULL
              AND NOT EXISTS (SELECT 1 FROM {silver} s WHERE s.event_id = b.event_id)
              AND NOT EXISTS (SELECT 1 FROM {quarantine} q
                              WHERE get_json_object(q.raw_json, '$.id') = b.event_id)""",

    # Integrity and operational checks.
    "no silver event is dated in the future":
        f"SELECT COUNT(*) FROM {silver} WHERE event_time > current_timestamp() + INTERVAL 1 HOUR",

    f"newest bronze load is less than {max_bronze_age_hours} hours old":
        f"""SELECT CASE WHEN MAX(_ingested_at) >= current_timestamp() - INTERVAL {max_bronze_age_hours} HOURS
                   THEN 0 ELSE 1 END
            FROM {bronze}""",

    f"quarantined share of the latest bronze batch is below {max_quarantine_pct}%":
        f"""WITH latest AS (SELECT MAX(_ingested_at) AS ts FROM {bronze}),
                 loaded AS (SELECT COUNT(*) AS n FROM {bronze} WHERE _ingested_at = (SELECT ts FROM latest)),
                 bad    AS (SELECT COUNT(*) AS n FROM {quarantine} WHERE _bronze_ingested_at = (SELECT ts FROM latest))
            SELECT CASE WHEN loaded.n > 0 AND 100.0 * bad.n / loaded.n >= {max_quarantine_pct}
                        THEN bad.n ELSE 0 END
            FROM loaded, bad""",

    "silver regions are names, not two-letter ANSS codes":
        f"SELECT COUNT(*) FROM {silver} WHERE region RLIKE '^[A-Z]{{2}}$'",

    "silver review_status is a known value":
        f"SELECT COUNT(*) FROM {silver} WHERE review_status NOT IN ('automatic', 'reviewed', 'deleted')",

    # Reconciliation 3: Gold adds up to Silver.
    "gold daily activity sums to the silver earthquake count":
        f"""SELECT ABS((SELECT COALESCE(SUM(events), 0) FROM {catalog}.{schema}.gold_daily_region_activity)
                     - (SELECT COUNT(*) FROM {silver} WHERE event_type = 'earthquake'))""",

    "gold event revisions has one row per silver event":
        f"""SELECT ABS((SELECT COUNT(*) FROM {catalog}.{schema}.gold_event_revisions)
                     - (SELECT COUNT(*) FROM {silver}))""",
}

# COMMAND ----------

results = []
for name, sql in checks.items():
    violations = spark.sql(sql).first()[0]
    results.append((name, int(violations), "PASS" if violations == 0 else "FAIL"))

display(spark.createDataFrame(results, "check STRING, violations LONG, result STRING"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Check history
# MAGIC Every run appends its results to `dq_check_results`, before the pass/fail decision below,
# MAGIC so failed runs are recorded too. One row per check per run.

# COMMAND ----------

from pyspark.sql import functions as F

(
    spark.createDataFrame(results, "check STRING, violations LONG, result STRING")
    .withColumn("checked_at", F.current_timestamp())
    .withColumn("job_run_id", F.lit(job_run_id).cast("string"))
    .write.mode("append")
    .saveAsTable(results_table)
)

display(spark.sql(f"""
    SELECT checked_at, job_run_id,
           SUM(CASE WHEN result = 'PASS' THEN 1 ELSE 0 END) AS passed,
           COUNT(*)                                         AS checks
    FROM {results_table}
    GROUP BY checked_at, job_run_id
    ORDER BY checked_at DESC
    LIMIT 10
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Quarantine summary (information, not a failure)

# COMMAND ----------

display(spark.sql(f"SELECT _reject_reason, COUNT(*) AS rows FROM {quarantine} GROUP BY _reject_reason ORDER BY rows DESC"))

# COMMAND ----------

failed = [name for name, violations, result in results if result == "FAIL"]
if failed:
    raise Exception("Data-quality checks failed: " + "; ".join(failed))
print(f"All {len(results)} checks passed.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## What the operational checks catch
# MAGIC * **Freshness:** no new data for longer than `max_bronze_age_hours`, e.g. the extractor stopped.
# MAGIC * **Quarantine share:** a source or schema change that suddenly makes many rows invalid.
