#!/usr/bin/env python3
"""Generate adaptive Monochrome Tonal-Gradient SVGs for github.com/ozdil.

Zero third-party dependencies (Python 3 stdlib only). Designed to run locally
and inside GitHub Actions using the built-in GITHUB_TOKEN.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CACHE_PATH = ASSETS_DIR / "metrics.json"
README_PATH = ROOT / "README.md"

USERNAME = "ozdil"
FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'SFMono-Regular', ui-monospace, 'Cascadia Mono', 'DejaVu Sans Mono', Menlo, Consolas, monospace"

# Pure achromatic monochrome palettes with tonal silver/obsidian & archival-paper gradients
THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#0e0f11",
        "bg_mid": "#131519",
        "bg_end": "#17191e",
        "surface": "#181a20",
        "surface_end": "#111317",
        "surface_alt": "#1f2229",
        "border": "#272a31",
        "border_strong": "#3a3e48",
        "grid": "#20232a",
        "ink_primary": "#f5f6f8",
        "ink_body": "#c4c7ce",
        "ink_muted": "#8a8f99",
        "ink_subtle": "#5b606b",
        "accent": "#eef0f4",
        "accent_mid": "#a6acb8",
        "accent_low": "#464b56",
        "glow": "#ffffff",
        "glow_opacity": "0.07",
        "bar_top": "#f4f5f7",
        "bar_bottom": "#686d78",
        "bar_peak_top": "#ffffff",
        "bar_peak_bottom": "#9ca2ae",
        "btn_bg_start": "#272a33",
        "btn_bg_end": "#1a1c22",
        "btn_border": "#4a4f5c",
        "lang_steps": ["#f2f3f5", "#a7acb6", "#6d727d", "#424650"],
    },
    "light": {
        "bg": "#fafafa",
        "bg_mid": "#f5f5f4",
        "bg_end": "#ededeb",
        "surface": "#ffffff",
        "surface_end": "#f4f4f2",
        "surface_alt": "#eaeae7",
        "border": "#dcdcd9",
        "border_strong": "#bebec2",
        "grid": "#e5e5e2",
        "ink_primary": "#111113",
        "ink_body": "#323439",
        "ink_muted": "#60636b",
        "ink_subtle": "#8c8f97",
        "accent": "#16171a",
        "accent_mid": "#5c6069",
        "accent_low": "#c5c7cd",
        "glow": "#000000",
        "glow_opacity": "0.04",
        "bar_top": "#18191c",
        "bar_bottom": "#787c85",
        "bar_peak_top": "#0b0b0d",
        "bar_peak_bottom": "#484b53",
        "btn_bg_start": "#1c1d21",
        "btn_bg_end": "#2c2e34",
        "btn_border": "#1c1d21",
        "lang_steps": ["#16171a", "#5c6069", "#9498a2", "#c8cbd2"],
    },
}

DEFAULT_METRICS: dict[str, Any] = {
    "total_contributions": 3952,
    "total_commits": 2565,
    "total_prs": 831,
    "weekly_16": [0, 1, 117, 243, 189, 100, 275, 204, 407, 395, 739, 285, 244, 256, 226, 271],
    "active_public_repos": 22,
    "languages": [
        {"name": "Rust", "pct": 53.2},
        {"name": "QML", "pct": 27.1},
        {"name": "Python", "pct": 9.7},
        {"name": "Other", "pct": 10.0},
    ],
    "releases": {
        "totaldrop_linux": "0.3.0-beta.7",
        "omastudio": "v3.4.0",
        "omablock": "v1.5.0",
        "security_sentinel": "v1.4.0",
        "omanotes": "v1.4.0",
        "quicknews": "v0.2.3",
        "omarank": "v1.2.0",
    },
    "updated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def github_request(url: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ozdil-profile-generator/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_latest_release_tag(repo: str, token: str, prefix: str | None = None) -> str | None:
    try:
        releases = github_request(f"https://api.github.com/repos/{repo}/releases?per_page=15", token)
        if not isinstance(releases, list):
            return None
        for rel in releases:
            if rel.get("draft"):
                continue
            tag = str(rel.get("tag_name") or "")
            if not tag:
                continue
            if prefix:
                if tag.startswith(prefix):
                    return tag[len(prefix):]
            else:
                return tag
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
        return None
    return None


def load_cached_metrics() -> dict[str, Any]:
    if CACHE_PATH.exists():
        try:
            data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            merged = json.loads(json.dumps(DEFAULT_METRICS))
            merged.update({k: v for k, v in data.items() if k != "releases"})
            if isinstance(data.get("releases"), dict):
                merged["releases"].update(data["releases"])
            return merged
        except (OSError, json.JSONDecodeError):
            pass
    return json.loads(json.dumps(DEFAULT_METRICS))


def fetch_live_metrics(token: str) -> dict[str, Any]:
    metrics = load_cached_metrics()
    if not token:
        print("No GitHub token found; using cached/default metrics.", file=sys.stderr)
        metrics["updated_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        return metrics

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                contributionCount
              }
            }
          }
        }
        repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
          nodes {
            name
            isArchived
            languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name }
              }
            }
          }
        }
      }
    }
    """
    try:
        res = github_request(
            "https://api.github.com/graphql",
            token,
            payload={"query": query, "variables": {"login": USERNAME}},
        )
        user = (res.get("data") or {}).get("user") or {}
        cc = user.get("contributionsCollection") or {}
        cal = cc.get("contributionCalendar") or {}
        total_contrib = int(cal.get("totalContributions") or 0)
        if total_contrib > 0:
            metrics["total_contributions"] = total_contrib
            metrics["total_commits"] = int(cc.get("totalCommitContributions") or metrics["total_commits"])
            metrics["total_prs"] = int(cc.get("totalPullRequestContributions") or metrics["total_prs"])
            weeks = [
                sum(int(day.get("contributionCount") or 0) for day in (w.get("contributionDays") or []))
                for w in (cal.get("weeks") or [])
            ]
            if len(weeks) >= 16:
                metrics["weekly_16"] = weeks[-16:]

        nodes = (user.get("repositories") or {}).get("nodes") or []
        lang_bytes: dict[str, int] = {}
        active_count = 0
        for repo in nodes:
            if repo.get("isArchived"):
                continue
            name = str(repo.get("name") or "")
            if name not in {USERNAME, ".github"}:
                active_count += 1
            for edge in (repo.get("languages") or {}).get("edges") or []:
                lname = (edge.get("node") or {}).get("name")
                size = int(edge.get("size") or 0)
                if lname and size > 0:
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + size

        if active_count > 0:
            metrics["active_public_repos"] = active_count

        total_bytes = sum(lang_bytes.values())
        if total_bytes > 0:
            ranked = sorted(lang_bytes.items(), key=lambda kv: -kv[1])
            top3 = ranked[:3]
            top3_sum = sum(v for _, v in top3)
            other_bytes = max(0, total_bytes - top3_sum)
            entries = [{"name": k, "pct": round(v * 100.0 / total_bytes, 1)} for k, v in top3]
            if other_bytes > 0:
                rem = round(max(0.0, 100.0 - sum(e["pct"] for e in entries)), 1)
                entries.append({"name": "Other", "pct": rem})
            metrics["languages"] = entries
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print(f"GraphQL fetch warning (preserving cached values): {exc}", file=sys.stderr)

    release_specs = [
        ("totaldrop_linux", "totaldrop-app/totaldrop", "linux-v"),
        ("omastudio", "ozdil/omarchy-omastudio", None),
        ("omablock", "ozdil/omarchy-omablock", None),
        ("security_sentinel", "ozdil/omarchy-security-sentinel", None),
        ("omanotes", "ozdil/omarchy-omanotes", None),
        ("quicknews", "ozdil/quicknews", None),
        ("omarank", "ozdil/omarchy-omarank", None),
    ]
    for key, repo, prefix in release_specs:
        tag = fetch_latest_release_tag(repo, token, prefix=prefix)
        if tag:
            metrics["releases"][key] = tag

    metrics["updated_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    return metrics


def render_hero(theme_name: str, m: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    contribs = f"{int(m['total_contributions']):,}"
    prs = f"{int(m['total_prs']):,}"

    # Medium-format lens focus scale ticks along bottom strip
    ticks = []
    for i in range(-10, 11):
        x = 440 + i * 10
        if i == 0:
            ticks.append(
                f'<line x1="{x}" y1="207" x2="{x}" y2="221" stroke="{t["accent"]}" stroke-width="1.6" stroke-linecap="round"/>'
            )
        elif i % 5 == 0:
            ticks.append(
                f'<line x1="{x}" y1="210" x2="{x}" y2="218" stroke="{t["ink_muted"]}" stroke-width="1.1" opacity="0.7"/>'
            )
        else:
            ticks.append(
                f'<line x1="{x}" y1="212" x2="{x}" y2="216" stroke="{t["ink_subtle"]}" stroke-width="1" opacity="0.4"/>'
            )
    ticks_svg = "\n    ".join(ticks)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="880" height="232" viewBox="0 0 880 232" role="img" aria-label="Ozan Özdil — Linux, Open Source &amp; Medium Format Photography">
  <defs>
    <linearGradient id="hero-bg-{theme_name}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t["bg"]}"/>
      <stop offset="52%" stop-color="{t["bg_mid"]}"/>
      <stop offset="100%" stop-color="{t["bg_end"]}"/>
    </linearGradient>
    <radialGradient id="hero-glow-{theme_name}" cx="78%" cy="14%" r="54%">
      <stop offset="0%" stop-color="{t["glow"]}" stop-opacity="{t["glow_opacity"]}"/>
      <stop offset="100%" stop-color="{t["glow"]}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="hero-sheen-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="0"/>
      <stop offset="25%" stop-color="{t["accent"]}" stop-opacity="0.45"/>
      <stop offset="55%" stop-color="{t["accent_mid"]}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="hero-title-{theme_name}" x1="0" y1="0" x2="1" y2="0.6">
      <stop offset="0%" stop-color="{t["ink_primary"]}"/>
      <stop offset="100%" stop-color="{t["accent_mid"]}"/>
    </linearGradient>
    <clipPath id="hero-clip-{theme_name}">
      <rect x="0.5" y="0.5" width="879" height="231" rx="14"/>
    </clipPath>
  </defs>

  <g clip-path="url(#hero-clip-{theme_name})">
    <rect x="0" y="0" width="880" height="232" fill="url(#hero-bg-{theme_name})"/>
    <rect x="0" y="0" width="880" height="232" fill="url(#hero-glow-{theme_name})"/>
    <rect x="0" y="0" width="880" height="2" fill="url(#hero-sheen-{theme_name})"/>
  </g>
  <rect x="0.5" y="0.5" width="879" height="231" rx="14" fill="none" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Medium-format viewfinder corner registration marks -->
  <g fill="none" stroke="{t["accent_mid"]}" stroke-width="1.2" stroke-opacity="0.6" stroke-linecap="square">
    <path d="M14 23 V14 H23"/>
    <path d="M857 14 H866 V23"/>
    <path d="M14 209 V218 H23"/>
    <path d="M857 218 H866 V209"/>
  </g>

  <!-- Top metadata bar -->
  <circle cx="36" cy="24" r="3" fill="{t["accent"]}"/>
  <text x="48" y="27.5" font-family="{FONT_MONO}" font-size="10" font-weight="500" letter-spacing="1.2" fill="{t["ink_muted"]}">KASTAMONU, TÜRKİYE  ·  41.38° N  33.78° E</text>
  <text x="846" y="27.5" text-anchor="end" font-family="{FONT_MONO}" font-size="10" font-weight="500" letter-spacing="1.2" fill="{t["ink_muted"]}">LINUX  ·  OPEN SOURCE  ·  MEDIUM FORMAT</text>
  <line x1="34" y1="42" x2="846" y2="42" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Left editorial identity -->
  <text x="34" y="96" font-family="{FONT_SANS}" font-size="36" font-weight="700" letter-spacing="-0.8" fill="url(#hero-title-{theme_name})">Ozan Özdil<tspan dx="14" font-family="{FONT_MONO}" font-size="13.5" font-weight="500" letter-spacing="0.2" fill="{t["ink_muted"]}">@ozdil</tspan></text>

  <text x="34" y="128" font-family="{FONT_SANS}" font-size="14" font-weight="400" fill="{t["ink_body"]}">Developer and photographer crafting native Linux tools for</text>
  <text x="34" y="150" font-family="{FONT_SANS}" font-size="14" font-weight="400" fill="{t["ink_body"]}">Omarchy in Rust and Qt 6, post-quantum open-source software,</text>
  <text x="34" y="172" font-family="{FONT_SANS}" font-size="14" font-weight="400" fill="{t["ink_body"]}">and medium-format photography of the Western Black Sea.</text>

  <!-- Vertical divider -->
  <line x1="550" y1="58" x2="550" y2="184" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Right studio readout panel -->
  <text x="574" y="74" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.4" fill="{t["ink_muted"]}">FLAGSHIP WORK</text>
  <text x="574" y="93" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="{t["ink_primary"]}">TotalDrop · OmaStudio · FOSSWire · Taqva</text>
  <line x1="574" y1="106" x2="846" y2="106" stroke="{t["border"]}" stroke-width="1"/>

  <text x="574" y="122" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.4" fill="{t["ink_muted"]}">CORE STACK</text>
  <text x="574" y="141" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="{t["ink_primary"]}">Rust · Qt 6 · Vulkan · Flutter · Astro</text>
  <line x1="574" y1="154" x2="846" y2="154" stroke="{t["border"]}" stroke-width="1"/>

  <text x="574" y="170" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.4" fill="{t["ink_muted"]}">SHIPPING PULSE (12M)</text>
  <text x="574" y="188" font-family="{FONT_MONO}" font-size="11.5" font-weight="600" fill="{t["ink_primary"]}">{esc(contribs)} contributions · {esc(prs)} PRs</text>

  <!-- Bottom hairline + focus scale -->
  <line x1="34" y1="198" x2="846" y2="198" stroke="{t["border"]}" stroke-width="1"/>
  <text x="34" y="218" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.2" fill="{t["ink_muted"]}">OZANOZDIL.COM</text>
  <g>
    {ticks_svg}
  </g>
  <text x="846" y="218" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" letter-spacing="1.2" fill="{t["ink_muted"]}">TOTALDROP  ·  OMARCHY  ·  KASTAMONU</text>
</svg>
'''


def render_flagship_card(
    theme_name: str,
    slug: str,
    title: str,
    badge: str,
    summary: str,
    spec1: str,
    spec2: str,
    icon_svg: str,
) -> str:
    t = THEMES[theme_name]
    badge_w = max(76, round(len(badge) * 7.2 + 24))
    badge_x = 412 - badge_w

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="432" height="128" viewBox="0 0 432 128" role="img" aria-label="{esc(title)} — {esc(summary)}">
  <defs>
    <linearGradient id="card-bg-{slug}-{theme_name}" x1="0" y1="0" x2="0.8" y2="1">
      <stop offset="0%" stop-color="{t["surface"]}"/>
      <stop offset="100%" stop-color="{t["surface_end"]}"/>
    </linearGradient>
    <radialGradient id="card-glow-{slug}-{theme_name}" cx="12%" cy="18%" r="54%">
      <stop offset="0%" stop-color="{t["glow"]}" stop-opacity="{t["glow_opacity"]}"/>
      <stop offset="100%" stop-color="{t["glow"]}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="card-rail-{slug}-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="0.82"/>
      <stop offset="55%" stop-color="{t["accent_mid"]}" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="{t["accent_low"]}" stop-opacity="0.08"/>
    </linearGradient>
    <linearGradient id="icon-bg-{slug}-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t["surface_alt"]}"/>
      <stop offset="100%" stop-color="{t["bg"]}"/>
    </linearGradient>
    <clipPath id="card-clip-{slug}-{theme_name}">
      <rect x="0.5" y="0.5" width="431" height="127" rx="12"/>
    </clipPath>
  </defs>

  <g clip-path="url(#card-clip-{slug}-{theme_name})">
    <rect x="0" y="0" width="432" height="128" fill="url(#card-bg-{slug}-{theme_name})"/>
    <rect x="0" y="0" width="432" height="128" fill="url(#card-glow-{slug}-{theme_name})"/>
    <rect x="0" y="0" width="432" height="2.5" fill="url(#card-rail-{slug}-{theme_name})"/>
  </g>
  <rect x="0.5" y="0.5" width="431" height="127" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Official monochrome vector mark -->
  <rect x="20" y="18" width="34" height="34" rx="8" fill="url(#icon-bg-{slug}-{theme_name})" stroke="{t["border_strong"]}" stroke-width="1"/>
  {icon_svg}

  <!-- Title & live status / version pill -->
  <text x="66" y="41.5" font-family="{FONT_SANS}" font-size="18.5" font-weight="700" letter-spacing="-0.3" fill="{t["ink_primary"]}">{esc(title)}</text>
  <rect x="{badge_x}" y="24" width="{badge_w}" height="22" rx="6" fill="{t["surface_alt"]}" stroke="{t["border"]}" stroke-width="1"/>
  <text x="{badge_x + badge_w / 2:.1f}" y="38.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" font-weight="600" fill="{t["ink_primary"]}">{esc(badge)}</text>

  <!-- Concise single-line editorial summary -->
  <text x="20" y="75" font-family="{FONT_SANS}" font-size="12.5" font-weight="400" fill="{t["ink_body"]}">{esc(summary)}</text>

  <!-- Spec footer -->
  <line x1="20" y1="92" x2="412" y2="92" stroke="{t["border"]}" stroke-width="1"/>
  <text x="20" y="111.5" font-family="{FONT_MONO}" font-size="10" font-weight="600" fill="{t["ink_primary"]}">{esc(spec1)}</text>
  <text x="412" y="111.5" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="500" fill="{t["ink_muted"]}">{esc(spec2)}</text>
</svg>
'''


def render_flagship_cards(theme_name: str, m: dict[str, Any]) -> dict[str, str]:
    t = THEMES[theme_name]
    rel = m["releases"]
    mark_ink = t["accent"]

    # Official TotalDrop teardrop path scaled into 34x34 box at (20, 18)
    td_icon = (
        f'<g transform="translate(26.5, 24.5) scale(0.1875)">'
        f'<path fill="{mark_ink}" d="M55 15H97V57A42 42 0 1 1 55 15Z"/>'
        f"</g>"
    )
    # Official OmaStudio medium-format camera viewfinder mark scaled into 34x34 box at (20, 18)
    os_icon = (
        f'<g transform="translate(25.2, 23.2) scale(0.092)" fill="none" stroke="{mark_ink}" stroke-width="18" stroke-linecap="round" stroke-linejoin="round">'
        f'<rect x="38" y="69" width="180" height="128" rx="24"/>'
        f'<path d="M83 69l13-24h64l13 24"/>'
        f'<circle cx="128" cy="133" r="37"/>'
        f'<circle cx="187" cy="99" r="9" fill="{mark_ink}" stroke="none"/>'
        f"</g>"
    )
    # Official FOSSWire wire-F with two nodes scaled into 34x34 box at (20, 18)
    fw_icon = (
        f'<g transform="translate(24.5, 22.5) scale(0.049)" fill="none" stroke="{mark_ink}" stroke-width="48" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M176 392V144h150"/>'
        f'<path d="M176 262h96"/>'
        f'<circle cx="356" cy="144" r="32" fill="{t["surface_alt"]}" stroke="{mark_ink}" stroke-width="32"/>'
        f'<circle cx="302" cy="262" r="32" fill="{t["surface_alt"]}" stroke="{mark_ink}" stroke-width="32"/>'
        f"</g>"
    )
    # Official Taqva Seljuk eight-point star with crescent & star scaled into 34x34 box at (20, 18)
    tq_icon = (
        f'<g transform="translate(37, 35) scale(0.056)">'
        f'<rect x="-150" y="-150" width="300" height="300" rx="26" fill="none" stroke="{mark_ink}" stroke-width="24"/>'
        f'<rect x="-150" y="-150" width="300" height="300" rx="26" transform="rotate(45)" fill="none" stroke="{mark_ink}" stroke-width="24"/>'
        f'<circle r="118" fill="{t["surface_alt"]}" fill-opacity="0.7" stroke="{mark_ink}" stroke-width="8" stroke-opacity="0.45"/>'
        f'<path d="M26 -64 A70 70 0 1 0 26 64 A54 54 0 1 1 26 -64 Z" fill="{mark_ink}"/>'
        f'<polygon points="36,-18 43,-4 58,-2 47,8 50,22 36,14 22,22 25,8 14,-2 29,-4" fill="{mark_ink}"/>'
        f"</g>"
    )

    return {
        f"card-totaldrop-{theme_name}.svg": render_flagship_card(
            theme_name=theme_name,
            slug="totaldrop",
            title="TotalDrop",
            badge=rel["totaldrop_linux"],
            summary="Post-quantum E2EE file transfer from any device, no account.",
            spec1="CPace · Noise · ML-KEM-768",
            spec2="53 targets · 35 langs · GPL / MIT",
            icon_svg=td_icon,
        ),
        f"card-omastudio-{theme_name}.svg": render_flagship_card(
            theme_name=theme_name,
            slug="omastudio",
            title="OmaStudio",
            badge=rel["omastudio"],
            summary="16-bit medium-format RAW editor on Rust + zero-copy Vulkan.",
            spec1="Fujifilm GFX · Hasselblad · HDR",
            spec2="x86_64 & ARM64 · 50 langs · MIT",
            icon_svg=os_icon,
        ),
        f"card-fosswire-{theme_name}.svg": render_flagship_card(
            theme_name=theme_name,
            slug="fosswire",
            title="FOSSWire",
            badge="LIVE · 0 ADS",
            summary="Open-source & hardware newswire from upstream sources.",
            spec1="$ curl https://fosswire.org",
            spec2="Astro · Cloudflare · Omarchy",
            icon_svg=fw_icon,
        ),
        f"card-taqva-{theme_name}.svg": render_flagship_card(
            theme_name=theme_name,
            slug="taqva",
            title="Taqva",
            badge="BETA · 0 ADS",
            summary="Privacy-first prayer & Quran app with Diyanet accuracy.",
            spec1="52 langs (6 RTL) · 0 tracking",
            spec2="Flutter · Cloudflare · taqva.app",
            icon_svg=tq_icon,
        ),
    }


def render_telemetry(theme_name: str, m: dict[str, Any]) -> str:
    t = THEMES[theme_name]
    weeks: list[int] = [int(v) for v in (m.get("weekly_16") or DEFAULT_METRICS["weekly_16"])][-16:]
    if len(weeks) < 16:
        weeks = ([0] * (16 - len(weeks))) + weeks
    peak = max(weeks) or 1
    peak_idx = weeks.index(peak)

    contribs = f"{int(m['total_contributions']):,}"
    commits = f"{int(m['total_commits']):,}"
    prs = f"{int(m['total_prs']):,}"
    active_repos = int(m.get("active_public_repos") or 22)
    updated = str(m.get("updated_utc") or "")

    # 16-week monochrome silver/charcoal gradient histogram bars inside x=30..469, y=84..146
    bar_w = 19
    gap = 9
    start_x = 30
    base_y = 146
    max_h = 62
    bars_svg = []
    for idx, count in enumerate(weeks):
        x = start_x + idx * (bar_w + gap)
        if count <= 0:
            h = 3
            fill_ref = t["ink_subtle"]
            fill_op = 0.28
        else:
            ratio = count / peak
            h = max(6, round(ratio * max_h))
            is_key = idx in (peak_idx, len(weeks) - 1)
            fill_ref = f"url(#bar-peak-{theme_name})" if is_key else f"url(#bar-std-{theme_name})"
            fill_op = 1.0 if is_key else round(0.42 + 0.48 * ratio, 2)
        y = base_y - h
        bars_svg.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" rx="3" fill="{fill_ref}" fill-opacity="{fill_op}"/>'
        )
    bars_block = "\n    ".join(bars_svg)

    # Monochrome tonal-step language bar inside x=524..850 (326px width), y=52, height=10
    langs: list[dict[str, Any]] = m.get("languages") or DEFAULT_METRICS["languages"]
    steps: list[str] = t["lang_steps"]
    bar_total_w = 326.0
    seg_x = 524.0
    segs_svg = []
    for i, item in enumerate(langs):
        pct = float(item["pct"])
        color = steps[min(i, len(steps) - 1)]
        w = max(4.0, (pct / 100.0) * bar_total_w)
        if i == len(langs) - 1:
            w = max(4.0, 524.0 + bar_total_w - seg_x)
        segs_svg.append(
            f'<rect x="{seg_x:.1f}" y="52" width="{w:.1f}" height="10" fill="{color}"/>'
        )
        if i > 0:
            segs_svg.append(
                f'<line x1="{seg_x:.1f}" y1="52" x2="{seg_x:.1f}" y2="62" stroke="{t["bg"]}" stroke-width="2"/>'
            )
        seg_x += w
    segs_block = "\n      ".join(segs_svg)

    # 2x2 legend rows cleanly centered vertically
    legend_svg = []
    coords = [
        (524, 94, 676),
        (698, 94, 850),
        (524, 122, 676),
        (698, 122, 850),
    ]
    for i, (item, (lx, ly, rx)) in enumerate(zip(langs[:4], coords)):
        name = str(item["name"])
        pct = f"{float(item['pct']):.1f}%"
        color = steps[min(i, len(steps) - 1)]
        legend_svg.append(
            f'<circle cx="{lx + 4}" cy="{ly - 3.5}" r="4" fill="{color}" stroke="{t["border_strong"]}" stroke-width="0.6"/>'
            f'<text x="{lx + 15}" y="{ly}" font-family="{FONT_MONO}" font-size="11.5" font-weight="500" fill="{t["ink_body"]}">{esc(name)}</text>'
            f'<text x="{rx}" y="{ly}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" font-weight="600" fill="{t["ink_primary"]}">{esc(pct)}</text>'
        )
    legend_block = "\n  ".join(legend_svg)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="880" height="184" viewBox="0 0 880 184" role="img" aria-label="Live GitHub engineering pulse and public codebase profile">
  <defs>
    <linearGradient id="tel-bg-{theme_name}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t["bg"]}"/>
      <stop offset="55%" stop-color="{t["bg_mid"]}"/>
      <stop offset="100%" stop-color="{t["bg_end"]}"/>
    </linearGradient>
    <linearGradient id="bar-std-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t["bar_top"]}"/>
      <stop offset="100%" stop-color="{t["bar_bottom"]}"/>
    </linearGradient>
    <linearGradient id="bar-peak-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t["bar_peak_top"]}"/>
      <stop offset="100%" stop-color="{t["bar_peak_bottom"]}"/>
    </linearGradient>
    <clipPath id="lang-bar-{theme_name}">
      <rect x="524" y="52" width="326" height="10" rx="5"/>
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="879" height="183" rx="14" fill="url(#tel-bg-{theme_name})" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Left panel: 16-week contribution cadence -->
  <text x="30" y="29" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.4" fill="{t["ink_muted"]}">16-WEEK SHIPPING CADENCE</text>
  <text x="469" y="29" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t["ink_primary"]}">PEAK {peak} / WK</text>

  <text x="30" y="61" font-family="{FONT_SANS}" font-size="26" font-weight="700" letter-spacing="-0.6" fill="{t["ink_primary"]}">{esc(contribs)}<tspan dx="8" font-family="{FONT_MONO}" font-size="11" font-weight="500" letter-spacing="0" fill="{t["ink_muted"]}">contributions / 12m</tspan></text>
  <text x="469" y="59" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" font-weight="500" fill="{t["ink_body"]}">{esc(commits)} commits · {esc(prs)} PRs</text>

  <!-- Subtle histogram reference lines -->
  <line x1="30" y1="84" x2="469" y2="84" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="2 4"/>
  <line x1="30" y1="115" x2="469" y2="115" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="2 4"/>
  <line x1="30" y1="146" x2="469" y2="146" stroke="{t["border_strong"]}" stroke-width="1"/>

  <g>
    {bars_block}
  </g>

  <text x="30" y="165" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1" fill="{t["ink_muted"]}">16 WEEKS AGO</text>
  <text x="250" y="165" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1" fill="{t["ink_subtle"]}">PUBLIC GITHUB ACTIVITY</text>
  <text x="469" y="165" text-anchor="end" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="1" fill="{t["ink_muted"]}">THIS WEEK</text>

  <!-- Vertical divider -->
  <line x1="498" y1="22" x2="498" y2="162" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Right panel: Public codebase profile -->
  <text x="524" y="29" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1.4" fill="{t["ink_muted"]}">PUBLIC CODEBASE</text>
  <text x="850" y="29" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="1" fill="{t["ink_muted"]}">{active_repos} ACTIVE REPOS</text>

  <rect x="524" y="52" width="326" height="10" rx="5" fill="{t["surface_alt"]}"/>
  <g clip-path="url(#lang-bar-{theme_name})">
      {segs_block}
  </g>

  {legend_block}

  <line x1="524" y1="144" x2="850" y2="144" stroke="{t["border"]}" stroke-width="1"/>
  <text x="524" y="165" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="0.8" fill="{t["ink_muted"]}">ORGS: totaldrop-app · Kastamonu</text>
  <text x="850" y="165" text-anchor="end" font-family="{FONT_MONO}" font-size="9" font-weight="500" letter-spacing="0.8" fill="{t["ink_subtle"]}">SYNC {esc(updated)}</text>
