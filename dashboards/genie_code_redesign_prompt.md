# Genie Code prompts: dashboard design pass

Second pass on the **USGS Earthquake Intelligence** dashboard, after a review of the first version (screenshots in `images/`). The first version worked but had inconsistent colours, three definitions of "significant", the same map and table repeated on several pages, unreadable units and a data-quality page without the pipeline's own checks.

> The colours, layout and typography in this file were replaced by the visual redesign in [genie_code_design_v3_prompts.md](genie_code_design_v3_prompts.md). The content and data rules here still apply: the shared dataset, `is_notable`, the filters, the page‑6 datasets and the number formats.

Send the prompts **in order, one per message**, in Genie Code on the existing dashboard. Prompt 0 sets the rules. Every later prompt refers to them as "the design system". If you start a new Genie Code conversation part-way, paste prompt 0 again first.

---

## Prompt 0: design system and audit (no changes yet)

```text
We are doing a design pass on this dashboard. Do not change anything in this message.
First, list every page, widget (with its dataset) and dataset. Then confirm you will apply this design system to every page in the following messages.

DESIGN SYSTEM

1. One magnitude scale everywhere (USGS naming). Use this exact expression for every magnitude class:
   CASE WHEN magnitude < 4.0 THEN '1 Minor (<4.0)'
        WHEN magnitude < 5.0 THEN '2 Light (4.0–4.9)'
        WHEN magnitude < 6.0 THEN '3 Moderate (5.0–5.9)'
        WHEN magnitude < 7.0 THEN '4 Strong (6.0–6.9)'
        ELSE '5 Major (7.0+)' END AS magnitude_class
   Colours, always the same: Minor #9DC3E6, Light #F2C14E, Moderate #F08A24, Strong #D7301F, Major #6A1B9A.
   Remove every other magnitude grouping (3-class "severity", 7-class histogram, "M<2.0" legend text).

2. One depth scale: shallow (<70 km) #9ECAE1, intermediate (70–300 km) #4292C6, deep (≥300 km) #08306B.

3. PAGER alert colours: green #2CA02C, yellow #F2C80F, orange #FF7F0E, red #D62728.
   NULL alert is shown as 'No PAGER alert' in grey #BDBDBD, never as the default blue and never as the word "Null".

4. Check results: PASS #2E7D32, FAIL #C62828. Review status: reviewed #2E7D32, automatic #F2C14E.

5. One definition of "notable earthquake", used everywhere (it is the gold table):
   workspace.quake.gold_significant_events = magnitude ≥ 5.0 OR a PAGER alert OR a tsunami flag.
   Rename every KPI or title that says "significant" with another rule. The USGS `significance` score may be shown
   as a column, but never used to define a count.

6. Number formats: counts with thousands separators and no K/M abbreviation below 100,000 (1,931 not 1.9K);
   magnitude 1 decimal; depth whole km with the unit in the header; percentages 1 decimal with %;
   durations in hours or days (never thousands of minutes); timestamps 'YYYY-MM-DD HH:mm UTC'.

7. Text: each page has one header text box of at most two short lines: the question the page answers, then
   "Times UTC · source USGS · refreshed daily". No other text box repeats the source.
   Widget titles stay as short questions; subtitles are one line and name the unit.
   Tables use friendly column headers (Time (UTC), Place, Magnitude, Depth (km), PAGER alert, Status, USGS page)
   and show the link as the text "Open" instead of the full URL.

8. Layout: at most 4 counters per row, all the same height; charts two per row; tables full width.
   No chart, map or table appears on more than one page.

9. Honest charts: count axes start at 0; bars and the moving-average line share one y-axis;
   averages per region only for regions with at least 10 events and never for a NULL region;
   no monthly comparisons while the history is shorter than three full months (use weeks, and only complete weeks).

10. Maps: use the Point map visualization (Coordinates = Longitude/Latitude), which draws the points on a real world map.
    No size encoding; colour by one class field; rows ordered by magnitude ascending so the strongest events are drawn on top.
    A longitude/latitude scatter is not a map and is not used.

When you reply, list the pages and widgets and any rule you cannot apply with the widget types available.
```

