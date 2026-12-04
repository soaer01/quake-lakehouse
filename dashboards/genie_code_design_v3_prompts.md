# Genie Code prompts: visual redesign (v3)

Third pass on the **USGS Earthquake Intelligence** dashboard. It applies the Databricks guide [Design beautiful dashboards in AI/BI](https://www.databricks.com/blog/design-beautiful-dashboards-aibi) on top of the content and data fixes from [genie_code_redesign_prompt.md](genie_code_redesign_prompt.md), which stay in force: the shared `silver_earthquakes` dataset, `map_events`, `is_notable`, the global filters, the page‑6 datasets and the number formats.

What the guide asks for and how it is applied here:

| Guide | Applied to this dashboard |
|---|---|
| 12‑column grid, split into 3 columns for executive pages and 6 for dense technical ones | Page 1 uses 3 columns. Pages 2–5 use 4 (analytical). Page 6 uses 6 (pipeline, technical). |
| Size by importance, not equal tiles | One hero widget per page, about twice the area of the others. On page 1 the hero KPI card also gets a dark style. |
| Z‑pattern for visual pages, F‑pattern for text or table pages | Pages 1–4: question and KPIs top left, main visual in the middle, detail bottom right. Pages 5–6: table first, read down the left. |
| Sans‑serif font, high contrast, no pure black on white | Inter. Text #08141A on #FCFCFD (18:1) in light mode, #E8EFF1 on #08141A (16:1) in dark mode. |
| 60‑30‑10 colours: neutral backgrounds, then text and data, then one accent | Neutral canvas and widgets, borders matching the widget background, one blue selection colour for filters and tabs. |
| 5–9 colours, colour-blind safe, no red next to green, readable in both modes | The palettes below. Checked for deuteranopia, protanopia and tritanopia. |

Send the prompts **in order, one per message**. If Genie Code cannot change a theme setting, use the manual steps under prompt V1.

---

## Colour system (checked)

All values were checked with a contrast and colour-blindness simulation (Machado 2009, full severity). "Min ΔE" is the smallest colour difference between any two colours in a set; above about 10, they are easy to tell apart.

| Use | Colours | Notes |
|---|---|---|
| Magnitude class (ordinal) | Minor **#7FA7C2** · Light **#2375A8** · Moderate **#E0B13C** · Strong **#C8541A** · Major **#B0306A** | Min ΔE: normal 25, deuteranopia 23, protanopia 21, tritanopia 14. Major has at least 3:1 contrast in both modes. |
| Depth class (sequential) | Shallow **#9DCBE3** · Intermediate **#4A90C2** · Deep **#2F4F8F** | Min ΔE above 23 for every vision type |
| PASS / FAIL | PASS **#2375A8** · FAIL **#DE7914** | Blue and orange instead of green and red, as the guide advises. Always shown with the word PASS or FAIL. |
| PAGER alert (official meaning) | green **#52A870** · yellow **#E0B13C** · orange **#DE7914** · red **#C8414B** · No PAGER alert **#B8C2C8** | These are USGS alert names, so the hues stay, muted. The label is always shown as text. |
| Review status | reviewed **#2375A8** · automatic **#E0B13C** | |
| Single-series charts | **#6B7880** (slate), 7‑day average line **#08141A** in light mode / **#E8EFF1** in dark mode | Counts that are not split by class stay neutral, so colour always means something. |
| Theme palette (other categories) | #2375A8, #15AFDD, #52A870, #C89930, #DE7914, #A05195, #C85070, #6B7880 | 8 colours from the guide's example, extended |

---

## Prompt V0: design system v3 (no changes yet)

```text
We are doing a visual redesign that follows the Databricks guide "Design beautiful dashboards in AI/BI".
Do not change anything in this message. Confirm the rules below and list any you cannot apply with your tools
(for example theme settings), so I can set them by hand.

The content rules from the earlier design system still apply (shared silver_earthquakes dataset, map_events,
is_notable, global filters, number formats). This replaces only the colours, layout and typography.

1. GRID AND HIERARCHY
   - 12-column grid. Page 1 (executive) uses 3 columns (widgets span 4 or 8 of 12). Pages 2-5 (analytical) use 4 columns
     (span 3, 6 or 9). Page 6 (technical) uses 6 columns (span 2, 4, 6 or 8).
   - Every page has ONE hero widget (the main visual) with about twice the area of any other widget. Never a grid of equal tiles.
   - Pages 1-4 follow a Z-pattern: page question and KPIs top left, hero visual in the middle, detail bottom right.
     Pages 5-6 follow an F-pattern: the main table near the top, secondary charts down the left and right.
   - Page height: at most about 1,300 px at 1920x1080 and 100% zoom. Header about 70 px, KPI row about 120 px,
     hero about 420-460 px, secondary charts about 260-340 px, tables at most 10 visible rows (page 5: 15 with paging).

2. TYPOGRAPHY
   - Font Inter for everything. Widget titles are short questions in sentence case; subtitles are one line and name the unit.
   - Never pure black on white: text #08141A on light, #E8EFF1 on dark.

3. UI COLOURS (60-30-10)
   - Light mode: canvas #EBEBEB, widget background #FCFCFD, widget border #FCFCFD (same as background), text #08141A.
   - Dark mode: canvas #1E343F, widget background #08141A, widget border #08141A, text #E8EFF1.
   - Selection/accent (filters, tabs, buttons, links) #2272B4, used for nothing else.
   - The hero KPI card on page 1 (Earthquakes) overrides its style: background and border #1F354B, text #EBEBEB.

4. DATA COLOURS (replace every earlier colour rule)
   - magnitude_class: 1 Minor #7FA7C2, 2 Light #2375A8, 3 Moderate #E0B13C, 4 Strong #C8541A, 5 Major #B0306A.
   - depth_class: Shallow #9DCBE3, Intermediate #4A90C2, Deep #2F4F8F.
   - pager_alert: green #52A870, yellow #E0B13C, orange #DE7914, red #C8414B, No PAGER alert #B8C2C8.
   - Check result: PASS #2375A8, FAIL #DE7914 (no red/green pairs). Review status: reviewed #2375A8, automatic #E0B13C.
   - Charts that show one series (no class split): #6B7880; a 7-day average line in the text colour.
   - Theme palette for anything else: #2375A8, #15AFDD, #52A870, #C89930, #DE7914, #A05195, #C85070, #6B7880.
   - Never use colour without meaning: a single-series chart is never multicoloured.

5. CHART HYGIENE
   - No rotated axis labels: long category names go on horizontal bars with data labels.
   - Remove gridlines that do not help reading values; keep one light horizontal grid on count charts.
   - Legends only where colour encodes a class; place them at the top or right, never repeated.
   - Every count axis starts at 0. One y-axis per chart.
```

## Prompt V1: theme

```text
Apply the theme from design system v3 now, for both light and dark mode:
canvas, widget background, widget border, text colour, selection colour, font Inter, and the 8-colour visualization palette.
Then apply the per-widget style override to the page-1 "Earthquakes" counter (background and border #1F354B, text #EBEBEB).
If your tools cannot change theme settings, say exactly which ones, and change nothing else in this message.
```

**If Genie can't set the theme, set it by hand.** In edit mode, open the dashboard **Settings** and its **Theme** section. The guide shows a theme editor with a light/dark toggle, **Preview colors in**, a font setting and a visualization palette.

| Setting | Light mode | Dark mode |
|---|---|---|
| Canvas background | #EBEBEB | #1E343F |
| Widget background | #FCFCFD | #08141A |
| Widget border | #FCFCFD | #08141A |
| Font colour | #08141A | #E8EFF1 |
| Selection colour | #2272B4 | #2272B4 |
| Font | Inter | Inter |
| Visualization palette | #2375A8, #15AFDD, #52A870, #C89930, #DE7914, #A05195, #C85070, #6B7880 | same |

For the hero card, select the **Earthquakes** counter and open its widget style settings. Set background and border to #1F354B and font colour to #EBEBEB.

---

## Prompt V2: page 1 "Overview" (executive, 3 columns, Z‑pattern)

```text
Redesign page 1 with design system v3. Keep the datasets and widget logic; change layout, sizes and colours.

Row 1 (12 wide, about 70 px): header text box, Markdown, exactly:
## How active has the planet been, and what stood out?

Times UTC · source USGS · refreshed daily

Row 2 (about 120 px), three counters of 4 columns each:
- "Earthquakes" (hero style override, full number with thousands separator)
- "Notable earthquakes" (COUNT where is_notable; subtitle "M5.0+, PAGER alert or tsunami flag")
- "Strongest" (max magnitude, 1 decimal; subtitle = its place)
Remove the "Last pipeline load" counter from this page (it is on page 6).

Row 3 (about 440 px):
- HERO, 8 columns: Point map "Where did they happen?" from map_events, colour = magnitude_class (v3 colours),
  no size encoding, smallest marker size and opacity 0.7 if available, legend at the top.
  Subtitle "Each dot is one earthquake · zoom and pan to explore".
- 4 columns: "How strong were they?" horizontal bars per magnitude_class, sorted Minor to Major top to bottom,
  v3 colours, data labels with the count, no legend (the bars are labelled).

Row 4 (12 wide, about 240 px): "Daily earthquakes" bars #6B7880 + 7-day average line in the text colour, one y-axis,
today excluded. Subtitle "Bars = events per day · line = 7-day average".

Row 5 (12 wide, at most 8 visible rows): "Latest notable earthquakes" table, no search box,
columns Time (UTC) 'YYYY-MM-DD HH:mm', Place, Magnitude (cell coloured by magnitude_class), Depth (km),
PAGER alert (v3 colours), USGS page ("Open"). Subtitle "10 most recent: M5.0+, PAGER alert or tsunami flag".

Reply with each widget's position (x, y, width, height in grid units) and the page's total height.
```

## Prompt V3: page 2 "When" (analytical, 4 columns)

```text
Redesign page 2 with design system v3.

Row 1: header "## When do earthquakes happen, and is activity changing?" + blank line + "Times UTC · source USGS · refreshed daily".
Row 2 (about 120 px): four counters of 3 columns: Average per day · Busiest day (date in subtitle) · Quietest day · M5.0+ per week.
Row 3 (about 420 px):
- HERO, 9 columns: "Weekly earthquakes by magnitude class", stacked columns per complete week, v3 magnitude colours, legend at the top.
- 3 columns: "Time of day (UTC)", events per hour 0-23 as columns in #6B7880, subtitle "No daily rhythm expected".
Row 4 (12 wide, about 260 px): "Share of each class per week", 100% stacked columns, v3 magnitude colours, no legend
(same colours as the hero above).
```

## Prompt V4: page 3 "Where" (analytical, 4 columns)

```text
Redesign page 3 with design system v3.

Row 1: header "## Where are earthquakes concentrated, and how deep are they there?" + blank line + "Times UTC · source USGS · refreshed daily".
Row 2 (about 460 px):
- HERO, 9 columns: Point map "How deep were they?" from map_events, colour = depth_class (v3 depth colours),
  no size encoding, legend at the top, subtitle "Deep events trace subducting plates (Tonga–Fiji, Japan, South America)".
- 3 columns: "Most active regions", top 10 horizontal bars stacked by magnitude_class, data labels with the total.
Row 3 (about 320 px), three widgets of 4 columns:
- "Strongest earthquake per region" as a table (Region, Max magnitude coloured, Place, Date), top 10.
- "Most M5.0+ earthquakes", top 10 horizontal bars in #E0B13C (Moderate colour), data labels.
- "Average depth by region", regions with at least 10 events, top 10 horizontal bars in #2F4F8F, data labels in km.
Put one line under the header row instead of repeating it in every subtitle: "Region = last part of the USGS place text, not an official boundary".
```

## Prompt V5: page 4 "Strength & depth" (analytical, 4 columns)

```text
Redesign page 4 with design system v3.

Row 1: header "## How strong and how deep are earthquakes, and do they follow the Gutenberg–Richter law?" + blank line + "Times UTC · source USGS · refreshed daily".
Row 2 (about 120 px): four counters of 3 columns: Median magnitude · Median depth (km) · Deepest (km, place in subtitle) · Deeper than 300 km (%).
Row 3 (about 400 px):
- HERO, 6 columns: "Frequency vs magnitude (Gutenberg–Richter)", events at or above each magnitude, LOG y-axis, line in #2375A8.
  Subtitle "Straight above ≈M4.5; slope b ≈ 1, as expected globally".
- 6 columns: "Magnitude distribution", events per 0.5 bin, columns coloured by magnitude_class, no legend.
Row 4 (about 300 px):
- 6 columns: "Depth vs magnitude" scatter, colour magnitude_class, opacity 0.5, small markers.
- 6 columns: "Magnitude class by depth", 100% stacked horizontal bars per depth_class, v3 magnitude colours.
Row 5 (12 wide, about 180 px): "Magnitude types", horizontal bars #6B7880 with data labels,
subtitle "ml/md local networks · mb body-wave (global) · mww moment magnitude (large events)".
```

## Prompt V6: page 5 "Event explorer" (table page, F‑pattern)

```text
Redesign page 5 with design system v3. This is the one detail page, so the table is the hero.

Row 1: header "## Which individual earthquakes matter most?" + blank line + "Times UTC · source USGS · refreshed daily".
Row 2 (about 120 px): four counters of 3 columns: Notable earthquakes · With a PAGER alert · Tsunami-flagged · Felt reports.
Row 3 HERO (12 wide, about 560 px): "All notable earthquakes" table with search, 15 rows per page, sorted by magnitude descending:
Time (UTC), Place, Region, Magnitude (coloured), Depth (km), PAGER alert (coloured), Tsunami, Felt reports, USGS page ("Open").
Row 4 (about 300 px):
- 6 columns: "Top 10 strongest", dot plot or horizontal bars from M2.5 (not 0), coloured by magnitude_class, labels "Place · date".
- 6 columns: "Top 10 deepest", horizontal bars in #2F4F8F from 0 km, labels "Place · date".
Row 5 (12 wide, about 240 px): "Notable earthquakes over time", scatter x = time, y = magnitude 4.5–7.5,
colour pager_alert (v3 PAGER colours), small markers.
```

## Prompt V7: page 6 "Pipeline & data quality" (technical, 6 columns, F‑pattern)

```text
Redesign page 6 with design system v3. Dense technical page: 6-column grid (spans of 2 = 4 of 12 columns).

Row 1: header "## Is the pipeline healthy, and is the data complete?" + blank line + "Checks run after every daily load".
Row 2 (about 120 px): four counters of 3 columns:
- HERO style: "Checks passing" (passed / total of the latest run, e.g. "14 / 14"), text #2375A8 when all pass, #DE7914 otherwise;
  subtitle the latest checked_at 'YYYY-MM-DD HH:mm UTC'.
- "Hours since last load" (1 decimal; subtitle "daily load at 09:00 UTC; over 48 h fails the freshness check").
- "Quarantined rows" · "Revised events".
Row 3 (about 420 px):
- HERO, 8 columns: "Latest data-quality run" table: Check, Violations, Result (PASS #2375A8 / FAIL #DE7914 badge), FAIL rows first, all 14 rows visible.
- 4 columns: "Checks per run", stacked columns per checked_at, PASS #2375A8, FAIL #DE7914, axis from 0.
Row 4 (about 260 px), three widgets of 4 columns: "Rows per layer" (bars #6B7880, data labels) ·
"Rows loaded per day" (columns #6B7880) · "Quarantined rows by reason" (horizontal bars #DE7914, data labels).
Row 5 (about 260 px), three widgets of 4 columns: "How long USGS keeps updating an event" (bars #6B7880,
subtitle "Not a freshness measure") · "Review status" (reviewed #2375A8, automatic #E0B13C) · "Reporting networks" (top 8, bars #6B7880).
Drop the "Optional USGS fields" chart and keep its one useful fact as a line in the header area:
"PAGER alerts and felt reports exist only for notable or felt events, so most rows leave them empty."
No global filter applies to this page.
```

## Prompt V8: final check

```text
Final pass over all six pages against design system v3:
1. List any widget whose colours differ from v3 (magnitude, depth, PAGER, PASS/FAIL, single-series slate) and fix it.
2. Check every page has exactly one hero widget and no row of equal tiles except the KPI row.
3. Report each page's total height in grid units and pixels; any page above about 1,300 px: shrink the secondary widgets, not the hero.
4. Check there are no rotated axis labels, no pure black text, no red/green pair, and no chart with two y-axes.
5. Switch to dark mode and confirm every chart, label and map dot is readable; list anything that is not.
6. Confirm global filters still apply to pages 1-5 and not to page 6.
Reply with the changes you made and anything you could not change.
```

---

## Checks by hand

- [ ] **Preview colors in** both light and dark: KPI values, map dots and table badges are readable in each.
- [ ] Colour-blind check: take a screenshot of page 1 and run it through a simulator (for example Adobe Color's colour-blind safe tool). The five magnitude classes stay distinct.
- [ ] Each page fits in one screenshot at 67 % browser zoom.
- [ ] The hero widget on each page is clearly the largest.
- [ ] Page 1 "Notable earthquakes" with no filters = `SELECT COUNT(*) FROM workspace.quake.gold_significant_events`.
- [ ] Page 6 shows "14 / 14" in blue after a normal run.

## Screenshots for GitHub

Use **View published** in **light mode**, with the browser at **67 %** zoom and the address bar cropped. Save one image per page in `docs/images/`, named `dashboard_1_overview.png` to `dashboard_6_pipeline.png`. Optionally, add one dark-mode capture of page 1 (`dashboard_1_overview_dark.png`) to show that the theme supports both modes.
