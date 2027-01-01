"""What the page shows: the nights, the queue and the settings, worked out from the ledger, the queue and GitHub."""
import hashlib
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import always
import decisions
import follow_up
import github
import groups
import look
import say
import settings
import stacking
import store
import taskfile
import tasks
from say import title as name
from spent import spent
from usage import usage

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
RECENT = 5
PARTS = ("changes", "checks", "decisions", "left", "noticed")


def title(event):
    """What a claim or result is called. A run of a group is named after its tasks."""
    return say.group_title(event["group"], event["repo"]) if "group" in event else name(event["task"], event["repo"])


def follow_up_name(task, repo, sent):
    n = len(sent["changes"])
    last = store.last_results().get(task, {})
    return f"{title(last) if 'group' in last else name(task, repo)}: {n} change{'s' * (n != 1)}"


def led(by):
    return f"{by['model'].capitalize()}, {by['effort']} effort"


def number(n):
    return NUMBERS[n] if n < len(NUMBERS) else str(n)


def when(event):
    return datetime.fromisoformat(event["at"])


def ms(moment):
    return int(moment.timestamp() * 1000)


def day(run_id):
    """What a run is listed under: what autopilot ran on a day, and what the owner started by hand, go together."""
    return run_id.removesuffix(store.BY_HAND)


def day_label(day_id):
    try:
        d = datetime.strptime(day_id, "%Y-%m-%d")
        return f"{d:%a} {d.day} {d:%b}"
    except ValueError:
        return day_id


def sections(result):
    """What the worker reported. In older reports the checks and what is left are one text each, and
    `split` is None: they were not asked for it."""
    report = {"built": "", "split": None, "changes": [], "checks": [], "decisions": [], "left": [], "noticed": [],
              "question": {"ask": "", "why": "", "recommend": ""}, "file": "", "phases": []} | (result.get("report") or {})
    if isinstance(report["checks"], str):
        report["checks"] = [{"what": part, "result": "", "note": ""} for part in report["checks"].split("\n\n") if part.strip()]
    if isinstance(report["left"], str):
        report["left"] = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", report["left"].strip()) if s]
    return report


def nights():
    config, latest = store.load_config(), store.last_results()
    claims, ends = store.events("claim"), {e["run"]: e for e in store.events("end")}  # the old nightly runs left a closing note
    runs, now = store.runs(), {c["session"] for c in store.running(config)}
    sent = {(e["session"], e["round"]): e for e in store.events("changes")}
    out = []
    for day_id in sorted({day(c["run"]) for c in claims} | set(ends), reverse=True)[:14]:
        tasks, last = [], {}  # a task that was paused and went on has a row for each part, and counts once
        for c, r in (pair for pair in runs if day(pair[0]["run"]) == day_id):
            if r:
                # When a worker was found left behind says nothing about when it stopped.
                status, to = r["status"], when(c) + timedelta(minutes=10) if r.get("orphan") else when(r)
            elif c["session"] in now:
                status, to = "running", datetime.now(timezone.utc)
            else:
                status, to = "failed", when(c) + timedelta(minutes=10)
            follows = sent.get((c["session"], c.get("round")))
            if follows and r and r.get("report"):  # its report is about the PR, and its task was done before
                status = "done"
            grouped = list(c["group"]) if "group" in c and not follows else []
            each = {}  # of a group: how each task ended, without one that went back in line
            for member in grouped:
                section = ((r or {}).get("report") or {}).get("tasks", {}).get(member)
                if not section or not section.get("back"):
                    each[member] = section["status"] if section else status
                else:  # also what an earlier, paused part of the run said of it
                    last.pop((c["session"], c.get("round"), member), None)
            for member, ended in (each or {"": status}).items():
                last[c["session"], c.get("round"), member] = ended
            r, newest = r or {}, latest.get(c["task"])
            # Of the run that reported last, the decisions have those from before it too.
            shown = newest if r and newest and (r["session"], r.get("round")) == (newest["session"], newest.get("round")) and r.get("report") else None
            report = sections(shown or r)
            went_on = next((when(o) for o in claims if o["session"] == c["session"] and when(o) > when(c)), None)
            error = f"Paused, because {r['error']}." if status == "paused" else r.get("error") or ""
            problem = say.upper(error) or ("Still working." if status == "running" else "It stopped without leaving a result.")
            part = spent(c["session"], when(c), went_on)
            if grouped and part["cost"]:
                part["cost"] += f" for {len(grouped)} tasks"
            tasks.append({
                "task": c["task"], "name": follow_up_name(c["task"], c["repo"], follows) if follows else title(c), "repo": c["repo"], "type": c.get("task_type", ""), "from": ms(when(c)), "to": ms(to),
                **({"tasks_of": grouped, "each": {m: say.label(each[m]) if m in each else "" for m in grouped},
                    "sections": group_sections(c, shown or r)} if grouped else {}),
                "round": c.get("round"), "changed": told_of(follows, r) if follows else "",
                "status": say.label(status), "built": report["built"] or problem, "split": report["split"],
                "resumed": any((o["session"], o.get("round")) == (c["session"], c.get("round")) and when(o) < when(c) for o in claims),
                "reported": bool(r.get("report")), "pr": r.get("pr"), "by_hand": c["run"].endswith(store.BY_HAND),
                "lead": led(r) if r.get("model") else "",
                "models": ", ".join(r.get("models") or []),
                "branch": r.get("branch") or c["branch"],
                "cards": decisions.cards_of(shown) if shown else None,
                **{k: report[k] for k in (*PARTS, "question")}, **({"changes": []} if grouped else {}),  # each task has its own
                **part})
        end, counts = ends.get(day_id), Counter((bool(follow), s) for (_, follow, _), s in last.items())
        parts = [f"{number(n)} {('follow-up ' if n == 1 else 'follow-ups ') * follow}{say.headline(s)}"
                 for (follow, s), n in sorted(counts.items(), key=lambda i: (i[0][0], list(say.STATUSES).index(i[0][1])))]
        said = ", ".join(parts) or "nothing ran"
        own = sum(not follow for _, follow, _ in last)
        kinds = [f"{number(n)} {what if n == 1 else what + 's'}" for n, what in ((own, "task"), (len(last) - own, "follow-up")) if n]
        ran = f"{say.upper(' and '.join(kinds))} ran. " if tasks else ""
        closing = end["why"] if end else ""
        out.append({"id": day_id, "label": day_label(day_id), "headline": say.upper(said),
                    "summary": ran + closing, "tasks": tasks})
    return out


