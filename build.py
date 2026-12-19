# Builds card-dark.svg and card-light.svg from card/profile.json, card/ascii.txt, and GitHub stats.

import argparse
import base64
import datetime as dt
import json
import os
import pathlib
import urllib.request
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent
CARD = ROOT / "card"
API = "https://api.github.com/graphql"

PAD = 25
P_FONT, P_LINE, P_COLS, P_ROWS = 8, 10, 96, 48
R_FONT, R_LINE, R_COLS = 16, 20, 56
ADV = 0.6
P_W = P_COLS * P_FONT * ADV
R_W = R_COLS * R_FONT * ADV
GAP = 28
WIDTH = round(PAD + P_W + GAP + R_W + PAD)
HEIGHT = PAD * 2 + P_ROWS * P_LINE
R_X = PAD + P_W + GAP

HI = set("@#%&MWNgqpwm")
MID = set("hkzxcvtrlji*+=<>()/\\|")

THEMES = {
    "dark": {
        "bg": "#161b22", "text": "#c9d1d9", "key": "#ffa657", "value": "#a5d6ff", "dim": "#616e7f",
        "add": "#3fb950", "del": "#f85149", "hi": "#f0f6fc", "mid": "#c9d1d9", "lo": "#6e7681",
        "glint": "#ffffff", "trail": "#79c0ff", "scan": "#58a6ff", "hl": "#58a6ff",
    },
    "light": {
        "bg": "#f6f8fa", "text": "#24292f", "key": "#953800", "value": "#0a3069", "dim": "#8c959f",
        "add": "#1a7f37", "del": "#cf222e", "hi": "#1f2328", "mid": "#424a53", "lo": "#8c959f",
        "glint": "#0969da", "trail": "#0969da", "scan": "#0969da", "hl": "#0969da",
    },
}

REPOS_Q = """query($cursor: String) { viewer { id login createdAt followers { totalCount }
  owned: repositories(ownerAffiliations: OWNER) { totalCount }
  repositories(first: 50, after: $cursor, isFork: false,
    ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) {
    totalCount pageInfo { hasNextPage endCursor }
    nodes { name stargazerCount owner { login } defaultBranchRef { id } } } } }"""

HISTORY_Q = """query($owner: String!, $name: String!, $id: ID!, $cursor: String) {
  repository(owner: $owner, name: $name) { defaultBranchRef { target { ... on Commit {
    history(first: 100, after: $cursor, author: { id: $id }) {
      totalCount pageInfo { hasNextPage endCursor } nodes { additions deletions } } } } } } }"""


