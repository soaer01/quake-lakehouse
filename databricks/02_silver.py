# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 02 Silver: one clean, current row per earthquake
# MAGIC
# MAGIC Steps:
# MAGIC 1. Read only the Bronze rows that arrived since the last Silver run.
# MAGIC 2. Parse the JSON with an explicit schema and give every column a proper type.
# MAGIC 3. Send invalid rows to a quarantine table with the reason. They are not dropped silently.
# MAGIC 4. Keep the newest version of each event in the batch.
# MAGIC 5. `MERGE` into Silver: insert new events, update events whose record was revised.
# MAGIC
# MAGIC The source revises events after first publishing them (magnitude and location get
# MAGIC corrected), so the same `event_id` arrives more than once with a later `updated` time.
# MAGIC That is why this layer needs an upsert and cannot simply append.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

bronze_table = f"{catalog}.{schema}.bronze_usgs_events"
silver_table = f"{catalog}.{schema}.silver_earthquakes"
quarantine_table = f"{catalog}.{schema}.silver_earthquakes_quarantine"
state_table = f"{catalog}.{schema}.pipeline_state"

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Which Bronze rows are new?
# MAGIC `pipeline_state` stores the latest Bronze load time that Silver has processed.

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql import types as T
from pyspark.sql.window import Window


def read_watermark():
    if not spark.catalog.tableExists(state_table):
        return None
    row = spark.table(state_table).where(F.col("layer") == "silver").first()
    return row["last_bronze_ingested_at"] if row else None


watermark = read_watermark()
bronze = spark.table(bronze_table)
new_rows = bronze if watermark is None else bronze.where(F.col("_ingested_at") > F.lit(watermark))

batch_max = new_rows.agg(F.max("_ingested_at")).first()[0]
print("Silver watermark:", watermark, "| newest Bronze row in this batch:", batch_max)

if batch_max is None:
    dbutils.notebook.exit("No new Bronze rows. Nothing to do.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Parse and type
# MAGIC The schema is written out by hand. Schema inference would guess types from whatever
# MAGIC happens to be in the file, and the guess can change from one batch to the next.

# COMMAND ----------

event_schema = T.StructType([
    T.StructField("id", T.StringType()),
    T.StructField("properties", T.StructType([
        T.StructField("mag", T.DoubleType()),
        T.StructField("magType", T.StringType()),
        T.StructField("place", T.StringType()),
        T.StructField("time", T.LongType()),       # epoch milliseconds
        T.StructField("updated", T.LongType()),    # epoch milliseconds
        T.StructField("status", T.StringType()),
        T.StructField("type", T.StringType()),
        T.StructField("tsunami", T.IntegerType()),
        T.StructField("sig", T.IntegerType()),
        T.StructField("felt", T.IntegerType()),
        T.StructField("alert", T.StringType()),
        T.StructField("net", T.StringType()),
        T.StructField("url", T.StringType()),
    ])),
    T.StructField("geometry", T.StructType([
        T.StructField("coordinates", T.ArrayType(T.DoubleType())),   # [longitude, latitude, depth_km]
    ])),
])


def ms_to_timestamp(column):
    return (column / 1000).cast("timestamp")


# Region = the text after the last comma of `place`. USGS writes some regions as ANSS codes
# ("80 km W of Bayview, CA", "Delta, B.C., MX") and others with a " region" suffix ("Japan region"),
# so the same area would otherwise appear under two names. Offshore and ridge names
# ("south of the Fiji Islands", "Mid-Indian Ridge") are distinct seismic regions and are kept as-is.
REGION_CODES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico", "MX": "Mexico",
}
region_code_map = F.create_map(*[F.lit(x) for pair in REGION_CODES.items() for x in pair])


def normalise_region(place):
    last_part = F.trim(F.element_at(F.split(place, ","), -1))
    without_suffix = F.regexp_replace(last_part, r"\s+region$", "")
    return F.when(without_suffix == "", None).otherwise(
        F.coalesce(region_code_map[without_suffix], without_suffix)
    )


parsed = new_rows.withColumn("j", F.from_json("raw_json", event_schema))

