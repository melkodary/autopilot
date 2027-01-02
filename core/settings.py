"""What the owner can change on the page. It is kept in local/config.json, where it can be edited by hand too.

A setting is one entry in SETTINGS: the page draws it, and `change` checks it, from what is said there.
"""
import copy

NUMBER, TICK, CHOICE = "number", "tick", "choice"
START, STOP, WHILE, NEW = "When a task may start", "When a running task stops", "While a task runs", "New tasks"


def number(group, key, default, low, high, unit, label, note="", whole=True):
    return {"group": group, "kind": NUMBER, "at": ("limits", key), "default": default, "low": low, "high": high,
            "unit": unit, "label": label, "note": note, "whole": whole}


def tick(group, key, default, label, note, when):
    """`when` is from when on a change counts: "next start", "new tasks", "next task" or "now". The page shows it."""
    return {"group": group, "kind": TICK, "at": ("features", key), "default": default, "label": label, "note": note, "when": when}


def choice(key, default, label):
    return {"group": NEW, "kind": CHOICE, "at": ("orchestrator", key), "default": default, "label": label, "note": ""}


SETTINGS = (
    tick(START, "wait_until_away", True, "Wait until I’m away", "Without this, tasks also start while you work.", "next start"),
    tick(START, "stack_by_default", False, "Start before the earlier task is merged",
         "For a task that runs after another in the same repo. You can still choose for each task.", "new tasks"),
    tick(START, "follow_plan", True, "Follow my Claude plan’s limits",
         "Switch this off if you pay per use or go through a gateway. Then only the dollar limit stops a task that uses too much.", "next start"),
    number(START, "owner_away_minutes", 30, 5, 480, "minutes", "I’m away after", "Without using Claude Code on this Mac."),
    number(START, "stop_at_5_hour_percent", 70, 5, 100, "%", "Start below, 5-hour limit"),
    number(START, "stop_at_weekly_percent", 80, 5, 100, "%", "Start below, weekly limit"),
    number(START, "unreviewed_per_repo", 2, 1, 20, "results", "Waiting for my review, per repo", "With this many, that repo’s next tasks wait."),
    number(STOP, "pause_at_5_hour_percent", 85, 5, 100, "%", "Pause at, 5-hour limit"),
    number(STOP, "pause_at_weekly_percent", 90, 5, 100, "%", "Pause at, weekly limit"),
    number(STOP, "worker_hours", 4, 0.5, 24, "hours", "Longest a task may work", whole=False),
    number(STOP, "stop_at_dollars_per_10_minutes", 20, 5, 500, "$ in 10 min", "Stop any session that uses",
           "At API prices. Your own sessions too, if their hook is on.", whole=False),
    tick(WHILE, "pause_when_back", True, "Pause when I’m back and usage is running out",
         "Only a task that autopilot started, and only if the 5-hour limit would run out before it resets.", "next task"),
    tick(WHILE, "notes", True, "Notes to a running task",
         "The field “Tell it” on a running task. Off, a running task can only be paused or stopped.", "now"),
    tick(WHILE, "cost_so_far", True, "Show what it cost so far", "Beside a running task, at API prices.", "now"),
    tick(WHILE, "measure", True, "Measure CPU and memory", "Of the worker and everything it starts, every 10 seconds.", "next task"),
    choice("model", "opus", "Model"),
    choice("effort", "high", "Effort"))
# The mark for pausing may not be under the one for starting, or a task would start and pause in turns.
PAIRS = (("stop_at_5_hour_percent", "pause_at_5_hour_percent", "5-hour"), ("stop_at_weekly_percent", "pause_at_weekly_percent", "weekly"))


def key(setting):
    return ".".join(setting["at"])


def fill(config):
    """Gives what config.json leaves out its default."""
    for s in SETTINGS:
        part, name = s["at"]
        config.setdefault(part, {}).setdefault(name, s["default"])
    return config


def problem(setting, value, options):
    """Why the setting can't have this value, or None."""
    kind, label = setting["kind"], setting["label"]
    if kind == TICK:
        return None if isinstance(value, bool) else f"{label}: it is on or off"
    if kind == CHOICE:
        return None if value in options else f"{label}: there is no {value!r}"
    low, high = setting["low"], setting["high"]
    if type(value) not in (int, float) or not low <= value <= high or setting["whole"] and value != int(value):
        return f"{label}: give a {'whole ' if setting['whole'] else ''}number from {low:g} to {high:g}"
    return None


def change(config, changes, options):
    """Puts the changes, {"limits.worker_hours": 3}, into the config, and leaves the rest as it is.
    Only what is changed is checked. Returns why it was refused, or None."""
    known = {key(s): s for s in SETTINGS}
    for k, value in changes.items():
        if k not in known:
            return f"There is no setting {k}"
        if wrong := problem(known[k], value, options.get(known[k]["at"][1], ())):
            return wrong
        part, name = known[k]["at"]
        config.setdefault(part, {})[name] = int(value) if known[k].get("whole") else value
    limits = fill(copy.deepcopy(config))["limits"]
    for start, pause, name in PAIRS:
        if {f"limits.{start}", f"limits.{pause}"} & changes.keys() and limits[pause] < limits[start]:
            return f"The {name} limit: tasks would pause at {limits[pause]:g}% but start up to {limits[start]:g}%. Pause at the same mark or a higher one"
    return None
