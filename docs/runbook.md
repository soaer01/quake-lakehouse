# Runbook: reproduce the pipeline from zero

Each step lists what you should see. If your numbers differ, find out why before moving on.

## 1. Local extractor (about 30 minutes)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
$env:PYTHONPATH = "src"
python -m quake_lakehouse.extract
```

**Expect:** 20 tests pass. The extract writes `data/landing/raw/usgs/ingest_date=<today>/usgs_<run_id>.ndjson`, a matching manifest under `data/landing/manifests/`, and `data/state/usgs_watermark.json`. Run the extract a second time: only events changed since the watermark come back, often just a handful.

Settings are environment variables, all listed in [`.env.example`](../.env.example): `QUAKE_MIN_MAGNITUDE` (default 2.5), `QUAKE_FIRST_RUN_DAYS` (7), `QUAKE_LOOKBACK_DAYS` (30), `QUAKE_S3_BUCKET`, `QUAKE_DATABRICKS_VOLUME`.

## 2. Databricks Free Edition with the sample data (about half a day)

You can do this in the UI, or from the command line with [`scripts/dbx.py`](../scripts/dbx.py) (`deploy`, `run 00_setup`, `upload-sample 1`, `run-all`, `counts`).

1. **Import the project.** Run `python scripts/build_dbx_zip.py` and import `dist/quake-lakehouse-v6.zip` (Workspace > Import). It contains the pipeline notebooks, the extractor code (`00a_extractor_code`), the docs as notebooks and `90_load_sample_data`. Alternatives: a Git folder of this repository, or `python scripts/dbx.py deploy`.
2. **Run `00_setup`.** It creates the schema `workspace.quake`, the volume `landing`, and its folders. It also prints whether a notebook can reach the USGS API. On Free Edition it usually cannot, and that is expected.
3. **Load sample file 1.** Run `90_load_sample_data` with `sample = 1`. It writes `usgs_sample_1.ndjson` and its manifest into the landing volume. (By hand: upload `sample_data/raw/usgs/ingest_date=2026-11-16/usgs_sample_1.ndjson` into `raw/usgs/ingest_date=2026-11-16/`, and its manifest into `manifests/usgs/ingest_date=2026-11-16/`.)
4. **Run `01_bronze` → `02_silver` → `03_gold` → `04_checks`.**
   **Expect:** Bronze 25, Silver 25, quarantine 0, all checks pass.
5. **Load sample file 2** (`90_load_sample_data` with `sample = 2`) and run the four notebooks again.
   **Expect:** Bronze 31, Silver still 25. The `MERGE` reports 1 row updated and 0 inserted (`us6000u3lf` goes from M5.1 to M5.2). Quarantine holds 4 rows. In `04_checks`, the quarantine-share check **fails** (4 of 6 rows is over 5 %). That failure is intended. Set the widget `max_quarantine_pct` to 100 to see the rest pass.
6. **Run `02_silver` again with nothing new.**
   **Expect:** it exits with "No new Bronze rows. Nothing to do."
7. **Run `05_analysis`.** It is read-only, so you can run it any time after `03_gold`.

To start again from zero: `python scripts/dbx.py reset --yes` drops the whole schema.

## 3. AWS S3 (one to two hours)

Follow [aws_setup.md](aws_setup.md). In short: set a budget alert, create one private bucket, create an IAM user whose policy allows only writing to and listing that bucket, then run the extractor with `QUAKE_S3_BUCKET` set.

**Expect:** objects under `raw/usgs/ingest_date=.../` and `manifests/usgs/ingest_date=.../` in the S3 console.

## 4. Connect the extractor to Databricks

Create a personal access token. Set `DATABRICKS_HOST`, `DATABRICKS_TOKEN` and `QUAKE_DATABRICKS_VOLUME=/Volumes/workspace/quake/landing`, then run the extractor.

**Expect:** each run's file lands in S3 (the system of record) and in the volume (what Bronze reads).

## 5. Schedule

Jobs & Pipelines > Create job. Add five notebook tasks in order, `00b_extract` → `01_bronze` → `02_silver` → `03_gold` → `04_checks`, with a daily schedule and an email on failure. `00_setup` runs once by hand, and `05_analysis` is not part of the job.

`00b_extract` imports the extractor package. In the imported zip it loads it from `00a_extractor_code`; in a Git folder or a `dbx.py deploy` folder it uses `src/` directly. Its watermark lives in the `state` volume created by `00_setup`.
