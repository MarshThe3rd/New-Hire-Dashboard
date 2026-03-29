# New Associate Performance Dashboard

> **Tampa FC (TPA) — FYE 2027** | Powered by Drax Data (`wmt-drax-prod`)

A self-contained HTML dashboard that tracks new-hire productivity week-over-week.
Data is pulled from BigQuery via a one-click refresh script and injected directly
into the HTML — **no server required**, just open the file in any browser.

---

## Repository Layout

```
New_hire_dashboard/
├── tpa_new_associate_dashboard.html         # Live dashboard (data-filled, open this!)
├── tpa_new_associate_dashboard_TEMPLATE.html# Template — no live data, re-usable
├── refresh_new_assoc_dashboard.py           # Weekly BQ refresh script
├── generate_template.py                     # Regenerates the template from the live file
└── README.md
```

---

## Quickstart — Weekly Refresh (TPA)

```bash
# Full refresh — pulls fresh data from BigQuery
python refresh_new_assoc_dashboard.py

# Re-use cached JSON (no BQ call, useful for testing layout changes)
python refresh_new_assoc_dashboard.py --skip-bq
```

The script will:
1. Query `VIEWS_ASSOCIATE_PERFORMANCE_DAY` × `EVENTS_ASSOCIATE` × `CALENDAR_DIM`
2. Query shift assignments from `EVENTS_ASSOCIATE`
3. Inject `const RAW`, `const WKS`, and `SHIFT_MAP` into the HTML
4. Advance the **WK N LIVE** badge in the header
5. Attempt to archive a dated copy to the network share

> **Schedule:** Run every Sunday after the prior week closes in DRAX (~6 AM).

---

## Using the Template for a New FC

The template file (`tpa_new_associate_dashboard_TEMPLATE.html`) contains **no live data**.
All FC-specific strings are replaced with `{{placeholder}}` tokens.

### Step 1 — Copy and rename

```bash
copy tpa_new_associate_dashboard_TEMPLATE.html  <FC>_new_associate_dashboard.html
copy refresh_new_assoc_dashboard.py             refresh_<FC>_dashboard.py
```

### Step 2 — Replace placeholders in the HTML

| Placeholder | Example value | Where it appears |
|---|---|---|
| `{{FC}}` | `TPA` | Header title |
| `{{FC_NAME}}` | `Tampa FC` | Header subtitle & page title |
| `{{HIRE_AFTER}}` | `Jan 30, 2026` | Header subtitle |
| `{{FISCAL_YEAR}}` | `FYE 2027` | Header subtitle |
| `{{BQ_PROJECT}}` | `wmt-drax-prod` | Header subtitle |

Example (PowerShell):
```powershell
(Get-Content .\MIA_new_associate_dashboard.html) `
  -replace '\{\{FC\}\}',          'MIA' `
  -replace '\{\{FC_NAME\}\}',     'Miami FC' `
  -replace '\{\{HIRE_AFTER\}\}',  'Feb 15, 2026' `
  -replace '\{\{FISCAL_YEAR\}\}', 'FYE 2027' `
  -replace '\{\{BQ_PROJECT\}\}',  'wmt-drax-prod' `
  | Set-Content .\MIA_new_associate_dashboard.html
```

### Step 3 — Update `DEPT_GOALS` (if needed)

In the HTML, find `const DEPT_GOALS={...}` and adjust UPH goals per department
for the target FC. The refresh script does **not** modify this block.

### Step 4 — Configure the refresh script

Open the copied `refresh_<FC>_dashboard.py` and update the **Config** block:

```python
# ── Config ─────────────────────────────────────────────
WS          = Path(r'C:\path\to\<FC>_dashboard_folder')
HTML        = WS / '<FC>_new_associate_dashboard.html'
HIRE_AFTER  = '2026-02-15'   # Associates hired after this date
PROD_START  = '2026-02-15'   # Performance data start date
```

Also update the BQ queries — change the `FC_ID = 'TPA'` filter to your FC code.

### Step 5 — First run

```bash
python refresh_<FC>_dashboard.py
```

---

## Regenerating the Template

If you make layout/style changes to the live dashboard, re-run:

```bash
python generate_template.py
```

This strips all live data from `tpa_new_associate_dashboard.html` and writes a
fresh `tpa_new_associate_dashboard_TEMPLATE.html`.

---

## Data Sources (BigQuery)

| Table | Project | Purpose |
|---|---|---|
| `DRAX_VM.VIEWS_ASSOCIATE_PERFORMANCE_DAY` | `wmt-drax-prod` | UPH, volume, hours by dept/day |
| `DRAX_VM.EVENTS_ASSOCIATE` | `wmt-drax-prod` | Hire date, shift, FC assignment |
| `US_CORE_DIM_VM.CALENDAR_DIM` | `wmt-edw-prod` | Fiscal week mapping |

---

## Dashboard Features

- **At-a-Glance KPIs** — associates, avg UPH, total volume, productive hours, idle rate
- **Executive Insights** — auto-generated callouts for standout performers and watch list
- **Per-SC-Code Charts** — trend lines + goal lines per department, filterable by week
- **Associate Performance Summary** — week-by-week UPH and volume table with trend arrows
- **Department Detail** — raw row-level breakdown by associate, week, and department
- **Associate Drill-Down Modal** — click any name to see UPH vs goal by SC code
- **Shift Badges** — S1 / S4 shift labels pulled from `EVENTS_ASSOCIATE`
- **Fully offline** — single HTML file, no server or npm needed

---

## Notes

- **Network archive** (`\\US06253w8000d2a...\Whse_Mgr\Marshall's Folder`) requires
  corporate VPN / Eagle WiFi. Archive is skipped gracefully when unreachable.
- Cache files (`*_cache.json`) are excluded from git — they can contain associate
  PII (names, IDs). Always re-run the refresh script after cloning.
- Associates are cohort-filtered: hired after `HIRE_AFTER` and tracked from `PROD_START`.