def group_sections(event, result):
    """A section for each task of a group's run, as the page shows it. `event` is its claim or result."""
    found = (result.get("report") or {}).get("tasks") or {}
    return [{"id": task, "name": name(task, event["repo"]), "type": event.get("types", {}).get(task, ""), "word": "Back in line" if s.get("back") else say.label(s["status"]),
             # Nothing of a blocked one is in the PR, whatever the worker listed.
             "built": s.get("built") or "", "changes": [] if s["status"] == "blocked" else s.get("changes") or [],
             "commits": [] if s["status"] == "blocked" else s.get("commits") or [],
             "ask": "" if s.get("back") else (s.get("question") or {}).get("ask") or "", "branch": s.get("branch") or "",
             "unmarked": bool(s.get("unmarked"))}
            for task in event.get("group", {}) if (s := found.get(task))]


def told_of(follows, r):
    """How many of the changes this run was sent it made."""
    if not r.get("report"):
        return ""
    made = sum(bool(a["done"]) for a in r["report"].get("asked") or [] if a["decision"] in {c["decision"] for c in follows["changes"]})
    return f"{made} made, {len(follows['changes']) - made} not made"


def outcome(root, refs, result):
    """merged | open | closed, for a finished result."""
    repo = result["repo"]
    if (not result.get("pr") or result.get("base")) and repo not in refs:
        try:
            refs[repo] = github.main_ref(root / repo)
        except (RuntimeError, OSError):
            return "open"  # can't tell now, so keep showing it
    return github.review_state(root / repo, refs.get(repo), result)


