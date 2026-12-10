"""Generate animated SVG cards for the profile README from live GitHub data.

Usage:
    GITHUB_TOKEN=... python scripts/generate_cards.py <username> <out_dir>
    python scripts/generate_cards.py <username> <out_dir> --mock   # fake data, for local previews

Produces: stats.svg, languages.svg, activity.svg, city.svg
Standard library only, so it runs on any GitHub Actions runner as is.
"""

import datetime as dt
import json
import math
import os
import random
import sys
import urllib.request
from html import escape

# ── theme ──────────────────────────────────────────────────────────────
BG1, BG2 = "#0b0f1a", "#120a24"
CYAN, PURPLE, PINK, YELLOW = "#00f5d4", "#9b5de5", "#f15bb5", "#fee440"
TEXT, MUTED, DIM = "#e6e6f0", "#8b949e", "#30363d"
SANS = "'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
MONO = "Consolas, Menlo, 'Courier New', monospace"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


# ── data ───────────────────────────────────────────────────────────────
def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise SystemExit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def mock():
    rnd = random.Random(7)
    start = dt.date.today() - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)  # weeks start on Sunday
    weeks, day = [], start
    while day <= dt.date.today():
        week = []
        for _ in range(7):
            if day > dt.date.today():
                break
            c = rnd.choice([0, 0, 0, 1, 2, 3, 5, 8]) if rnd.random() < 0.7 else 0
            week.append({"date": day.isoformat(), "contributionCount": c})
            day += dt.timedelta(days=1)
        weeks.append({"contributionDays": week})
    total = sum(d["contributionCount"] for w in weeks for d in w["contributionDays"])
    langs = [("Python", "#3572A5", 52000), ("JavaScript", "#f1e05a", 41000),
             ("HTML", "#e34c26", 18000), ("CSS", "#663399", 9000),
             ("Java", "#b07219", 7000), ("C", "#555555", 3000)]
    return {
        "followers": {"totalCount": 12}, "pullRequests": {"totalCount": 9},
        "issues": {"totalCount": 4},
        "repositories": {"totalCount": 14, "nodes": [{"stargazerCount": 3, "languages": {"edges": [
            {"size": s, "node": {"name": n, "color": c}} for n, c, s in langs]}}]},
        "contributionsCollection": {
            "totalCommitContributions": int(total * 0.8), "restrictedContributionsCount": 0,
            "contributionCalendar": {"totalContributions": total, "weeks": weeks}},
    }


def streaks(days):
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    current = 0
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not counted yet: don't break the streak
        i -= 1
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


# ── svg helpers ────────────────────────────────────────────────────────
def frame(w, h, body, extra_defs="", extra_css=""):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG2}"/></linearGradient>
  <linearGradient id="neon" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{CYAN}"/><stop offset=".5" stop-color="{PURPLE}"/><stop offset="1" stop-color="{PINK}"/></linearGradient>
  <filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  {extra_defs}
</defs>
<style>
  .sans {{ font-family: {SANS}; }} .mono {{ font-family: {MONO}; }}
  .in {{ opacity: 0; animation: in .6s ease forwards; }}
  @keyframes in {{ from {{ opacity: 0; transform: translateY(6px); }} to {{ opacity: 1; transform: none; }} }}
  {extra_css}
</style>
<rect width="{w}" height="{h}" rx="16" fill="url(#bg)"/>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="15.5" fill="none" stroke="url(#neon)" stroke-opacity=".45"/>
{body}
</svg>
"""


def fmt(n):
    return f"{n:,}"


# ── cards ──────────────────────────────────────────────────────────────
def stats_card(u, days):
    cc = u["contributionsCollection"]
    stars = sum(r["stargazerCount"] for r in u["repositories"]["nodes"])
    cur, best = streaks(days)
    rows = [
        ("Contributions (1y)", cc["contributionCalendar"]["totalContributions"], CYAN),
        ("Commits (1y)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"], PURPLE),
        ("Pull requests", u["pullRequests"]["totalCount"], PINK),
        ("Issues", u["issues"]["totalCount"], YELLOW),
        ("Public repos", u["repositories"]["totalCount"], CYAN),
        ("Stars earned", stars, PURPLE),
    ]
    body = [f'<text x="24" y="38" class="sans in" font-size="17" font-weight="700" fill="{TEXT}">⚡ GitHub Stats</text>']
    for i, (label, val, color) in enumerate(rows):
        y = 74 + i * 26
        body.append(
            f'<g class="in" style="animation-delay:{.15 + i * .12:.2f}s">'
            f'<circle cx="30" cy="{y - 5}" r="4" fill="{color}" filter="url(#glow)"/>'
            f'<text x="44" y="{y}" class="sans" font-size="13.5" fill="{MUTED}">{label}</text>'
            f'<text x="236" y="{y}" class="mono" font-size="14" font-weight="700" fill="{TEXT}" text-anchor="end">{fmt(val)}</text></g>')
    # streak ring
    cx, cy, r = 335, 118, 52
    circ = 2 * math.pi * r
    frac = min(cur / max(best, 1), 1) if best else 0
    body.append(f"""
