# Quake Lakehouse

![A seismograph trace of the daily USGS feed](docs/banner.svg)

An incremental lakehouse pipeline for the USGS global earthquake catalogue. One daily Databricks job extracts what changed from the USGS API, lands the raw files in a Unity Catalog volume, and turns them into Bronze, Silver and Gold Delta tables guarded by data-quality checks that fail the job when the data is wrong.

**Stack:** Python 3.12+ · PySpark and Spark SQL · Delta Lake (`MERGE`) · Auto Loader · Unity Catalog volumes · Databricks Free Edition (serverless) · AWS S3 and IAM · GitHub Actions

A personal learning project, built with AI assistance.

[![tests](https://github.com/soaer01/quake-lakehouse/actions/workflows/tests.yml/badge.svg)](https://github.com/soaer01/quake-lakehouse/actions/workflows/tests.yml)

![Overview page of the AI/BI dashboard: weekly KPIs, a world map of earthquakes by magnitude class, daily activity and the latest notable events](images/dashboard_1_overview.png)

---

## The problem

USGS publishes each earthquake as a JSON record and keeps **revising** it after first publication: magnitude, location and review status change, and the same event id returns with a later `updated` time. Re-downloading everything is wasteful; appending everything duplicates earthquakes. The pipeline therefore:

1. extracts only what changed since the last run (watermark plus overlap),
2. keeps every raw file exactly as received (**Bronze**),
3. keeps one current, validated row per earthquake (**Silver**, `MERGE` upsert),
4. builds tables shaped for questions (**Gold**),
5. reconciles every stage against the previous one and stops the job on any violation (**checks**).

## Architecture

```mermaid
flowchart LR
    API[USGS API] -->|"changes since watermark − 10 min"| EX[Extract task]
    EX --> VOL[(Landing volume)]
    EX <--> ST[(State volume: watermark)]
    API -.->|optional laptop run| S3[(S3 copy)]
    VOL -->|Auto Loader| BR[Bronze: raw lines]
    BR -->|parse · validate · dedupe · MERGE| SV[Silver: 1 row per event]
    BR -->|invalid rows + reason| QU[Quarantine]
    SV --> GD[Gold: 6 tables]
    BR & SV & QU & GD --> CH{14 checks}
    CH -->|any violation| FAIL[job fails, email]
    SV & GD --> AN[Analysis]
```

| Stage | Code | What it does | Why |
|---|---|---|---|
| Extract | [`00b_extract`](databricks/00b_extract.py) running [`src/quake_lakehouse/`](src/quake_lakehouse/) | Requests events updated after the stored watermark minus 10 minutes; writes one NDJSON file and one manifest (event count) per run into the landing volume; advances the watermark in the state volume only after both files are written. | A failed run repeats instead of skipping. The watermark comes from the data, not the clock. |
| Bronze | [`01_bronze`](databricks/01_bronze.py) | Auto Loader appends each new file once, one unparsed line per row, with source file and load time. | Everything downstream can be rebuilt from here. |
| Silver | [`02_silver`](databricks/02_silver.py) | Processes only new Bronze rows; explicit schema; invalid rows to quarantine with a reason; region names normalised; newest version per event; `MERGE` that updates only when the incoming version is newer. | Revisions and the deliberate overlap duplicates are absorbed; re-runs are harmless. |
| Gold | [`03_gold`](databricks/03_gold.py) | Rebuilds six tables: daily activity by region, magnitude bands, event revisions (from Bronze history), region summary, depth classes, significant events. | A revision can move an event between groups; a full rebuild is always correct and cheap at this size. |
| Checks | [`04_checks`](databricks/04_checks.py) | 14 queries that each count violations; results are appended to `dq_check_results` (failed runs included), then any non-zero count raises and fails the job. | Wrong data should stop the pipeline, not flow downstream. |
| Analysis | [`05_analysis`](databricks/05_analysis.py) | 18 read-only queries over Silver and Gold. | Shows what the tables answer. |

Table grains and write modes: [docs/architecture.md](docs/architecture.md).

![The daily Databricks job: extract → bronze → silver → gold → checks, all succeeded](images/job_graph.png)

Unity Catalog draws the lineage from the job's own reads and writes:

![Unity Catalog lineage from bronze_usgs_events through silver_earthquakes to the six Gold tables](images/lineage.png)

## Data-quality checks

| Kind | What is checked |
|---|---|
| Integrity | Silver not empty · one row per `event_id` · required columns not null · coordinates and magnitude in range · no event updated before it happened · no event in the future · regions are names, not codes · `review_status` is a known value |
| Reconciliation | Bronze rows = sum of manifest counts · every Bronze event id is in Silver or quarantine · Gold daily totals = Silver count · one revision row per Silver event |
| Operational | newest Bronze load under 48 h old · quarantined share of the latest load under 5 % |

<p>
  <img src="images/checks_passing.png" alt="All 14 checks with zero violations" width="49%">
  <img src="images/silver_merge.png" alt="The Silver MERGE and its inserted and updated row counts" width="49%">
</p>

## Results

From the run on Databricks Free Edition on 20 Nov 2026, covering events from 17 Oct to 17 Nov 2026, magnitude 2.5 and above.

**Pipeline**

| Bronze rows | Source files | Silver events | Quarantined | Reconciliation |
|---:|---:|---:|---:|---|
| 989 | 4 | 949 | 4 | Bronze = manifests (989); every Bronze id in Silver or quarantine; Gold sums to Silver |

The 4 quarantined rows come from a deliberately corrupted test file: 2 unparseable or missing id, 1 missing event time, 1 coordinates out of range. The test file also carried one revision (`us6000u3lf`, M5.1 → M5.2), which the `MERGE` applied as an update, and one exact duplicate, which it ignored.

**Earthquakes**

- 949 earthquakes, magnitude 2.5 to 7.0 (median 4.2); 111 of M5+ and 10 of M6+.
- Largest: **M7.0, 189 km ENE of Nagqu, China** (22 Oct, orange PAGER alert), then M6.6 Tual, Indonesia (16 Nov) and M6.5 Bonin Islands, Japan (25 Oct, depth 475 km).
- Most active: Alaska (271 events, mostly small: average M3.0) and **Vanuatu (134 events, 33 of them M5+)**.
- The Vanuatu sequence of 19–28 Oct produced up to 78 events within 100 km and 7 days of a single M6 shock. An M6.0 on 19 Oct was followed by an M6.3 a day later, so the first shock was a foreshock (negative Båth gap).
- Depth: 759 shallow (<70 km), 143 intermediate, 47 deep (≥300 km). Deep events were rarely felt: on average 1 "Did You Feel It?" report, against about 20 for shallow ones.
- M5+ earthquakes occurred every 6.3 hours on average (median 2.1 h, longest gap 43 h).
- **Revisions:** 7 of 949 events (0.7 %) were revised within the extraction window; one changed magnitude (by 0.1). 94 % of events were already reviewed.
- **Gutenberg-Richter b-value:** 1.02 ± 0.05 with completeness magnitude 4.5 (349 events), matching the global expectation of about 1. With Mc 2.5 the estimate collapses to 0.30, because below about M4.5 the catalogue holds mainly US regional networks. The magnitude histogram shows this as a dip between M3 and M4. The M4.5 figure was computed from the same 949 events; `05_analysis` now defaults to Mc 4.5.

## Dashboard and Genie

A six-page AI/BI dashboard reads Silver, Gold and `dq_check_results`. Each page answers one question; the counters compare the last complete week with the week before. A Genie space answers questions in plain English from trusted queries ([genie/genie_agent.md](genie/genie_agent.md)). The dashboard definition is in [dashboards/](dashboards/).

| When | Where |
|---|---|
| ![When: daily activity and time of day](images/dashboard_2_when.png) | ![Where: depth map and most active regions](images/dashboard_3_where.png) |
| **Strength and depth** | **Pipeline and data quality** |
| ![Strength and depth: magnitude distribution and Gutenberg–Richter](images/dashboard_4_strength_depth.png) | ![Pipeline page: 14 of 14 checks, freshness, rows per layer](images/dashboard_6_pipeline.png) |

<p>
  <img src="images/genie_checks.png" alt="Genie answering whether all checks passed in the latest run" width="49%">
  <img src="images/genie_bvalue.png" alt="Genie computing the Gutenberg–Richter b-value" width="49%">
</p>

More screenshots (job runs, Delta history, quarantine, dark mode, a filtered view) are in [images/](images/); how each was taken is in [docs/SCREENSHOTS.md](docs/SCREENSHOTS.md).

## Design decisions

- **Data-driven watermark with overlap.** It is the largest `updated` value seen, minus 10 minutes. Re-reading costs a few duplicates; skipping a record would cost correctness.
- **Watermark moves last**, after files are written and uploaded.
- **Bronze is unparsed and append-only**; later layers are rebuildable.
- **Explicit schema**, never inferred, so types cannot drift between batches.
- **Quarantine with reasons** instead of silent drops.
- **Idempotent `MERGE`**: update only when the incoming row is newer; deterministic tie-break on load time and source file.
- **Region normalisation**: USGS writes `CA`/`California` and `Japan region`/`Japan`; codes and suffixes are mapped to one name. Offshore and ridge names are distinct seismic regions and stay as they are.
- **Full Gold rebuild**; at scale this would become a rebuild of affected dates only.
- **Manifests** let the checks prove Bronze holds everything the extractor wrote.
- **Least-privilege S3**: the IAM user can write to and list one private bucket and cannot delete ([docs/aws_setup.md](docs/aws_setup.md)).
- **One extractor, two entry points.** The same tested package runs as the job's first task (`00b_extract`, watermark in a volume, no credentials outside Databricks) or from a laptop, which also copies each file to S3 through a least-privilege IAM user.

## Repository

```
src/quake_lakehouse/      extractor: API client with paging and retries, watermark, landing layout, S3/volume upload
tests/                    21 unit tests, no network (GitHub Actions workflow in .github/)
databricks/               notebooks 00–05; 00b_extract → 01–04 form the daily job
sample_data/              small raw files + manifests, including a deliberately corrupted one
scripts/dbx.py            deploy notebooks and src/, run and query via the Databricks CLI
scripts/build_dbx_zip.py  builds one Workspace > Import zip: notebooks, bundled extractor, docs, sample data
dashboards/               AI/BI dashboard definition (.lvdash.json) and the Genie Code prompts used to design it
genie/                    Genie space instructions and trusted queries
images/                   screenshots used in this README
docs/                     architecture.md · runbook.md (reproduce step by step) · aws_setup.md · SCREENSHOTS.md
```

## Running it

```powershell
pip install -r requirements.txt
python -m unittest discover -s tests -v
$env:PYTHONPATH = "src"; python -m quake_lakehouse.extract
```

Databricks: import `dist/quake-lakehouse-v6.zip` (built by `python scripts/build_dbx_zip.py`; a Git folder of this repository works too), run `00_setup` once, then schedule `00b_extract` → `01_bronze` → `02_silver` → `03_gold` → `04_checks` as one daily job with a failure email. Step-by-step instructions with expected numbers: [docs/runbook.md](docs/runbook.md).

## Status

| Part | State |
|---|---|
| Extractor | 21 unit tests pass; live incremental runs against the USGS API from a laptop on 16–17 Nov 2026 |
| Extract task in Databricks (`00b_extract`) | Runs as the first task of the daily job; the volume watermark carried a 3-day gap (26–28 Nov 2026) into one catch-up load of 355 rows |
| S3 landing | Least-privilege upload ran on 17 Nov 2026 |
| Notebooks 00–05 | Ran on Databricks Free Edition; results above are from the 20 Nov 2026 run |
| Daily scheduled job | `00b_extract` → `01_bronze` → `02_silver` → `03_gold` → `04_checks`, daily at 09:00 UTC with a failure email; scheduled runs succeeded 22–25 Nov and 29 Nov – 3 Dec 2026 |
| Checks | 14 of 14 passed in every run since 28 Nov 2026 (latest: 3 Dec 2026, 2,847 Silver earthquakes); every run is recorded in `dq_check_results` with its job run id |
| Dashboard and Genie | AI/BI dashboard over Silver, Gold and `dq_check_results`; Genie Agent with trusted queries ([genie/genie_agent.md](genie/genie_agent.md)) |

## Known limits

- Offset paging can miss or repeat a row if the catalogue changes mid-run; the overlap window covers this.
- Revisions to events older than the 30-day lookback are not picked up; deleted events are not handled.
- The watermark is a single file, so one extractor entry point should own it: the job task or a laptop, each with its own watermark.
- Free Edition has no external locations, so Bronze reads a volume copy rather than S3 directly.
- Free Edition has no SLA: the schedule produced no runs on 26–28 Nov 2026 while unpaused. A run that never starts cannot fail its freshness check, so a missed day shows only as the "hours since last load" counter on the dashboard; the watermark makes the next run catch up without loss.
- Magnitude types are mixed (`mb`, `ml`, `mww`, `md`) and treated as comparable in the analysis.
