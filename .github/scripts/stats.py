"""Generate the GitHub activity card shown in the profile README.

Queries the GitHub GraphQL API for the last 12 months, the same window as
the contribution graph on the profile page, and writes
stats-dark.svg and stats-light.svg into the output directory.
"""

import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

LOGIN = os.environ.get("GH_LOGIN", "BenjaminGott")
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount date } }
      }
    }
  }
}
"""

THEMES = {
    "dark": {"text": "#e6edf3", "muted": "#8b949e", "accent": "#8cc49b", "accent2": "#5c7a45",
             "border": "#30363d", "bar_empty": "#21262d", "bg": "#0d1117"},
    "light": {"text": "#1f2328", "muted": "#59636e", "accent": "#2f5d46", "accent2": "#8a9a5b",
              "border": "#d1d9e0", "bar_empty": "#eff2f5", "bg": "#ffffff"},
}
MONTHS = "JFMAMJJASOND"


def fetch(today: dt.date) -> dict:
    start = today - dt.timedelta(days=364)
    variables = {
        "login": LOGIN,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{today.isoformat()}T23:59:59Z",
    }
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if "errors" in payload:
        sys.exit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def summarise(user: dict, today: dt.date) -> dict:
    coll = user["contributionsCollection"]
    days = [
        (dt.date.fromisoformat(d["date"]), d["contributionCount"])
        for w in coll["contributionCalendar"]["weeks"]
        for d in w["contributionDays"]
    ]
    start = today - dt.timedelta(days=364)
    days = [(d, c) for d, c in days if start <= d <= today]

    # 12 buckets, oldest month first, ending with the current month.
    months = [((today.month - 12 + i) % 12) + 1 for i in range(12)]
    monthly = [0] * 12
    for d, c in days:
        age = (today.year - d.year) * 12 + today.month - d.month
        if age < 12:
            monthly[11 - age] += c

    longest = run = 0
    for _, c in days:
        run = run + 1 if c else 0
        longest = max(longest, run)

    current = 0
    for i, (d, c) in enumerate(reversed(days)):
        if c:
            current += 1
        elif i > 0:  # an empty today does not break the streak yet
            break

    best_day, best_count = max(days, key=lambda x: x[1]) if days else (today, 0)
    return {
        "months": months,
        "total": coll["contributionCalendar"]["totalContributions"],
        "commits": coll["totalCommitContributions"] + coll["restrictedContributionsCount"],
        "prs": coll["totalPullRequestContributions"],
        "active_days": sum(1 for _, c in days if c),
        "longest": longest,
        "current": current,
        "best_day": best_day,
        "best_count": best_count,
        "monthly": monthly,
        "public_repos": user["repositories"]["totalCount"],
    }


def render(s: dict, t: dict) -> str:
    w, h = 820, 210
    tiles = [
        (f"{s['commits']}", "commits"),
        (f"{s['prs']}", "pull requests"),
        (f"{s['active_days']}", "active days"),
        (f"{s['longest']} d", "longest streak"),
    ]
    tile_svg = ""
    for i, (value, label) in enumerate(tiles):
        x = 24 + (i % 2) * 130
        y = 118 + (i // 2) * 44
        tile_svg += (
            f'<text x="{x}" y="{y}" class="v">{value}</text>'
            f'<text x="{x}" y="{y + 16}" class="l">{label}</text>'
        )

    peak = max(s["monthly"]) or 1
    chart_x, chart_y, chart_h, bar_w, gap = 330, 46, 118, 30, 9
    bars = ""
    for i, c in enumerate(s["monthly"]):
        x = chart_x + i * (bar_w + gap)
        bh = max(3, round(chart_h * c / peak)) if c else 3
        fill = "url(#g)" if c else t["bar_empty"]
        bars += (
            f'<rect x="{x}" y="{chart_y + chart_h - bh}" width="{bar_w}" height="{bh}" rx="4" fill="{fill}">'
            f'<title>{c} contributions</title></rect>'
            f'<text x="{x + bar_w / 2}" y="{chart_y + chart_h + 18}" class="m" text-anchor="middle">{MONTHS[s["months"][i] - 1]}</text>'
        )
        if c:
            bars += f'<text x="{x + bar_w / 2}" y="{chart_y + chart_h - bh - 5}" class="c" text-anchor="middle">{c}</text>'

    best = f"Best day: {s['best_day'].strftime('%b %d')} ({s['best_count']})"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{s['total']} GitHub contributions in the last year">
<defs><linearGradient id="g" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{t['accent2']}"/><stop offset="1" stop-color="{t['accent']}"/></linearGradient></defs>
<style>
text {{ font-family: 'Segoe UI', Ubuntu, 'Helvetica Neue', sans-serif; }}
.big {{ font-size: 46px; font-weight: 700; fill: {t['accent']}; }}
.sub {{ font-size: 14px; fill: {t['text']}; font-weight: 600; }}
.v {{ font-size: 20px; font-weight: 700; fill: {t['text']}; }}
.l, .m {{ font-size: 12px; fill: {t['muted']}; }}
.c {{ font-size: 10px; fill: {t['muted']}; }}
.h {{ font-size: 13px; font-weight: 600; fill: {t['text']}; }}
.f {{ font-size: 11px; fill: {t['muted']}; }}
.fade {{ opacity: 0; animation: in .6s ease forwards; }}
@keyframes in {{ to {{ opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t['bg']}" stroke="{t['border']}"/>
<g class="fade">
<text x="24" y="66" class="big">{s['total']}</text>
<text x="24" y="90" class="sub">contributions in the last year</text>
{tile_svg}
<line x1="300" y1="24" x2="300" y2="{h - 24}" stroke="{t['border']}"/>
<text x="{chart_x}" y="32" class="h">Activity per month, last 12 months</text>
<text x="{w - 24}" y="32" class="f" text-anchor="end">{best}</text>
{bars}
</g>
</svg>
"""


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "dist")
    out.mkdir(parents=True, exist_ok=True)
    today = dt.datetime.now(dt.timezone.utc).date()
    if os.environ.get("STATS_FIXTURE"):
        user = json.loads(Path(os.environ["STATS_FIXTURE"]).read_text())
    else:
        user = fetch(today)
    stats = summarise(user, today)
    for name, theme in THEMES.items():
        (out / f"stats-{name}.svg").write_text(render(stats, theme), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k != "best_day"}))


if __name__ == "__main__":
    main()