<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{DIM}" stroke-width="8"/>
<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="url(#neon)" stroke-width="8" stroke-linecap="round"
  stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}" transform="rotate(-90 {cx} {cy})" class="ring"
  style="--end:{circ * (1 - max(frac, .02)):.1f}"/>
<text x="{cx}" y="{cy - 14}" text-anchor="middle" font-size="18" class="flame">🔥</text>
<text x="{cx}" y="{cy + 14}" text-anchor="middle" class="mono in" font-size="24" font-weight="700" fill="{TEXT}" style="animation-delay:.6s">{cur}</text>
<text x="{cx}" y="{cy + 32}" text-anchor="middle" class="sans" font-size="11" fill="{MUTED}">day streak</text>
<text x="{cx}" y="{cy + r + 30}" text-anchor="middle" class="sans in" font-size="12" fill="{MUTED}" style="animation-delay:1s">best: <tspan fill="{PINK}" font-weight="700">{best} days</tspan></text>""")
    css = """.ring { animation: ring 1.6s ease forwards .3s; } @keyframes ring { to { stroke-dashoffset: var(--end); } }
  .flame { transform-box: fill-box; transform-origin: center bottom; animation: flick 1.2s ease-in-out infinite; }
  @keyframes flick { 50% { transform: scale(1.15) rotate(-4deg); } }"""
    return frame(420, 230, "\n".join(body), extra_css=css)


def languages_card(u):
    totals, colors = {}, {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            totals[n] = totals.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or MUTED
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:6]
    whole = sum(v for _, v in top) or 1
    body = [f'<text x="24" y="38" class="sans in" font-size="17" font-weight="700" fill="{TEXT}">🧬 Top Languages</text>']
    if not top:
        body.append(f'<text x="24" y="120" class="sans" font-size="13" fill="{MUTED}">No language data yet. Push some code!</text>')
    # stacked bar
    x = 24
    for i, (name, size) in enumerate(top):
        w = 372 * size / whole
        body.append(f'<rect x="{x:.1f}" y="54" width="{w:.1f}" height="10" fill="{colors[name]}" class="grow" style="animation-delay:{i * .1:.1f}s"/>')
        x += w
    body.append('<rect x="24" y="54" width="372" height="10" rx="5" fill="none" stroke="#0b0f1a" stroke-width="3"/>')
    for i, (name, size) in enumerate(top):
        col, row = i % 2, i // 2
        bx, by = 24 + col * 190, 96 + row * 42
        pct = 100 * size / whole
        body.append(
            f'<g class="in" style="animation-delay:{.3 + i * .1:.1f}s">'
            f'<circle cx="{bx + 5}" cy="{by - 4}" r="5" fill="{colors[name]}"/>'
            f'<text x="{bx + 16}" y="{by}" class="sans" font-size="13" fill="{TEXT}">{escape(name)}</text>'
            f'<text x="{bx + 170}" y="{by}" class="mono" font-size="12" fill="{MUTED}" text-anchor="end">{pct:.1f}%</text>'
            f'<rect x="{bx}" y="{by + 8}" width="170" height="4" rx="2" fill="{DIM}"/>'
            f'<rect x="{bx}" y="{by + 8}" width="{max(170 * pct / 100, 4):.1f}" height="4" rx="2" fill="{colors[name]}" class="grow" style="animation-delay:{.5 + i * .1:.1f}s"/></g>')
    css = """.grow { transform-box: fill-box; transform-origin: left; transform: scaleX(0); animation: grow 1s ease forwards; }
  @keyframes grow { to { transform: scaleX(1); } }"""
    return frame(420, 230, "\n".join(body), extra_css=css)


def activity_card(days):
    last = days[-31:]
    W, H, L, R, T, B = 900, 280, 56, 28, 64, 46
    pw, ph = W - L - R, H - T - B
    peak = max([d["contributionCount"] for d in last] + [4])
    step = pw / (len(last) - 1)
    pts = [(L + i * step, T + ph - ph * d["contributionCount"] / peak) for i, d in enumerate(last)]

    line = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):  # smooth curve
        mx = (x0 + x1) / 2
        line += f" C{mx:.1f},{y0:.1f} {mx:.1f},{y1:.1f} {x1:.1f},{y1:.1f}"
    area = f"{line} L{pts[-1][0]:.1f},{T + ph} L{pts[0][0]:.1f},{T + ph} Z"

    month_total = sum(d["contributionCount"] for d in last)
    body = [
        f'<text x="28" y="38" class="sans in" font-size="17" font-weight="700" fill="{TEXT}">📈 Contribution Pulse</text>',
        f'<text x="{W - 28}" y="38" class="mono in" font-size="13" fill="{MUTED}" text-anchor="end">'
        f'<tspan fill="{CYAN}" font-weight="700">{fmt(month_total)}</tspan> contributions · last 31 days</text>',
    ]
    for k in range(5):  # grid + y labels
        y = T + ph * k / 4
        body.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="{DIM}" stroke-dasharray="3 5"/>')
        body.append(f'<text x="{L - 10}" y="{y + 4:.1f}" class="mono" font-size="10" fill="{MUTED}" text-anchor="end">{round(peak * (1 - k / 4))}</text>')
    for i, d in enumerate(last):  # x labels
        if i % 5 == 0 or i == len(last) - 1:
            label = dt.date.fromisoformat(d["date"]).strftime("%d %b")
            body.append(f'<text x="{pts[i][0]:.1f}" y="{H - 20}" class="mono" font-size="10" fill="{MUTED}" text-anchor="middle">{label}</text>')
    body.append(f'<path d="{area}" fill="url(#area)" class="fadein"/>')
    body.append(f'<path d="{line}" fill="none" stroke="url(#neon)" stroke-width="3" stroke-linecap="round" pathLength="1" class="draw" filter="url(#glow)"/>')
    for i, (x, y) in enumerate(pts):
        if last[i]["contributionCount"]:
            body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{BG1}" stroke="{PINK}" stroke-width="2" class="in" style="animation-delay:{1.2 + i * .03:.2f}s"/>')
    # a comet that keeps riding the line
    body.append(f'<circle r="4" fill="#fff" filter="url(#glow)"><animateMotion dur="6s" begin="2s" repeatCount="indefinite" path="{line}"/></circle>')
    defs = f'<linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PURPLE}" stop-opacity=".45"/><stop offset="1" stop-color="{PURPLE}" stop-opacity="0"/></linearGradient>'
    css = """.draw { stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 2s ease forwards .2s; }
  @keyframes draw { to { stroke-dashoffset: 0; } }
  .fadein { opacity: 0; animation: fade 1.2s ease forwards 1.4s; } @keyframes fade { to { opacity: 1; } }"""
    return frame(W, H, "\n".join(body), defs, css)


def city_card(weeks, total):
    W, H, ground = 900, 300, 262
    rnd = random.Random(42)
    week_totals = [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks]
    active = [sum(1 for d in w["contributionDays"] if d["contributionCount"]) for w in weeks]
    peak = max(week_totals + [1])
    n = len(weeks)
    gap, x0 = 2, 30
    bw = (W - 2 * x0 - gap * (n - 1)) / n

    body = []
    for _ in range(60):  # stars
        sx, sy = rnd.uniform(10, W - 10), rnd.uniform(10, 150)
        body.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="{rnd.choice([.6, .8, 1.1])}" fill="#fff" class="tw" style="animation-delay:{rnd.uniform(0, 4):.1f}s"/>')
    body.append(f'<circle cx="790" cy="62" r="24" fill="{YELLOW}" opacity=".9" filter="url(#moon)"/>'
                f'<circle cx="801" cy="55" r="22" fill="{BG1}" opacity=".85"/>')
    body.append('<line x1="-60" y1="0" x2="0" y2="0" stroke="url(#trail)" stroke-width="2" class="shoot"/>')

    for i, (t, a) in enumerate(zip(week_totals, active)):
        x = x0 + i * (bw + gap)
        h = 6 if t == 0 else 20 + 145 * math.sqrt(t / peak)
        y = ground - h
        delay = .4 + i * .025
        parts = [f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{h:.1f}" rx="1.5" '
                 f'fill="{"url(#tower)" if t else DIM}" opacity="{.95 if t else .6}"/>']
        if t:
            for wy in range(int(y) + 6, ground - 6, 9):  # windows
                for wx in (x + bw * .22, x + bw * .58):
                    if rnd.random() < .25 + .7 * a / 7:
                        parts.append(f'<rect x="{wx:.1f}" y="{wy}" width="{bw * .2:.1f}" height="4" fill="{YELLOW}" '
                                     f'class="win" style="animation-delay:{rnd.uniform(2, 9):.1f}s"/>')
            if t == peak:  # antenna light on the tallest tower
                parts.append(f'<line x1="{x + bw / 2:.1f}" y1="{y:.1f}" x2="{x + bw / 2:.1f}" y2="{y - 14:.1f}" stroke="{MUTED}"/>'
                             f'<circle cx="{x + bw / 2:.1f}" cy="{y - 15:.1f}" r="2.5" fill="{PINK}" class="beacon"/>')
        body.append(f'<g class="rise" style="animation-delay:{delay:.2f}s">{"".join(parts)}</g>')

    body.append(f'<rect x="0" y="{ground}" width="{W}" height="2" fill="url(#neon)" filter="url(#glow)"/>')
    body.append(f'<rect x="0" y="{ground + 2}" width="{W}" height="{H - ground - 2}" fill="url(#reflect)" opacity=".5"/>')
    body.append(f'<text x="28" y="40" class="sans in" font-size="17" font-weight="700" fill="{TEXT}">🌃 Contribution City</text>'
                f'<text x="28" y="62" class="mono in" font-size="12" fill="{MUTED}" style="animation-delay:.3s">'
                f'<tspan fill="{CYAN}" font-weight="700">{fmt(total)}</tspan> contributions · one tower per week · lights = active days</text>')
    first = dt.date.fromisoformat(weeks[0]["contributionDays"][0]["date"]).strftime("%b %Y")
    last = dt.date.fromisoformat(weeks[-1]["contributionDays"][-1]["date"]).strftime("%b %Y")
    body.append(f'<text x="30" y="{H - 12}" class="mono" font-size="10" fill="{MUTED}">{first}</text>'
                f'<text x="{W - 30}" y="{H - 12}" class="mono" font-size="10" fill="{MUTED}" text-anchor="end">{last}</text>')

    defs = f"""<linearGradient id="tower" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PURPLE}"/><stop offset="1" stop-color="#1b1340"/></linearGradient>
  <linearGradient id="reflect" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{PURPLE}" stop-opacity=".35"/><stop offset="1" stop-color="{PURPLE}" stop-opacity="0"/></linearGradient>
  <linearGradient id="trail" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>
  <filter id="moon" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>"""
    css = """.rise { transform-box: fill-box; transform-origin: bottom; transform: scaleY(0); animation: rise .9s cubic-bezier(.2,.9,.3,1.2) forwards; }
  @keyframes rise { to { transform: scaleY(1); } }
  .win { animation: flick 7s steps(1) infinite; } @keyframes flick { 0%, 92% { opacity: 1; } 93%, 100% { opacity: .15; } }
  .tw { animation: tw 3s ease-in-out infinite; } @keyframes tw { 50% { opacity: .15; } }
  .beacon { animation: tw 1.2s ease-in-out infinite; }
  .shoot { opacity: 0; animation: shoot 9s linear infinite 3s; }
  @keyframes shoot { 0% { opacity: 0; transform: translate(150px, 20px) rotate(18deg); } 2% { opacity: 1; }
                     10% { opacity: 0; transform: translate(520px, 140px) rotate(18deg); } 100% { opacity: 0; } }"""
    return frame(W, H, "\n".join(body), defs, css)


# ── main ───────────────────────────────────────────────────────────────
def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    login, out = sys.argv[1], sys.argv[2]
    if "--mock" in sys.argv:
        user = mock()
    else:
        token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
        user = fetch(login, token)
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = [w for w in cal["weeks"] if w["contributionDays"]]
    days = [d for w in weeks for d in w["contributionDays"]]

    os.makedirs(out, exist_ok=True)
    cards = {
        "stats.svg": stats_card(user, days),
        "languages.svg": languages_card(user),
        "activity.svg": activity_card(days),
        "city.svg": city_card(weeks, cal["totalContributions"]),
    }
    for name, svg in cards.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", os.path.join(out, name))


if __name__ == "__main__":
    main()
