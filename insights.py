"""Turns Buffer metrics into a short report for the content prompt."""
from datetime import datetime
from zoneinfo import ZoneInfo

WEIGHTS = {"saved": 4, "saves": 4, "shares": 4, "follows": 5, "comments": 3, "clicks": 3,
           "reactions": 1, "likes": 1, "reach": 0.02, "views": 0.01}


def score(post):
    return round(sum(WEIGHTS.get(m["type"].lower(), 0) * (m["value"] or 0)
                     for m in post.get("metrics") or []), 2)


def report(sent, timezone):
    measured = sorted((p for p in sent if score(p) > 0), key=score, reverse=True)
    print(f"Insights: {len(sent)} sent posts, {len(measured)} with metrics")
    if not measured:
        return ""

    def line(p):
        when = ""
        if p.get("dueAt"):
            t = datetime.fromisoformat(p["dueAt"].replace("Z", "+00:00")).astimezone(ZoneInfo(timezone))
            when = t.strftime("%a %H:%M")
        stats = ", ".join(f"{m['type']}={m['value']}" for m in p["metrics"] or [] if m["value"])
        first = (p.get("text") or "").strip().split("\n")[0][:100]
        return f"- score {score(p)} | {when} | {stats} | {first}"

    out = ["BEST (learn the angle and hook, do not copy):", *map(line, measured[:5])]
    if len(measured) >= 8:
        out += ["WEAKEST (avoid these patterns):", *map(line, measured[-3:])]
    return "\n".join(out)
