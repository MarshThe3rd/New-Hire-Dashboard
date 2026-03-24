"""
refresh_new_assoc_dashboard.py

Weekly one-click refresh for tpa_new_associate_dashboard.html.

Pipeline
--------
  1. BQ query  -- performance data (VIEWS_ASSOCIATE_PERFORMANCE_DAY
                  x EVENTS_ASSOCIATE x CALENDAR_DIM)
  2. BQ query  -- shift assignments (EVENTS_ASSOCIATE, FC=TPA)
  3. Inject    -- const RAW=[...]      into HTML
  4. Inject    -- const WKS=[...]      into HTML
  5. Update    -- WK badge in header   in HTML
  6. Inject    -- SHIFT_MAP            into HTML
  7. Archive   -- dated copy to network share (if reachable)

Usage
-----
    python refresh_new_assoc_dashboard.py           # full run
    python refresh_new_assoc_dashboard.py --skip-bq # reuse cached JSON

Schedule: run every Sunday after the prior week closes in DRAX (~6 AM).
"""

import argparse
import json
import logging
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
WS          = Path(r'C:\Users\m0m0ag5\Documents\puppy_workspace\New_hire_dashboard')
HTML        = WS / 'tpa_new_associate_dashboard.html'
CACHE_PERF  = WS / 'tpa_new_assoc_perf_cache.json'
CACHE_SHIFT = WS / 'tpa_new_assoc_shift_cache.json'
NET         = Path(r"\\\\US06253w8000d2a.s06253.US.wal-mart.com\\Whse_Mgr\\"
                   r"Marshall's Folder\\FY27 Projects\\Puppy Projects")
ARCHIVE_DIR = NET / 'New Hire Tracking'

BQ_CMD      = r'C:\Users\m0m0ag5\AppData\Local\Google\CloudSDK\google-cloud-sdk\bin\bq.cmd'

# Associates to track: hired after this date
HIRE_AFTER  = '2026-01-30'
# Performance data start date
PROD_START  = '2026-02-01'

# ---------------------------------------------------------------------------
# BQ Queries
# ---------------------------------------------------------------------------
PERF_QUERY = f"""
SELECT
  ea.DEFAULT_ID,
  ea.NAME,
  ea.HIRED_DATE,
  ea.FC_ID,
  cal.WM_WEEK_NBR,
  cal.WM_WEEK_NAME,
  cal.FISCAL_YEAR_NAME,
  p.AREA,
  p.SUPER_DEPARTMENT,
  p.DEPARTMENT,
  SUM(p.HOURS)                             AS HOURS,
  SUM(p.IDLE_HOURS)                        AS IDLE_HOURS,
  SUM(p.VOLUME)                            AS VOLUME,
  SAFE_DIVIDE(SUM(p.VOLUME), SUM(p.HOURS)) AS UPH
FROM `wmt-drax-prod.DRAX_VM.VIEWS_ASSOCIATE_PERFORMANCE_DAY` p
JOIN `wmt-drax-prod.DRAX_VM.EVENTS_ASSOCIATE` ea
  ON p.ASSOCIATE_ID = ea.ID
JOIN `wmt-edw-prod.US_CORE_DIM_VM.CALENDAR_DIM` cal
  ON p.DATE = cal.CALENDAR_DATE
WHERE p.FC_ID = 'TPA'
  AND ea.HIRED_DATE > '{HIRE_AFTER}'
  AND p.DATE >= '{PROD_START}'
GROUP BY 1,2,3,4,5,6,7,8,9,10
ORDER BY ea.NAME, cal.WM_WEEK_NBR
"""

SHIFT_QUERY = f"""
SELECT
  DEFAULT_ID,
  NAME,
  SHIFT
FROM `wmt-drax-prod.DRAX_VM.EVENTS_ASSOCIATE`
WHERE FC_ID = 'TPA'
  AND HIRED_DATE > '{HIRE_AFTER}'
ORDER BY NAME
"""

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format='%(asctime)s  %(levelname)-8s %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def bq_query(sql: str, label: str) -> list:
    """Run a BigQuery SQL query via stdin and return a list of dicts."""
    import os
    log.info(f'BQ query: {label}')
    env = os.environ.copy()
    env['CLOUDSDK_PYTHON'] = r'C:\Users\m0m0ag5\.code-puppy-venv\Scripts\python.exe'
    result = subprocess.run(
        [BQ_CMD, 'query', '--use_legacy_sql=false',
         '--format=json', '--max_rows=5000'],
        input=sql,
        capture_output=True, text=True,
        encoding='utf-8', errors='replace',
        env=env,
    )
    if result.returncode != 0:
        log.error(f'BQ stderr: {result.stderr[:800]}')
        log.error(f'BQ stdout: {result.stdout[:800]}')
        raise RuntimeError(f'BQ query failed: {label}')
    rows = json.loads(result.stdout)
    log.info(f'  {len(rows)} rows returned')
    return rows


def inject_raw(html: str, rows: list) -> str:
    """Replace const RAW=[...]; with fresh data."""
    raw_js = 'const RAW=' + json.dumps(rows, ensure_ascii=False) + ';'
    new_html, n = re.subn(
        r'const RAW=\[.*?\];', raw_js, html,
        flags=re.DOTALL, count=1,
    )
    if n == 0:
        raise RuntimeError('inject_raw: const RAW pattern not found in HTML')
    return new_html


