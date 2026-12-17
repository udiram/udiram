#!/usr/bin/env python3
"""Generate an animated, theme-adaptive GitHub contribution graph header for @udiram.

Uses only Python 3.12 stdlib + GitHub GraphQL API (built-in GITHUB_TOKEN in Actions).
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "udiram")
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

# Exact GitHub Primer contribution square palettes (NONE -> FOURTH_QUARTILE)
LEVEL_PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "NONE": "#161b22",
        "FIRST_QUARTILE": "#0e4429",
        "SECOND_QUARTILE": "#006d32",
        "THIRD_QUARTILE": "#26a641",
        "FOURTH_QUARTILE": "#39d353",
        "PULSE_EMPTY": "#1f2933",
        "PULSE_ACTIVE": "#56d364",
        "CELL_STROKE": "rgba(255,255,255,0.04)",
        "MUTED": "#8b949e",
        "ACCENT": "#39d353",
    },
    "light": {
        "NONE": "#ebedf0",
        "FIRST_QUARTILE": "#9be9a8",
        "SECOND_QUARTILE": "#40c463",
        "THIRD_QUARTILE": "#30a14e",
        "FOURTH_QUARTILE": "#216e39",
        "PULSE_EMPTY": "#dce3ea",
        "PULSE_ACTIVE": "#1a7f37",
        "CELL_STROKE": "rgba(27,31,35,0.06)",
        "MUTED": "#656d76",
        "ACCENT": "#1a7f37",
    },
}

MONO_FONT = "ui-monospace, 'SFMono-Regular', 'SF Mono', Menlo, Consolas, monospace"


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def get_token() -> str:
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        tok = os.environ.get(var, "").strip()
        if tok:
            return tok
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
        if out:
            return out
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass
    raise RuntimeError("No GitHub token found in GITHUB_TOKEN, GH_TOKEN, or `gh auth token`.")


def fetch_calendar(token: str) -> dict[str, Any]:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-contrib-header",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL error {err.code}: {detail}") from err
    if "errors" in body:
        raise RuntimeError(f"GitHub GraphQL returned errors: {body['errors']}")
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def render_contrib_svg(calendar: dict[str, Any], mode: str) -> str:
    pal = LEVEL_PALETTES[mode]
    weeks = calendar["weeks"]
    total = int(calendar["totalContributions"])
    weekly_totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    active_days = sum(1 for w in weeks for d in w["contributionDays"] if d["contributionCount"] > 0)
    peak_week = max(weekly_totals) if weekly_totals else 0

    cell = 12
    gap = 3.5
    step = cell + gap
    n_weeks = len(weeks)
    pad_x = 4.0
    pad_top = 18.0
    grid_w = n_weeks * step - gap
    width = round(grid_w + pad_x * 2, 1)
    grid_h = 7 * step - gap
    height = round(pad_top + grid_h + 26.0, 1)

    # Subtle month labels above the grid (authentic GitHub layout)
    month_svg: list[str] = []
    last_month = ""
    last_label_x = -99.0
    for w_idx, week in enumerate(weeks):
        first_day = week.get("firstDay", "")
        if not first_day:
            continue
        try:
            d_obj = dt.date.fromisoformat(first_day)
        except ValueError:
            continue
        mon = d_obj.strftime("%b")
        x = pad_x + w_idx * step
        if mon != last_month and (x - last_label_x) >= 34:
            month_svg.append(
                f'  <text x="{x:.1f}" y="11" class="lbl" fill="{pal["MUTED"]}">{mon}</text>'
            )
            last_month = mon
            last_label_x = x

    # Single calm left-to-right scan-wave across the real contribution heatmap on load
    # (SMIL <animate> works natively inside GitHub <img> tags, just like @leereilly's header)
    rects: list[str] = []
    sweep_dur = 4.8
    for w_idx, week in enumerate(weeks):
        x = pad_x + w_idx * step
        delay = round(0.15 + (w_idx / max(n_weeks - 1, 1)) * 2.4, 2)
        for d_idx, day in enumerate(week["contributionDays"]):
            y = pad_top + d_idx * step
            level = day.get("contributionLevel", "NONE")
            base_fill = pal.get(level, pal["NONE"])
            is_active = level != "NONE"
            peak_fill = pal["PULSE_ACTIVE"] if is_active else pal["PULSE_EMPTY"]
            if is_active:
                rects.append(
                    f'  <rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" '
                    f'fill="{base_fill}" stroke="{pal["CELL_STROKE"]}" stroke-width="0.6">'
                    f'<animate attributeName="fill" values="{base_fill};{peak_fill};{base_fill}" '
                    f'keyTimes="0;0.45;1" dur="0.75s" begin="{delay}s" repeatCount="1" fill="freeze"/>'
                    f"</rect>"
                )
            else:
                rects.append(
                    f'  <rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" '
                    f'fill="{base_fill}" stroke="{pal["CELL_STROKE"]}" stroke-width="0.6"/>'
                )

    footer_y = pad_top + grid_h + 16.0
    legend_levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    legend_svg: list[str] = []
    legend_end = width - pad_x
    legend_svg.append(
        f'  <text x="{legend_end:.1f}" y="{footer_y:.1f}" class="lbl" fill="{pal["MUTED"]}" text-anchor="end">More</text>'
    )
    sq_start = legend_end - 32 - len(legend_levels) * 13
    legend_svg.append(
        f'  <text x="{sq_start - 5:.1f}" y="{footer_y:.1f}" class="lbl" fill="{pal["MUTED"]}" text-anchor="end">Less</text>'
    )
    for idx, lvl in enumerate(legend_levels):
        sx = sq_start + idx * 13
        sy = footer_y - 8.5
        legend_svg.append(
            f'  <rect x="{sx:.1f}" y="{sy:.1f}" width="10" height="10" rx="2" fill="{pal[lvl]}" stroke="{pal["CELL_STROKE"]}" stroke-width="0.6"/>'
        )

    summary = f"{total:,} contributions in the last year · {active_days} active days · peak {peak_week}/wk"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="cg-title">
  <title id="cg-title">{esc(summary)}</title>
  <style>
    .lbl {{
      font-family: {MONO_FONT};
      font-size: 10px;
    }}
  </style>
{chr(10).join(month_svg)}
{chr(10).join(rects)}
  <text x="{pad_x:.1f}" y="{footer_y:.1f}" class="lbl" fill="{pal['MUTED']}">{esc(summary)}</text>
{chr(10).join(legend_svg)}
</svg>
"""


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = get_token()
    calendar = fetch_calendar(token)

    for mode in ("dark", "light"):
        svg = render_contrib_svg(calendar, mode)
        (ASSETS_DIR / f"contrib-{mode}.svg").write_text(svg, encoding="utf-8")

    print(
        f"Generated contribution graph SVGs "
        f"(total={calendar['totalContributions']}, weeks={len(calendar['weeks'])})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
