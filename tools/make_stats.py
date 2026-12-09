#!/usr/bin/env python3
"""Genera stats.svg y langs.svg con los datos públicos de GitHub.

Se ejecuta en el workflow (usa GITHUB_TOKEN, sin secretos extra) y deja los SVG
en la carpeta de salida (por defecto dist/). No depende de servicios de terceros.

Uso:  GITHUB_TOKEN=... python3 tools/make_stats.py USUARIO [carpeta_salida]
"""
import html
import json
import os
import sys
import urllib.request

MONO = "'JetBrains Mono','Fira Code',Consolas,'Courier New',monospace"
SANS = "'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
CYAN = "#22d3ee"
FALLBACK = ["#22d3ee", "#a78bfa", "#34d399", "#f0abfc", "#fdba74", "#fde68a"]

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      totalPullRequestContributions
      totalIssueContributions
    }
    pullRequests { totalCount }
    repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data or not data.get("data", {}).get("user"):
        raise SystemExit(f"Error de la API de GitHub: {data.get('errors')}")
    return data["data"]["user"]


def summarize(user):
    c = user["contributionsCollection"]
    repos = user["repositories"]["nodes"]
    langs = {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            n = e["node"]
            cur = langs.setdefault(n["name"], {"size": 0, "color": n.get("color")})
            cur["size"] += e["size"]
    total = sum(v["size"] for v in langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: -kv[1]["size"])[:6]
    return {
        "commits": c["totalCommitContributions"] + c["restrictedContributionsCount"],
        "prs": user["pullRequests"]["totalCount"],
        "issues": c["totalIssueContributions"],
        "repos": user["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in repos),
        "contributed": user["repositoriesContributedTo"]["totalCount"],
        "langs": [(name, v["size"] / total * 100, v["color"] or FALLBACK[i % len(FALLBACK)]) for i, (name, v) in enumerate(top)],
    }


def frame(w, h, label, body, accent=CYAN):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">
<defs>
  <linearGradient id="bd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{accent}"/><stop offset="1" stop-color="#8b5cf6"/></linearGradient>
  <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#101935"/><stop offset="1" stop-color="#080c18"/></linearGradient>
  <pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse"><path d="M18 0H0V18" fill="none" stroke="#ffffff" stroke-opacity="0.045"/></pattern>
</defs>
<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="url(#bg)"/>
<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="url(#grid)"/>
<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="none" stroke="url(#bd)" stroke-width="1.5"/>
<text x="20" y="30" font-family="{MONO}" font-size="11.5" letter-spacing="1.4" fill="{accent}">{esc(label.upper())}</text>
{body}
</svg>
"""


def stats_svg(s, login):
    rows = [("Commits (último año)", s["commits"]), ("Pull requests", s["prs"]), ("Issues", s["issues"]),
            ("Repos públicos", s["repos"]), ("Estrellas recibidas", s["stars"]), ("Contribuido a", s["contributed"])]
    out = []
    for i, (k, v) in enumerate(rows):
        col, row = divmod(i, 3)
        x = 20 + col * 200
        y = 62 + row * 38
        out.append(f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="12.5" fill="#9fb0c8">{esc(k)}</text>')
        out.append(f'<text x="{x}" y="{y + 20}" font-family="{SANS}" font-size="19" font-weight="700" fill="#f1f5f9">{esc(v)}</text>')
    return frame(420, 180, f"Estadísticas de {login}", "\n".join(out))


def langs_svg(s):
    langs = s["langs"]
    out, x = [], 20.0
    bar_w = 300.0
    out.append('<clipPath id="bar"><rect x="20" y="46" width="300" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">')
    for name, pct, color in langs:
        w = bar_w * pct / 100
        out.append(f'<rect x="{x:.1f}" y="46" width="{w:.1f}" height="10" fill="{color}"/>')
        x += w
    out.append("</g>")
    for i, (name, pct, color) in enumerate(langs):
        col, row = divmod(i, 3)
        lx = 20 + col * 150
        ly = 86 + row * 24
        out.append(f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>')
        out.append(f'<text x="{lx + 17}" y="{ly}" font-family="{SANS}" font-size="13" fill="#d6e0ee">{esc(name)} <tspan fill="#9fb0c8">{pct:.1f}%</tspan></text>')
    if not langs:
        out.append(f'<text x="20" y="90" font-family="{SANS}" font-size="13" fill="#9fb0c8">Sin lenguajes detectados todavía.</text>')
    return frame(340, 180, "Lenguajes más usados", "\n".join(out), "#a78bfa")


def main():
    login = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else "dist"
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Falta GITHUB_TOKEN")
    s = summarize(fetch(login, token))
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "stats.svg"), "w", encoding="utf-8") as f:
        f.write(stats_svg(s, login))
    with open(os.path.join(outdir, "langs.svg"), "w", encoding="utf-8") as f:
        f.write(langs_svg(s))
    print("Generados stats.svg y langs.svg en", outdir)


if __name__ == "__main__":
    main()