def inject_wks(html: str, rows: list) -> str:
    """Replace const WKS=[...]; and update the WK badge."""
    weeks = sorted({int(r['WM_WEEK_NBR']) for r in rows if r.get('WM_WEEK_NBR')})
    if not weeks:
        raise RuntimeError('inject_wks: no week numbers found in data')
    max_wk = weeks[-1]

    wks_js = f'const WKS={json.dumps(weeks)};'
    new_html, n = re.subn(
        r'const WKS=\[.*?\];', wks_js, html, count=1,
    )
    if n == 0:
        raise RuntimeError('inject_wks: const WKS pattern not found in HTML')

    # Update the live-week badge in the header
    new_html = re.sub(
        r'&#9679;\s*WK\s*\d+\s*LIVE',
        f'&#9679; WK {max_wk} LIVE',
        new_html, count=1,
    )
    log.info(f'  Weeks: {weeks} | Badge: WK {max_wk} LIVE')
    return new_html


def inject_shift_map(html: str, shift_rows: list) -> str:
    """Replace const SHIFT_MAP={...}; with fresh shift data."""
    # Deduplicate by DEFAULT_ID (keep last seen — same associate, multiple FC rows)
    seen: dict = {}
    for r in shift_rows:
        seen[r['DEFAULT_ID']] = r
    deduped = list(seen.values())

    lines = []
    for r in deduped:
        did   = r['DEFAULT_ID']
        name  = r['NAME']
        shift = (r.get('SHIFT') or '').strip()
        lines.append(f"  '{did}':'{shift}', // {name}")

    shift_body = '\n'.join(lines)
    new_js = f'const SHIFT_MAP={{\n{shift_body}\n}};'

    new_html, n = re.subn(
        r'const SHIFT_MAP=\{.*?\};', new_js, html,
        flags=re.DOTALL, count=1,
    )
    if n == 0:
        raise RuntimeError('inject_shift_map: SHIFT_MAP pattern not found in HTML')
    log.info(f'  Shift map updated for {len(deduped)} associates')
    return new_html


def save_archive(html_path: Path) -> None:
    """Save a dated copy to the network archive folder."""
    today = date.today().strftime('%Y-%m-%d')
    fname = f'TPA_New_Assoc_Dashboard_{today}.html'
    try:
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        dest = ARCHIVE_DIR / fname
        shutil.copy2(html_path, dest)
        log.info(f'Archived -> {dest}')
        # Keep only the most recent 12 weeks
        existing = sorted(ARCHIVE_DIR.glob('TPA_New_Assoc_Dashboard_*.html'))
        for old in existing[:-12]:
            old.unlink()
            log.info(f'Pruned old archive: {old.name}')
    except Exception as exc:
        log.warning(f'Archive skipped (network unreachable?): {exc}')


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description='Weekly refresh for tpa_new_associate_dashboard.html',
    )
    parser.add_argument(
        '--skip-bq', action='store_true',
        help='Skip BigQuery fetch and reuse cached JSON files',
    )
    args = parser.parse_args()

    log.info('=' * 60)
    log.info('TPA New Associate Dashboard  --  Weekly Refresh')
    log.info(f'Run date: {date.today()}')
    log.info('=' * 60)

    # ── Step 1 & 2: fetch data ─────────────────────────────────────
    if args.skip_bq:
        log.info('--skip-bq: loading cached JSON files')
        if not CACHE_PERF.exists() or not CACHE_SHIFT.exists():
            raise FileNotFoundError('Cache files missing — run without --skip-bq first')
        perf_rows  = json.loads(CACHE_PERF.read_text(encoding='utf-8'))
        shift_rows = json.loads(CACHE_SHIFT.read_text(encoding='utf-8'))
    else:
        perf_rows  = bq_query(PERF_QUERY,  'associate performance')
        shift_rows = bq_query(SHIFT_QUERY, 'shift assignments')
        CACHE_PERF.write_text(
            json.dumps(perf_rows, ensure_ascii=False, indent=2), encoding='utf-8'
        )
        CACHE_SHIFT.write_text(
            json.dumps(shift_rows, ensure_ascii=False, indent=2), encoding='utf-8'
        )
        log.info(f'Cached: {CACHE_PERF.name}, {CACHE_SHIFT.name}')

    # ── Step 3–6: patch the HTML ───────────────────────────────────
    html = HTML.read_text(encoding='utf-8')
    log.info(f'Loaded {HTML.name} ({len(html):,} chars)')

    html = inject_raw(html, perf_rows)
    log.info('Injected const RAW')

    html = inject_wks(html, perf_rows)
    log.info('Injected const WKS + WK badge')

    html = inject_shift_map(html, shift_rows)
    log.info('Injected SHIFT_MAP')

    HTML.write_text(html, encoding='utf-8')
    log.info(f'Saved {HTML.name} ({HTML.stat().st_size / 1024:.1f} KB)')

    # ── Step 7: archive ────────────────────────────────────────────
    save_archive(HTML)

    log.info('='  * 60)
    log.info('Refresh complete!')
    log.info('='  * 60)


if __name__ == '__main__':
    main()
