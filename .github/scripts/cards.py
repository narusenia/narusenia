"""Render stats and top-language SVG cards from the GitHub GraphQL API.

Usage: GITHUB_TOKEN=... python cards.py <login> <outdir>
"""
import json
import os
import sys
import urllib.request
from html import escape

QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    name
    followers { totalCount }
    contributionsCollection { contributionCalendar { totalContributions } }
    repositories(first: 100, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

THEMES = {
    "": {"bg": "#ffffff", "border": "#d1d9e0", "title": "#0969da", "text": "#1f2328", "mute": "#59636e"},
    "-dark": {"bg": "#0d1117", "border": "#3d444d", "title": "#4493f8", "text": "#e6edf3", "mute": "#9198a1"},
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"


def gql(login, after):
    body = json.dumps({"query": QUERY, "variables": {"login": login, "after": after}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        data = json.load(r)
    if "errors" in data:
        sys.exit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def collect(login):
    after, repos, user = None, [], None
    while True:
        user = gql(login, after)
        page = user["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    sizes, colors = {}, {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            sizes[n] = sizes.get(n, 0) + e["size"]
            colors[n] = e["node"]["color"] or "#8b949e"
    total = sum(sizes.values()) or 1
    langs = [(n, s * 100 / total, colors[n]) for n, s in sorted(sizes.items(), key=lambda x: -x[1])[:6]]
    return {
        "name": user["name"] or login,
        "stars": sum(r["stargazerCount"] for r in repos),
        "contrib": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "repos": user["repositories"]["totalCount"],
        "followers": user["followers"]["totalCount"],
        "langs": langs,
    }


def frame(w, h, t, title, inner):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'font-family="{FONT}" role="img" aria-label="{escape(title)}">'
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="6" fill="{t["bg"]}" stroke="{t["border"]}"/>'
        f'<text x="20" y="32" font-size="15" font-weight="600" fill="{t["title"]}">{escape(title)}</text>'
        f"{inner}</svg>"
    )


def stats_svg(d, t):
    rows = [
        ("Total stars", d["stars"]),
        ("Contributions (last year)", d["contrib"]),
        ("Public repositories", d["repos"]),
        ("Followers", d["followers"]),
    ]
    inner = "".join(
        f'<text x="20" y="{62 + i * 26}" font-size="14" fill="{t["mute"]}">{label}</text>'
        f'<text x="320" y="{62 + i * 26}" font-size="14" font-weight="600" fill="{t["text"]}" text-anchor="end">{v:,}</text>'
        for i, (label, v) in enumerate(rows)
    )
    return frame(340, 165, t, f"{d['name']}'s GitHub stats", inner)


def langs_svg(d, t):
    x, bar, shown = 20.0, [], sum(p for _, p, _ in d["langs"])
    for _, pct, color in d["langs"]:
        w = 260 * pct / shown  # bar spans the top languages; legend keeps the true share
        bar.append(f'<rect x="{x:.2f}" y="48" width="{w:.2f}" height="8" fill="{color}"/>')
        x += w
    legend = "".join(
        f'<circle cx="{25 + (i % 2) * 135}" cy="{80 + (i // 2) * 24}" r="5" fill="{color}"/>'
        f'<text x="{36 + (i % 2) * 135}" y="{85 + (i // 2) * 24}" font-size="13" fill="{t["text"]}">'
        f'{escape(name)} <tspan fill="{t["mute"]}">{pct:.1f}%</tspan></text>'
        for i, (name, pct, color) in enumerate(d["langs"])
    )
    clip = '<clipPath id="c"><rect x="20" y="48" width="260" height="8" rx="4"/></clipPath>'
    return frame(300, 165, t, "Most used languages", f'<defs>{clip}</defs><g clip-path="url(#c)">{"".join(bar)}</g>{legend}')


def main():
    login, out = sys.argv[1], sys.argv[2]
    d = collect(login)
    assert d["langs"], "no language data"
    os.makedirs(out, exist_ok=True)
    for suffix, t in THEMES.items():
        for name, fn in (("stats", stats_svg), ("langs", langs_svg)):
            with open(os.path.join(out, f"{name}{suffix}.svg"), "w") as f:
                f.write(fn(d, t))
    print(f"stars={d['stars']} contrib={d['contrib']} repos={d['repos']} langs={len(d['langs'])}")


if __name__ == "__main__":
    main()
