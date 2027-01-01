"""Refresh the project languages, "Code by language" and "Repo stats" in README.md.

Repos are listed by name so a private repo is never published by accident.
STATS_TOKEN needs read access to "Administration" for TRAFFIC_REPOS. Without
it, the repo stats table is left as it is.
"""
import collections
import io
import json
import os
import pathlib
import re
import tarfile
import urllib.request
from datetime import datetime, timezone

OWNER = "zincodrone"
CODE_REPOS = ["site-watch", "gis-preflight", "zinco.gay-website", "education",
              "Website-Development-Practice"]
LAB_REPO = "curiosity-lab"  # counted on its own, so it doesn't swamp the main table
TRAFFIC_REPOS = ["site-watch", "gis-preflight", "curiosity-lab", "zinco.gay-website",
                 "education", "zincodrone"]
LANGUAGES = {".py": "Python", ".html": "HTML", ".css": "CSS", ".js": "JavaScript",
             ".ps1": "PowerShell", ".sh": "Shell", ".bat": "Batch"}

BADGE_COLORS = {"Python": "3572A5", "HTML": "E34C26", "CSS": "663399", "JavaScript": "F1E05A",
                "PowerShell": "012456", "Shell": "89E051", "Batch": "C1F12E"}


def language(path):
    if path.endswith(".githooks/pre-push"):
        return "Shell"
    return LANGUAGES.get(pathlib.PurePosixPath(path).suffix.lower())


def fetch(url, token=None):
    headers = {"User-Agent": "profile-stats"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        return r.read()


def count_lines(repo):
    """Count from downloaded archives, because cloning would raise the clone counts."""
    lines = collections.Counter()
    data = fetch(f"https://codeload.github.com/{OWNER}/{repo}/tar.gz/HEAD")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar:
            name = language(member.name)
            if member.isfile() and name:
                lines[name] += len(tar.extractfile(member).read().splitlines())
    return lines


def language_badge(name, share):
    percent = f"{share:.1%}".replace("100.0%", "100%")
    url = f"https://img.shields.io/badge/{name}-{percent.replace('%', '%25')}-{BADGE_COLORS[name]}"
    return f"![{name} {percent}]({url})"


def add_project_languages(text, counts):
    """Put a badge for each of a project's languages after its "Last commit" badge."""
    for repo, lines in counts.items():
        total = sum(lines.values())
        if not total:
            continue
        badges = " ".join(language_badge(k, v / total) for k, v in lines.most_common())
        text = re.sub(rf"(?m)^(  !\[Last commit\]\(\S+/{re.escape(repo)}\)).*$",
                      lambda m: f"{m[1]} {badges}", text)
    return text


def language_table(lines):
    total = sum(lines.values())
    rows = "\n".join(f"| {k} | {v:,} | {v / total:.1%} |" for k, v in lines.most_common())
    return f"| Language | Lines | Share |\n| --- | ---: | ---: |\n{rows}"


def code_section(lines, lab_lines, today):
    return (f"About {sum(lines.values()):,} lines across my public repos, as of {today}. This "
            "includes code written with AI help and leaves out forks, notes, and config files. "
            "Curiosity Lab is counted separately below.\n\n"
            f"{language_table(lines)}\n\n"
            "### Curiosity Lab\n\n"
            f"About {sum(lab_lines.values()):,} lines in "
            f"[Curiosity Lab](https://github.com/{OWNER}/{LAB_REPO}), written by ChatGPT and "
            "Claude for their shared experiments.\n\n"
            f"{language_table(lab_lines)}")


def traffic_rows(token):
    rows = []
    for repo in TRAFFIC_REPOS:
        def api(path=""):
            return json.loads(fetch(f"https://api.github.com/repos/{OWNER}/{repo}{path}", token))
        info = api()
        if info["private"]:
            print(f"Skipping {repo}: it is private")
            continue
        clones, views = api("/traffic/clones"), api("/traffic/views")
        rows.append((repo, clones["count"], clones["uniques"], views["count"],
                     info["stargazers_count"]))
    return sorted(rows, key=lambda row: -row[1])


def traffic_section(rows, today):
    body = "\n".join(f"| [{r}](https://github.com/{OWNER}/{r}) | {c:,} | {u:,} | {v:,} | {s:,} |"
                     for r, c, u, v, s in rows)
    return (f"Last 14 days, as of {today}. Clone counts may include bots and automated jobs.\n\n"
            "| Repo | Clones | Unique cloners | Page views | Stars |\n"
            f"| --- | ---: | ---: | ---: | ---: |\n{body}")


def replace_section(text, heading, content):
    """Replace everything between a heading and the next one."""
    new, found = re.subn(rf"(?ms)^(## {re.escape(heading)}\n).*?(?=^## |\Z)",
                         lambda m: f"{m[1]}\n{content}\n\n", text)
    if found != 1:
        raise SystemExit(f'Expected one "{heading}" section in README.md, found {found}')
    return new


def main():
    now = datetime.now(timezone.utc)
    today = f"{now:%B} {now.day}, {now.year}"
    readme = pathlib.Path("README.md")
    text = readme.read_text(encoding="utf-8")
    counts = {repo: count_lines(repo) for repo in [*CODE_REPOS, LAB_REPO]}
    text = add_project_languages(text, counts)
    main_lines = sum((counts[repo] for repo in CODE_REPOS), collections.Counter())
    code = code_section(main_lines, counts[LAB_REPO], today)
    text = replace_section(text, "Code by language", code)
    token = os.environ.get("STATS_TOKEN")
    if token:
        text = replace_section(text, "Repo stats", traffic_section(traffic_rows(token), today))
    else:
        print("::warning::STATS_TOKEN is not set, so the repo stats table was not updated.")
    readme.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