</svg>
'''


def render_sponsor(theme_name: str) -> str:
    t = THEMES[theme_name]
    btn_ink = "#f5f6f8"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="880" height="78" viewBox="0 0 880 78" role="img" aria-label="Support Ozan Özdil on GitHub Sponsors">
  <defs>
    <linearGradient id="sp-bg-{theme_name}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t["bg"]}"/>
      <stop offset="100%" stop-color="{t["surface"]}"/>
    </linearGradient>
    <linearGradient id="sp-rail-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t["accent"]}"/>
      <stop offset="100%" stop-color="{t["accent_mid"]}" stop-opacity="0.35"/>
    </linearGradient>
    <linearGradient id="sp-btn-{theme_name}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{t["btn_bg_start"]}"/>
      <stop offset="100%" stop-color="{t["btn_bg_end"]}"/>
    </linearGradient>
  </defs>

  <rect x="0.5" y="0.5" width="879" height="77" rx="12" fill="url(#sp-bg-{theme_name})" stroke="{t["border"]}" stroke-width="1"/>
  <rect x="1.5" y="16" width="3" height="46" rx="1.5" fill="url(#sp-rail-{theme_name})"/>

  <text x="28" y="34" font-family="{FONT_SANS}" font-size="14.5" font-weight="600" fill="{t["ink_primary"]}">Independent, ad-free, tracker-free open source</text>
  <text x="28" y="55" font-family="{FONT_SANS}" font-size="12" font-weight="400" fill="{t["ink_muted"]}">Sponsorship funds hosting, CI builds, Linux test hardware, and TotalDrop&#39;s independent security audit.</text>

  <rect x="684" y="21" width="168" height="36" rx="8" fill="url(#sp-btn-{theme_name})" stroke="{t["btn_border"]}" stroke-width="1"/>
  <text x="768" y="43" text-anchor="middle" font-family="{FONT_MONO}" font-size="12" font-weight="600" fill="{btn_ink}">Sponsor @ozdil -&gt;</text>
</svg>
'''