typed = parsed.select(
    F.col("j.id").alias("event_id"),
    ms_to_timestamp(F.col("j.properties.time")).alias("event_time"),
    ms_to_timestamp(F.col("j.properties.updated")).alias("updated_at"),
    F.col("j.properties.mag").alias("magnitude"),
    F.col("j.properties.magType").alias("magnitude_type"),
    F.col("j.properties.place").alias("place"),
    normalise_region(F.col("j.properties.place")).alias("region"),
    F.col("j.geometry.coordinates")[1].alias("latitude"),
    F.col("j.geometry.coordinates")[0].alias("longitude"),
    F.col("j.geometry.coordinates")[2].alias("depth_km"),
    F.col("j.properties.status").alias("review_status"),
    F.col("j.properties.type").alias("event_type"),
    (F.col("j.properties.tsunami") == 1).alias("tsunami_flag"),
    F.col("j.properties.sig").alias("significance"),
    F.col("j.properties.felt").alias("felt_reports"),
    F.col("j.properties.alert").alias("alert_level"),
    F.col("j.properties.net").alias("source_network"),
    F.col("j.properties.url").alias("detail_url"),
    F.col("_ingested_at").alias("_bronze_ingested_at"),
    F.col("_source_file"),
    F.col("raw_json"),
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Validate. Invalid rows go to quarantine with a reason.

# COMMAND ----------

reject_reason = (
    F.when(F.col("event_id").isNull(), "missing id or unparseable JSON")
    .when(F.col("event_time").isNull(), "missing event time")
    .when(F.col("updated_at").isNull(), "missing updated time")
    .when(F.col("latitude").isNull() | F.col("longitude").isNull(), "missing coordinates")
    .when(~F.col("latitude").between(-90, 90) | ~F.col("longitude").between(-180, 180), "coordinates out of range")
    .when(F.col("magnitude").isNotNull() & ~F.col("magnitude").between(-2, 10), "magnitude out of range")
)

checked = typed.withColumn("_reject_reason", reject_reason)
valid = checked.where(F.col("_reject_reason").isNull()).drop("_reject_reason", "raw_json")
rejected = checked.where(F.col("_reject_reason").isNotNull()).select(
    "raw_json", "_source_file", "_bronze_ingested_at", "_reject_reason",
    F.current_timestamp().alias("_quarantined_at"),
)

rejected.write.mode("append").saveAsTable(quarantine_table)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Newest version of each event in this batch
# MAGIC The ordering ends with `_source_file` so that two rows with the same `updated_at`
# MAGIC and load time always resolve the same way. Without a full tie-breaker the row chosen
# MAGIC could differ between runs.

# COMMAND ----------

newest_first = Window.partitionBy("event_id").orderBy(
    F.col("updated_at").desc(), F.col("_bronze_ingested_at").desc(), F.col("_source_file").desc()
)
latest = (
    valid.withColumn("_rn", F.row_number().over(newest_first))
    .where(F.col("_rn") == 1)
    .drop("_rn")
    .withColumn("_silver_updated_at", F.current_timestamp())
)

print(
    "batch rows:", new_rows.count(),
    "| valid:", valid.count(),
    "| quarantined:", rejected.count(),
    "| distinct events after de-duplication:", latest.count(),
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Upsert into Silver
# MAGIC * New `event_id`: insert.
# MAGIC * Existing `event_id` and the incoming row is newer: update every column.
# MAGIC * Existing `event_id` and the incoming row is the same age or older: do nothing.
# MAGIC   This is what makes re-running a batch, or re-reading the overlap window, harmless.

# COMMAND ----------

if not spark.catalog.tableExists(silver_table):
    latest.write.saveAsTable(silver_table)
    print("Created", silver_table, "with", spark.table(silver_table).count(), "rows")
else:
    latest.createOrReplaceTempView("silver_updates")
    result = spark.sql(f"""
        MERGE INTO {silver_table} AS t
        USING silver_updates AS s
        ON t.event_id = s.event_id
        WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)
    display(result)   # rows affected, updated, inserted

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Record progress
# MAGIC Written last, so a failure above leaves the watermark where it was and the next run
# MAGIC processes the same Bronze rows again.

# COMMAND ----------

(
    spark.createDataFrame([("silver", batch_max)], "layer STRING, last_bronze_ingested_at TIMESTAMP")
    .write.mode("overwrite")
    .saveAsTable(state_table)
)
print("Silver rows:", spark.table(silver_table).count(), "| watermark now:", batch_max)

# COMMAND ----------

display(spark.table(silver_table).orderBy(F.col("updated_at").desc()).limit(20))
