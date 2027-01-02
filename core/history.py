"""What the ledger says: how each run, task and follow-up went, what runs now, and whether autopilot stopped itself."""
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import shell
import store

BAD = ("failed", "runaway", "limited")  # a few of these in a row, and autopilot stops itself
FREE = ("limited", "stopped", "paused")  # results that say nothing about the task, so they are no attempt


class Run(NamedTuple):
    """One time that a worker ran. A session that was paused, or that was sent changes, has one for each time it went on."""
    claim: dict
    result: dict | None = None
    changes: dict | None = None  # what the owner sent, if it is a follow-up
    resumed: bool = False  # whether it went on with a task or a follow-up that had begun before. Not if the owner had a failed one go on
    went_on: str | None = None  # when its session went on after it


def runs():
    """All of them, the first one first. A result belongs to the latest claim of its session before it."""
    found, latest, sent, begun = [], {}, {}, set()
    for e in store.events():
        if e["type"] == "changes":
            sent[e["session"], e["round"]] = e
        elif e["type"] == "claim":
            session, part = e["session"], (e["session"], e.get("round"))
            way = part if e.get("round") else (*part, e.get("version"))  # a task that goes on after it failed is a new version, in the same session
            if session in latest:
                found[latest[session]] = found[latest[session]]._replace(went_on=e["at"])
            latest[session] = len(found)
            found.append(Run(e, changes=sent.get(part), resumed=way in begun))
            begun.add(way)
        elif e["type"] == "result" and e["session"] in latest:
            found[latest[e["session"]]] = found[latest[e["session"]]]._replace(result=e)
    return found


def adopted():
    """{task: its claim} for each of the owner's own sessions that is a task now: adopted, and neither over nor put away."""
    found = {}
    for e in store.events(adopted=True):
        if e.get("origin") == "adopted" and e["type"] == "claim":
            found[e["task"]] = e
        elif e.get("origin") == "adopted" and e["type"] == "result":
            found.pop(e["task"], None)
    return found


def last_end(task):
    """The latest result that says how this task went, for a fresh session. One that only found its session gone says nothing of it."""
    last = last_results().get(task)
    if last and last.get("lost"):
        return next((r for r in reversed(store.events("result")) if r["task"] == task and not r.get("round") and r["status"] not in FREE), last)
    return last


def last_results():
    """{task: its latest result}. A follow-up without a report says nothing about the task, so it is passed over. One with
    a report leaves the task as done as it was, and its decisions come after the earlier ones, which keep their numbers."""
    found, wanted = {}, {}
    for e in store.events():
        if e["type"] == "changes":
            wanted[e["session"], e["round"]] = e
        elif e["type"] == "result":
            if e.get("round"):
                before = found.get(e["task"])
                if not before or not e.get("report"):
                    continue
                e = whole(before, e, wanted.get((e["session"], e["round"]), {"changes": []}))
            found[e["task"]] = e
            if e.get("group") and not e.get("round"):  # one line holds them all, so a crash can't leave half of them
                for name, section in ((e.get("report") or {}).get("tasks") or {}).items():
                    if name in e["group"] and not section.get("back"):
                        found[name] = of_group(e, name, section)
    return found


def of_group(e, name, section):
    """The result that a task has from a run of its group: its own status and section, with the run's session, branch
    and PR. Nothing of a blocked one is in those."""
    blocked, report = section["status"] == "blocked", e["report"]
    own = {k: section.get(k) or [] for k in ("changes", "decisions", "left", "commits", "phases")} | {"file": section.get("file") or ""}
    found = {k: e.get(k) for k in ("type", "repo", "session", "model", "effort", "models", "at", "branch", "pr", "head", "base")} | {
        "task": name, "of": e["task"], "version": e["group"][name], "status": section["status"], "error": None,
        "report": own | {"status": section["status"], "built": section.get("built") or "", "question": section.get("question") or {},
                         "checks": report.get("checks") or [], "split": report.get("split"), "noticed": []}}
    found["task_type"] = e.get("types", {}).get(name, "")
    if made := e.get("ready_mades", {}).get(name):
        found["ready_made"] = made
    if e.get("only_report") and not blocked:
        found["only_report"] = True
    if blocked:
        found |= {"branch": section.get("branch") or "", "pr": None, "head": None, "base": None}
    return found


