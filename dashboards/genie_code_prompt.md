# Genie Code prompt for the Quake Lakehouse dashboard

The AI/BI dashboard was generated with **Genie Code** (the dashboard authoring agent) from the prompt below, then reviewed by hand. Paste the **master prompt** into Genie Code on a new, empty dashboard. If the agent stops before every page is built, continue with the **follow-up prompts**.

All tables are in `workspace.quake`. Change the catalog and schema in the prompt if yours differ.

---

## Master prompt

```text
Build a 4-page AI/BI dashboard named "Quake Lakehouse – Global Earthquakes".

CONTEXT
The data comes from an incremental Databricks lakehouse pipeline over the USGS earthquake catalogue
(magnitude 2.5 and above, all times UTC), refreshed by a daily job:
extract -> Bronze -> Silver (MERGE upsert) -> Gold -> 14 data-quality checks.
Tables (catalog workspace, schema quake):
- @silver_earthquakes: one current row per event. Columns: event_id, event_time, updated_at, magnitude,
  magnitude_type, place, region, latitude, longitude, depth_km, review_status ('automatic'/'reviewed'),
  event_type, tsunami_flag, significance, felt_reports, alert_level (PAGER: green/yellow/orange/red or null),
  source_network, detail_url, _bronze_ingested_at.
- @gold_daily_region_activity: event_date, region, events, max_magnitude, avg_magnitude, events_m5_plus, tsunami_flagged_events.
- @gold_region_summary: region, events, active_days, avg_magnitude, max_magnitude, strongest_event_place, strongest_event_time, avg_depth_km, events_m5_plus, felt_reports.
- @gold_magnitude_bands: magnitude_band (sortable text like '1: below 3'), events.
- @gold_depth_classes: depth_class (sortable text), events, avg_magnitude, max_magnitude, avg_felt_reports, events_m5_plus.
- @gold_significant_events: M5+, alerted or tsunami-flagged events with event_time, magnitude, magnitude_type, place, region, depth_km, alert_level, tsunami_flag, felt_reports, detail_url.
- @gold_event_revisions: event_id, versions_seen, first_magnitude, latest_magnitude, magnitude_change, was_revised.
- @bronze_usgs_events: raw lines; _source_file, _ingested_at.
- @silver_earthquakes_quarantine: rejected rows with _reject_reason.
- @dq_check_results: one row per data-quality check per run: check, violations, result ('PASS'/'FAIL'), checked_at, job_run_id.

RULES
- Only use the tables and columns listed above. Do not invent columns.
- Always filter silver_earthquakes to event_type = 'earthquake'.
- Use the SQL given below for each dataset exactly; name the datasets as given.
- Round magnitudes to 1 decimal, averages to 2, percentages to 1. Show times as UTC.
- Every widget gets a short title and a one-line description saying what it shows.
- Consistent colours: magnitude as a sequential scale (light = small, dark = large);
  PASS green, FAIL red; depth classes shallow / intermediate / deep in three distinct colours.

DATASETS
kpis:
  SELECT COUNT(*) AS earthquakes,
         SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END) AS m5_plus,
         SUM(CASE WHEN magnitude >= 6 THEN 1 ELSE 0 END) AS m6_plus,
         MAX(magnitude) AS max_magnitude,
         COUNT(DISTINCT region) AS regions,
         ROUND(100 * AVG(CASE WHEN review_status = 'reviewed' THEN 1 ELSE 0 END), 1) AS pct_reviewed,
         MAX(_bronze_ingested_at) AS last_loaded_at
  FROM workspace.quake.silver_earthquakes WHERE event_type = 'earthquake'

events:
  SELECT event_id, event_time, CAST(event_time AS DATE) AS event_date, HOUR(event_time) AS hour_utc,
         magnitude, magnitude_type, depth_km, region, place, latitude, longitude, review_status,
         alert_level, felt_reports, source_network, detail_url,
         CASE WHEN depth_km < 70 THEN 'shallow (<70 km)' WHEN depth_km < 300 THEN 'intermediate (70-300 km)'
              ELSE 'deep (>=300 km)' END AS depth_class
  FROM workspace.quake.silver_earthquakes WHERE event_type = 'earthquake' AND magnitude IS NOT NULL

daily:
  WITH d AS (SELECT event_date, SUM(events) AS events, SUM(events_m5_plus) AS events_m5_plus,
                    MAX(max_magnitude) AS max_magnitude
             FROM workspace.quake.gold_daily_region_activity GROUP BY event_date)
  SELECT event_date, events, events_m5_plus, max_magnitude,
         ROUND(AVG(events) OVER (ORDER BY event_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS events_7d_avg
  FROM d

regions:
  SELECT region, events, events_m5_plus, avg_magnitude, max_magnitude, strongest_event_place, avg_depth_km
  FROM workspace.quake.gold_region_summary WHERE region IS NOT NULL

magnitude_bands:
  SELECT magnitude_band, events FROM workspace.quake.gold_magnitude_bands

gutenberg_richter:
  WITH bins AS (SELECT ROUND(magnitude, 1) AS magnitude, COUNT(*) AS n
                FROM workspace.quake.silver_earthquakes
                WHERE event_type = 'earthquake' AND magnitude IS NOT NULL GROUP BY 1)
  SELECT magnitude,
         SUM(n) OVER (ORDER BY magnitude DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS events_at_or_above
  FROM bins

depth:
  SELECT depth_class, events, avg_magnitude, max_magnitude, avg_felt_reports, events_m5_plus
  FROM workspace.quake.gold_depth_classes

significant:
  SELECT event_time, magnitude, magnitude_type, place, region, depth_km, alert_level, tsunami_flag,
         felt_reports, detail_url
  FROM workspace.quake.gold_significant_events

aftershocks:
  WITH q AS (SELECT * FROM workspace.quake.silver_earthquakes WHERE event_type = 'earthquake'),
       main AS (SELECT event_id, event_time, magnitude, place, latitude, longitude FROM q WHERE magnitude >= 6),
       pairs AS (
         SELECT m.event_id AS main_id, a.magnitude AS after_magnitude,
                2 * 6371 * ASIN(SQRT(POW(SIN(RADIANS(a.latitude - m.latitude) / 2), 2)
                  + COS(RADIANS(m.latitude)) * COS(RADIANS(a.latitude))
                  * POW(SIN(RADIANS(a.longitude - m.longitude) / 2), 2))) AS distance_km
         FROM main m JOIN q a
           ON a.event_time > m.event_time AND a.event_time <= m.event_time + INTERVAL 7 DAYS
          AND a.event_id <> m.event_id)
  SELECT m.event_time, m.magnitude, m.place,
         COUNT(p.main_id) AS aftershocks_100km_7d,
         ROUND(MAX(p.after_magnitude), 1) AS largest_aftershock,
         ROUND(m.magnitude - MAX(p.after_magnitude), 1) AS bath_gap
  FROM main m LEFT JOIN pairs p ON p.main_id = m.event_id AND p.distance_km <= 100
  GROUP BY m.event_id, m.event_time, m.magnitude, m.place

revisions:
  SELECT CASE WHEN NOT was_revised THEN 'never revised'
              WHEN magnitude_change = 0 THEN 'revised, same magnitude'
              ELSE 'revised, magnitude changed' END AS revision_class,
         COUNT(*) AS events
  FROM workspace.quake.gold_event_revisions GROUP BY 1

pipeline:
  SELECT 'Bronze rows' AS layer, COUNT(*) AS row_count, 1 AS sort_order FROM workspace.quake.bronze_usgs_events
  UNION ALL SELECT 'Silver events', COUNT(*), 2 FROM workspace.quake.silver_earthquakes
  UNION ALL SELECT 'Quarantined', COUNT(*), 3 FROM workspace.quake.silver_earthquakes_quarantine
  UNION ALL SELECT 'Revised events', SUM(CASE WHEN was_revised THEN 1 ELSE 0 END), 4 FROM workspace.quake.gold_event_revisions

loads:
  SELECT CAST(_ingested_at AS DATE) AS load_date, COUNT(*) AS bronze_rows, COUNT(DISTINCT _source_file) AS files
  FROM workspace.quake.bronze_usgs_events GROUP BY 1

quarantine_reasons:
  SELECT _reject_reason, COUNT(*) AS rows FROM workspace.quake.silver_earthquakes_quarantine GROUP BY 1

dq_latest:
  SELECT check, violations, result, checked_at FROM workspace.quake.dq_check_results
  WHERE checked_at = (SELECT MAX(checked_at) FROM workspace.quake.dq_check_results)

dq_history:
  SELECT checked_at, job_run_id,
         SUM(CASE WHEN result = 'PASS' THEN 1 ELSE 0 END) AS passed,
         SUM(CASE WHEN result = 'FAIL' THEN 1 ELSE 0 END) AS failed
  FROM workspace.quake.dq_check_results GROUP BY checked_at, job_run_id

PAGES
Page 1 "Overview"
- Text header: title, subtitle "USGS catalogue M2.5+, incremental Databricks lakehouse, refreshed daily (UTC)".
- Counters (one row) from kpis: Earthquakes, M5+, M6+, Strongest (max_magnitude), Regions, Reviewed % (pct_reviewed), Last load (last_loaded_at).
- Point map from events: latitude/longitude, size = magnitude, colour = depth_class, tooltip place, magnitude, event_time. Full width.
- Line chart from daily: x event_date, y events and events_7d_avg; a second axis or separate bar for events_m5_plus.
- Horizontal bar from regions: top 15 regions by events, sorted descending, tooltip max_magnitude and strongest_event_place.

Page 2 "Seismicity"
- Bar from magnitude_bands: x magnitude_band sorted ascending, y events.
- Line from gutenberg_richter: x magnitude, y events_at_or_above with a LOG y-axis. Title "Frequency vs magnitude (Gutenberg-Richter)",
  description "Straight above about M4.5, the catalogue's completeness magnitude; slope b ≈ 1".
- Bar from depth: events per depth_class; tooltip avg_magnitude and avg_felt_reports.
- Scatter from events: x depth_km, y magnitude, colour depth_class.
- Bar from events: count of events by hour_utc (0-23).
- Table from aftershocks sorted by magnitude descending, title "Aftershock candidates after M6+ (100 km, 7 days)";
  description "Båth's law expects the largest aftershock about 1.2 below the main shock; a negative gap marks a foreshock".

Page 3 "Events"
- Table from significant: sorted by magnitude descending; detail_url shown as a link; alert_level coloured
  (green/yellow/orange/red).
- Pie or bar from revisions: events per revision_class, title "How often USGS revises an event".
- Table from events filtered to review_status = 'automatic', title "Awaiting review".

Page 4 "Pipeline & data quality"
- Counter from dq_latest: number of rows with result = 'PASS', title "Checks passing (latest run)", plus the total checks.
- Table from dq_latest: check, violations, result, with result coloured PASS green / FAIL red.
- Stacked bar from dq_history: x checked_at, y passed (green) and failed (red), title "Data-quality checks per run".
- Bar from pipeline: x layer sorted by sort_order, y row_count, title "Rows per layer".
- Bar from loads: x load_date, y bronze_rows, title "Rows loaded per day".
- Table from quarantine_reasons, title "Quarantined rows by reason".

FILTERS (global, applied to every page where the field exists)
- Date range on event_time / event_date for datasets events, daily, significant.
- Region (multi-select) for events and regions.
- Minimum magnitude (number, default 2.5) on magnitude for events and significant.

When finished, list every dataset and widget you created and any instruction you could not follow.
```