def stacked(repo, result):
    """What the owner should know about the PR this one was built on, or nothing."""
    if not result.get("base") or result["pr"] == result["base"]["pr"]:
        return ""
    pr, where, said = github.pr_view(repo, result["pr"]), github.ground(repo, result["base"]), stacking.latest(result)
    if not pr or not where:
        return f"Built on {name(result['base']['task'], result['repo'])}. Nobody has looked at it on GitHub yet, so check that one before you merge."
    now, below = where
    title = name(now["task"], result["repo"])
    if pr["state"] == "merged":
        state = (github.ground(repo, result) or (now, {"state": "open"}))[1]
        return {"merged": "It is merged.", "open": f"It was merged into {title}, and gets to main with that one."}.get(
            state["state"], "It was merged into a branch that doesn't get to main any more, so it is not on main. Open a new PR from its branch. To give it up, remove its worktree and its branch on this Mac.")
    if below["state"] in ("closed", "stranded"):
        text = f"Built on {title}, " + ("which you closed without merging" if below["state"] == "closed" else "which never got to main") + ", so its changes are in here too."
        return text + (" Point it at main on GitHub before you merge it, or it won't get there." if pr["into"] in stacking.chain(result["base"]) else "")
    target = "main" if below["state"] == "merged" else below["branch"]
    text = f"Built on {title}, " + ("which is merged." if target == "main" else "so merge that one first.")
    if pr["into"] != target and pr["into"] in stacking.chain(result["base"]):
        text = f"Don't merge it yet: it still goes into the branch of a PR that is merged already. Autopilot points it at {'main' if target == 'main' else title} within minutes, unless it is off."
    how = said and said["how"]
    if how == "conflict":
        text += " It conflicts with what changed there since. Queue a task that links this PR to solve it."
    elif how == "failed":
        text += f" Autopilot could not update it: {said['onto']}."
    elif how == "updated" and when(said) >= when(result):  # a follow-up reports on what it found
        text += " Autopilot has merged what changed there into it since, so the reported checks are from before that."
    return text


def where(repo, result):
    """Where the work is, if the PR doesn't say it all."""
    return stacked(repo, result) if result.get("pr") else f"On the branch {result['branch']}." if result.get("branch") else ""


def cards(config, queued):
    """What needs the owner, what was merged or closed lately, what became of each finished task: {task: merged, open or closed},
    and the finished ones whose changes were sent: {task: its card}."""
    root, states, refs, needs, recent = Path(config["root"]), {t["id"]: t["state"] for t in queued}, {}, [], []
    became, sent, follow_ups = {}, {}, store.follow_ups()
    states_of = {t["id"]: t for t in queued}
    left = {e["session"] for e in store.events("leave")}  # the reports the owner has read and put away
    stuck = {t["id"]: {"task": t["id"], "task_type": t.get("type", ""), "repo": t["repo"], "status": "failed", "error": "It stopped without leaving a result."}
             | ({"group": {m["id"]: "" for m in t["members"]}} if "members" in t else {})
             for t in queued if t["state"].kind in look.STUCK}
    for r in (stuck | store.last_results()).values():
        report = sections(r)
        told = {"reported": bool(r.get("report")), **{k: report[k] for k in PARTS}, "branch": r.get("branch"), "type": r.get("task_type", ""),
                "only_report": bool(r.get("only_report"))}
        if "group" in r:
            told |= {"group": True, "sections": group_sections(r, r), "changes": []}  # each task has its own
        called_it = title(r)
        only_report = r.get("only_report") and r["status"] == "done"  # nothing to merge, and no need to ask anyone
        ended = r["status"] == "done" and ("merged" if only_report else outcome(root, refs, r))
        if ended and r.get("of"):  # it is in its group's row
            became[r["task"]] = ended
            continue
        if ended:
            became[r["task"]] = ended
            told["cards"] = decisions.cards_of(r)
            follows = follow_ups.get(r["task"])
            if follows and follows["over"] in (None, "failed"):
                told["sent"] = about_sent(follows)
            if r.get("came"):
                told["came"] = {"text": say.came(r["came"]), "at": ms(when(r))}
            if follows and not follows["over"]:
                t = states_of.get(r["task"], {})
                sent[r["task"]] = {"id": r["task"], "name": called_it, "repo": r["repo"], "pr": r.get("pr"), "built": report["built"], **told,
                                   "hindered": hindered(t.get("hindered"), t["state"].text) if t.get("hindered") else None}
                continue
        unread = only_report and r["session"] not in left
        if ended in ("merged", "closed") and not unread:
            left_work = r.get("pr") or r.get("branch")
            recent.append({"id": r["task"], "built": report["built"], "name": called_it, "repo": r["repo"], "pr": r.get("pr"), "at": ms(when(r)), **told,
                           "how": "done" if only_report else "merged" if ended == "merged" else "closed without a merge" if left_work else "done"})
        elif ended or r["task"] in stuck:
            card = {"task": r["task"], "repo": r["repo"], "name": called_it, "title": called_it, "pr": r.get("pr"), **told}
            if unread:
                needs.append(card | {"kind": "To read", "text": report["built"]})
                continue
            needs.append(card | need(look.Kind.DONE if ended else states[r["task"]].kind, r, report, root / r["repo"]))
            if told.get("cards"):
                needs[-1] |= can_go_on(root / r["repo"], r)
    # Merged or put away on this page: it may have finished long before.
    later = {e["task"]: ms(when(e)) for e in store.events() if e["type"] in ("merge", "leave")}
    recent = sorted(reversed(recent), key=lambda r: -max(r["at"], later.get(r["id"], 0)))  # of two in the same second, the later one first
    kinds = ("Too fast", "Question", "Review", "To read", "Partly done", "Failed")
    needs.sort(key=lambda n: kinds.index(n["kind"]))
    return needs, recent[:RECENT], became, sent


