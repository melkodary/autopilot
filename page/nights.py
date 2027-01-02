"""The nights: what ran on each day, how it ended and what it cost."""
from collections import Counter
from datetime import datetime, timedelta, timezone

import abilities
import auto_merge
import decisions
import follow_up
import history
import say
import store
from common import PARTS, basics, group_sections, led, ms, name, sections, title, when
from spent import spent
import session

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
KEPT = 14  # how many of them the page keeps


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def day(run_id):
    """What a run is listed under: what autopilot ran on a day, and what the owner started by hand, go together."""
    return run_id.removesuffix(store.BY_HAND)


def day_label(day_id):
    try:
        d = datetime.strptime(day_id, "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b}"
    except ValueError:
        return day_id


def days():
    """Those that the page keeps, the latest first."""
    return sorted({day(c["run"]) for c in store.events("claim")} | {e["run"] for e in store.events("end")} | set(own_ends()), reverse=True)[:KEPT]


def nights():
    config, latest = store.load_config(), history.last_results()
    ends = {e["run"]: e for e in store.events("end")}  # the old nightly runs left a closing note
    runs, saved, now = history.runs(), store.spent(), {c["session"] for c in history.running(config)}
    switched, theirs = auto_merge.lines(), own_sessions(config)
    out = []
    for day_id in days():
        tasks, last = [], {}  # a task that was paused and went on has a row for each part, and counts once
        for run in (run for run in runs if day(run.claim["run"]) == day_id):
            c, r, follows = run.claim, run.result, run.changes
            if r:
                # When a worker was found left behind says nothing about when it stopped.
                status, to = r["status"], when(c) + timedelta(minutes=10) if r.get("orphan") else when(r)
            elif c["session"] in now:
                status, to = "running", datetime.now(timezone.utc)
            else:
                status, to = "failed", when(c) + timedelta(minutes=10)
            if follows and r and r.get("report"):  # its report is about the PR, and its task was done before
                status = "done"
            grouped = list(c["group"]) if "group" in c and not follows else []
            each = {}  # of a group: how each task ended, without one that went back in line
            for member in grouped:
                section = ((r or {}).get("report") or {}).get("tasks", {}).get(member)
                if not section or not section.get("back"):
                    each[member] = section["status"] if section else status
                else:  # also what an earlier, paused part of the run said of it
                    last.pop((c["session"], c.get("round"), c.get("version"), member), None)
            for member, ended in (each or {"": status}).items():
                last[c["session"], c.get("round"), c.get("version"), member] = ended  # one that went on after it ended has another version
            r, newest = r or {}, latest.get(c["task"])
            # Of the run that reported last, the decisions have those from before it too.
            shown = newest if r and newest and (r["session"], r.get("round"), r.get("version")) == (newest["session"], newest.get("round"), newest.get("version")) and r.get("report") else None
            report = sections(shown or r)
            error = f"Paused, because {r['error']}." if status == "paused" else r.get("error") or ""
            problem = say.upper(error) or ("Still working." if status == "running" else "It stopped without leaving a result.")
            part = spent(saved.get((c["session"], c["at"])), c["session"], when(c), run.went_on and datetime.fromisoformat(run.went_on))
            if grouped and part["cost"]:
                part["cost"] += f" for {len(grouped)} tasks"
            tasks.append({
                "task": c["task"], **basics(c["task"], c["repo"], follows, title(c)), "type": c.get("task_type", ""), "auto_merge": auto_merge.of_run(c, switched), "from": ms(when(c)), "to": ms(to),
                **({"tasks_of": grouped, "each": {m: say.label(each[m]) if m in each else "" for m in grouped},
                    "sections": group_sections(c, shown or r)} if grouped else {}),
                "round": c.get("round"), "changed": told_of(follows, r) if follows else "",
                "status": say.label(status), "built": report["built"] or problem, "split": report["split"],
                "resumed": run.resumed,
                "reported": bool(r.get("report")), "pr": r.get("pr"), "by_hand": c["run"].endswith(store.BY_HAND),
                "lead": led(r) if r.get("model") else "",
                "models": ", ".join(r.get("models") or []),
                "branch": r.get("branch") or c["branch"], **session.about(config, c, status == "running"),
                "cards": (of := decisions.cards_of(shown) if shown else None), "forgotten": bool(of) and not follow_up.remembered(of),
                # Its `changes` are what it reported, not how many were sent. Each task of a group has its own.
                **{k: report[k] for k in (*PARTS, "question")}, **({"changes": []} if grouped else {}),
                **part})
        end, counts = ends.get(day_id), Counter((bool(follow), s) for (_, follow, *_), s in last.items())
        parts = [f"{number(n)} {('follow-up ' if n == 1 else 'follow-ups ') * follow}{say.headline(s)}"
                 for (follow, s), n in sorted(counts.items(), key=lambda i: (i[0][0], list(say.STATUSES).index(i[0][1])))]
        said = ", ".join(parts) or "nothing ran"
        own = sum(not follow for _, follow, *_ in last)
        kinds = [f"{number(n)} {what if n == 1 else what + 's'}" for n, what in ((own, "task"), (len(last) - own, "follow-up")) if n]
        ran = f"{say.upper(' and '.join(kinds))} ran. " if tasks else ""
        closing = end["why"] if end else ""
        out.append({"id": day_id, "label": day_label(day_id), "headline": say.upper(said),
                    "summary": ran + closing, "tasks": tasks, "adopted": theirs.get(day_id, [])})
    return out


ENDS = {"merged": "Merged", "closed": "Closed without a merge", "gone": "Gone", "put away": "Put away"}


def own_ends():
    """{day: how the owner's own sessions ended that they had adopted and that were over on it}. One that was put away without a PR leaves no
    trace, and of one that was adopted again on the same day only the last end counts."""
    found = {}
    for e in store.events("result", adopted=True):
        if e.get("origin") == "adopted":
            found.setdefault(f"{when(e).astimezone():%Y-%m-%d}", {})[e["session"]] = e
    left = {day_id: [e for e in ended.values() if e["why"] != "put away" or e.get("prs")] for day_id, ended in found.items()}
    return {day_id: ended for day_id, ended in left.items() if ended}


def own_sessions(config):
    """The same, as the page shows them."""
    def shown(e):
        can = abilities.of(config, e)["history"]
        return {"task": e["task"], "name": name(e["task"], e["repo"]), "repo": e["repo"], "how": ENDS[e["why"]], "at": ms(when(e)), "cost": e.get("cost"), "agents": e.get("agents"),
                "prs": e.get("prs") or [], "lost": can.why if can.can == abilities.LOST else ""}
    return {day_id: [shown(e) for e in ended] for day_id, ended in own_ends().items()}


def told_of(follows, r):
    """How many of the changes this run was sent it made, or what became of the conflicts."""
    if not r.get("report"):
        return ""
    if follows.get("conflict"):
        return say.conflicts(history.conflicts(r["report"]))
    made = sum(bool(a["done"]) for a in r["report"].get("asked") or [] if a["decision"] in {c["decision"] for c in follows["changes"]})
    return f"{made} made, {len(follows['changes']) - made} not made"
