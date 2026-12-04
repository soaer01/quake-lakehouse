# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 00 Setup
# MAGIC Creates the Unity Catalog schema and two volumes:
# MAGIC * `landing`: `raw/usgs` (event files), `manifests/usgs` (per-file event counts) and
# MAGIC   `_checkpoints` (Auto Loader state).
# MAGIC * `state`: the extractor's watermark, `usgs_watermark.json`.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.landing")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.state")

landing = f"/Volumes/{catalog}/{schema}/landing"
for folder in ("raw/usgs", "manifests/usgs", "_checkpoints"):
    dbutils.fs.mkdirs(f"{landing}/{folder}")

print("Landing volume:", landing)
print("State volume:  ", f"/Volumes/{catalog}/{schema}/state")
display(dbutils.fs.ls(landing))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Connectivity test
# MAGIC Databricks Free Edition restricts outbound internet to trusted domains. The `00b_extract`
# MAGIC task calls the USGS API from Databricks, so this cell confirms the API is reachable.

# COMMAND ----------

import urllib.request

url = "https://earthquake.usgs.gov/fdsnws/event/1/count?format=text&minmagnitude=6"
try:
    with urllib.request.urlopen(url, timeout=20) as response:
        print("USGS API reachable from this notebook. Response:", response.read().decode()[:50])
except Exception as exc:
    print("USGS API NOT reachable from this notebook:", type(exc).__name__, exc)