def about_sent(follows):
    """What the page says of changes that were sent: what they are, and how the last run ended."""
    last = follows["last"] or {}
    return {"n": len(follows["changes"]), "changes": {str(c["decision"]): c["want"] for c in follows["changes"]}, "failed": follows["over"] == "failed",
            "error": say.upper(last.get("error") or ""), "at": ms(when(last)) if last else None}


def hindered(kind, text):
    return {"kind": kind, "text": say.upper(text)}


def can_go_on(repo, result):
    """Whether the changes can go to the session of this open result: why not, or what reading it again costs."""
    try:
        why = follow_up.hindrance(repo, result)
    except OSError:  # its repo is gone
        why = None
    if not why and not (store.FINISHED / f"{result['task']}.toml").exists():
        why = "file", "its task file isn't with the finished ones any more"
    return {"hindered": hindered(*why) if why else None, "reading": follow_up.reading(result["session"])}


def need(kind, r, report, repo):
    """What the card of a finished or stuck task says."""
    if kind == look.Kind.DONE:
        return {"kind": "Review", "text": report["built"], "hint": where(repo, r), "misfit": r.get("misfit", "")}
    if kind == look.Kind.BLOCKED:
        q = report["question"]
        return {"kind": "Question", "text": q["why"], "recommend": q["recommend"], "pr": None, "stuck": True,
                "hint": "Add your answer to the task and it runs again."} | ({"title": q["ask"]} if q["ask"] else {})
    if kind == look.Kind.PARTIAL:
        return {"kind": "Partly done", "text": report["built"], "stuck": True, "hint": where(repo, r)}
    if kind == look.Kind.RUNAWAY:
        return {"kind": "Too fast", "text": f"Autopilot stopped it, because {r['error']}. Nothing starts it again until you try again.",
                "hint": where(repo, r), "stuck": True}
    if kind == look.Kind.ORPHANED:
        return {"kind": "Failed", "text": "Autopilot was stopped twice while it ran, so it may be what stops it. Nothing starts it again until you try again.",
                "stuck": True}
    return {"kind": "Failed", "text": f"It failed and has no attempts left. The last error: {r['error']}", "stuck": True}


def queue():
    """The queue as autopilot knows it. It never asks GitHub: check() does, when a task is opened."""
    with github.reading(shown=True):
        return read_queue()


def saved_queue():
    """The same without git, so at once. The page shows it until queue() is there."""
    with github.reading(shown=True, saved=True):
        return read_queue()


def check(id):
    """Asks GitHub about this task: its PR, those it builds on and those it waits for. What it says is kept, and the queue
    goes by that. Returns whether all of it could be read."""
    config, results = store.load_config(), store.last_results()
    root, task = Path(config["root"]), next((t for t in taskfile.load_tasks(config) if t["id"] == id and not t["problem"]), None)
    found = [results[i] for i in [id, *(task.get("after", []) if task else [])] if i in results]  # a group that changes were sent to has none
    # Main tells whether the files a task needs are there, and whether work without a PR of its own is.
    mains = {root / r["repo"] for r in found if not r.get("pr") or r.get("base")} | ({root / task["repo"]} if task else set())
    read = True
    with github.reading():
        github.ask_ahead(mains, [(root / r["repo"], r) for r in found])
        refs = {}
        for repo in mains:
            try:
                refs[repo] = github.main_ref(repo)
            except (RuntimeError, OSError):
                read = False
        for r in found:
            if r["status"] == "done" and not r.get("pr") and root / r["repo"] in refs:
                github.review_state(root / r["repo"], refs[root / r["repo"]], r)  # finds its PR, if it has one after all
            below = r
            while below:
                read = bool(not below.get("pr") or github.pr_view(root / r["repo"], below["pr"])) and read
                below = below.get("base")
    answers["/queue"].forget()
    return {"read": read}


