"""A task that merges by itself: its switch, and the look that merges its PR once CI is through.

What merges is the PR of the task's own branch, while that is still at the commit the task ended on. The worker's report has no
say in it: worker.py takes the branch of such a task from its worktree, and its PR from GitHub. A worker can switch its worktree
to the branch of somebody else, so only a branch that autopilot made for the task counts.

The switch is a line in the ledger, {"type": "auto_merge", "task", "on", "of"}, and not a field of the task file, which a worker could
write. `of` says which text it was switched on for, so a changed task has it off. Each claim and result says in `sig` which text it
ran. One switched on for a task that had begun also names the "session" of that run. Only the page switches it on.
"""
import hashlib
import json
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import github
import history
import merging
import stacking
import store
import taskfile
import together

TYPES = ("build", "custom")  # a review works on the PR of somebody else, and merging research or a spec approves it
SOON = timedelta(minutes=5)  # since the run ended, so that CI had time to begin


# The switch

def sign(queued, kind, text, sources, stack):
    return hashlib.sha1(json.dumps([str(queued), kind, text, sources, stack]).encode()).hexdigest()[:12]


def of_file(data):
    """The `of` of what is in a task file."""
    return sign(data.get("queued", ""), data.get("type", ""), data.get("task", ""), data.get("sources", []), data.get("stack", False))


def of_task(task):
    """The same of a task as load_tasks() gives it."""
    return sign(task["queued"], task["type"], task["instruction"], task["sources"], task["stack"])


def may(task):
    """Whether this task can have the switch, from its file or from load_tasks(). Not a group."""
    return "group" not in task and task.get("type") in TYPES


def may_run(event):
    """The same from a claim or a result. One that makes changes you sent waits for you in any case."""
    return not any(event.get(k) for k in ("group", "of", "round")) and event.get("task_type") in TYPES


def can_switch(task):
    """Whether the page has the switch on this task in the queue, from load_tasks()."""
    return may(task) and not (task.get("in_group") or task.get("round"))


def lines():
    """{task: the latest line about its switch}"""
    return {e["task"]: e for e in store.events("auto_merge")}


def is_on(task, said=None):
    """Whether this task, as load_tasks() gives it, has the switch on. `said` is lines(), if that was read already."""
    line = (lines() if said is None else said).get(task["id"])
    return bool(line and line["on"] and "instruction" in task and may(task) and line["of"] == of_task(task))


def of_run(event, said=None):
    """Whether the run with this claim or result has the switch, whenever that was switched on."""
    line = (lines() if said is None else said).get(event["task"], {})
    same = any(event.get(theirs) and line.get(ours) == event[theirs] for ours, theirs in (("of", "sig"), ("session", "session")))
    return bool(line.get("on") and (same or event.get("auto_merge")))  # `auto_merge` is on runs from an earlier version


def mark(tasks):
    """Notes on each of these whether its switch is on. One in a group keeps its line, but the group has no switch."""
    said, last = lines(), history.last_results()
    for t in tasks:
        began = t.get("paused") or t.get("round") and last[t["id"]]
        t["auto_merge"] = of_run(began, said) if began else not t.get("in_group") and is_on(t, said)
    return tasks


def turn(name, data, on):
    """Switches it on or off for a task with this in its file. Call it before that is written: a run that starts in between
    then finds it off."""
    on, line, now = on and may(data), lines().get(name), of_file(data)
    if on and not (line and line["on"] and line["of"] == now) or not on and line and line["on"]:
        store.append({"type": "auto_merge", "task": name, "on": on, "of": now})


def switch(name, on):
    """What the button on the page does, in whatever state the task is: until its PR is merged or closed."""
    task = next((t for t in taskfile.load_tasks(store.load_config()) if t["id"] == name), None)
    begun = next((c for c in history.left_behind() if c["task"] == name), None) or history.paused().get(name)
    no = store.Refused("this task can\u2019t merge by itself")
    if task and task.get("in_group"):
        raise no
    file = store.QUEUE / f"{name}.toml"
    if not begun and file.is_file():
        data = tomllib.loads(file.read_text())
        if on and not may(data):
            raise no
        return turn(name, data, on)
    event = begun or history.last_results().get(name)
    if not event or on and not may_run(event):
        raise no
    if not begun and event.get("pr") and is_over(event):
        raise store.Refused("its PR is merged or closed already")
    if on:
        store.append({"type": "auto_merge", "task": name, "on": True, "of": event.get("sig", ""), "session": event["session"]})
    elif lines().get(name, {}).get("on"):
        store.append({"type": "auto_merge", "task": name, "on": False, "of": ""})
    else:
        raise store.Refused("that task doesn't merge by itself")


