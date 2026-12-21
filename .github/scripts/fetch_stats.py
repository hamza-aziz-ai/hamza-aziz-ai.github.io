"""Fetch GitHub and LeetCode activity into the built copy (D-031).

Writes _site/assets/data/stats.json, which the homepage's activity cards read.
Run by deploy.yml after stage_site.sh; never committed. A source that fails is
left out, so its card hides itself, and the deploy carries on.

Needs GITHUB_TOKEN (the workflow's own token is enough: the contribution
calendar is public). Run locally with:  GITHUB_TOKEN=$(gh auth token) python -I .github/scripts/fetch_stats.py
"""
import datetime
import json
import os
import pathlib
import sys
import urllib.request

GITHUB_USER = "hamza-aziz-ai"
LEETCODE_USER = "hamza_aziz_ai"
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "_site/assets/data/stats.json")
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def post(url, payload, headers):
    req = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors") or not body.get("data"):
        raise ValueError(str(body.get("errors"))[:300])
    return body["data"]


def github():
    q = """query($u:String!){user(login:$u){
      followers{totalCount}
      repositories(ownerAffiliations:OWNER, privacy:PUBLIC){totalCount}
      contributionsCollection{contributionCalendar{totalContributions
        weeks{contributionDays{date contributionLevel}}}}}}"""
    u = post("https://api.github.com/graphql", {"query": q, "variables": {"u": GITHUB_USER}},
             {"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "hamzaaziz.dev-stats"})["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    first = datetime.date.fromisoformat(days[0]["date"])
    return {
        "user": GITHUB_USER,
        "total": cal["totalContributions"],
        "repos": u["repositories"]["totalCount"],
        "followers": u["followers"]["totalCount"],
        "start": (first.weekday() + 1) % 7,  # rows run Sunday..Saturday, as on GitHub
        "days": [LEVELS[d["contributionLevel"]] for d in days],
    }


def leetcode():
    q = """query($u:String!){matchedUser(username:$u){
      submitStatsGlobal{acSubmissionNum{difficulty count}}
      userCalendar{streak totalActiveDays}}}"""
    m = post("https://leetcode.com/graphql", {"query": q, "variables": {"u": LEETCODE_USER}},
             {"Referer": f"https://leetcode.com/u/{LEETCODE_USER}/", "User-Agent": "Mozilla/5.0"})["matchedUser"]
    n = {s["difficulty"]: s["count"] for s in m["submitStatsGlobal"]["acSubmissionNum"]}
    return {
        "user": LEETCODE_USER,
        "solved": n["All"], "easy": n["Easy"], "medium": n["Medium"], "hard": n["Hard"],
        "bestStreak": m["userCalendar"]["streak"],
        "activeDays": m["userCalendar"]["totalActiveDays"],
    }


def main():
    stats = {"updated": datetime.date.today().isoformat()}
    for name, fetch in (("github", github), ("leetcode", leetcode)):
        try:
            stats[name] = fetch()
        except Exception as e:  # one source down must not block the deploy
            print(f"::warning::{name} stats skipped: {e}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(stats, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT}: {', '.join(k for k in stats if k != 'updated') or 'no sources'}")


if __name__ == "__main__":
    main()