def read_queue():
    config = store.load_config()
    queued, now = look.look(config), store.running(config)
    at_it = {c["task"] for c in now} | {t["id"] for t in queued if t["state"].kind == look.Kind.RUNNING}  # one may have started or ended in between
    needs, recent, became, sent = cards(config, queued)
    ready, paused = [t for t in queued if t["state"].kind == look.Kind.READY and t["id"] not in at_it], [t for t in queued if t.get("paused") and t["id"] not in at_it]
    paused = store.first_paused(paused)
    tonight = tasks.plan(ready, store.events("claim"), f"{datetime.now():%Y-%m-%d}")
    waiting = [t for t in queued if t not in tonight and t not in paused and t["state"].kind not in (*look.STUCK, look.Kind.GROUPED)
               and t["id"] not in at_it]

    def why(t):
        text = t["state"].text
        for id in t.get("after", []):
            text = text.replace(f"waits for {id}", f"waits for {called(config, id)}")
        return say.upper(text)

    last = store.last_results()

    def called_task(t):
        if "members" in t:
            return say.group_title([m["id"] for m in t["members"]], t["repo"] or "")
        done = last.get(t["id"], {})  # a group that is done has no tasks in the queue any more
        return title(done) if "group" in done else name(t["id"], t["repo"] or "")

    def of_group(t):
        """What the page shows of a group's tasks, and what to know before it runs."""
        if "members" not in t:
            return {}
        return {"group": [{"id": m["id"], "name": name(m["id"], t["repo"] or ""), "type": m.get("type", ""), **about(config, m)} for m in t["members"]],
                "warnings": [] if t["problem"] else groups.warnings(t, lambda id: called(config, id))}

    def item(t, note=""):
        follows = t.get("round")
        return {"id": t["id"], "repo": t["repo"], "name": follow_up_name(t["id"], t["repo"], follows) if follows else called_task(t), **of_group(t),
                "changes": len(follows["changes"]) if follows else 0, "note": note, "type": t.get("type", ""), **about(config, t),
                "ready": t["state"].kind == look.Kind.READY, "able": bool(t.get("able"))}

    def doing(claim):
        t = next((t for t in queued if t["id"] == claim["task"]), None)
        asked = store.asked(claim["session"]).exists()
        follows = t and t.get("round")
        called_it = called_task(t) if t else title(claim)
        # The file's type, or the claim's if the file is gone.
        return {"id": claim["task"], "repo": claim["repo"], "type": t.get("type", "") if t else claim.get("task_type", ""),
                **(about(config, t) if t else {}), **(of_group(t) if t else {}), "from": ms(when(claim)),
                "name": follow_up_name(claim["task"], claim["repo"], follows) if follows else called_it,
                "of": called_it, "changes": len(follows["changes"]) if follows else 0,
                "pausing": (store.PAUSES / claim["session"]).exists() or asked, "asked": asked}

    # Where a task that is done as part of a group is shown.
    inside = {task: r["of"] for task, r in store.last_results().items() if r.get("of") and r["status"] == "done"}
    return {"form": form(config, queued, needs), "inside": inside | {t["id"]: t["in_group"] for t in queued if t.get("in_group")},
            "edit": editable(config, [t for t in queued if t not in paused and not t.get("round") and t["id"] not in at_it
                                      and "group" not in t and not t.get("in_group")]),
            "needs": needs, "runs": [doing(c) for c in now],
            "running": doing(now[0]) if now else None,  # only for a tab from before several could run, which knows no list
            "paused": [item(t, why(t)) | {"by_owner": bool(t["paused"].get("by_owner")), "waits": not tasks.can_start(t)} for t in paused],
            "recent": recent, "became": became, "sent": sent, "fable_next": any(groups.uses_fable(t) for t in tonight),
            "tonight": [item(t, "You sent these. They go before new tasks" if t.get("round") else "") for t in tonight],
            "waiting": [item(t, why(t)) for t in waiting]}


