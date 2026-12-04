# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 00b Extract: USGS API to the landing volume
# MAGIC
# MAGIC First task of the daily job. Runs the same extractor as `src/quake_lakehouse`, with its data
# MAGIC folder set to `/Volumes/<catalog>/<schema>`:
# MAGIC * raw files and manifests are written to the `landing` volume, where `01_bronze` reads them;
# MAGIC * the watermark is kept in the `state` volume, so each run asks only for changes since the last one.
# MAGIC
# MAGIC The watermark moves only after both files are written. A failed run leaves it unchanged and
# MAGIC fails the task, so the job stops before Bronze and the next run repeats the same request.

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("schema", "quake")
dbutils.widgets.text("min_magnitude", "2.5")
dbutils.widgets.text("lookback_days", "30")
dbutils.widgets.text("first_run_days", "7")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

# COMMAND ----------

# The extractor package lives in `src/`: one level up in a Git folder (repo/databricks/ next to
# repo/src/), next to the notebooks when deployed with `scripts/dbx.py deploy`, or in a temp folder
# written by `00a_extractor_code` when the workspace package zip was imported.
import os
import sys

candidates = [os.path.abspath(os.path.join(os.getcwd(), p)) for p in ("../src", "src")]
if "bundled_src_dir" in globals():
    candidates.append(bundled_src_dir)
src_dir = next((p for p in candidates if os.path.isdir(os.path.join(p, "quake_lakehouse"))), None)
if src_dir is None:
    raise FileNotFoundError(f"quake_lakehouse package not found in any of: {candidates}")
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)
print("Extractor code:", src_dir)

# COMMAND ----------

import logging
from datetime import datetime, timezone
from pathlib import Path

from quake_lakehouse import extract, usgs, watermark

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)

data_dir = Path(f"/Volumes/{catalog}/{schema}")
state_path = data_dir / "state" / "usgs_watermark.json"
min_magnitude = dbutils.widgets.get("min_magnitude")

config = extract.Config(
    data_dir=data_dir,
    lookback_days=int(dbutils.widgets.get("lookback_days")),
    first_run_days=int(dbutils.widgets.get("first_run_days")),
    min_magnitude=None if min_magnitude.lower() in ("", "none") else float(min_magnitude),
)

previous_ms = watermark.load(state_path)
manifest = extract.run(config, fetch=usgs.http_fetcher(), now=datetime.now(timezone.utc))
current_ms = watermark.load(state_path)


def as_time(ms):
    return None if ms is None else watermark.ms_to_datetime(ms).isoformat()


print("Watermark before:", as_time(previous_ms))
print("Watermark after: ", as_time(current_ms))
print("Events written:  ", manifest["event_count"], "| distinct ids:", manifest["distinct_event_ids"])

# COMMAND ----------

# MAGIC %md
# MAGIC ## Files from the latest runs

# COMMAND ----------

raw_root = f"/Volumes/{catalog}/{schema}/landing/raw/usgs"
latest_day = sorted(f.path for f in dbutils.fs.ls(raw_root))[-1]
display(dbutils.fs.ls(latest_day))
