# Genie Agent: "Ask the earthquake lakehouse"

Configuration of the Databricks **Genie Agent** (formerly Genie space) that answers plain-English questions over the pipeline's tables and is linked to the dashboard ("Ask Genie"). Recreate it with the values below.

## Tables

`workspace.quake.silver_earthquakes`, `gold_daily_region_activity`, `gold_region_summary`, `gold_significant_events`, `gold_event_revisions`, `gold_magnitude_bands`, `gold_depth_classes`, `dq_check_results`, `bronze_usgs_events`, `silver_earthquakes_quarantine`.

## Description

```text
Answers questions about global earthquakes (USGS catalogue, magnitude 2.5+, all times UTC) and about the health of the lakehouse pipeline that loads them daily (Bronze -> Silver -> Gold -> data-quality checks).
```

## General instructions

```text
Data and meaning
- silver_earthquakes has one current row per earthquake. Always filter event_type = 'earthquake' unless the user asks about other event types.
- All times are UTC. "Today", "this week" and "last N days" are relative to the newest event_time in silver_earthquakes, not the clock, because data arrives once a day.
- The catalogue only contains magnitude 2.5 and above. Say so when a user asks about small earthquakes.
- "Strong" or "significant" means magnitude >= 5; "major" means magnitude >= 6; "great" means >= 8.
- region is the country, US state or named sea/ridge area derived from the place text (for example 'California', 'Japan', 'south of the Fiji Islands'). Use place for the exact location of one event.
- Depth classes: shallow < 70 km, intermediate 70-300 km, deep >= 300 km.
- review_status 'automatic' = not yet checked by a seismologist; 'reviewed' = confirmed.
- alert_level is the USGS PAGER impact alert (green, yellow, orange, red); null means no alert.
- A revision is a later version of the same event_id; gold_event_revisions holds first vs latest magnitude.
- detail_url links to the USGS event page; include it when listing individual events.

Which table to use
- Counts and trends per day or region: gold_daily_region_activity and gold_region_summary.
- Lists of strong or alerted events: gold_significant_events.
- Anything per event (map, depth, time of day, network): silver_earthquakes.
- Pipeline questions ("is the data fresh", "did the checks pass", "how many rows were rejected"):
  dq_check_results (use the rows with the latest checked_at for "latest"), bronze_usgs_events._ingested_at for freshness,
  silver_earthquakes_quarantine._reject_reason for rejected rows.

Answers
- Round magnitudes to 1 decimal. Show times as 'YYYY-MM-DD HH:MM UTC'.
- For "how many" questions also state the date range the answer covers.
- Never show raw_json unless the user asks for raw records.
- For the Gutenberg-Richter b-value use the example query with completeness magnitude 4.5 and explain that below about M4.5 the global catalogue is incomplete.
```

## Example SQL queries (trusted assets)

Add each as an example query with its title. The `:parameters` make them trusted assets.

**Earthquakes in a region between two dates**
```sql
SELECT event_time, magnitude, place, depth_km, review_status, detail_url
FROM workspace.quake.silver_earthquakes
WHERE event_type = 'earthquake'
  AND region = :region
  AND event_time >= :start_date
  AND event_time < DATE_ADD(:end_date, 1)
ORDER BY magnitude DESC
```

**Strongest earthquakes above a magnitude**
```sql
SELECT event_time, magnitude, magnitude_type, place, region, depth_km, alert_level, detail_url
FROM workspace.quake.silver_earthquakes
WHERE event_type = 'earthquake' AND magnitude >= :min_magnitude
ORDER BY magnitude DESC, event_time DESC
LIMIT 25
```

**Most active regions**
```sql
SELECT region, events, events_m5_plus, max_magnitude, strongest_event_place, avg_depth_km
FROM workspace.quake.gold_region_summary
WHERE region IS NOT NULL
ORDER BY events DESC
LIMIT 15
```