def marks():
    """{session: {number: what the owner thinks of that decision}}. A change that is in a new task is marked "task",
    and says which one that is and whether it is done. One that a follow-up was sent is "changed" or "not" after it."""
    config, results, ended = store.load_config(), store.last_results(), decisions.outcomes()

    def shown(session, n, kept):
        d = {k: v for k, v in kept[n].items() if k != "round"} | {"mark": decisions.mark_of(session, n, kept, ended)}
        if d["mark"] != "task":
            return d
        done = d["task"] in results and results[d["task"]]["status"] == "done"
        return d | {"task": {"id": d["task"], "name": called(config, d["task"]), "done": done}}
    kept = {f.stem: decisions.read(f.stem) for f in decisions.FOLDER.glob("*.json")}
    return {session: {n: shown(session, n, all) for n in all} for session, all in kept.items()}


def called(config, id):
    """The name of a task that another one waits for, which may be long gone."""
    return name(id, next((r["name"] for r in config["repos"] if id.startswith(f"{r['name']}-")), ""))


def about(config, t):
    """What the page shows of a task as it was written."""
    return {"type": t["type"], "led": led(t), "task": t["instruction"], "sources": t["sources"],
            "after": [called(config, id) for id in t["after"]], "stack": t["stack"]} if not t["problem"] else {}


def form(config, queued, needs):
    """What can be chosen for a new task."""
    # What it can wait for: one still in the queue, or one waiting for its merge.
    earlier = {t["id"]: t["repo"] for t in queued if not t["problem"] and "group" not in t} | {n["task"]: n["repo"] for n in needs if not n.get("group")}
    # The tasks of a group can be waited for, not the group.
    earlier |= {s["id"]: n["repo"] for n in needs for s in n.get("sections", []) if s["word"] in (say.label("done"), say.label("partial"))}
    return {"repos": [r["name"] for r in config["repos"]], "efforts": taskfile.EFFORTS, "chosen": config["orchestrator"],
            "models": taskfile.models(config), "stack": config["features"]["stack_by_default"],
            "earlier": [{"id": i, "name": f"{name(i, repo)}, in {repo}", "repo": repo} for i, repo in earlier.items()]}


def editable(config, queued):
    """{task: what the form shows of it}"""
    repos = {r["name"] for r in config["repos"]}
    return {t["id"]: {"name": name(t["id"], t["repo"]), "type": t["type"], "task": t["instruction"], "sources": "\n".join(t["sources"]),
                      "after": "\n".join(t["after"]), "model": t["model"], "effort": t["effort"], "stamp": stamp(t["text"]),
                      "repo": t["repo"], "stack": t["stack"]}
            for t in queued if t["repo"] in repos}


def stamp(text):
    return hashlib.sha1(text.encode()).hexdigest()


def choices(config):
    return {"model": taskfile.models(config), "effort": taskfile.EFFORTS}


def all_settings():
    config = store.load_config()
    options = choices(config)
    return [{**s, "key": settings.key(s), "value": config[s["at"][0]][s["at"][1]], "options": options.get(s["at"][1])} for s in settings.SETTINGS]


class Cached:
    """Keeps a slow answer for a while. One request works it out, the others wait for it."""

    def __init__(self, make, seconds, changes=lambda: None):
        """What `changes` gives is another one once the answer is out of date before its time."""
        self.make, self.seconds, self.changes, self.made_for = make, seconds, changes, None
        self.at, self.began, self.forgotten, self.lock = 0, 0, 0, threading.Lock()

    def get(self):
        asked = time.monotonic()
        with self.lock:
            # One that was begun after this was asked for is new enough. So those that wait don't each work it out again.
            now = self.changes()
            if self.began <= self.forgotten or self.began <= asked and (time.time() - self.at > self.seconds or now != self.made_for):
                began = time.monotonic()
                self.answer, self.at = self.make(), time.time()
                self.began, self.made_for = began, now
            return self.answer

    def forget(self):
        """Doesn't wait for one that is being worked out now: that one counts as forgotten too."""
        self.forgotten = time.monotonic()


def last_event():
    return store.LEDGER.stat().st_mtime_ns if store.LEDGER.exists() else 0


answers = {"/nights": Cached(nights, 0), "/queue": Cached(queue, 15, last_event), "/queue-saved": Cached(saved_queue, 0), "/usage": Cached(usage, 180),
           "/program": Cached(always.program, 0), "/decisions": Cached(marks, 0), "/settings": Cached(all_settings, 0)}