def turn_off(name):
    switch(name, False)


# What it waits for

def is_over(result):
    """Whether its PR is known to be merged, or was seen closed. Then GitHub isn't asked again."""
    return result["pr"] in github.known() or github.seen().get(result["pr"], {}).get("state") in ("merged", "closed")


def has_it(result):
    """Whether this result has a PR that should merge by itself."""
    return bool(result and result["status"] == "done" and result.get("pr")) and of_run(result) and not is_over(result)


def updated(result):
    """(the commit its PR is at by what autopilot knows, when that got there). Autopilot itself brings a stacked PR up to date."""
    head, at = result.get("head"), result["at"]
    for e in store.events("stack"):
        if e["session"] == result["session"] and head and e.get("from") == head:
            head, at = e["head"], e["at"]
    return head, at


def is_new(result):
    return datetime.now(timezone.utc) - datetime.fromisoformat(updated(result)[1]) < SOON


def needs_you(config, result, pr):
    """Why this waits for the owner, or None. `pr` is from merging.about(), which also says if it goes into another branch."""
    if result["task"] in history.follow_ups():
        return "You sent something to its session after it was done."
    if not pr["can"]:
        return None
    repo = Path(config["root"]) / result["repo"]
    if result["branch"] not in {c["branch"] for c in store.events("claim") if c["task"] == result["task"]}:
        return "It ended on another branch than the one autopilot made for it."
    found = github.find_pr(repo, result["branch"])  # none from a fork
    if not found:
        return "No PR of this task\u2019s own branch was found on GitHub."
    if found.lower() != result["pr"].lower():
        return "This is not the PR of this task\u2019s own branch."
    if not result.get("head") or pr["head"] != updated(result)[0]:
        return "The PR is not at the commit that the task ended on."
    if base := stacking.built_on(result):  # also one that a worker pointed at main too early
        below = stacking.under(repo, base)
        if not (below and below[2]):
            return "The PR it is built on isn\u2019t in main yet."
        # GitHub may point it at main before it has what changed below. Merging it then could bring back what was taken out there.
        if not stacking.within(repo, below[1]["commit"], pr["head"]):
            return "It doesn\u2019t have what was merged below it yet. Autopilot brings that in."
    if together.in_owners_stack(repo, pr):
        return "You made a stack with it on GitHub."
    return None


def holds(config, result, pr):
    """What keeps it from being merged now: "failed" for a check, "ci" while that isn't through, "now" for needs_you() or what
    `pr`, from merging.about(), says, or None."""
    return "now" if needs_you(config, result, pr) else waits(result, pr)


def waits(result, pr):
    """The same without needs_you(), which asks GitHub more."""
    if pr.get("checks") == "failed":
        return "failed"
    if pr.get("checks") == "running":
        return "ci"
    return "now" if not pr["can"] else "ci" if is_new(result) else None


def is_off():
    """Whether nothing happens by itself now."""
    return store.controls()["held"] or bool(history.stopped_itself())


def about(config, task):
    """What the page shows of this task's PR: what together.answer() says, and in `auto` what one with the switch waits for. That is
    "ci" too when the next look merges it. `why` is there if it waits for the owner."""
    pr, result = together.answer(config, task), history.last_results().get(task)
    if not has_it(result):
        return pr
    why = needs_you(config, result, pr)
    return pr | ({"auto": "now", "why": why} if why else {"auto": waits(result, pr) or "ci"})


# The look that merges

def look(config, tell):
    """Merges each PR that has the switch and waits for nothing. `watch` calls it, and `tell` shows the owner a notification."""
    for task, result in history.last_results().items():
        if is_off():
            return
        try:
            one(config, task, result, tell)
        except Exception as err:  # it is tried again later, and must not keep tasks from starting
            print(f"{task} was not merged by itself: {err if isinstance(err, store.Refused) else repr(err)}", file=sys.stderr, flush=True)


def one(config, task, result, tell):
    if not has_it(result) or is_new(result):
        return
    pr = merging.about(config, task)
    if waits(result, pr) or needs_you(config, result, pr):
        return

    def against(now):
        """Why not after all, just before the merge. `now` is what merging.about() says then."""
        latest = history.last_results()[task]
        if is_off():
            return "Autopilot was switched off."
        if not has_it(latest):
            return "Its switch was turned off, or it ran again."
        return "It has to wait again." if holds(config, latest, now) else None
    left = together.merge(config, task, pr["head"], False, against=against)["left"]
    tell(f"{task} was merged by itself", f"But main was not pulled: {left}" if left else (result.get("report") or {}).get("built") or "")
