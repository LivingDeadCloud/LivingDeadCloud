"""Aggiorna le sezioni automatiche del README del profilo.

Sostituisce il contenuto tra i marcatori:
  <!-- STATS:START --> ... <!-- STATS:END -->
  <!-- ACTIVITY:START --> ... <!-- ACTIVITY:END -->
Usa solo la libreria standard e le API pubbliche di GitHub.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

USER = os.environ.get("GH_USER", "LivingDeadCloud")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
API = "https://api.github.com"
MAX_ACTIVITY = 8
# Repository da non mostrare mai, letti dalla variabile EXCLUDE_REPOS
# (impostata come variabile di repository, così il nome non compare nei file pubblici).
EXCLUDE = {n.strip().lower() for n in os.environ.get("EXCLUDE_REPOS", "").split(",") if n.strip()}
# Repository messi in evidenza con statistiche dedicate.
FEATURED = [n.strip() for n in os.environ.get("FEATURED_REPOS", "OrcGladiator_analysis").split(",") if n.strip()]


def excluded(name):
    """name può essere 'repo' oppure 'owner/repo'."""
    return name.split("/")[-1].lower() in EXCLUDE


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "readme-stats-action",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def public_repos():
    repos, page = [], 1
    while True:
        batch = get(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos += batch
        if len(batch) < 100:
            return [r for r in repos if not r.get("fork") and r["name"] != USER
                    and not r.get("private") and not excluded(r["name"])]
        page += 1


def stats_block(repos):
    stars = sum(r["stargazers_count"] for r in repos)
    langs = {}
    for r in repos:
        if r.get("language"):
            langs[r["language"]] = langs.get(r["language"], 0) + 1
    top = ", ".join(f"{k} ({v})" for k, v in sorted(langs.items(), key=lambda x: -x[1])[:5]) or "n/d"
    latest = max(repos, key=lambda r: r["pushed_at"], default=None)
    lines = [
        "| | |",
        "|---|---|",
        f"| 📦 Repository pubblici | **{len(repos)}** |",
        f"| ⭐ Stelle totali | **{stars}** |",
        f"| 🧰 Linguaggi principali | {top} |",
    ]
    if latest:
        lines.append(f"| 🔄 Ultimo aggiornamento | [{latest['name']}]({latest['html_url']}) ({latest['pushed_at'][:10]}) |")
    for r in repos:
        if r["name"] in FEATURED:
            lines.append(
                f"| 🌟 [{r['name']}]({r['html_url']}) | ⭐ {r['stargazers_count']} · 🍴 {r['forks_count']}"
                f" · {r.get('language') or 'n/d'} · aggiornato il {r['pushed_at'][:10]} |"
            )
    return "\n".join(lines)


def describe(ev):
    repo = ev["repo"]["name"]
    link = f"[{repo}](https://github.com/{repo})"
    p, t = ev.get("payload", {}), ev["type"]
    if t == "PushEvent":
        n = p.get("size") or len(p.get("commits", [])) or 1
        return f"⬆️ {n} commit su {link}"
    if t == "CreateEvent":
        return f"🆕 Creato {p.get('ref_type', 'repository')} {('`' + p['ref'] + '` in ') if p.get('ref') else ''}{link}"
    if t == "PullRequestEvent":
        pr = p.get("pull_request", {})
        action = "Unita" if p.get("action") == "closed" and pr.get("merged") else p.get("action", "").capitalize()
        return f"🔀 {action} PR [#{pr.get('number')}]({pr.get('html_url')}) in {link}"
    if t == "IssuesEvent":
        i = p.get("issue", {})
        return f"📝 {p.get('action', '').capitalize()} issue [#{i.get('number')}]({i.get('html_url')}) in {link}"
    if t == "ReleaseEvent":
        rel = p.get("release", {})
        return f"🚀 Release [{rel.get('tag_name')}]({rel.get('html_url')}) di {link}"
    if t == "WatchEvent":
        return f"⭐ Stella a {link}"
    return None


def activity_block(events):
    lines = []
    for ev in events:
        if excluded(ev["repo"]["name"]) or not ev.get("public", True):
            continue
        text = describe(ev)
        if text:
            lines.append(f"{len(lines) + 1}. {text} · {ev['created_at'][:10]}")
        if len(lines) >= MAX_ACTIVITY:
            break
    return "\n".join(lines) or "_Nessuna attività pubblica recente._"


def replace(text, name, body):
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        print(f"Marcatori {name} non trovati, sezione saltata.")
        return text
    return pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(3)}", text)


def main(path, repos=None, events=None):
    repos = public_repos() if repos is None else repos
    events = get(f"/users/{USER}/events/public?per_page=50") if events is None else events
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new = replace(text, "STATS", stats_block(repos))
    new = replace(new, "ACTIVITY", activity_block(events))
    if new != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print("README aggiornato.")
    else:
        print("Nessuna modifica.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "README.md")