def whole(before, e, sent):
    """The result of a follow-up, with all decisions of its session. A changed one says how it is now and how it was, and one
    that wasn't changed what was `tried`. `came` counts them, or the conflicts if it was sent to solve those."""
    wanted = {c["decision"]: c["want"] for c in sent["changes"]}
    said, decided = {a["decision"]: a for a in e["report"].get("asked") or []}, []
    for n, d in enumerate((before.get("report") or {}).get("decisions") or [], 1):
        d = {k: v for k, v in d.items() if k != "new"}
        if n in wanted:
            a = said.get(n, {})
            if a.get("done"):
                d = {k: v for k, v in d.items() if k != "tried"} | {
                    "what": a.get("now") or wanted[n], "why": "You asked for this.", "was": d["what"], "other_way": f"Put it back as it was: {d['what']}"}
            else:
                d["tried"] = {"want": wanted[n], "why": a.get("why") or "It didn\u2019t say what became of this.", "at": e["at"]}
        decided.append(d)
    # What an earlier one left to the owner still waits for them, unless this one was sent to solve it.
    left = {} if sent.get("conflict") else {"conflicts": [c for c in (before.get("report") or {}).get("conflicts") or [] if c["yours"]]}
    new = [d | {"new": True} for d in e["report"].get("decisions") or []]
    changed = sum(bool(said.get(n, {}).get("done")) for n in wanted)
    kept = {k: before[k] for k in ("misfit", "only_report", "sig", "auto_merge", "ready_made") if k in before}  # said of the task, when it finished
    grouped = {k: before[k] for k in ("group", "types", "ready_mades") if k in before}
    sections = {"tasks": before["report"]["tasks"]} if "tasks" in (before.get("report") or {}) else {}
    # What it made stays what it is, unless this one names another file or other phases.
    made = {k: e["report"].get(k) or (before.get("report") or {}).get(k) for k in ("file", "phases")}
    made = {k: v for k, v in made.items() if v}
    return e | kept | grouped | {"first": before.get("first") or before.get("at"), "status": before["status"], "report": e["report"] | made | sections | left | {"decisions": decided + new},
                "came": {"changed": changed, "not": len(wanted) - changed, "new": len(new)} | (
                    {"conflicts": conflicts(e["report"])} if sent.get("conflict") else {})}


def conflicts(report):
    """How many conflicts a follow-up solved, and how many it left to the owner."""
    yours = [bool(c["yours"]) for c in report.get("conflicts") or []]
    return {"solved": yours.count(False), "yours": yours.count(True)}


def follow_ups():
    """{task: the changes that were last sent to its session}. With `over`, how that ended: "made", "failed", "back" if the owner
    took them back, or None. `began` is when its first run did, and `last` its latest result. If they were taken back before they
    began, what is known of an earlier try that failed still holds."""
    found = {}
    for e in store.events():
        f = found.get(e.get("task"))
        if e["type"] == "changes":
            found[e["task"]] = e | {"over": None, "began": None, "last": None, "before": f if f and f["over"] == "failed" else None}
        elif f and f["over"] != "back" and (e.get("round"), e.get("session")) == (f["round"], f["session"]):
            if e["type"] == "changes_back":
                f["over"] = "back"
                if not f["began"] and f["before"]:
                    found[e["task"]] = f["before"]
            elif e["type"] == "claim":
                f["began"] = f["began"] or e["at"]
            elif e["type"] == "result":
                twice = e.get("orphan") and (f["last"] or {}).get("orphan")
                f |= {"last": e, "over": "made" if e.get("report") else "failed" if twice or e["status"] in ("failed", "runaway") else None}
    return found


def over(result):
    """Whether its task, or the follow-up it is of, is over with this result, which is in the ledger already."""
    return bool(follow_ups()[result["task"]]["over"]) if result.get("round") else result["status"] == "done"


def sent():
    """The follow-ups that wait, run or are paused."""
    return {task: f for task, f in follow_ups().items() if not f["over"]}


def retries(task):
    """How often the owner gave it a fresh start."""
    return sum(e["task"] == task for e in store.events("retry"))


def retried():
    """{task: the last time the owner tried it again}. With `session` that is to go on, and `words` is what they said. `version` is the
    task's since then."""
    return {e["task"]: e for e in store.events("retry")}


def began(session, version):
    """When this version of the task began, if its session is from an earlier one, which failed. None if it didn't go on like that."""
    claims = [e for e in store.events("claim") if e["session"] == session]
    mine = [e["at"] for e in claims if e.get("version") == version]
    return datetime.fromisoformat(mine[0]).timestamp() if mine and len(mine) < len(claims) else None


def paused():
    """{task: its result} for each task whose latest run was paused, whatever became of its file, in the order they paused:
    several may in the same second. So is a paused one that hit a usage limit as it went on: only such a limit has
    `seconds`. The pause of a follow-up is gone once its changes were taken back."""
    latest, now = {r.claim["task"]: r.result for r in runs()}, sent()
    held = {task: r for task, r in latest.items() if r and (r["status"] == "paused" or r["status"] == "limited" and "seconds" in r)
            and (not r.get("round") or task in now and now[task]["round"] == r["round"])}
    return {r["task"]: r for r in store.events("result") if held.get(r["task"]) == r}


def first_paused(tasks):
    """These paused tasks as they go on: the one that paused first at the front."""
    order = list(paused())
    return sorted(tasks, key=lambda t: order.index(t["id"]) if t["id"] in order else len(order))


def lately():
    """The results since `on` or the owner's last `go-on`. None while it isn't switched on."""
    found = None
    for e in store.events():
        if e["type"] == "on" or e["type"] == "go_on" and found is not None:
            found = []
        elif e["type"] == "off":
            found = None
        elif e["type"] == "result" and found is not None:
            found.append(e)
    return found