---

## Follow-up prompts

Use these one at a time if the master prompt was only partly applied.

```text
Page 2 "Seismicity" is missing or incomplete. Build it exactly as described in the master prompt, using the datasets magnitude_bands, gutenberg_richter, depth, events and aftershocks. The Gutenberg-Richter chart must use a logarithmic y-axis.
```

```text
Build page 4 "Pipeline & data quality" from the datasets dq_latest, dq_history, pipeline, loads and quarantine_reasons. Colour PASS green and FAIL red everywhere on this page.
```

```text
Connect the global filters: date range to events.event_time, daily.event_date and significant.event_time; region to events.region and regions.region; minimum magnitude to events.magnitude and significant.magnitude. Confirm which widgets each filter controls.
```

```text
Review the whole dashboard: every widget has a title and a one-line description, the axes are labelled with units (magnitude, km, UTC), counters are aligned in one row, and no widget uses a column that is not in its dataset. Fix anything that does not meet this, then list the changes.
```

```text
Beautify the dashboard: consistent spacing, the map full width on page 1, tables sized so that 10 rows show without scrolling, and the same sequential colour scale for magnitude on every page.
```

---

## Review checklist (by hand, after generation)

- [ ] The **Earthquakes** counter equals `SELECT COUNT(*) FROM workspace.quake.silver_earthquakes WHERE event_type = 'earthquake'`.
- [ ] The top region bar matches `SELECT region, events FROM workspace.quake.gold_region_summary ORDER BY events DESC LIMIT 5`.
- [ ] The Gutenberg-Richter y-axis is logarithmic.
- [ ] The latest-run checks table shows 14 rows.
- [ ] The date filter changes the map, the daily chart and the significant-events table.
- [ ] No dataset SQL differs from the prompt without a reason you understand.