---

## Prompt 0b: foundations (one shared event dataset, filters, maps)

The audit after prompt 0 showed four competing magnitude groupings (`severity_bucket`, `magnitude_tier`, `magnitude_category`, `magnitude_bin`). It also showed that global filters reach only `silver_earthquakes`, and that the agent has no pass/fail data to work with. Fix those at the dataset level once, before rebuilding pages.

```text
Before rebuilding any page, set up the foundations. Make these changes now.

1. Replace the SQL of the dataset "silver_earthquakes" with exactly this, so every event widget shares the same derived columns:

SELECT *,
       CAST(event_time AS DATE)                      AS event_date,
       CAST(date_trunc('WEEK', event_time) AS DATE)  AS week_start,
       HOUR(event_time)                              AS hour_utc,
       CASE WHEN magnitude < 4.0 THEN '1 Minor (<4.0)'
            WHEN magnitude < 5.0 THEN '2 Light (4.0–4.9)'
            WHEN magnitude < 6.0 THEN '3 Moderate (5.0–5.9)'
            WHEN magnitude < 7.0 THEN '4 Strong (6.0–6.9)'
            ELSE '5 Major (7.0+)' END                AS magnitude_class,
       CASE WHEN depth_km < 70  THEN '1 Shallow (<70 km)'
            WHEN depth_km < 300 THEN '2 Intermediate (70–300 km)'
            ELSE '3 Deep (≥300 km)' END              AS depth_class,
       COALESCE(alert_level, 'No PAGER alert')       AS pager_alert,
       COALESCE(magnitude >= 5.0 OR alert_level IS NOT NULL OR tsunami_flag, FALSE) AS is_notable,
       CASE WHEN tsunami_flag THEN 'Yes' ELSE 'No' END AS tsunami
FROM workspace.quake.silver_earthquakes
WHERE event_type = 'earthquake' AND magnitude IS NOT NULL

   is_notable is the same rule as workspace.quake.gold_significant_events, so "Notable earthquakes" = COUNT where is_notable.

2. Delete the columns severity_bucket, magnitude_tier, magnitude_category and magnitude_bin from every dataset, and repoint every widget
   that used them to magnitude_class (colours from the design system). Give the Top-10 Strongest, Top-10 Deepest and
   Top 15 Significant Events datasets the same magnitude_class, depth_class and pager_alert expressions.

3. On pages 1–5, build counts, trends and region rankings by aggregating the silver_earthquakes dataset inside the widget,
   not from gold tables, so the global filters apply to them. Keep a gold-table dataset only where a widget cannot aggregate
   (for example "strongest place per region"), and say "all dates" in that widget's subtitle.

4. Global filters (replace the current set):
   Event date range (event_time) · Magnitude range (magnitude) · Depth range (depth_km) · Magnitude class (magnitude_class, multi-select) ·
   Region (region, multi-select) · PAGER alert (pager_alert) · Tsunami (tsunami).
   Remove the old "Magnitude Tier" filter. Bind each filter to every dataset that has the field.
   Do not bind any filter to the pipeline datasets that page 6 will add (dq_latest, dq_history, freshness, layers, loads, update_window).

5. Maps: do NOT encode size (sizing by magnitude is what produced the overlapping blobs). Colour by magnitude_class on page 1
   and by depth_class on page 3. Feed the maps from a dataset "map_events" = the silver_earthquakes SQL above with
   ORDER BY magnitude ASC, so the strongest events are drawn last. (Prompt 1b turns the maps into Point maps with a world basemap.)

6. Counters with times: use the preset date-time format that includes hours and minutes.

7. Run SELECT COUNT(*) FROM workspace.quake.dq_check_results and tell me whether the table exists and how many rows it has.
   Do not build any page-6 widget yet.

Reply with the datasets you changed, the widgets you repointed, the final filter list with their bindings, and the result of step 7.
```

