# Screenshots

The images the README and the project post use, what each one proves, and how to take it. Save them in `images/` with the file names below.

## How to take them

- **Browser:** Chrome or Edge, window maximised, zoom **67 %** for dashboard pages and **90 %** for everything else.
- **Theme:** light mode for all images, except the dark-mode dashboard set (C7, C8).
- **Capture:** Win + Shift + S, then crop.
- **Crop out:**
  - the address bar, which contains the workspace URL;
  - your e-mail and avatar (top right);
  - AWS account IDs and access-key IDs;
  - anything under "Users/<email>" in breadcrumbs.

  Blur what cannot be cropped. Paint or the Snipping Tool's highlighter works for this.
- **Export:** save as PNG, about 1600–2000 px wide.
- **Before you start:** take every image after a successful scheduled run, so the counters, checks and freshness agree with each other.

## A. Pipeline (proves it runs, daily, unattended)

| # | File | Where | What must be visible |
|---|---|---|---|
| A1 | `job_graph.png` | Jobs & Pipelines → the job → latest successful run → **Graph** | The five tasks `extract → bronze → silver → gold → checks`, all green, with durations |
| A2 | `job_runs.png` | the job → **Runs** tab | At least five runs on consecutive days, trigger **Scheduled**, all *Succeeded* |
| A3 | `job_schedule.png` | the job's right panel | Schedule (daily, 14:00 Asia/Karachi), **Failure** e-mail notification configured (blur the address), parameter `job_run_id = {{job.run_id}}` |
| A4 | `catalog_tables.png` | Catalog → `workspace` → `quake` | The table list (bronze, silver, quarantine, six gold tables, `dq_check_results`) and the `landing` and `state` volumes |
| A5 | `lineage.png` | Catalog → `silver_earthquakes` → **Lineage** → *See lineage graph* | Bronze → Silver → Gold arrows, generated automatically by Unity Catalog |
| A6 | `delta_history.png` | SQL editor: `DESCRIBE HISTORY workspace.quake.silver_earthquakes` | `MERGE` operations with `numTargetRowsUpdated` / `numTargetRowsInserted` in operationMetrics, one per day |

## B. Code and data quality (proves the engineering)

| # | File | Where | What must be visible |
|---|---|---|---|
| B1 | `silver_merge.png` | notebook `02_silver`, the MERGE cell and its output | The `MERGE … WHEN MATCHED AND s.updated_at > t.updated_at` code and the inserted/updated counts |
| B2 | `quarantine.png` | SQL: `SELECT _reject_reason, COUNT(*) FROM workspace.quake.silver_earthquakes_quarantine GROUP BY 1` | The three rejection reasons. This shows bad rows are kept, not dropped |
| B3 | `checks_passing.png` | notebook `04_checks` output from a job run (open the run's `checks` task) | The 14 checks with `0` violations and `PASS`, plus the "Check history" table |
| B4 | `tests_ci.png` | GitHub → **Actions** → latest *tests* run, after the first push | Green tick, "21 tests" in the log |
| B5 | `s3_landing.png` (optional) | AWS console → S3 → the bucket → `raw/usgs/…` | Date-partitioned prefixes with NDJSON files. Blur the bucket's account ID |

## C. Dashboard (proves the result is usable)

Use the published v4 dashboard (Tectonic theme), filters at their defaults. These were taken as full-page captures at 1920 px wide, once in light and once in dark mode, then cleaned: the workspace bar (search box, account menu) is cropped off the top, the floating Genie button that a full-page capture repeats down the page is removed, and the empty canvas below the last widget is trimmed. The unedited captures stay in `images/old/` (not committed: their file names contain the workspace URL).

| # | File | Page | What it shows |
|---|---|---|---|
| C1 | `dashboard_1_overview.png` | 1 · Overview | header band with filters, the four KPI tiles (with ▲/▼ changes), map with the magnitude and PAGER bars, daily earthquakes, latest notable earthquakes |
| C2 | `dashboard_2_when.png` | 2 · When | daily activity and time of day |
| C3 | `dashboard_3_where.png` | 3 · Where | depth map, most active regions, regions table |
| C4 | `dashboard_4_strength_depth.png` | 4 · Strength & depth | magnitude distribution and Gutenberg–Richter curve |
| C5 | `dashboard_5_events.png` | 5 · Event explorer | the notable-earthquakes table |
| C6 | `dashboard_6_pipeline.png` | 6 · Pipeline & data quality | "Checks passing 14 / 14", freshness, latest-run table, checks per run, rows per layer |
| C7 | `dashboard_<page>_dark.png` | every page above in dark mode | same crop as the light version |
| C8 | `dashboard_filtered.png`, `dashboard_filtered_dark.png` | 1 · Overview with Magnitude class = *4 Strong* and *5 Major* selected | every widget narrowed to 26 earthquakes. Shows interactivity |

## D. Genie (proves natural-language access)

| # | File | Where | What must be visible |
|---|---|---|---|
| D1 | `genie_checks.png` | Genie space, ask "Did all data-quality checks pass in the latest run?" | the answer table and the **Trusted** label with the SQL expanded |
| D2 | `genie_bvalue.png` | ask "What is the Gutenberg-Richter b-value?" | b ≈ 1.0 with completeness magnitude 4.5, labelled Trusted |

## Which images go where

| Use | Images |
|---|---|
| README, top | C1 (hero image) |
| README, "Architecture" | the Mermaid diagram already in the README (GitHub renders it), then A1 and A5 |
| README, "Data-quality checks" | B3, C6 |
| README, "Results" | C3, C4 |
| LinkedIn post (carousel, in this order) | C1 → A1 → A5 → B3 → C6 → D1 → C4 |
| LinkedIn "Featured" / project media | C1 and A1 |
| Résumé or portfolio site | C1 only |

## README snippet

After the images exist, add under the title:

```markdown
![Overview page of the AI/BI dashboard](images/dashboard_1_overview.png)
```

and in the relevant sections:

```markdown
![Daily job: extract → bronze → silver → gold → checks](images/job_graph.png)
![Unity Catalog lineage from Bronze to Gold](images/lineage.png)
![All 14 data-quality checks passing](images/checks_passing.png)
```
