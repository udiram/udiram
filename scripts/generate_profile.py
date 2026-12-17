#!/usr/bin/env python3
"""Generate dual-theme (light/dark) SVG assets for github.com/udiram.

Zero third-party dependencies — runs cleanly with Python 3.10+ stdlib in
GitHub Actions using the built-in GITHUB_TOKEN.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import subprocess
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

USERNAME = os.environ.get("GITHUB_USERNAME", "udiram")
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests(states: MERGED) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        updatedAt
        primaryLanguage { name color }
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "card_bg": "#fafbf9",
        "card_surface": "#ffffff",
        "card_tint": "#f0f3ef",
        "border": "#d5dcd5",
        "hairline": "#e2e8e2",
        "ink": "#202b25",
        "muted": "#525e57",
        "subtle": "#6e7a73",
        "green": "#244c40",
        "green_soft": "#e6efe9",
        "rust": "#9d4c32",
        "rust_soft": "#f7eae5",
        "grid": "#202b25",
        "grid_opacity": "0.035",
        "well_bg": "#070b08",
        "well_border": "#1d2d24",
        "well_ink": "#d9e2dc",
        "well_muted": "#7e9688",
        "contour": "#86ef9a",
        "oar": "#e4a184",
        "lang_1": "#244c40",
        "lang_2": "#9d4c32",
        "lang_3": "#9e7b2f",
        "lang_4": "#4c6c61",
        "lang_5": "#73827a",
        "lang_6": "#9ea9a2",
    },
    "dark": {
        "card_bg": "#151f1a",
        "card_surface": "#19251f",
        "card_tint": "#1f2e26",
        "border": "#33463c",
        "hairline": "#283930",
        "ink": "#ecece1",
        "muted": "#b4c1b8",
        "subtle": "#86978d",
        "green": "#b2d3be",
        "green_soft": "#22342b",
        "rust": "#e4a184",
        "rust_soft": "#342621",
        "grid": "#ecece1",
        "grid_opacity": "0.035",
        "well_bg": "#070b08",
        "well_border": "#263a2f",
        "well_ink": "#d9e2dc",
        "well_muted": "#7e9688",
        "contour": "#86ef9a",
        "oar": "#e4a184",
        "lang_1": "#86ef9a",
        "lang_2": "#e4a184",
        "lang_3": "#d6b14a",
        "lang_4": "#7aa896",
        "lang_5": "#6b8278",
        "lang_6": "#4f6259",
    },
}

FEATURED_PROJECTS = [
    {
        "slug": "radkev",
        "repo": "RadKev",
        "index": "01",
        "eyebrow": "RADIOLOGY DECISION AI",
        "title": "RadKev",
        "line1": "Open-weight 9B & 27B decision models returning",
        "line2": "calibrated single-pass radiology probabilities.",
        "stack": "Python · Hugging Face · LoRA",
        "badge_fallback": "9B & 27B WEIGHTS",
        "accent": "green",
        "lang_color_light": "#244c40",
        "lang_color_dark": "#86ef9a",
        "glyph": "pulse",
    },
    {
        "slug": "protocoliq",
        "repo": "ProtocolIQ_RSNA",
        "index": "02",
        "eyebrow": "CLINICAL EHR · RSNA 2026",
        "title": "ProtocolIQ",
        "line1": "Guideline-grounded CT protocoling inside the EHR",
        "line2": "with CDS Hooks 2.0, FHIR R5, and cited ACR rules.",
        "stack": "Python · FastAPI · React · FHIR",
        "badge_fallback": "LIVE DEMO",
        "accent": "green",
        "lang_color_light": "#244c40",
        "lang_color_dark": "#86ef9a",
        "glyph": "protocol",
    },
    {
        "slug": "medphysbench",
        "repo": "MedPhysBench",
        "index": "03",
        "eyebrow": "EVALUATION & SAFETY",
        "title": "MedPhysBench",
        "line1": "Safety-aware benchmark with deterministic graders",
        "line2": "and sealed task packs for medical-physics AI.",
        "stack": "Python · TypeScript · MIT / CC0",
        "badge_fallback": "BENCHMARK",
        "accent": "green",
        "lang_color_light": "#244c40",
        "lang_color_dark": "#86ef9a",
        "glyph": "shield",
    },
    {
        "slug": "voxelweave",
        "repo": "VoxelWeave-Designer",
        "index": "04",
        "eyebrow": "DICOM → FABRICATION",
        "title": "VoxelWeave Designer",
        "line1": "Six-stage macOS workspace turning clinical DICOM",
        "line2": "series into calibrated Prusa XL CT phantoms.",
        "stack": "TypeScript · Tauri · Python",
        "badge_fallback": "MACOS · 6 STAGES",
        "accent": "rust",
        "lang_color_light": "#9d4c32",
        "lang_color_dark": "#e4a184",
        "glyph": "cube",
    },
    {
        "slug": "manim-ppt",
        "repo": "manim-ppt",
        "index": "05",
        "eyebrow": "PRESENTATION ENGINE",
        "title": "manim-ppt",
        "line1": "Exports Manim animations as native, editable",
        "line2": "PowerPoint Morph slides — zero video clips.",
        "stack": "Python · Manim · OOXML · MIT",
        "badge_fallback": "NATIVE MORPH",
        "accent": "rust",
        "lang_color_light": "#9d4c32",
        "lang_color_dark": "#e4a184",
        "glyph": "layers",
    },
    {
        "slug": "spectrepdf",
        "repo": "SpectrePDF",
        "index": "06",
        "eyebrow": "PRIVACY & OCR",
        "title": "SpectrePDF",
        "line1": "High-resolution OCR detection, smart line grouping,",
        "line2": "and irreversible PDF redaction for de-identification.",
        "stack": "Python · Tesseract · OpenCV",
        "badge_fallback": "OPEN SOURCE",
        "accent": "rust",
        "lang_color_light": "#9d4c32",
        "lang_color_dark": "#e4a184",
        "glyph": "redact",
    },
]

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"
MONO = "ui-monospace, 'SFMono-Regular', 'SF Mono', Menlo, Consolas, monospace"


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


def fetch_github_data(token: str) -> dict[str, Any]:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-generator",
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
    return body["data"]["user"]


def compute_metrics(user: dict[str, Any]) -> dict[str, Any]:
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks_raw = cal["weeks"]
    weekly_counts = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks_raw]
    week_dates = [w["firstDay"] for w in weeks_raw]
    days = [d for w in weeks_raw for d in w["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_week = max(weekly_counts) if weekly_counts else 0
    peak_week_idx = weekly_counts.index(peak_week) if weekly_counts else 0

    repos = user["repositories"]["nodes"]
    repo_map = {r["name"]: r for r in repos}

    # Aggregate language bytes with a 200KB per-repo cap so vendored datasets/notebooks don't skew.
    buckets: Counter[str] = Counter()
    for r in repos:
        for edge in r["languages"]["edges"]:
            lang = edge["node"]["name"]
            if lang in ("Jupyter Notebook", "Rich Text Format"):
                continue
            capped = min(int(edge["size"]), 200_000)
            if lang == "Python":
                buckets["Python"] += capped
            elif lang == "TypeScript":
                buckets["TypeScript"] += capped
            elif lang in ("C", "C++", "Cython"):
                buckets["C / C++"] += capped
            elif lang in ("HTML", "CSS", "SCSS"):
                buckets["HTML / CSS"] += capped
            elif lang == "JavaScript":
                buckets["JavaScript"] += capped
            else:
                buckets["TeX & Other"] += capped

    total_lang_bytes = sum(buckets.values()) or 1
    lang_items = [
        {"name": name, "pct": round(size * 100.0 / total_lang_bytes, 1)}
        for name, size in buckets.most_common(6)
    ]
    # Normalize last item so displayed percentages add up cleanly to 100.0
    if lang_items:
        diff = round(100.0 - sum(item["pct"] for item in lang_items), 1)
        lang_items[-1]["pct"] = round(max(0.1, lang_items[-1]["pct"] + diff), 1)

    return {
        "total_contributions": int(cal["totalContributions"]),
        "merged_prs": int(user["pullRequests"]["totalCount"]),
        "public_source_repos": int(user["repositories"]["totalCount"]),
        "active_days": active_days,
        "peak_week": peak_week,
        "peak_week_idx": peak_week_idx,
        "weekly_counts": weekly_counts,
        "week_dates": week_dates,
        "languages": lang_items,
        "repos": repo_map,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def render_hero(mode: str) -> str:
    t = THEMES[mode]
    # Mathematical axial Shepp-Logan / clinical CT phantom centered in the right instrument well
    # Well rect: x=532, y=20, w=324, h=228 -> center (694, 134)
    cx, cy = 694, 136

    # Subtle architectural background grid on left editorial surface
    grid_lines = []
    for gx in range(56, 512, 32):
        grid_lines.append(
            f'<line x1="{gx}" y1="20" x2="{gx}" y2="248" stroke="{t["grid"]}" stroke-opacity="{t["grid_opacity"]}" stroke-width="1"/>'
        )
    for gy in range(52, 248, 32):
        grid_lines.append(
            f'<line x1="20" y1="{gy}" x2="516" y2="{gy}" stroke="{t["grid"]}" stroke-opacity="{t["grid_opacity"]}" stroke-width="1"/>'
        )

    # Instrument well reticle grid
    well_grid = []
    for wx in range(556, 856, 24):
        well_grid.append(
            f'<line x1="{wx}" y1="20" x2="{wx}" y2="248" stroke="{t["contour"]}" stroke-opacity="0.055" stroke-width="1"/>'
        )
    for wy in range(44, 248, 24):
        well_grid.append(
            f'<line x1="532" y1="{wy}" x2="856" y2="{wy}" stroke="{t["contour"]}" stroke-opacity="0.055" stroke-width="1"/>'
        )

    # Hounsfield scale wedge ticks at bottom of well
    hu_bars = []
    hu_shades = ["#151b18", "#26312c", "#3e4e47", "#5c7067", "#84998f", "#b6c8bf", "#e5eee9"]
    for idx, shade in enumerate(hu_shades):
        bx = 672 + idx * 8
        hu_bars.append(f'<rect x="{bx}" y="229" width="7" height="5" rx="1" fill="{shade}"/>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 268" width="880" height="268" role="img" aria-labelledby="hero-title hero-desc">
  <title id="hero-title">Udbhav Ram — Medical Physics PhD Student at UW-Madison</title>
  <desc id="hero-desc">Editorial masthead paired with a clinical axial CT phantom and radiotherapy target contour viewport.</desc>
  <defs>
    <clipPath id="well-clip-{mode}">
      <rect x="532" y="20" width="324" height="228" rx="9"/>
    </clipPath>
    <linearGradient id="scan-beam-{mode}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['contour']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{t['contour']}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{t['contour']}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="ct-glow-{mode}" cx="50%" cy="50%" r="55%">
      <stop offset="0%" stop-color="#192820" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="#070b08" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="target-glow-{mode}" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['contour']}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{t['contour']}" stop-opacity="0.04"/>
    </radialGradient>
  </defs>
  <style>
    .serif {{ font-family: {SERIF}; }}
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
    @keyframes scanSweep {{
      0% {{ transform: translateY(-20px); opacity: 0; }}
      12% {{ opacity: 1; }}
      88% {{ opacity: 1; }}
      100% {{ transform: translateY(205px); opacity: 0; }}
    }}
    @keyframes isoPulse {{
      0%, 100% {{ opacity: 0.95; transform: scale(1); }}
      50% {{ opacity: 0.35; transform: scale(1.22); }}
    }}
    @keyframes statusBlink {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.4; }}
    }}
    .scan-line {{ animation: scanSweep 6.8s ease-in-out infinite; }}
    .iso-ring {{
      transform-box: fill-box;
      transform-origin: center;
      animation: isoPulse 3.2s ease-in-out infinite;
    }}
    .status-dot {{ animation: statusBlink 2.8s ease-in-out infinite; }}
    @media (prefers-reduced-motion: reduce) {{
      .scan-line, .iso-ring, .status-dot {{ animation: none; }}
    }}
  </style>

  <!-- Outer Frame -->
  <rect x="0.5" y="0.5" width="879" height="267" rx="12" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1"/>

  <!-- Subtle Left Drafting Grid -->
  {''.join(grid_lines)}

  <!-- Top Precision Accent Rule -->
  <rect x="28" y="20" width="22" height="2.5" rx="1.25" fill="{t['rust']}"/>
  <rect x="54" y="20.75" width="458" height="1" fill="{t['hairline']}"/>

  <!-- Top Eyebrow Rail -->
  <circle class="status-dot" cx="33" cy="44" r="3.5" fill="{t['green']}"/>
  <text class="mono" x="45" y="48" font-size="10.2" letter-spacing="1.2" fill="{t['green']}" font-weight="600">UW–MADISON · ZHANG LAB<tspan fill="{t['subtle']}" font-weight="400">   //   MEDICAL PHYSICS &amp; RADIOLOGY</tspan></text>

  <!-- Signature Serif Wordmark (matches udbhavram.com) -->
  <text class="serif" x="28" y="106" font-size="47" letter-spacing="-1.1" fill="{t['ink']}">Udbhav Ram<tspan fill="{t['rust']}">.</tspan></text>

  <!-- Positioning Copy -->
  <text class="sans" x="30" y="138" font-size="14.5" fill="{t['muted']}">PhD student building clinically grounded AI, medical imaging</text>
  <text class="sans" x="30" y="159" font-size="14.5" fill="{t['muted']}">systems, and radiation oncology software.</text>

  <!-- Hairline Divider -->
  <line x1="28" y1="181" x2="512" y2="181" stroke="{t['hairline']}" stroke-width="1"/>

  <!-- Structured Proof Columns -->
  <text class="mono" x="28" y="201" font-size="9.2" letter-spacing="1.1" fill="{t['subtle']}">DOCTORATE</text>
  <text class="sans" x="28" y="219" font-size="12.5" font-weight="600" fill="{t['ink']}">UW–Madison MedPhys</text>

  <line x1="188" y1="192" x2="188" y2="224" stroke="{t['hairline']}" stroke-width="1"/>
  <text class="mono" x="204" y="201" font-size="9.2" letter-spacing="1.1" fill="{t['subtle']}">COLLABORATION</text>
  <text class="sans" x="204" y="219" font-size="12.5" font-weight="600" fill="{t['ink']}">UAB RadOnc</text>

  <line x1="330" y1="192" x2="330" y2="224" stroke="{t['hairline']}" stroke-width="1"/>
  <text class="mono" x="346" y="201" font-size="9.2" letter-spacing="1.1" fill="{t['subtle']}">PUBLIC RECORD</text>
  <text class="sans" x="346" y="219" font-size="12.5" font-weight="600" fill="{t['ink']}">4 Papers · 27 Talks</text>

  <!-- Bottom Coordinate Strip -->
  <text class="mono" x="28" y="248" font-size="9.4" letter-spacing="1.0" fill="{t['subtle']}">MADISON, WI  ·  CLINICAL AI  ·  AUTO-SEGMENTATION  ·  ADAPTIVE RT</text>

  <!-- Right Clinical-Instrument DICOM / Phantom Well -->
  <rect x="532" y="20" width="324" height="228" rx="9" fill="{t['well_bg']}" stroke="{t['well_border']}" stroke-width="1"/>
  <g clip-path="url(#well-clip-{mode})">
    <rect x="532" y="20" width="324" height="228" fill="url(#ct-glow-{mode})"/>
    {''.join(well_grid)}

    <!-- Corner Registration Brackets -->
    <path d="M542 36 V29 H549 M846 36 V29 H839 M542 232 V239 H549 M846 232 V239 H839"
          fill="none" stroke="#4f6d5d" stroke-width="1.2"/>

    <!-- Top HUD -->
    <text class="mono" x="553" y="38" font-size="8.8" letter-spacing="1.0" fill="{t['well_muted']}">AXIAL CT · PHANTOM</text>
    <text class="mono" x="835" y="38" font-size="8.8" letter-spacing="0.8" fill="{t['contour']}" text-anchor="end">W:400 L:40</text>

    <!-- Classic Axial Shepp-Logan CT Phantom Geometry -->
    <g transform="translate({cx}, {cy})">
      <!-- Outer cortical skull rim -->
      <ellipse cx="0" cy="0" rx="64" ry="82" fill="#2c3530" stroke="#7d8f85" stroke-width="2.4" stroke-opacity="0.72"/>
      <!-- Inner cranial vault -->
      <ellipse cx="0" cy="1.5" rx="58" ry="75" fill="#171f1b"/>
      <!-- Soft-tissue parenchymal shell -->
      <ellipse cx="0" cy="2" rx="53" ry="69" fill="#222d27" fill-opacity="0.85"/>
      <!-- Right & left ventricular cavities -->
      <ellipse cx="16" cy="2" rx="9" ry="26" transform="rotate(-18 16 2)" fill="#0a0f0c" stroke="#394b42" stroke-width="0.8"/>
      <ellipse cx="-16" cy="2" rx="12" ry="30" transform="rotate(18 -16 2)" fill="#0a0f0c" stroke="#394b42" stroke-width="0.8"/>
      <!-- Superior subtle parenchymal structure -->
      <ellipse cx="0" cy="-28" rx="16" ry="20" fill="#324139" fill-opacity="0.65"/>
      <!-- Central midline structures -->
      <ellipse cx="0" cy="-8" rx="5" ry="6" fill="#3f5248" fill-opacity="0.7"/>
      <ellipse cx="0" cy="14" rx="5" ry="6" fill="#3f5248" fill-opacity="0.65"/>
      <!-- Posterior subtle lesions/structures -->
      <ellipse cx="-8" cy="48" rx="4.5" ry="3" fill="#4f6459" fill-opacity="0.75"/>
      <ellipse cx="0" cy="48" rx="3" ry="3" fill="#4f6459" fill-opacity="0.75"/>
      <ellipse cx="7" cy="48" rx="3" ry="4.5" fill="#4f6459" fill-opacity="0.75"/>

      <!-- OAR Avoidance Contour (Terracotta) -->
      <path d="M-27 -18 C-19 -28, -9 -22, -7 -6 C-5 12, -13 28, -22 28 C-30 28, -34 10, -31 -6 Z"
            fill="{t['oar']}" fill-opacity="0.10" stroke="{t['oar']}" stroke-width="1.2" stroke-dasharray="3 2.5"/>

      <!-- Planning Target Volume (PTV dashed margin) -->
      <path d="M12 -38 C28 -44, 46 -32, 46 -13 C46 5, 33 17, 16 14 C3 12, -2 -2, 1 -18 C3 -28, 6 -35, 12 -38 Z"
            fill="none" stroke="{t['contour']}" stroke-opacity="0.58" stroke-width="1.1" stroke-dasharray="3.5 2.5"/>

      <!-- Gross Tumor Volume / Segmented Target Contour (Solid #86ef9a) -->
      <path d="M15 -31 C27 -35, 39 -26, 39 -13 C39 -1, 29 8, 17 6 C8 4, 4 -5, 6 -17 C8 -24, 10 -29, 15 -31 Z"
            fill="url(#target-glow-{mode})" stroke="{t['contour']}" stroke-width="1.6"/>

      <!-- Isocenter Crosshair & Pulse -->
      <line x1="22" y1="-28" x2="22" y2="-2" stroke="{t['contour']}" stroke-opacity="0.55" stroke-width="0.9"/>
      <line x1="9" y1="-15" x2="35" y2="-15" stroke="{t['contour']}" stroke-opacity="0.55" stroke-width="0.9"/>
      <circle class="iso-ring" cx="22" cy="-15" r="5.5" fill="none" stroke="{t['contour']}" stroke-width="1.1"/>
      <circle cx="22" cy="-15" r="2" fill="{t['contour']}"/>

      <!-- Precision Callout Leaders -->
      <polyline points="42,-23 58,-37 86,-37" fill="none" stroke="{t['contour']}" stroke-opacity="0.7" stroke-width="0.9"/>
      <text class="mono" x="89" y="-34" font-size="8.2" fill="{t['contour']}">PTV</text>
      <text class="mono" x="89" y="-24" font-size="7.6" fill="{t['well_muted']}">D95%</text>

      <polyline points="-31,8 -56,20 -84,20" fill="none" stroke="{t['oar']}" stroke-opacity="0.7" stroke-width="0.9"/>
      <text class="mono" x="-87" y="23" font-size="8.2" fill="{t['oar']}" text-anchor="end">OAR</text>
      <text class="mono" x="-87" y="33" font-size="7.6" fill="{t['well_muted']}" text-anchor="end">SPARE</text>
    </g>

    <!-- Animated Axial Scan Sweep -->
    <g class="scan-line">
      <rect x="536" y="34" width="316" height="22" fill="url(#scan-beam-{mode})"/>
      <line x1="536" y1="45" x2="852" y2="45" stroke="{t['contour']}" stroke-opacity="0.38" stroke-width="0.8"/>
    </g>

    <!-- Bottom Instrument Scale & Coordinates -->
    <text class="mono" x="553" y="235" font-size="8.4" fill="{t['well_muted']}">ISO 0.0, 0.0</text>
    {''.join(hu_bars)}
    <text class="mono" x="835" y="235" font-size="8.4" fill="{t['well_muted']}" text-anchor="end">10 mm</text>
    <line x1="776" y1="232" x2="794" y2="232" stroke="{t['well_muted']}" stroke-width="1"/>
    <line x1="776" y1="229" x2="776" y2="235" stroke="{t['well_muted']}" stroke-width="1"/>
    <line x1="794" y1="229" x2="794" y2="235" stroke="{t['well_muted']}" stroke-width="1"/>
  </g>
</svg>
"""