If step 7 reports that `dq_check_results` does not exist, the workspace runs an older `04_checks`. Re-import `04_checks` from the latest package (it appends every run's results to that table), add the task parameter `job_run_id = {{job.run_id}}` to the job's checks task, and run the job once before prompt 6.

---

## Prompt 1: page 1 "Overview" (answer the main questions in ten seconds)

```text
Apply the design system to page 1 and rebuild it as follows. Rename the page "1 · Overview".

- Header text box (two lines): "How active has the planet been, and what stood out?" / "Times UTC · source USGS · refreshed daily".
- Counters, one row of 4:
  Earthquakes (count, full number) · Notable earthquakes (COUNT where is_notable) · Strongest (max magnitude, 1 decimal, subtitle = its place) · Last pipeline load (MAX(_bronze_ingested_at), 'YYYY-MM-DD HH:mm UTC').
- Full width: the world map from map_events, coloured by magnitude_class (design system colours), no size encoding, tooltip place, magnitude, depth, time.
  This is the only all-events map in the dashboard.
- Left: "Daily earthquakes" — bars = events per day, line = 7-day average, SAME y-axis. Exclude today's incomplete day.
- Right: "How strong were they?" — bar of events per magnitude_class, sorted by class, with the class colours and the count shown in the tooltip.
- Full width: "Latest notable earthquakes" — table of the 10 most recent rows from gold_significant_events:
  Time (UTC), Place, Magnitude (coloured by magnitude_class), Depth (km), PAGER alert (coloured, 'No PAGER alert' for NULL), USGS page ("Open").
- Remove the long intro paragraph, the "Average Depth" and "Average Magnitude" counters and the old 3-class magnitude bar.
```

## Prompt 1b: real world map behind the points

AI/BI dashboards have a **Point map** visualization (one of three map types, with Choropleth and Path map). It places each event on a world basemap, so coastlines and countries are visible. The page‑1 map is still a longitude/latitude scatter because Genie assumed no map widget existed. Send this before prompt 2:

```text
The world map on page 1 is a scatter of longitude vs latitude, so there is no real map behind the points.
AI/BI dashboards have a Point map visualization (map types: Choropleth map, Point map, Path map).
Look it up with Get Viz Type Definition (it may be listed as a point/symbol map rather than "point map").

1. Replace the page-1 scatter with a Point map in the same position and size, full width, about 1.5x its current height:
   - dataset map_events (ORDER BY magnitude ASC, so strong events are drawn on top)
   - Coordinates: Longitude = longitude, Latitude = latitude
   - Color: magnitude_class, with the design-system class colours
   - Size: none
   - Tooltip: place, magnitude (1 decimal), depth_km, event_time ('YYYY-MM-DD HH:mm UTC'), pager_alert
   - Title "Where did they happen?", subtitle "Each dot is one earthquake · colour = magnitude class · zoom and pan to explore"
2. Check that all 7 global filters still apply to map_events.
3. Fetch the render data and confirm the widget draws a basemap and every non-null coordinate pair.

If the Point map type is not in your widget definitions, do not keep or rebuild the scatter: tell me, and I will convert the widget
in the editor by hand. Then do not change that widget's type again in later prompts.
```

**If Genie can't create it, do it by hand (about 2 minutes):**

1. Open the dashboard in **Edit** mode and click the page‑1 map widget.
2. In the configuration panel on the right, change **Visualization** to **Point map**.
3. **Coordinates:** choose *Longitude/Latitude*, then set Longitude = `longitude` and Latitude = `latitude`.
4. **Color:** click **+** and pick `magnitude_class`. Set the five class colours from the design system: Minor `#9DC3E6`, Light `#F2C14E`, Moderate `#F08A24`, Strong `#D7301F`, Major `#6A1B9A`.
5. **Size:** leave it empty.
6. **Tooltip:** add `place`, `magnitude`, `depth_km`, `event_time` and `pager_alert`, if the panel offers a tooltip field.
7. Drag the bottom edge so the map is about 1.5 times taller. Then **Publish**.
8. Tell Genie: "I converted the page-1 map to a Point map by hand. Keep its type in later prompts."

A choropleth by country is not used. `region` mixes countries, US states and sea or ridge names ("south of the Fiji Islands"), so many events would match no country shape and silently disappear.

## Prompt 2: page 2 "Trends" (when)

```text
Apply the design system to page 2 and rebuild it. Rename it "2 · When".

- Header: "When do earthquakes happen, and is activity changing?" / "Times UTC · source USGS · refreshed daily".
- Counters (4): Average per day · Busiest day (count and date in the subtitle) · Quietest day · M5.0+ per week (average).
- Full width: "Weekly earthquakes by magnitude class" — stacked columns per complete week (week starts Monday),
  stacked by magnitude_class with the design system colours. Drop the first and the current week if they are incomplete.
- Left: "Share of each class per week" — the same data as a 100% stacked column, so the small Strong/Major classes are visible.
- Right: "Time of day (UTC)" — events per hour 0–23, single neutral colour #4C78A8, subtitle "Natural earthquakes show no daily rhythm; reporting does not depend on time of day".
- Remove: the monthly bar, the monthly severity stack, the daily line (it is on page 1), and the duplicate "Total Earthquakes" counter.
```

## Prompt 3: page 3 "Where"

```text
Apply the design system to page 3 and rebuild it. Rename it "3 · Where".

- Header: "Where are earthquakes concentrated, and how deep are they there?" / "Times UTC · source USGS · refreshed daily".
- Full width: a Point map (same widget type as page 1, NOT a scatter) of all events from map_events, Coordinates = longitude/latitude,
  coloured by depth_class (design system depth colours), no size encoding, tooltip place, depth_km, magnitude, event_time.
  Title "How deep were they?", subtitle "Deep events trace subducting plates (Tonga–Fiji, Japan, South America)".
  (Page 1 colours by magnitude; this page by depth.) If you made the page-1 Point map by hand, duplicate that widget and change only colour, title and tooltip.
- Left: "Most active regions" — top 12 regions by events (aggregated from silver_earthquakes so filters apply), horizontal bars stacked by magnitude_class.
- Right: "Strongest earthquake per region" — top 12 regions by max magnitude shown as a DOT plot or a table
  (Region, Max magnitude, Place, Date), NOT bars starting at 0, so 6.1 vs 7.0 is readable.
- Left: "Regions with the most M5.0+ earthquakes" — top 12, bars in the Moderate colour.
- Right: "Average depth by region" — only regions with ≥ 10 events and region IS NOT NULL, top 12 by average depth,
  bars in the deep-blue colour, tooltip shows the event count.
- Remove the significant-events table from this page (it lives on page 5).
- Note in the subtitle of the region charts: "Region = last part of the USGS place text, not an official boundary".
```

## Prompt 4: page 4 "How strong and how deep"

```text
Apply the design system to page 4 and rebuild it. Rename it "4 · Strength & depth".

- Header: "How strong and how deep are recorded earthquakes?" / "Times UTC · source USGS · refreshed daily".
- Counters (4): Median magnitude · Median depth (km) · Deepest event (km, place in subtitle) · Share deeper than 300 km (%).
- Left: "Magnitude distribution" — events per 0.5-magnitude bin (2.5, 3.0, … 7.0), columns coloured by magnitude_class.
  Subtitle: "Two peaks: US networks report small events, the global network mainly M4+".
- Right: "Frequency vs magnitude (Gutenberg–Richter)" — line of events at or above each magnitude (0.1 steps), LOG y-axis.
  Subtitle: "Straight above ≈M4.5; slope b ≈ 1 as expected for global seismicity".
- Left: "Depth vs magnitude" — scatter, x = depth (km), y = magnitude, colour = magnitude_class, opacity 0.5, no felt-report colour scale.
- Right: "Magnitude class by depth" — 100% stacked bar per depth class, stacked by magnitude_class.
- Full width: "Magnitude types" — horizontal bar of events per magnitude_type with a one-line subtitle:
  "ml/md = local networks (small events), mb = body-wave (global), mww = moment magnitude (large events)".
- Remove: the page-level Depth Category and Review Status filters (global filters cover this), the severity × PAGER chart
  (PAGER moves to page 5), and the 1.47K-style counters.
```

## Prompt 5: page 5 "Event explorer"

```text
Apply the design system to page 5 and rebuild it. Rename it "5 · Event explorer".

- Header: "Look up individual earthquakes" / "Times UTC · source USGS · refreshed daily".
- Counters (4): Notable earthquakes · With a PAGER alert · Tsunami-flagged · Felt reports (sum).
- Left: "Top 10 strongest" — horizontal bars labelled "Place · date", x-axis starting at 2.5 (not 0) or a dot plot, coloured by magnitude_class.
- Right: "Top 10 deepest" — horizontal bars labelled "Place · date", deep-blue colour, x in km from 0.
- Full width: "Notable earthquakes over time" — scatter of silver_earthquakes where is_notable, x = time, y = magnitude,
  colour = pager_alert (design system, NULL = 'No PAGER alert' grey), small fixed marker size, y-axis from 4.5 to 7.5, no clipping at the edges.
- Full width: "All notable earthquakes" — the ONE detailed table in the dashboard, from silver_earthquakes where is_notable, with search:
  Time (UTC), Place, Region, Magnitude (coloured), Depth (km), PAGER alert (coloured), Tsunami (Yes/No), Felt reports, USGS page ("Open").
  Sort by magnitude descending by default, 15 rows per page.
- Remove the M≥5.0 map (page 1 and 3 have maps) and the second copy of the significance table.
```

## Prompt 6: page 6 "Pipeline & data quality"

```text
Apply the design system to page 6 and rebuild it around the lakehouse pipeline. Rename it "6 · Pipeline & data quality".
Create these datasets exactly (replace older ones that do the same job):

dq_latest:
  SELECT check, violations, result, checked_at FROM workspace.quake.dq_check_results
  WHERE checked_at = (SELECT MAX(checked_at) FROM workspace.quake.dq_check_results)

dq_history:
  SELECT checked_at, SUM(CASE WHEN result = 'PASS' THEN 1 ELSE 0 END) AS passed,
         SUM(CASE WHEN result = 'FAIL' THEN 1 ELSE 0 END) AS failed
  FROM workspace.quake.dq_check_results GROUP BY checked_at

freshness:
  SELECT MAX(_ingested_at) AS last_load,
         ROUND((unix_timestamp(current_timestamp()) - unix_timestamp(MAX(_ingested_at))) / 3600, 1) AS hours_since_last_load
  FROM workspace.quake.bronze_usgs_events

layers:
  SELECT 'Bronze rows' AS layer, COUNT(*) AS row_count, 1 AS sort_order FROM workspace.quake.bronze_usgs_events
  UNION ALL SELECT 'Silver events', COUNT(*), 2 FROM workspace.quake.silver_earthquakes
  UNION ALL SELECT 'Quarantined', COUNT(*), 3 FROM workspace.quake.silver_earthquakes_quarantine
  UNION ALL SELECT 'Revised events', SUM(CASE WHEN was_revised THEN 1 ELSE 0 END), 4 FROM workspace.quake.gold_event_revisions

loads:
  SELECT CAST(_ingested_at AS DATE) AS load_date, COUNT(*) AS bronze_rows, COUNT(DISTINCT _source_file) AS files
  FROM workspace.quake.bronze_usgs_events GROUP BY 1

update_window:
  SELECT CASE WHEN h < 1 THEN '1 under 1 h' WHEN h < 24 THEN '2 1–24 h' WHEN h < 168 THEN '3 1–7 days' ELSE '4 over 7 days' END AS time_to_last_update,
         COUNT(*) AS events
  FROM (SELECT (unix_timestamp(updated_at) - unix_timestamp(event_time)) / 3600 AS h
        FROM workspace.quake.silver_earthquakes WHERE event_type = 'earthquake')
  GROUP BY 1

Layout:
- Header: "Is the pipeline healthy, and how complete is the source data?" / "Checks run after every daily load".
- Counters (4): Checks passing in the latest run (e.g. "14 / 14", green when all pass) · Hours since last load (freshness) ·
  Quarantined rows · Revised events.
- Full width: "Latest data-quality run" — table check, violations, result (PASS/FAIL coloured), sorted with FAIL first.
- Left: "Checks per run" — stacked columns from dq_history, passed green, failed red.
- Right: "Rows per layer" — bars from layers sorted by sort_order.
- Left: "Rows loaded per day" — columns from loads.
- Right: "Quarantined rows by reason" — bars or table from silver_earthquakes_quarantine grouped by _reject_reason.
- Left: "How long USGS keeps updating an event" — bars from update_window, subtitle
  "Time from event to its latest USGS update. Recent events have had less time to be updated, so this is not a freshness measure."
- Right: "Review status" — reviewed vs automatic (design system colours) and "Reporting networks" (top 8 networks by events) side by side or as two small bars.
- Rename the missing-data chart to "Optional USGS fields" with subtitle
  "PAGER alerts and felt reports exist only for notable or felt events, so high NULL shares are expected".
  Show only alert_level and felt_reports; drop the fields that are always 0%.
- Remove: "Avg Reporting Latency" counter and the latency-by-day line (misleading, see update_window), the event-type bar
  (one category), the magnitude-vs-significance scatter, and the three date-only counters.
```

### Prompt 6b: after `dq_check_results` exists

If prompt 6 reports that the table is missing, first re-import `04_checks` from the latest package, set the checks task parameter `job_run_id = {{job.run_id}}` and run the job once. The notebook writes its results before it raises, so the table is created even if a check fails. Then send:

```text
workspace.quake.dq_check_results now exists. It is written by the 04_checks task of the daily job:
one row per check per run (check, violations, result 'PASS'/'FAIL', checked_at, job_run_id), failed runs included.
pipeline_state is the extractor watermark, not check results; do not use it for checks.

1. Re-run dq_latest and dq_history and confirm they return rows.
2. Build the three reserved widgets in their slots:
   - Counter "Checks passing": passed / total for the latest run, e.g. "14 / 14", green #2E7D32 when all pass, red #C62828 otherwise,
     subtitle = the latest checked_at ('YYYY-MM-DD HH:mm UTC').
   - Full-width table "Latest run": check, violations, result (PASS green / FAIL red badge), FAIL rows first.
   - Left of Rows per layer: "Checks per run" stacked columns per checked_at, PASS green / FAIL red, count axis from 0.
3. Do not bind any global filter to these widgets.
4. Fetch render data and report the counter value and any FAIL rows.
```

## Prompt 7: final quality pass

```text
Final quality pass over all six pages against the design system:
1. List any widget that still uses a colour, magnitude grouping, number format or "significant" definition that differs from the design system, and fix it.
2. Check that no chart, map or table appears on more than one page, and that both maps (page 1 and 3) are Point maps with a basemap, not scatters.
3. Check every count axis starts at 0 and that no chart uses two y-axes.
4. Check the global filters (event date, magnitude range, depth range, magnitude class, region, PAGER alert, tsunami) apply to every widget on pages 1–5,
   and do NOT apply to the page 6 pipeline widgets (dq_latest, dq_history, freshness, layers, loads).
5. Check every page renders without errors and report the counter values on page 1 and page 6.
Reply with the list of changes you made and anything you could not change.
```

## Prompt 8: compact layout (each page in about 1.5 screens)

After prompt 7 the Overview page was about 2,500 px tall at 100 % zoom: a header box with empty space, counters about 260 px tall, a full-width map taller than the screen, a magnitude bar with rotated labels, and a table with a search box. At 25 % zoom the map repeated the world four times. Send this to shrink every page:

```text
The pages are far too tall: page 1 needs four screenshots at 100% zoom, and at small zoom the full-width map repeats the world
several times. Make every page compact. Target: each page fits in about 1.5 screen heights at 1920x1080 and 100% zoom
(about 1,300 px), so it can be captured in one screenshot at 67% zoom. Apply to all six pages:

1. Header text box: only as tall as its two lines (smallest height), no empty space.
2. Counters: one row of at most 4, about half their current height; values must not truncate ("2026-11-28..." is truncated).
3. Charts: two per row, height about 1/3 of the screen (roughly 320–380 px). Subtitles one line; shorten any that wrap.
4. Tables: full width, at most 10 visible rows, no search box unless the table is the page's main purpose (page 5 only).
5. Maps: never full width. Put the map at 2/3 width with a chart beside it at 1/3 width, height about 420 px,
   so the whole world shows once with no repetition. If the Point map exposes marker size/radius or opacity,
   use the smallest size and opacity 0.7.
6. Bar charts with long category names: horizontal bars (categories on the y-axis) with data labels, never rotated x labels.

Page 1 layout after the change, top to bottom:
- Header (2 lines).
- Counters (4): Earthquakes · Notable earthquakes · Strongest (subtitle = place) ·
  "Data up to" = MAX(event_time) as a DATE only (YYYY-MM-DD), subtitle "Newest event, UTC · loaded daily".
  (The full load timestamp and hours-since-load stay on page 6.)
- Row: map (2/3 width) | "How strong were they?" as HORIZONTAL bars per magnitude_class with data labels (1/3 width).
- Row: "Daily earthquakes" full width, height about 300 px, subtitle "Bars = events per day · line = 7-day average · today excluded".
- Row: "Latest notable earthquakes" table, no search box, subtitle "10 most recent: M5.0+, PAGER alert or tsunami flag",
  time format 'YYYY-MM-DD HH:mm'.

Use the same proportions on pages 2–6 (page 3: depth map 2/3 width with "Most active regions" beside it).
Reply with each page's widgets, their width and height in grid units, and each page's total height in grid units.
```

---

## Checks by hand after the pass

- [ ] Colours: the same magnitude class has the same colour on pages 1, 2, 3, 4 and 5.
- [ ] Page 1 "Notable earthquakes" with no filters set = `SELECT COUNT(*) FROM workspace.quake.gold_significant_events`.
- [ ] Page 6 "Checks passing" shows 14 / 14 after a normal run.
- [ ] No counter shows "K" for a number below 100,000; no duration is shown in minutes above 120.
- [ ] Each map, table and chart appears once.
- [ ] Both maps show coastlines and countries behind the dots, and the strongest events (Major, purple) are visible on top, not hidden under small ones.
- [ ] Date filter: changes pages 1–5, not page 6.
- [ ] Retake the screenshots (see below) after the pass.

## Screenshots to retake for GitHub

One per page, published view, browser at 100 %, same theme, address bar and user menu cropped. Save in `docs/images/` (the README links there):

| File | Page | Crop to |
|---|---|---|
| `dashboard_1_overview.png` | 1 · Overview | header, 4 counters, map |
| `dashboard_2_when.png` | 2 · When | counters, weekly stacked chart |
| `dashboard_3_where.png` | 3 · Where | depth map + strongest-per-region |
| `dashboard_4_strength_depth.png` | 4 · Strength & depth | distribution + Gutenberg–Richter |
| `dashboard_5_events.png` | 5 · Event explorer | top-10 bars + notable table |
| `dashboard_6_pipeline.png` | 6 · Pipeline & data quality | counters, latest checks table, checks per run |
| `genie_trusted_answer.png` | Ask Genie | a Trusted answer with the SQL expanded |
