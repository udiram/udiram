#!/usr/bin/env python3
"""Update github.com/udiram profile README and dual-theme neofetch SVGs.

Zero third-party dependencies — runs in GitHub Actions with Python 3.12 stdlib
and the built-in GITHUB_TOKEN.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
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
README_PATH = REPO_ROOT / "README.md"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    pullRequests(states: MERGED) { totalCount }
    repositories(
      first: 100
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: {field: PUSHED_AT, direction: DESC}
    ) {
      totalCount
      nodes {
        name
        url
        description
        pushedAt
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name }
          }
        }
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 8) {
                nodes {
                  messageHeadline
                  committedDate
                  oid
                  author {
                    name
                    user { login }
                  }
                }
              }
            }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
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

# Exact GitHub Primer Dark & Light palettes so the single neofetch block
# integrates natively with github.com instead of looking like an external widget.
THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#161b22",
        "border": "#30363d",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "dots": "#484f58",
        "rule": "#30363d",
        "header": "#e6edf3",
        "key": "#ffa657",
        "val": "#79c0ff",
        "accent": "#3fb950",
        "ascii_bone": "#c9d1d9",
        "ascii_mid": "#6e7681",
        "ascii_soft": "#484f58",
        "ascii_target": "#3fb950",
    },
    "light": {
        "bg": "#f6f8fa",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "dots": "#afb8c1",
        "rule": "#d0d7de",
        "header": "#1f2328",
        "key": "#953800",
        "val": "#0550ae",
        "accent": "#1a7f37",
        "ascii_bone": "#24292f",
        "ascii_mid": "#6e7781",
        "ascii_soft": "#afb8c1",
        "ascii_target": "#1a7f37",
    },
}

# Modified Shepp-Logan axial CT phantom parameters: (attenuation, a, b, x0, y0, phi_deg)
PHANTOM_ELLIPSES = [
    (1.00, 0.76, 0.94, 0.00, 0.00, 0.0),    # cortical skull bone
    (-0.78, 0.68, 0.86, 0.00, -0.01, 0.0),  # cranial parenchyma
    (-0.22, 0.12, 0.32, 0.22, -0.02, -18.0),  # right ventricle
    (-0.22, 0.16, 0.40, -0.22, -0.02, 18.0),  # left ventricle
    (0.14, 0.21, 0.24, 0.00, 0.34, 0.0),    # superior lobe
    (0.14, 0.055, 0.055, 0.00, 0.09, 0.0),
    (0.14, 0.055, 0.055, 0.00, -0.13, 0.0),
    (0.16, 0.055, 0.032, -0.10, -0.58, 0.0),
    (0.16, 0.032, 0.032, 0.00, -0.58, 0.0),
    (0.16, 0.032, 0.055, 0.10, -0.58, 0.0),
]

ASCII_RAMP = " .:-=+*#%@"
MONO_FONT = "ui-monospace, 'SFMono-Regular', 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"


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
            "User-Agent": f"{USERNAME}-profile-updater",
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


def is_bot_or_noise_commit(commit: dict[str, Any]) -> bool:
    msg = (commit.get("messageHeadline") or "").strip()
    author = commit.get("author") or {}
    author_name = (author.get("name") or "").lower()
    login = ((author.get("user") or {}).get("login") or "").lower()
    noise_bots = ("dependabot", "renovate", "github-actions", "snyk-bot")
    if any(b in login or b in author_name for b in noise_bots):
        return True
    lowered = msg.lower()
    if lowered.startswith(("bump ", "chore(deps)", "merge branch ", "merge pull request ")):
        return True
    return False


def clean_headline(text: str, max_len: int = 66) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = cleaned.replace("|", "/").replace("[", "(").replace("]", ")")
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[: max_len - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-(") + "…"


def compute_metrics(user: dict[str, Any]) -> dict[str, Any]:
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    weekly_counts = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_week = max(weekly_counts) if weekly_counts else 0

    repos = user["repositories"]["nodes"]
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
                buckets["C/C++"] += capped
            elif lang in ("HTML", "CSS", "SCSS"):
                buckets["HTML/CSS"] += capped
            elif lang == "JavaScript":
                buckets["JS"] += capped
            else:
                buckets["Other"] += capped

    total_lang = sum(buckets.values()) or 1
    top_langs = [
        (name, round(size * 100.0 / total_lang))
        for name, size in buckets.most_common(3)
    ]
    lang_summary = " · ".join(f"{name} {pct}%" for name, pct in top_langs)

    # Recent non-dependabot commits across public source repos, sorted newest first
    recent_items: list[dict[str, str]] = []
    for r in repos[:25]:
        name = r["name"]
        if name == USERNAME:
            continue
        history = (((r.get("defaultBranchRef") or {}).get("target") or {}).get("history") or {}).get("nodes") or []
        chosen = None
        for commit in history:
            if not is_bot_or_noise_commit(commit):
                chosen = commit
                break
        if not chosen:
            continue
        date_str = (chosen.get("committedDate") or r["pushedAt"])[:10]
        headline = chosen.get("messageHeadline") or ""
        if headline.lower() == "initial commit" and r.get("description"):
            headline = r["description"]
        recent_items.append(
            {
                "repo": name,
                "url": r["url"],
                "commit_url": f"{r['url']}/commit/{chosen['oid']}",
                "date": date_str,
                "summary": clean_headline(headline, max_len=64),
            }
        )
    recent_items.sort(key=lambda x: x["date"], reverse=True)
    recent_items = recent_items[:7]

    return {
        "total_contributions": int(cal["totalContributions"]),
        "merged_prs": int(user["pullRequests"]["totalCount"]),
        "public_source_repos": int(user["repositories"]["totalCount"]),
        "active_days": active_days,
        "peak_week": peak_week,
        "lang_summary": lang_summary,
        "recent_items": recent_items,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def sample_ct_phantom(x: float, y: float) -> float:
    val = 0.0
    for amp, a, b, x0, y0, phi in PHANTOM_ELLIPSES:
        rad = math.radians(phi)
        c, s = math.cos(rad), math.sin(rad)
        xr = (x - x0) * c + (y - y0) * s
        yr = -(x - x0) * s + (y - y0) * c
        if (xr / a) ** 2 + (yr / b) ** 2 <= 1.0:
            val += amp
    return max(0.0, min(1.0, val))


def build_ascii_ct_rows(cols: int = 38, rows: int = 21) -> list[list[tuple[str, str]]]:
    """Return 21 rows of (char, role) tuples for a 4x4 supersampled axial CT slice."""
    grid: list[list[tuple[str, str]]] = []
    for row in range(rows):
        line: list[tuple[str, str]] = []
        for col in range(cols):
            acc = 0.0
            for sy in range(4):
                y = 1.0 - 2.0 * (row + (sy + 0.5) / 4.0) / rows
                for sx in range(4):
                    x = (2.0 * (col + (sx + 0.5) / 4.0) / cols - 1.0) * 1.05
                    acc += sample_ct_phantom(x, y)
            val = acc / 16.0
            cx = (2.0 * (col + 0.5) / cols - 1.0) * 1.05
            cy = 1.0 - 2.0 * (row + 0.5) / rows
            td = ((cx - 0.28) / 0.19) ** 2 + ((cy - 0.24) / 0.21) ** 2

            if 0.62 <= td <= 1.15:
                line.append(("+", "target"))
            elif td < 0.62:
                line.append(("#" if td > 0.14 else "@", "target"))
            else:
                idx = min(len(ASCII_RAMP) - 1, int(round(val * (len(ASCII_RAMP) - 1))))
                ch = ASCII_RAMP[idx]
                if val >= 0.48:
                    role = "bone"
                elif val >= 0.20:
                    role = "mid"
                else:
                    role = "soft"
                line.append((ch, role))
        grid.append(line)
    return grid


def compress_spans(row: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Group adjacent ASCII characters sharing the same color role into compact tspans."""
    spans: list[tuple[str, str]] = []
    for ch, role in row:
        if spans and spans[-1][1] == role:
            spans[-1] = (spans[-1][0] + ch, role)
        else:
            spans.append((ch, role))
    return spans