def render_glyph(kind: str, stroke: str) -> str:
    if kind == "pulse":
        return (
            f'<polyline points="2,10 5.5,10 7.5,4 10.5,15 12.5,8.5 14.5,10 18,10" '
            f'fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if kind == "protocol":
        return (
            f'<rect x="3.5" y="2.5" width="13" height="15" rx="2" fill="none" stroke="{stroke}" stroke-width="1.5"/>'
            f'<line x1="6.5" y1="7" x2="13.5" y2="7" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/>'
            f'<line x1="6.5" y1="10.5" x2="13.5" y2="10.5" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/>'
            f'<line x1="6.5" y1="14" x2="10.5" y2="14" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/>'
        )
    if kind == "shield":
        return (
            f'<path d="M10 2.5 L16.5 5 V10 C16.5 13.8 13.7 16.5 10 17.8 C6.3 16.5 3.5 13.8 3.5 10 V5 Z" '
            f'fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<polyline points="7.2,10.2 9.2,12.2 13,8.2" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    if kind == "cube":
        return (
            f'<polygon points="10,2.5 16.8,6.2 16.8,13.8 10,17.5 3.2,13.8 3.2,6.2" '
            f'fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<polyline points="3.2,6.2 10,10 16.8,6.2" fill="none" stroke="{stroke}" stroke-width="1.3"/>'
            f'<line x1="10" y1="10" x2="10" y2="17.5" stroke="{stroke}" stroke-width="1.3"/>'
        )
    if kind == "layers":
        return (
            f'<polygon points="10,3 17,6.8 10,10.6 3,6.8" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<polyline points="3,10.4 10,14.2 17,10.4" fill="none" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<polyline points="3,13.8 10,17.5 17,13.8" fill="none" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    return (
        f'<rect x="3" y="3" width="14" height="14" rx="2" fill="none" stroke="{stroke}" stroke-width="1.5"/>'
        f'<rect x="5.8" y="6.5" width="8.4" height="2.4" rx="0.8" fill="{stroke}"/>'
        f'<line x1="5.8" y1="12.2" x2="12.2" y2="12.2" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/>'
    )


def render_project_card(project: dict[str, str], repo_info: dict[str, Any] | None, mode: str) -> str:
    t = THEMES[mode]
    accent = t["green"] if project["accent"] == "green" else t["rust"]
    accent_soft = t["green_soft"] if project["accent"] == "green" else t["rust_soft"]
    dot_color = project["lang_color_light"] if mode == "light" else project["lang_color_dark"]

    stars = int(repo_info.get("stargazerCount", 0)) if repo_info else 0
    forks = int(repo_info.get("forkCount", 0)) if repo_info else 0
    if stars >= 2:
        badge_text = f"★ {stars} · {forks} FORKS" if forks > 0 else f"★ {stars}"
    else:
        badge_text = project["badge_fallback"]

    badge_width = max(72, len(badge_text) * 6.5 + 18)
    badge_x = 412 - badge_width
    glyph_svg = render_glyph(project["glyph"], accent)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 432 158" width="432" height="158" role="img" aria-labelledby="title-{project['slug']}">
  <title id="title-{project['slug']}">{esc(project['title'])} — {esc(project['eyebrow'])}</title>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>

  <!-- Card Frame -->
  <rect x="0.5" y="0.5" width="431" height="157" rx="10" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1"/>
  <!-- Left Precision Accent Strip -->
  <rect x="1.5" y="16" width="3" height="126" rx="1.5" fill="{accent}"/>

  <!-- Eyebrow + Live Status Pill -->
  <text class="mono" x="22" y="29" font-size="9.4" letter-spacing="1.15" fill="{accent}" font-weight="600">{esc(project['index'])} // {esc(project['eyebrow'])}</text>
  <rect x="{badge_x:.1f}" y="16" width="{badge_width:.1f}" height="19" rx="4" fill="{accent_soft}"/>
  <text class="mono" x="{badge_x + badge_width / 2:.1f}" y="29" font-size="8.8" letter-spacing="0.7" fill="{accent}" font-weight="600" text-anchor="middle">{esc(badge_text)}</text>

  <!-- Title + Minimal Icon -->
  <g transform="translate(20, 44)">{glyph_svg}</g>
  <text class="sans" x="48" y="60" font-size="18" font-weight="700" letter-spacing="-0.3" fill="{t['ink']}">{esc(project['title'])}</text>

  <!-- Crisp Two-Line Description -->
  <text class="sans" x="22" y="85" font-size="12.8" fill="{t['muted']}">{esc(project['line1'])}</text>
  <text class="sans" x="22" y="104" font-size="12.8" fill="{t['muted']}">{esc(project['line2'])}</text>

  <!-- Footer Hairline -->
  <line x1="22" y1="121" x2="412" y2="121" stroke="{t['hairline']}" stroke-width="1"/>

  <!-- Tech Stack & Action -->
  <circle cx="27" cy="139" r="3.6" fill="{dot_color}"/>
  <text class="mono" x="37" y="142.5" font-size="9.6" fill="{t['subtle']}">{esc(project['stack'])}</text>
  <text class="mono" x="412" y="142.5" font-size="9.8" font-weight="600" fill="{accent}" text-anchor="end">udiram/{esc(project['repo'])} ↗</text>
</svg>
"""


def build_smooth_path(points: list[tuple[float, float]], y_min: float, y_max: float) -> str:
    """Monotone-clamped cubic Bezier path so waveform never dips below baseline."""
    n = len(points)
    if n == 0:
        return ""
    if n == 1:
        return f"M {points[0][0]:.1f} {points[0][1]:.1f}"

    d = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]
    for i in range(n - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(n - 1, i + 2)]

        # Smooth tangent with clamping to prevent overshoot below y_max or above y_min
        cp1x = p1[0] + (p2[0] - p0[0]) / 6.0
        cp1y = p1[1] + (p2[1] - p0[1]) / 6.0
        cp2x = p2[0] - (p3[0] - p1[0]) / 6.0
        cp2y = p2[1] - (p3[1] - p1[1]) / 6.0

        lo = min(p1[1], p2[1])
        hi = max(p1[1], p2[1])
        cp1y = max(y_min, min(y_max, max(lo - 4, min(hi + 4, cp1y))))
        cp2y = max(y_min, min(y_max, max(lo - 4, min(hi + 4, cp2y))))

        d.append(f"C {cp1x:.1f} {cp1y:.1f}, {cp2x:.1f} {cp2y:.1f}, {p2[0]:.1f} {p2[1]:.1f}")
    return " ".join(d)


def render_telemetry(metrics: dict[str, Any], mode: str) -> str:
    t = THEMES[mode]

    # Waveform plot coordinates inside the obsidian well (x=24..532, y=120..236)
    wx0, wx1 = 42.0, 514.0
    wy_top, wy_base = 156.0, 212.0
    counts = metrics["weekly_counts"] or [0] * 52
    dates = metrics["week_dates"] or [""] * len(counts)
    max_val = max(max(counts), 1)
    n = len(counts)

    points: list[tuple[float, float]] = []
    for idx, val in enumerate(counts):
        x = wx0 + (wx1 - wx0) * (idx / max(n - 1, 1))
        # Subtle sqrt compression keeps quiet weeks legible while preserving big spikes
        norm = math.sqrt(val / max_val)
        y = wy_base - norm * (wy_base - wy_top)
        points.append((x, y))

    line_path = build_smooth_path(points, wy_top - 2.0, wy_base)
    area_path = f"{line_path} L {points[-1][0]:.1f} {wy_base:.1f} L {points[0][0]:.1f} {wy_base:.1f} Z"

    peak_idx = metrics["peak_week_idx"]
    peak_x, peak_y = points[peak_idx] if points else (wx0, wy_base)

    # Month axis ticks (~6 evenly spaced labels from real calendar week_dates)
    month_labels = []
    if dates and dates[0]:
        sample_indices = [0, 9, 18, 27, 36, 44, n - 1]
        seen_x = -999.0
        for idx in sample_indices:
            if idx < len(dates) and dates[idx]:
                x = points[idx][0]
                if x - seen_x < 48:
                    continue
                seen_x = x
                try:
                    mon = dt.date.fromisoformat(dates[idx]).strftime("%b").upper()
                except ValueError:
                    mon = ""
                anchor = "start" if idx == 0 else ("end" if idx == n - 1 else "middle")
                month_labels.append(
                    f'<text class="mono" x="{x:.1f}" y="228" font-size="8.2" fill="{t["well_muted"]}" text-anchor="{anchor}">{mon}</text>'
                )

    # Language segmented bar (x=554..854, width=300)
    lang_colors = [t["lang_1"], t["lang_2"], t["lang_3"], t["lang_4"], t["lang_5"], t["lang_6"]]
    bar_x = 554.0
    bar_w = 300.0
    bar_segments = []
    cur_x = bar_x
    langs = metrics["languages"]
    gap = 2.0
    usable_w = bar_w - gap * max(len(langs) - 1, 0)
    for i, item in enumerate(langs):
        seg_w = max(3.0, usable_w * (item["pct"] / 100.0))
        if i == len(langs) - 1:
            seg_w = max(2.0, (bar_x + bar_w) - cur_x)
        color = lang_colors[i % len(lang_colors)]
        bar_segments.append(
            f'<rect x="{cur_x:.1f}" y="144" width="{seg_w:.1f}" height="9" rx="2.5" fill="{color}"/>'
        )
        cur_x += seg_w + gap

    # Language 2-column × 3-row legend
    legend_rows = []
    for i, item in enumerate(langs[:6]):
        col = i % 2
        row = i // 2
        lx = 554 + col * 160
        pct_x = 692 if col == 0 else 854
        ly = 175 + row * 21
        color = lang_colors[i % len(lang_colors)]
        legend_rows.append(
            f'<circle cx="{lx + 4}" cy="{ly - 3.5}" r="3.5" fill="{color}"/>'
            f'<text class="sans" x="{lx + 14}" y="{ly}" font-size="11.4" fill="{t["ink"]}">{esc(item["name"])}</text>'
            f'<text class="mono" x="{pct_x}" y="{ly}" font-size="10.4" fill="{t["subtle"]}" text-anchor="end">{item["pct"]:.1f}%</text>'
        )

    kpis = [
        (f"{metrics['total_contributions']:,}", "CONTRIBUTIONS · 12 MO", t["green"]),
        (f"{metrics['merged_prs']:,}", "MERGED PRS · ALL-TIME", t["ink"]),
        (f"{metrics['public_source_repos']}", "PUBLIC SOURCE REPOS", t["ink"]),
        (f"{metrics['active_days']}", f"ACTIVE DAYS · PEAK {metrics['peak_week']}/WK", t["rust"]),
    ]
    kpi_svg = []
    col_w = 832 / 4.0
    for i, (val, label, val_color) in enumerate(kpis):
        kx = 24 + i * col_w
        if i > 0:
            kpi_svg.append(
                f'<line x1="{kx:.1f}" y1="54" x2="{kx:.1f}" y2="100" stroke="{t["hairline"]}" stroke-width="1"/>'
            )
        pad_x = kx + (18 if i > 0 else 4)
        kpi_svg.append(
            f'<text class="sans" x="{pad_x:.1f}" y="81" font-size="27" font-weight="700" letter-spacing="-0.6" fill="{val_color}">{esc(val)}</text>'
            f'<text class="mono" x="{pad_x:.1f}" y="99" font-size="8.8" letter-spacing="0.9" fill="{t["subtle"]}">{esc(label)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 252" width="880" height="252" role="img" aria-labelledby="tel-title tel-desc">
  <title id="tel-title">Live GitHub Engineering Telemetry for @udiram</title>
  <desc id="tel-desc">{metrics['total_contributions']:,} contributions over 12 months, {metrics['merged_prs']:,} merged PRs, 52-week contribution waveform, and public source language breakdown.</desc>
  <defs>
    <linearGradient id="wave-fill-{mode}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['contour']}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{t['contour']}" stop-opacity="0.01"/>
    </linearGradient>
  </defs>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
    @keyframes peakPulse {{
      0%, 100% {{ opacity: 0.9; transform: scale(1); }}
      50% {{ opacity: 0.25; transform: scale(1.45); }}
    }}
    .peak-halo {{
      transform-box: fill-box;
      transform-origin: center;
      animation: peakPulse 2.8s ease-in-out infinite;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .peak-halo {{ animation: none; }}
    }}
  </style>

  <!-- Outer Frame -->
  <rect x="0.5" y="0.5" width="879" height="251" rx="12" fill="{t['card_bg']}" stroke="{t['border']}" stroke-width="1"/>

  <!-- Top Header Strip -->
  <text class="mono" x="28" y="30" font-size="9.8" letter-spacing="1.2" fill="{t['green']}" font-weight="600">ENGINEERING TELEMETRY<tspan fill="{t['subtle']}" font-weight="400">   //   @UDIRAM</tspan></text>
  <text class="mono" x="852" y="30" font-size="9.2" letter-spacing="0.8" fill="{t['subtle']}" text-anchor="end">SYNCED {esc(metrics['synced_date'])} UTC · GITHUB ACTIONS</text>
  <line x1="24" y1="41" x2="856" y2="41" stroke="{t['hairline']}" stroke-width="1"/>

  <!-- 4 KPI Readout Modules -->
  {''.join(kpi_svg)}

  <!-- Left Obsidian Oscilloscope Well (52-Week Contribution Waveform) -->
  <rect x="24" y="116" width="508" height="118" rx="9" fill="{t['well_bg']}" stroke="{t['well_border']}" stroke-width="1"/>
  <text class="mono" x="40" y="135" font-size="8.8" letter-spacing="1.1" fill="{t['well_muted']}">52-WEEK CONTRIBUTION CADENCE</text>
  <text class="mono" x="516" y="135" font-size="8.8" letter-spacing="0.8" fill="{t['contour']}" text-anchor="end">PEAK {metrics['peak_week']} / WK</text>

  <!-- Subtle Horizontal Guide Lines -->
  <line x1="40" y1="156" x2="516" y2="156" stroke="{t['contour']}" stroke-opacity="0.09" stroke-width="1" stroke-dasharray="2 3"/>
  <line x1="40" y1="184" x2="516" y2="184" stroke="{t['contour']}" stroke-opacity="0.09" stroke-width="1" stroke-dasharray="2 3"/>
  <line x1="40" y1="212" x2="516" y2="212" stroke="{t['contour']}" stroke-opacity="0.20" stroke-width="1"/>

  <!-- Waveform Area & Curve -->
  <path d="{area_path}" fill="url(#wave-fill-{mode})"/>
  <path d="{line_path}" fill="none" stroke="{t['contour']}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>

  <!-- Peak Marker -->
  <circle class="peak-halo" cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="6" fill="none" stroke="{t['contour']}" stroke-width="1"/>
  <circle cx="{peak_x:.1f}" cy="{peak_y:.1f}" r="2.6" fill="{t['contour']}"/>

  <!-- Month Axis -->
  {''.join(month_labels)}

  <!-- Right Language Composition Panel -->
  <text class="mono" x="554" y="132" font-size="9.2" letter-spacing="1.1" fill="{t['ink']}" font-weight="600">LANGUAGE MIX</text>
  <text class="mono" x="854" y="132" font-size="8.6" letter-spacing="0.8" fill="{t['subtle']}" text-anchor="end">PUBLIC SOURCE</text>
  {''.join(bar_segments)}
  {''.join(legend_rows)}
  <text class="mono" x="554" y="232" font-size="8.3" fill="{t['subtle']}">Per-repo capped source bytes · notebooks excluded</text>
</svg>
"""


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = get_token()
    user = fetch_github_data(token)
    metrics = compute_metrics(user)

    for mode in ("light", "dark"):
        (ASSETS_DIR / f"hero-{mode}.svg").write_text(render_hero(mode), encoding="utf-8")
        (ASSETS_DIR / f"telemetry-{mode}.svg").write_text(render_telemetry(metrics, mode), encoding="utf-8")
        for project in FEATURED_PROJECTS:
            repo_info = metrics["repos"].get(project["repo"])
            svg = render_project_card(project, repo_info, mode)
            (ASSETS_DIR / f"card-{project['slug']}-{mode}.svg").write_text(svg, encoding="utf-8")

    print(
        f"Generated 16 SVGs in {ASSETS_DIR} "
        f"(contributions={metrics['total_contributions']}, merged_prs={metrics['merged_prs']}, "
        f"source_repos={metrics['public_source_repos']}, synced={metrics['synced_date']})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