def line_by_line(log=None):
    """After each line of the ledger: (what in_a_row() says then, whether it is switched on)."""
    found, begun, counted, on = [], {}, 0, False
    for n, e in enumerate(store.events() if log is None else log):
        if e["type"] in ("on", "off"):
            on = e["type"] == "on"
        if e["type"] == "on" or e["type"] == "go_on" and on:
            found = []
        elif e["type"] == "claim":
            begun[e["session"]] = n
        elif e["type"] == "result" and e["status"] not in ("stopped", "paused"):
            if found and found[-1][0]["status"] in BAD and begun.get(e["session"], n) < counted:
                found[-1].append(e)
            else:
                found.append([e])
                counted = n
        yield found, on


def at_the_end():
    """The same after the last line."""
    return [([], False), *line_by_line()][-1]


def in_a_row():
    """What ended since `on` or the owner's last `go-on`, as lists: a result, and after a failure or a limit also those of
    runs that had begun before it. They ran beside it, so they say nothing new. Nothing is beside one that ended well.
    Which was first goes by the ledger's order: its times are whole seconds. A stopped or paused run says nothing either way."""
    return at_the_end()[0]


def too_many(found, on):
    """Why it stops itself after these, or None."""
    ends = [together[0]["status"] for together in found[-3:]] if on else []
    if len(ends) > 1 and {*ends[-2:]} <= {"failed", "runaway"}:
        return "two tasks in a row failed" if "runaway" not in ends[-2:] else "two tasks in a row failed or used too much too fast"
    if ends == ["limited"] * 3:
        return "three tasks in a row hit a usage limit"
    return None


def stopped_itself():
    """Why nothing starts until the owner says `go-on`, or None."""
    return too_many(*at_the_end())


def stops(log):
    """{the place in this ledger of each result after which it stopped itself: why}, and whether the last of them still holds."""
    found, why = {}, None
    for n, now in enumerate(line_by_line(log)):
        before, why = why, too_many(*now)
        if why and not before:
            found[n] = why
    return found, bool(why)


def running(config):
    """The claims of all workers still at it, the longest-running first."""
    return [c for c in unfinished(config) if alive(c) is not False]


def unfinished(config):
    """The same, and those whose script is gone but whose worker nobody has stopped yet: it may still commit and push."""
    stale = datetime.now(timezone.utc) - timedelta(hours=config["limits"]["stale_claim_hours"])

    # An old one is taken as over, unless its script still runs: the time a worker gets stands still while the Mac sleeps.
    return [c for c in left_behind() if datetime.fromisoformat(c["at"]) > stale or (at_work(c) if (known := alive(c)) is None else known)]


def running_task(config, task):
    """The claim of this task if it runs now, or None."""
    return next((c for c in running(config) if c["task"] == task), None)


def is_busy(config, task):
    """Whether a worker is, or may still be, at this task."""
    return any(c["task"] == task for c in unfinished(config))


def branches(task):
    """The branches its sessions worked on, the latest first."""
    named = {r["session"]: r["branch"] for r in store.events("result")}
    return list(dict.fromkeys(named.get(c["session"], c["branch"]) for c in reversed(store.events("claim")) if c["task"] == task))


def alive(claim):
    """Whether the script that made this claim still runs. None for one from before each run had its own lock."""
    if "lock" not in claim:
        return None
    try:
        return store.held(store.RUNS / claim["lock"])
    except FileNotFoundError:  # somebody removed it, which says nothing about the script
        return at_work(claim)


def at_work(claim):
    """The same by its process. The number alone may be another program's by now."""
    return "pid" in claim and "autopilot" in shell.run("ps", "-ww", "-o", "command=", "-p", str(claim["pid"]))[1]


def left_behind():
    """Claims with no result. Only a task's latest claim counts: a result for an older one would hide what came after it."""
    all = runs()
    latest = {r.claim["task"]: n for n, r in enumerate(all)}
    return [r.claim for n, r in enumerate(all) if not r.result and latest[r.claim["task"]] == n]


def stack_merges():
    """{id: what is known of each merge that autopilot began through a stack on GitHub}. together.py writes their lines."""
    found = {}
    for e in store.events("stack_merge"):
        found[e["id"]] = {"began": e["at"]} | found.get(e["id"], {}) | e
    return found


def being_merged():
    """{the link of a PR, in small letters: the merge it is in}, for those that GitHub may be merging now. Nobody else touches them."""
    return {p["pr"].lower(): m for m in stack_merges().values() if m.get("asked") and not m.get("over") for p in m["prs"]}


def crashed():
    """Those whose script is gone, so that nobody writes their result. Of one without a lock of its own this holds only for
    who has the ledger's, if only shared: its script would have that for itself alone."""
    gone = [c for c in left_behind() if not alive(c)]
    return [c for c in left_behind() if c in gone] if gone else []  # again: one may have ended in between


def go_on():
    """Has it start tasks again after it stopped itself."""
    store.append({"type": "go_on"})