def sync_readme_markers(m: dict[str, Any]) -> None:
    if not README_PATH.exists():
        return
    releases = m.get("releases") or {}
    text = README_PATH.read_text(encoding="utf-8")

    def replace_marker(match: re.Match[str]) -> str:
        key = match.group(1)
        inner = match.group(2)
        tag = releases.get(key)
        if not tag:
            return match.group(0)
        if inner.startswith("<code>") and inner.endswith("</code>"):
            new_inner = f"<code>{esc(tag)}</code>"
        elif inner.startswith("`") and inner.endswith("`"):
            new_inner = f"`{tag}`"
        else:
            new_inner = tag
        return f"<!-- rel:{key} -->{new_inner}<!-- /rel:{key} -->"

    updated = re.sub(r"<!-- rel:(\w+) -->(.*?)<!-- /rel:\1 -->", replace_marker, text)
    if updated != text:
        README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    metrics = fetch_live_metrics(token)

    CACHE_PATH.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    outputs: dict[str, str] = {}
    for theme in ("dark", "light"):
        outputs[f"hero-{theme}.svg"] = render_hero(theme, metrics)
        outputs.update(render_flagship_cards(theme, metrics))
        outputs[f"telemetry-{theme}.svg"] = render_telemetry(theme, metrics)
        outputs[f"sponsor-{theme}.svg"] = render_sponsor(theme)

    for filename, content in outputs.items():
        (ASSETS_DIR / filename).write_text(content, encoding="utf-8")

    sync_readme_markers(metrics)
    print(f"Generated {len(outputs)} monochrome gradient SVGs in {ASSETS_DIR} (sync {metrics['updated_utc']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
