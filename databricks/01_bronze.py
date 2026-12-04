# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 01 Bronze: raw files exactly as received
# MAGIC
# MAGIC * **Source:** newline-delimited JSON files in the landing volume, one earthquake event per line.
# MAGIC * **Target:** `bronze_usgs_events`, an append-only Delta table with one row per line.
# MAGIC * Nothing is parsed or cleaned. Each line is stored as a string with its source file and load
# MAGIC   time, so every later layer can be rebuilt from here.
# MAGIC * **Incremental:** Auto Loader checkpoints the files it has loaded, so no file is loaded twice.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

landing = f"/Volumes/{catalog}/{schema}/landing"
source_path = f"{landing}/raw/usgs/"
checkpoint_path = f"{landing}/_checkpoints/bronze_usgs_events"
bronze_table = f"{catalog}.{schema}.bronze_usgs_events"

# COMMAND ----------

from pyspark.sql import functions as F

rows_before = spark.table(bronze_table).count() if spark.catalog.tableExists(bronze_table) else 0

raw = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "text")      # one row per line, no parsing
    .schema("value STRING")
    .load(source_path)
    .select(
        F.col("value").alias("raw_json"),
        F.col("_metadata.file_path").alias("_source_file"),
        F.col("_metadata.file_modification_time").alias("_file_modified_at"),
        F.current_timestamp().alias("_ingested_at"),
    )
)

query = (
    raw.writeStream
    .option("checkpointLocation", checkpoint_path)
    .trigger(availableNow=True)               # process all new files, then stop (batch-style on serverless)
    .toTable(bronze_table)
)
query.awaitTermination()

rows_after = spark.table(bronze_table).count()
print(f"Bronze rows: {rows_before} -> {rows_after} (+{rows_after - rows_before})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Rows loaded per source file

# COMMAND ----------

display(
    spark.table(bronze_table)
    .groupBy("_source_file")
    .agg(F.count("*").alias("rows"), F.max("_ingested_at").alias("ingested_at"))
    .orderBy(F.col("ingested_at").desc())
)
