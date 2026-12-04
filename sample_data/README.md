# Sample data

Small files for testing the Databricks notebooks without calling the API. Each raw file has a matching manifest, and both need to be uploaded, or the reconciliation check in `04_checks` will report the difference.

| File | Rows | Contents | What it tests |
|---|---:|---|---|
| `raw/.../usgs_sample_1.ndjson` | 25 | 25 real USGS events | the normal load path: Bronze 25, Silver 25 |
| `raw/.../usgs_sample_2.ndjson` | 6 | 1 revision of `us6000u3lf` (M5.1 → M5.2), 1 exact duplicate of an event already loaded, 3 synthetic invalid records (missing id, latitude 123, no event time), 1 line that is not JSON | the `MERGE` updates only the newer version, the duplicate changes nothing, and the 4 bad rows go to quarantine with their reasons |
| `manifests/.../usgs_sample_*.json` | | `event_count` per raw file | Bronze row count = sum of manifest counts |

The folder layout (`raw/usgs/ingest_date=YYYY-MM-DD/`) mirrors the landing zone the extractor writes, so files can be uploaded into the volume at the same relative paths.