def gql(token, query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Authorization": f"bearer {token}", "User-Agent": "profile-card", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        data = json.load(res)
    if data.get("errors"):
        raise RuntimeError(data["errors"][0].get("message", "GraphQL error"))
    return data["data"]


def fetch_stats(token):
    repos, cursor, viewer = [], None, None
    while True:
        viewer = gql(token, REPOS_Q, {"cursor": cursor})["viewer"]
        page = viewer["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    commits = additions = deletions = 0
    for repo in repos:
        if not repo["defaultBranchRef"]:
            continue
        cursor = None
        while True:
            ref = gql(token, HISTORY_Q, {"owner": repo["owner"]["login"], "name": repo["name"],
                                         "id": viewer["id"], "cursor": cursor})["repository"]["defaultBranchRef"]
            history = ref["target"]["history"]
            if cursor is None:
                commits += history["totalCount"]
            for node in history["nodes"]:
                additions += node["additions"]
                deletions += node["deletions"]
            if not history["pageInfo"]["hasNextPage"]:
                break
            cursor = history["pageInfo"]["endCursor"]

    stars = sum(r["stargazerCount"] for r in repos if r["owner"]["login"] == viewer["login"])
    return {
        "created": viewer["createdAt"][:10], "repos": viewer["owned"]["totalCount"],
        "contributed": viewer["repositories"]["totalCount"], "stars": stars,
        "followers": viewer["followers"]["totalCount"], "commits": commits,
        "additions": additions, "deletions": deletions,
    }


def uptime(start, today):
    years, months, days = today.year - start.year, today.month - start.month, today.day - start.day
    if days < 0:
        months -= 1
        days += (today.replace(day=1) - dt.timedelta(days=1)).day
    if months < 0:
        years -= 1
        months += 12
    parts = [(years, "year"), (months, "month"), (days, "day")]
    return ", ".join(f"{n} {word}{'' if n == 1 else 's'}" for n, word in parts)


def key_segments(key):
    segs = []
    for i, part in enumerate(key.split(".")):
        if i:
            segs.append((".", "t"))
        segs.append((part, "k"))
    return segs


def pair(key, value_segs, width):
    value_len = sum(len(t) for t, _ in value_segs)
    dots = max(1, width - len(key) - 3 - value_len)
    return [*key_segments(key), (":", "t"), (" " + "." * dots + " ", "d"), *value_segs]


def row(key, value):
    return [(". ", "d"), *pair(key, [(value, "v")], R_COLS - 2)]


def rule(title):
    head = f"- {title} "
    return [(head, "t"), ("-" * (R_COLS - len(head)), "d")]


def build_lines(profile, stats, today):
    up = uptime(dt.date.fromisoformat(stats["created"]), today)
    lines = [[(profile["prompt"] + " ", "t"), ("-" * (R_COLS - len(profile["prompt"]) - 1), "d")]]
    for i, block in enumerate(profile["blocks"]):
        if i:
            lines.append([(".", "d")])
        for key, value in block:
            lines.append(row(key, value.replace("{uptime}", up)))
    lines.append([(".", "d")])
    lines.append(rule("Contact"))
    for key, value in profile["contact"]:
        lines.append(row(key, value))
    lines.append([(".", "d")])
    lines.append(rule("GitHub Stats"))

    n = lambda x: f"{x:,}"
    left_w = 31
    right_w = R_COLS - 2 - left_w - 3
    repos = [(n(stats["repos"]), "v"), (" {", "t"), ("Contributed", "k"), (": ", "t"),
             (n(stats["contributed"]), "v"), ("}", "t")]
    lines.append([(". ", "d"), *pair("Repos", repos, left_w), (" | ", "t"),
                  *pair("Stars", [(n(stats["stars"]), "v")], right_w)])
    lines.append([(". ", "d"), *pair("Commits", [(n(stats["commits"]), "v")], left_w), (" | ", "t"),
                  *pair("Followers", [(n(stats["followers"]), "v")], right_w)])
    loc = [(n(stats["additions"] - stats["deletions"]), "v"), (" ( ", "t"),
           (n(stats["additions"]) + "++", "a"), (", ", "t"), (n(stats["deletions"]) + "--", "r"), (" )", "t")]
    lines.append([(". ", "d"), *pair("Lines of Code", loc, R_COLS - 2)])
    lines.append([(profile["prompt"], "k"), (":", "t"), ("~", "v"), ("$ ", "t")])
    return lines


def font_face():
    data = base64.b64encode((CARD / "fonts" / "jetbrains-mono-subset.woff2").read_bytes()).decode()
    return f"@font-face{{font-family:'JBM';src:url(data:font/woff2;base64,{data}) format('woff2');}}"


def style(theme):
    c = THEMES[theme]
    typing_start = 1.6
    return f"""{font_face()}
svg{{font-family:'JBM',ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace}}
text{{white-space:pre}}
.t{{fill:{c['text']}}} .k{{fill:{c['key']}}} .v{{fill:{c['value']}}} .d{{fill:{c['dim']}}}
.a{{fill:{c['add']}}} .r{{fill:{c['del']}}}
.p{{font-size:{P_FONT}px;fill:{c['lo']}}} .p .h{{fill:{c['hi']}}} .p .m{{fill:{c['mid']}}}
.p text{{transition:fill 2.2s ease-out}}
.p text:hover,.p text:hover+text,.p text:has(+text:hover){{fill:{c['trail']};transition-duration:0s}}
.pr{{animation:develop .9s cubic-bezier(.2,.7,.2,1) both;animation-delay:calc(var(--i) * 26ms)}}
@keyframes develop{{from{{opacity:0}}to{{opacity:1}}}}
.scan{{fill:{c['scan']};opacity:0;animation:scan 1.5s linear .05s both}}
@keyframes scan{{0%{{opacity:.55;transform:translateY(0)}}90%{{opacity:.55}}100%{{opacity:0;transform:translateY({P_ROWS * P_LINE}px)}}}}
.glint{{animation:glint 7s ease-in-out 2.4s infinite both}}
@keyframes glint{{0%{{transform:translateX(-260px)}}35%,100%{{transform:translateX({P_W + 260:.0f}px)}}}}
.r16{{font-size:{R_FONT}px}}
.ln{{animation:type .45s steps(24,jump-start) both;animation-delay:calc({typing_start}s + var(--i) * 95ms)}}
@keyframes type{{from{{clip-path:inset(0 100% 0 0)}}to{{clip-path:inset(0 0 0 0)}}}}
.hl{{fill:{c['hl']};opacity:0;transition:opacity .25s}} .ln:hover .hl{{opacity:.12}}
.ln:hover .k{{fill:{c['value']}}}
.cursor{{fill:{c['text']};animation:blink 1.1s steps(1) infinite both;animation-delay:var(--d)}}
@keyframes blink{{0%{{opacity:0}}50%{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}.scan,.glint{{display:none}}}}"""


def portrait_text(rows):
    out = []
    for i, line in enumerate(rows):
        y = PAD + i * P_LINE + P_FONT
        cells = []
        for col, ch in enumerate(line[:P_COLS]):
            if ch == " ":
                continue
            cls = "h" if ch in HI else "m" if ch in MID else "l"
            cells.append(f'<text class="{cls}" x="{PAD + col * P_FONT * ADV:.1f}">{escape(ch)}</text>')
        out.append(f'<g class="p pr" style="--i:{i}" transform="translate(0 {y})">{"".join(cells)}</g>')
    return "\n".join(out)


def portrait_mask(rows):
    out = []
    for i, line in enumerate(rows):
        y = PAD + i * P_LINE + P_FONT
        out.append(f'<text class="p" fill="#fff" style="fill:#fff" x="{PAD}" y="{y}" textLength="{P_W:.1f}" '
                   f'lengthAdjust="spacingAndGlyphs">{escape(line.ljust(P_COLS)[:P_COLS])}</text>')
    return "\n".join(out)


def right_text(lines):
    top = PAD + (P_ROWS * P_LINE - len(lines) * R_LINE) / 2
    out = []
    for i, segs in enumerate(lines):
        y = top + i * R_LINE
        chars = sum(len(t) for t, _ in segs)
        spans = "".join(f'<tspan class="{cls}">{escape(t)}</tspan>' for t, cls in segs)
        out.append(
            f'<g class="ln" style="--i:{i}"><rect class="hl" x="{R_X - 6:.1f}" y="{y:.1f}" '
            f'width="{R_W + 12:.1f}" height="{R_LINE}" rx="3"/>'
            f'<text class="r16" x="{R_X:.1f}" y="{y + 15:.1f}" textLength="{chars * R_FONT * ADV:.1f}" '
            f'lengthAdjust="spacingAndGlyphs">{spans}</text></g>')
    last = lines[-1]
    end_x = R_X + sum(len(t) for t, _ in last) * R_FONT * ADV + 4
    end_y = top + (len(lines) - 1) * R_LINE + 2
    delay = 1.6 + len(lines) * 0.095 + 0.5
    out.append(f'<rect class="cursor" style="--d:{delay:.2f}s" x="{end_x:.1f}" y="{end_y:.1f}" '
               f'width="{R_FONT * ADV:.1f}" height="{R_LINE - 3}"/>')
    return "\n".join(out)


def svg(theme, rows, lines):
    c = THEMES[theme]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title">
<title id="title">gumi@gmiiii: an ASCII cat in glasses beside a system-info card</title>
<style>{style(theme)}</style>
<defs>
<linearGradient id="glint-grad" x1="0" x2="1" y1="0" y2="0">
<stop offset="0" stop-color="{c['glint']}" stop-opacity="0"/>
<stop offset=".5" stop-color="{c['glint']}" stop-opacity=".95"/>
<stop offset="1" stop-color="{c['glint']}" stop-opacity="0"/>
</linearGradient>
<mask id="portrait-mask" maskUnits="userSpaceOnUse" x="0" y="0" width="{WIDTH}" height="{HEIGHT}">
{portrait_mask(rows)}
</mask>
<clipPath id="portrait-clip"><rect x="{PAD}" y="{PAD}" width="{P_W:.1f}" height="{P_ROWS * P_LINE}"/></clipPath>
</defs>
<rect width="{WIDTH}" height="{HEIGHT}" rx="15" fill="{c['bg']}"/>
{portrait_text(rows)}
<g clip-path="url(#portrait-clip)" pointer-events="none">
<rect class="scan" x="{PAD}" y="{PAD - 2}" width="{P_W:.1f}" height="2"/>
<g mask="url(#portrait-mask)"><g transform="rotate(14 {PAD + P_W / 2:.0f} {PAD + P_ROWS * P_LINE / 2:.0f})"><rect class="glint" x="{PAD - 120}" y="{PAD - 80}" width="120" height="{P_ROWS * P_LINE + 160}" fill="url(#glint-grad)"/></g></g>
</g>
{right_text(lines)}
</svg>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="reuse card/stats.json instead of the API")
    args = ap.parse_args()

    profile = json.loads((CARD / "profile.json").read_text(encoding="utf-8"))
    rows = (CARD / "ascii.txt").read_text(encoding="utf-8").splitlines()
    stats_path = CARD / "stats.json"
    if args.offline:
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GH_TOKEN")
        if token:
            stats = fetch_stats(token)
            stats_path.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
        else:
            print("No ACCESS_TOKEN: keeping the last stats, refreshing the rest.")
            stats = json.loads(stats_path.read_text(encoding="utf-8"))

    lines = build_lines(profile, stats, dt.datetime.now(dt.timezone.utc).date())
    for theme in THEMES:
        (ROOT / f"card-{theme}.svg").write_text(svg(theme, rows, lines), encoding="utf-8")
    print(f"built {WIDTH}x{HEIGHT}: {', '.join(f'{k}={v}' for k, v in stats.items())}")


if __name__ == "__main__":
    main()
