"""
generate_template.py

Generates tpa_new_associate_dashboard_TEMPLATE.html from the live dashboard.

Strips all BQ-injected runtime data (RAW, WKS, SHIFT_MAP) and replaces
FC-specific strings with {{placeholder}} tokens so the template can be
re-used for any fulfillment center.

Usage:
    python generate_template.py
"""

import os
import re
import sys
from pathlib import Path

WS = Path(__file__).parent
SRC  = WS / 'tpa_new_associate_dashboard.html'
DEST = WS / 'tpa_new_associate_dashboard_TEMPLATE.html'


def main() -> None:
    if not SRC.exists():
        sys.exit(f'ERROR: source file not found: {SRC}')

    print(f'Reading {SRC.name} ({SRC.stat().st_size / 1024:.1f} KB) ...')
    html = SRC.read_text(encoding='utf-8')

    # ── Strip runtime data injected by refresh_new_assoc_dashboard.py ───
    html = re.sub(
        r'const RAW=\[.*?\];',
        'const RAW=[];',
        html, flags=re.DOTALL, count=1,
    )
    html = re.sub(
        r'const WKS=\[.*?\];',
        'const WKS=[];',
        html, count=1,
    )
    html = re.sub(
        r'const SHIFT_MAP=\{.*?\};',
        'const SHIFT_MAP={};',
        html, flags=re.DOTALL, count=1,
    )

    # ── Reset live-week badge ────────────────────────────────────────────
    html = re.sub(
        r'&#9679;\s*WK\s*\d+\s*LIVE',
        '&#9679; WK -- LIVE',
        html, count=1,
    )

    # ── Generalise FC-specific display strings ───────────────────────────
    replacements = [
        ('TPA New Associate Performance | Tampa FC',
         'New Associate Performance | {{FC_NAME}}'),
        ('TPA &mdash; New Associate Performance',
         '{{FC}} &mdash; New Associate Performance'),
        ('Tampa FC',     '{{FC_NAME}}'),
        ('Hired After Jan 30, 2026', 'Hired After {{HIRE_AFTER}}'),
        ('FYE 2027',     '{{FISCAL_YEAR}}'),
        ('Drax Data (wmt-drax-prod)', 'Drax Data ({{BQ_PROJECT}})'),
    ]
    for old, new in replacements:
        html = html.replace(old, new, 1)

    DEST.write_text(html, encoding='utf-8')
    print(f'Template written -> {DEST.name} ({DEST.stat().st_size / 1024:.1f} KB)')
    print('Done!')


if __name__ == '__main__':
    main()
