# Architecture

```mermaid
flowchart LR
    API[USGS earthquake API]
    API -.->|optional, from a laptop| LX[Python extractor<br/>local run]
    LX -->|boto3| S3[(AWS S3<br/>raw/ and manifests/)]
    LX -->|Databricks SDK| VOL

    subgraph Databricks job, daily
        API -->|"updatedafter = watermark - 10 min"| EX[00b_extract<br/>same extractor code]
        EX -->|raw/ and manifests/| VOL[(landing volume)]
        EX <-->|after files are written| WM[(state volume<br/>watermark)]
        VOL -->|Auto Loader, text| BR[Bronze<br/>one unparsed row per line]
        BR -->|parse, type, validate| SV[Silver<br/>one current row per event<br/>MERGE upsert]
        BR -->|invalid rows + reason| QU[Quarantine]
        SV -->|full rebuild| GD[Gold<br/>daily activity, magnitude bands,<br/>regions, depth, significant events]
        BR -->|revision history| GD
        VOL -->|manifests| CH[Checks]
        BR --> CH
        SV --> CH
        QU --> CH
        GD --> CH
        CH -->|any violation| FAIL[job fails, email sent]
    end
    SV --> AN[05_analysis<br/>read-only, run on demand]
    GD --> AN
```

## Where the extractor runs

The extractor is one Python package (`src/quake_lakehouse`) with two entry points:

* **In the daily job (`00b_extract`).** The USGS API is reachable from the workspace (the `00_setup` connectivity test, 20 Nov 2026). The notebook imports the package and sets its data folder to `/Volumes/<catalog>/<schema>`, so raw files and manifests land in the `landing` volume that Bronze reads, and the watermark is kept in the `state` volume. One schedule, one failure email, no credentials outside Databricks.
* **From a laptop (`python -m quake_lakehouse.extract`).** Same logic, plus a copy of each file to S3 with a least-privilege IAM user and an upload into the volume through the Databricks SDK.

The extract logic is unit-tested without a cluster in both cases. Databricks Free Edition does not support custom storage locations, so Bronze reads the volume rather than S3. On a paid workspace you would register the S3 bucket as an external location and point Bronze at `s3://...` directly; only `source_path` in `01_bronze` would change.

## Tables

| Table | Grain | Written by | Write mode |
|---|---|---|---|
| `landing` volume | one raw file and one manifest per extract run | `00b_extract` (or the laptop extractor) | new files only, never edited |
| `state` volume | `usgs_watermark.json` | `00b_extract` | overwritten after each successful extract |
| `bronze_usgs_events` | one line of a raw file | `01_bronze` | append, each file loaded once |
| `silver_earthquakes` | one earthquake (`event_id`) | `02_silver` | `MERGE`: insert new, update if newer |
| `silver_earthquakes_quarantine` | one rejected Bronze row | `02_silver` | append |
| `pipeline_state` | one row per layer | `02_silver` | overwrite |
| `gold_daily_region_activity` | date and region | `03_gold` | full rebuild |
| `gold_magnitude_bands` | magnitude band | `03_gold` | full rebuild |
| `gold_event_revisions` | one event (`event_id`), history from Bronze | `03_gold` | full rebuild |
| `gold_region_summary` | region | `03_gold` | full rebuild |
| `gold_depth_classes` | depth class (shallow / intermediate / deep) | `03_gold` | full rebuild |
| `gold_significant_events` | one M5+, alerted or tsunami-flagged event | `03_gold` | full rebuild |
| `dq_check_results` | one check in one `04_checks` run | `04_checks` | append, failed runs included |

`05_analysis` is read-only (temp view plus queries) and is not part of the scheduled job.