def dot_line(key: str, value: str, width: int = 58) -> tuple[str, str, str]:
    dots_count = max(2, width - len(key) - len(value) - 3)
    return key, f" {'.' * dots_count} ", value


def render_neofetch(metrics: dict[str, Any], mode: str) -> str:
    t = THEMES[mode]
    ascii_rows = build_ascii_ct_rows(cols=38, rows=21)

    role_fill = {
        "bone": t["ascii_bone"],
        "mid": t["ascii_mid"],
        "soft": t["ascii_soft"],
        "target": t["ascii_target"],
    }

    line_h = 18
    top_y = 38
    left_x = 24
    right_x = 360
    line_width = 58

    ascii_svg: list[str] = []
    for r_idx, row in enumerate(ascii_rows):
        y = top_y + r_idx * line_h
        parts = []
        for text_run, role in compress_spans(row):
            if text_run.strip() == "":
                parts.append(esc(text_run))
            else:
                parts.append(f'<tspan fill="{role_fill[role]}">{esc(text_run)}</tspan>')
        ascii_svg.append(f'  <text x="{left_x}" y="{y}" class="mono">{"".join(parts)}</text>')

    # Exactly 21 lines on the right so left ASCII CT and right neofetch align top-to-bottom.
    right_spec: list[tuple[str, Any]] = [
        ("header", ("udiram", "@", "uw-madison")),
        ("rule", line_width),
        ("kv", dot_line("Role", "PhD student, Medical Physics", line_width)),
        ("kv", dot_line("Lab", "UW-Madison · Zhang Lab", line_width)),
        ("kv", dot_line("Collaborator", "UAB Radiation Oncology", line_width)),
        ("kv", dot_line("Location", "Madison, WI", line_width)),
        ("kv", dot_line("Focus", "Clinical AI, imaging, adaptive RT", line_width)),
        ("kv", dot_line("Stack", "Python, TypeScript, C/C++, PyTorch", line_width)),
        ("blank", None),
        ("section", "Links"),
        ("rule", line_width),
        ("kv", dot_line("Web", "udbhavram.com", line_width)),
        ("kv", dot_line("Models", "huggingface.co/ramu9703", line_width)),
        ("kv", dot_line("Email", "ramu@mcmaster.ca", line_width)),
        ("blank", None),
        ("section", f"GitHub · synced {metrics['synced_date']}"),
        ("rule", line_width),
        (
            "kv",
            dot_line(
                "Contributions",
                f"{metrics['total_contributions']:,} (12 mo) · {metrics['active_days']} active days",
                line_width,
            ),
        ),
        (
            "kv",
            dot_line(
                "Repositories",
                f"{metrics['public_source_repos']} public source · {metrics['merged_prs']} public PRs",
                line_width,
            ),
        ),
        ("kv", dot_line("Peak week", f"{metrics['peak_week']} contributions", line_width)),
        ("kv", dot_line("Languages", metrics["lang_summary"], line_width)),
    ]

    right_svg: list[str] = []
    for r_idx, (kind, payload) in enumerate(right_spec):
        y = top_y + r_idx * line_h
        if kind == "blank":
            continue
        if kind == "header":
            u, at, host = payload
            right_svg.append(
                f'  <text x="{right_x}" y="{y}" class="mono">'
                f'<tspan fill="{t["accent"]}" font-weight="600">{esc(u)}</tspan>'
                f'<tspan fill="{t["muted"]}">{esc(at)}</tspan>'
                f'<tspan fill="{t["header"]}" font-weight="600">{esc(host)}</tspan>'
                f"</text>"
            )
        elif kind == "section":
            right_svg.append(
                f'  <text x="{right_x}" y="{y}" class="mono" fill="{t["header"]}" font-weight="600">{esc(payload)}</text>'
            )
        elif kind == "rule":
            right_svg.append(
                f'  <line x1="{right_x}" y1="{y - 4}" x2="813" y2="{y - 4}" stroke="{t["rule"]}" stroke-width="1"/>'
            )
        elif kind == "kv":
            k, dots, v = payload
            right_svg.append(
                f'  <text x="{right_x}" y="{y}" class="mono">'
                f'<tspan fill="{t["key"]}">{esc(k)}</tspan>'
                f'<tspan fill="{t["dots"]}">:{esc(dots)}</tspan>'
                f'<tspan fill="{t["val"]}">{esc(v)}</tspan>'
                f"</text>"
            )

    # Subtle caption centered under ASCII phantom (axial CT notation)
    caption_y = top_y + 21 * line_h + 6

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 864 432" width="864" height="432" role="img" aria-labelledby="nf-title nf-desc">
  <title id="nf-title">udiram@uw-madison — ASCII CT Phantom and GitHub Summary</title>
  <desc id="nf-desc">Monospace neofetch card pairing a 4x4 supersampled Shepp-Logan axial CT slice in ASCII with Udbhav Ram's UW-Madison profile and live GitHub metrics.</desc>
  <style>
    .mono {{
      font-family: {MONO_FONT};
      font-size: 13px;
      white-space: pre;
    }}
    .cap {{
      font-family: {MONO_FONT};
      font-size: 11px;
      white-space: pre;
    }}
  </style>
  <rect x="0.5" y="0.5" width="863" height="431" rx="6" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>
  <line x1="340" y1="24" x2="340" y2="408" stroke="{t['border']}" stroke-width="1"/>
{chr(10).join(ascii_svg)}
  <text x="180" y="{caption_y}" class="cap" fill="{t['muted']}" text-anchor="middle">axial ct · shepp-logan</text>
{chr(10).join(right_svg)}
</svg>
"""


def update_readme_activity(metrics: dict[str, Any]) -> None:
    if not README_PATH.exists():
        return
    content = README_PATH.read_text(encoding="utf-8")
    lines = []
    for item in metrics["recent_items"]:
        lines.append(
            f"- **[{item['repo']}]({item['url']})** ([`{item['date']}`]({item['commit_url']})) — "
            f"{item['summary']}"
        )
    block = "<!-- recent_activity:start -->\n" + "\n".join(lines) + "\n<!-- recent_activity:end -->"
    updated, count = re.subn(
        r"<!-- recent_activity:start -->.*?<!-- recent_activity:end -->",
        block,
        content,
        flags=re.DOTALL,
    )
    if count == 0:
        raise RuntimeError("Missing recent_activity markers in README.md")
    if updated != content:
        README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = get_token()
    user = fetch_github_data(token)
    metrics = compute_metrics(user)

    for mode in ("dark", "light"):
        svg = render_neofetch(metrics, mode)
        (ASSETS_DIR / f"neofetch-{mode}.svg").write_text(svg, encoding="utf-8")

    update_readme_activity(metrics)

    print(
        f"Updated neofetch SVGs and README activity "
        f"(contributions={metrics['total_contributions']}, merged_prs={metrics['merged_prs']}, "
        f"recent={len(metrics['recent_items'])}, synced={metrics['synced_date']})."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
