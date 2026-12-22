"""Fetch a GitHub user's contribution calendar and streaks into data.json.

usage:
  python fetch.py LOGIN OUT.json                 # GraphQL with $GH_TOKEN, falls back to the public calendar page
  python fetch.py --from-json RAW.json OUT.json  # recompute stats for an existing day list (local testing)
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request

QUERY = """query($login: String!, $from: DateTime, $to: DateTime) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionYears
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "mijaleta-skyline", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def graphql(token, login, frm=None, to=None):
    variables = {k: v for k, v in {"login": login, "from": frm, "to": to}.items() if v is not None}
    body = json.dumps({"query": QUERY, "variables": variables}).encode()
    out = json.loads(http("https://api.github.com/graphql", body,
                          {"Authorization": f"bearer {token}", "Content-Type": "application/json"}))
    if out.get("errors") or not (out.get("data") or {}).get("user"):
        raise RuntimeError(f"GraphQL error: {out.get('errors')}")
    return out["data"]["user"]["contributionsCollection"]


def calendar_days(cal):
    return [{"date": d["date"], "count": d["contributionCount"], "level": LEVELS.get(d["contributionLevel"], 0)}
            for w in cal["weeks"] for d in w["contributionDays"]]


def from_graphql(token, login):
    last = graphql(token, login)
    days = calendar_days(last["contributionCalendar"])
    history = {d["date"]: d["count"] for d in days}
    for year in sorted(last["contributionYears"]):
        cc = graphql(token, login, f"{year}-01-01T00:00:00Z", f"{year}-12-31T23:59:59Z")
        for d in calendar_days(cc["contributionCalendar"]):
            history.setdefault(d["date"], d["count"])
    return days, history, "all-time"


def from_public_page(login):
    """Fallback: parse the public calendar fragment that github.com/LOGIN renders.

    This markup is undocumented and can change without notice. Every count here comes from a
    tooltip, so if the tooltip element or its wording changes, each day silently reads as zero
    and the day count alone still looks healthy. Publishing a skyline of zeros over a good one
    is worse than skipping a run, so anything unreadable raises instead.
    """
    html = http(f"https://github.com/users/{login}/contributions", headers={"X-Requested-With": "XMLHttpRequest"}).decode()
    tips = {m.group(1): m.group(2) for m in re.finditer(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', html)}
    days, unreadable = [], 0
    for tag in re.findall(r"<td\b[^>]*data-date=[^>]*>", html):
        attr = dict(re.findall(r'([\w-]+)="([^"]*)"', tag))
        tip = tips.get(attr.get("id", ""), "")
        m = re.match(r"\s*(\d[\d,]*) contribution", tip)
        # "No contributions on ..." is a real empty day; anything else means the shape moved
        if m is None and not re.match(r"\s*No contributions\b", tip):
            unreadable += 1
        days.append({"date": attr["data-date"], "count": int(m.group(1).replace(",", "")) if m else 0,
                     "level": int(attr.get("data-level", 0))})
    if len(days) < 300:
        raise RuntimeError(f"could not read the public calendar ({len(days)} days)")
    if unreadable:
        raise RuntimeError(f"the public calendar's markup has changed: {unreadable} of {len(days)} days unreadable")
    days.sort(key=lambda d: d["date"])
    return days, {d["date"]: d["count"] for d in days}, "last-year"


def streaks(history, today):
    dates = sorted(d for d in history if d <= today)
    best = run = 0
    prev = None
    for d in dates:
        day = dt.date.fromisoformat(d)
        if history[d] > 0:
            run = run + 1 if prev is not None and (day - prev).days == 1 and run > 0 else 1
            best = max(best, run)
        else:
            run = 0
        prev = day
    # current streak: consecutive active days ending today (or yesterday, if today has nothing yet)
    cur = 0
    day = dt.date.fromisoformat(today)
    if history.get(today, 0) == 0:
        day -= dt.timedelta(days=1)
    while history.get(day.isoformat(), 0) > 0:
        cur += 1
        day -= dt.timedelta(days=1)
    return cur, best


def build(login, days, history, scope):
    today = days[-1]["date"]
    cur, best = streaks(history, today)
    peak = max(days, key=lambda d: (d["count"], d["date"]))
    return {
        "login": login,
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "today": today,
        "total_last_year": sum(d["count"] for d in days),
        "current_streak": cur,
        "longest_streak": best,
        "longest_streak_scope": scope,
        "peak": {"date": peak["date"], "count": peak["count"]},
        "days": days,
    }


def main(argv):
    if argv[0] == "--from-json":
        raw = json.load(open(argv[1]))
        days = raw["days"]
        data = build(raw["login"], days, {d["date"]: d["count"] for d in days}, "last-year")
        out = argv[2]
    else:
        login, out = argv[0], argv[1]
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        try:
            if not token:
                raise RuntimeError("no token")
            days, history, scope = from_graphql(token, login)
        except Exception as e:  # keep the daily image alive even if the API hiccups
            print(f"GraphQL unavailable ({e}); using the public calendar page", file=sys.stderr)
            days, history, scope = from_public_page(login)
        data = build(login, days, history, scope)
    json.dump(data, open(out, "w"), indent=1)
    print({k: v for k, v in data.items() if k != "days"}, f"{len(data['days'])} days")


if __name__ == "__main__":
    main(sys.argv[1:])
