"""A task that merges by itself: its switch, and the look that merges its PR once CI is through.

What merges is the PR of the task's own branch, while that is still at the commit the task ended on. The worker's report has no
say in it: worker.py takes the branch of such a task from its worktree, and its PR from GitHub. A worker can switch its worktree
to the branch of somebody else, so only a branch that autopilot made for the task counts.

The switch is a line in the ledger, {"type": "auto_merge", "task", "on", "of"}, and not a field of the task file, which a worker could
write. `of` says which text it was switched on for, so a changed task has it off. Only the page switches it on. The claim of a run
that finds it on has `auto_merge`, and so has its result.
"""
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import github
import history
import merging
import store
import together

TYPES = ("build", "custom")  # a review works on the PR of somebody else, and merging research or a spec approves it
SOON = timedelta(minutes=5)  # since the run ended, so that CI had time to begin


# The switch

def sign(queued, kind, text, sources, stack):
    return hashlib.sha1(json.dumps([str(queued), kind, text, sources, stack]).encode()).hexdigest()[:12]


def of_file(data):
    """The `of` of what is in a task file."""
    return sign(data.get("queued", ""), data.get("type", ""), data.get("task", ""), data.get("sources", []), data.get("stack", False))


def may(task):
    """Whether this task can have the switch, from its file or from load_tasks(). Not a group, or one that may start from an open PR."""
    return "group" not in task and task.get("type") in TYPES and not task.get("stack")


def can_switch(task):
    """Whether the page has the switch on this task, from mark(). One that has begun only has the button that turns it off."""
    return may(task) and not (task.get("in_group") or task.get("paused") or task.get("round"))


def lines():
    """{task: the latest line about its switch}"""
    return {e["task"]: e for e in store.events("auto_merge")}


def is_on(task, said=None):
    """Whether this task, as load_tasks() gives it, has the switch on. `said` is lines(), if that was read already."""
    line = (lines() if said is None else said).get(task["id"])
    return bool(line and line["on"] and "instruction" in task and may(task)
                and line["of"] == sign(task["queued"], task["type"], task["instruction"], task["sources"], task["stack"]))


def mark(tasks):
    """Notes on each of these whether its switch is on. One in a group keeps its line, but the group has no switch. One that
    is paused, or that changes were sent to, goes on as it began."""
    said, last = lines(), history.last_results()
    for t in tasks:
        began = t.get("paused") or t.get("round") and last[t["id"]]
        t["auto_merge"] = stays(began, said) if began else not t.get("in_group") and is_on(t, said)
    return tasks


def stays(event, said):
    """Whether this claim or result has the switch, and nobody turned it off since."""
    return bool(event.get("auto_merge") and said.get(event["task"], {}).get("on"))


def turn(name, data, on):
    """Switches it on or off for a task with this in its file. Call it before that is written: a run that starts in between
    then finds it off."""
    on, line, now = on and may(data), lines().get(name), of_file(data)
    if on and not (line and line["on"] and line["of"] == now) or not on and line and line["on"]:
        store.append({"type": "auto_merge", "task": name, "on": on, "of": now})


def turn_off(name):
    """For a task that runs, is paused or is finished. Off counts whatever its file says, also for a run that began with it on."""
    said, result = lines(), history.last_results().get(name)
    begun = next((c for c in history.left_behind() if c["task"] == name), None) or history.paused().get(name)
    if not any(e and stays(e, said) for e in (begun, result)):
        raise store.Refused("that task doesn't merge by itself")
    if not begun and is_over(result):
        raise store.Refused("its PR is merged or closed already")
    store.append({"type": "auto_merge", "task": name, "on": False, "of": ""})


# What it waits for

def is_over(result):
    """Whether its PR is known to be merged, or was seen closed. Then GitHub isn't asked again."""
    return result["pr"] in github.known() or github.seen().get(result["pr"], {}).get("state") in ("merged", "closed")


def has_it(result):
    """Whether this result has a PR that should merge by itself."""
    return bool(result and result["status"] == "done" and result.get("pr")) and stays(result, lines()) and not is_over(result)


def is_new(result):
    return datetime.now(timezone.utc) - datetime.fromisoformat(result["at"]) < SOON


def needs_you(config, result, pr):
    """Why this waits for the owner, or None. `pr` is from merging.about(), which also says if it goes into another branch."""
    if result["task"] in history.follow_ups():
        return "You sent something to its session after it was done."
    if not pr["can"]:
        return None
    if result["branch"] not in {c["branch"] for c in store.events("claim") if c["task"] == result["task"]}:
        return "It ended on another branch than the one autopilot made for it."
    found = github.find_pr(Path(config["root"]) / result["repo"], result["branch"])  # none from a fork
    if not found:
        return "No PR of this task\u2019s own branch was found on GitHub."
    if found.lower() != result["pr"].lower():
        return "This is not the PR of this task\u2019s own branch."
    if not result.get("head") or pr["head"] != result["head"]:
        return "The PR is not at the commit that the task ended on."
    if together.in_owners_stack(Path(config["root"]) / result["repo"], pr):
        return "You made a stack with it on GitHub."
    return None


def holds(config, result, pr):
    """What keeps it from being merged now: "failed" for a check, "ci" while that isn't through, "now" for needs_you() or what
    `pr`, from merging.about(), says, or None."""
    if needs_you(config, result, pr):
        return "now"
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
    return pr | ({"auto": "now", "why": why} if why else {"auto": holds(config, result, pr) or "ci"})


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
    if holds(config, result, pr):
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