**Daily earthquake counts with 7-day average**
```sql
WITH d AS (
  SELECT event_date, SUM(events) AS events, SUM(events_m5_plus) AS events_m5_plus
  FROM workspace.quake.gold_daily_region_activity
  GROUP BY event_date
)
SELECT event_date, events, events_m5_plus,
       ROUND(AVG(events) OVER (ORDER BY event_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS events_7d_avg
FROM d
ORDER BY event_date
```

**Aftershocks near an event**
```sql
WITH main AS (
  SELECT event_id, event_time, magnitude, place, latitude, longitude
  FROM workspace.quake.silver_earthquakes
  WHERE event_id = :event_id
)
SELECT a.event_time, a.magnitude, a.place,
       ROUND(2 * 6371 * ASIN(SQRT(POW(SIN(RADIANS(a.latitude - m.latitude) / 2), 2)
             + COS(RADIANS(m.latitude)) * COS(RADIANS(a.latitude))
             * POW(SIN(RADIANS(a.longitude - m.longitude) / 2), 2))), 1) AS distance_km
FROM main m
JOIN workspace.quake.silver_earthquakes a
  ON a.event_time > m.event_time
 AND a.event_time <= m.event_time + INTERVAL 7 DAYS
 AND a.event_id <> m.event_id
 AND a.event_type = 'earthquake'
WHERE 2 * 6371 * ASIN(SQRT(POW(SIN(RADIANS(a.latitude - m.latitude) / 2), 2)
      + COS(RADIANS(m.latitude)) * COS(RADIANS(a.latitude))
      * POW(SIN(RADIANS(a.longitude - m.longitude) / 2), 2))) <= 100
ORDER BY a.event_time
```

**Gutenberg-Richter b-value**
```sql
SELECT :completeness_magnitude AS completeness_magnitude,
       COUNT(*) AS events_used,
       ROUND(LOG10(EXP(1)) / (AVG(magnitude) - (:completeness_magnitude - 0.05)), 2) AS b_value,
       ROUND(LOG10(EXP(1)) / (AVG(magnitude) - (:completeness_magnitude - 0.05)) / SQRT(COUNT(*)), 2) AS b_value_std_error
FROM workspace.quake.silver_earthquakes
WHERE event_type = 'earthquake' AND magnitude >= :completeness_magnitude
```

**Latest data-quality run**
```sql
SELECT check, violations, result, checked_at, job_run_id
FROM workspace.quake.dq_check_results
WHERE checked_at = (SELECT MAX(checked_at) FROM workspace.quake.dq_check_results)
ORDER BY result, check
```

**Data freshness**
```sql
SELECT MAX(_ingested_at) AS last_bronze_load,
       ROUND((unix_timestamp(current_timestamp()) - unix_timestamp(MAX(_ingested_at))) / 3600, 1) AS hours_since_last_load,
       (SELECT MAX(event_time) FROM workspace.quake.silver_earthquakes) AS newest_event
FROM workspace.quake.bronze_usgs_events
```

Parameter defaults: `region` = `Alaska`, `start_date` / `end_date` = the last 7 days, `min_magnitude` = `5.0`, `event_id` = any M6+ event id, `completeness_magnitude` = `4.5`.

## Sample questions

```text
Where were the five strongest earthquakes this month?
Which regions had the most magnitude 5+ earthquakes?
How many earthquakes happened in Japan in the last 7 days?
Show daily earthquake counts with the 7-day average.
What share of earthquakes were deep (300 km or more)?
List the aftershocks of the largest earthquake.
What is the Gutenberg-Richter b-value?
How often does USGS revise an earthquake's magnitude?
Did all data-quality checks pass in the latest run?
How fresh is the data?
```

## Test questions and expected behaviour

| Question | Genie should |
|---|---|
| "How many earthquakes are there?" | count `silver_earthquakes` with `event_type = 'earthquake'` and state the date range |
| "Strongest earthquake in California" | filter `region = 'California'`, not `place LIKE '%CA%'` |
| "Earthquakes of magnitude 1" | say the catalogue starts at M2.5 |
| "Did the pipeline fail?" | read the latest `checked_at` in `dq_check_results` |
| "b-value" | use the trusted query with completeness magnitude 4.5 (answer labelled *Trusted*) |
