"""Runs one task: starts its Claude session, watches over it, and writes down how it ended."""
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import auto_merge
import costs
import decisions
import fits
import follow_up
import github
import groups
import history
import kinds
import pausing
import sampling
import say
import shell
import stacking
import store
import taskfile
import tasks
import together
import usage

GRACE = 10  # seconds a worker gets to clean up before it is killed
WAIT = 60 * 60  # seconds Claude Code waits for agents in the background once a worker has nothing else to do. By itself it stops them after 10 minutes
IN_TURN = 120  # seconds to wait while another task is being started
LOOK = min(2, float(os.environ.get("AUTOPILOT_TICK", 2)))  # seconds between looks at whether a worker should pause
USAGE_LIMIT = re.compile(r"\b(usage|session|weekly|5-hour|rate)[ _]limit|hit your [\w\s-]*limit", re.I)


def text(what):
    return {"type": "string", "description": what}


def fields(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def listed(what, items):
    return {"type": "array", "description": what, "items": items}


# What a worker hands back. The page is made from this. Claude Code refuses
# a report that doesn't fit, so its sections are always there. Lengths are only asked for: a worker that
# kept breaking a hard limit would end with no report at all.
REPORT = fields(
    status={"enum": ["done", "partial", "blocked"]},
    branch=text("the branch the work is on"),
    pr=text("the full URL of the PR the work is on, new or existing, or empty"),
    built=text("what the PR gives the owner, in one or two sentences: what someone can now do, or what a document says"),
    changes=listed("what is different now, most important first, at most six", text("one change, in one short sentence")),
    checks=listed("every check that ran or should have, one each", fields(
        what=text("the check, in a few words, such as: Unit tests"),
        result={"enum": ["passed", "failed", "not run"]},
        note=text("what the result alone doesn't say, in one or two sentences: what failed, or why it was not run. Else empty"))),
    decisions=listed("every choice the task, its sources or the guide did not settle, riskiest first", fields(
        what=text("what you decided, in one short sentence"),
        why=text("the reason, in one sentence"),
        other_way=text("the best other choice, as an instruction that can be carried out as it stands, such as: List them oldest first"),
        size={"enum": ["small", "medium", "large"], "description": "how much work it is to change if the owner disagrees"},
        if_you_disagree=text("what that change touches, in one sentence"))),
    asked=listed("only when the owner sent you changes to your decisions, else empty: one entry for each of them", fields(
        decision={"type": "integer", "description": "the number of the decision, as it was given to you"},
        done={"type": "boolean", "description": "whether you made the change"},
        now=text("how it is decided now, in one short sentence like the first one. Empty if you didn't make it"),
        why=text("why you didn't make the change, in one or two sentences. Else empty"))),
    file=text("the path, from the repo's root, of the research or spec file that this task made. Else empty"),
    phases=listed("always none: a spec is one task", text("one phase")),
    split=text("how you split the work and why, in one to three sentences: what you did yourself, what agents did, "
               "and the reason for each. Say so if it changed on the way"),
    left=listed("what the owner has to do, and any part of the task you skipped, one step each", text("one step, in one sentence")),
    noticed=listed("problems you found and did not fix, outside this task", text("one problem, in one sentence")),
    question=fields(ask=text("only when blocked, else empty: the question, in one sentence"),
                    why=text("what is unclear and why a wrong guess would waste the task"),
                    recommend=text("your recommendation and its reason")))


# And of a run that solves conflicts.
SOLVED = fields(**REPORT["properties"], conflicts=listed("each conflict, one each. Empty if git found none", fields(
    where=text("what it is about, in a few words, such as: The order of the list"),
    how=text("what each side wanted, and how both are kept now, in one or two sentences. For one that the owner has to decide: what each side "
             "wants and what you recommend"),
    yours={"type": "boolean", "description": "true if the two sides want opposite things, so that the owner has to decide. Then nothing is merged"})))


def report_of(names):
    """What the worker of a group hands back: what is for the whole run, and a section for each task, by name."""
    of = REPORT["properties"]
    section = fields(status=of["status"], built=of["built"], changes=of["changes"],
                     commits=listed("the commits of this task, each by its full hash", text("one hash")),
                     file=of["file"], phases=of["phases"], decisions=of["decisions"], left=of["left"], question=of["question"],
                     branch=text("only for work that was left out of the PR but kept: the branch it is on. Else empty"))
    return fields(branch=of["branch"], pr=of["pr"], checks=of["checks"], split=of["split"], noticed=of["noticed"],
                  tasks=fields(**dict.fromkeys(names, section)))


def tidy_up(config):
    """Stops workers whose script is gone, and writes down that they stopped. Others may go on. Returns their claims."""
    if not history.crashed() or not (start := store.take_lock(0, store.START)):
        return []
    with start:
        ledger = store.take_lock(0, shared=True)
        if not ledger:  # a script from before several could run at once
            return []
        with ledger:
            return tidy(config)


def tidy(config):
    """The same, for who has both locks already."""
    gone = history.crashed()
    for claim in gone:
        stop_session(claim["session"])
        # The owner wanted it paused, so it must not start again by itself.
        asked = store.asked(claim["session"]), store.stop_now(claim["session"])
        pause = any(file.exists() for file in asked) and "model" in claim
        for file in (store.PAUSES / claim["session"], *asked, *([] if pause else [store.note(claim["session"])])):
            file.unlink(missing_ok=True)
        cwd = Path(config["root"]) / claim["repo"]
        branch = github.own_branch(cwd, claim["branch"])
        result = {"type": "result", **{k: claim[k] for k in ("task", "task_type", "repo", "version", "session", "base", "round", "group", "types", "ready_made", "ready_mades", "sig", "auto_merge") if k in claim},
                **({"status": "paused", "error": store.BY_OWNER, "by_owner": True, "cut": True, "seconds": claim["seconds"]} if pause
                   else {"status": "stopped", "orphan": True, "error": "autopilot itself was stopped while it ran"}), "branch": branch, "pr": None,
                "head": shell.git(cwd, "rev-parse", "--verify", "--quiet", branch)[1] or None if cwd.is_dir() else None,
                "model": claim["model"] if pause else None, "effort": claim["effort"] if pause else None, "models": [], "report": None}
        store.append(result)
        if history.over(result):  # a follow-up that was cut off twice, which waits for the owner
            decisions.put_away(claim["task"])
    store.sweep({c.get("lock") for c in history.left_behind()})
    if gone:
        costs.save()
    return gone


def stop_session(session):
    """Ends the worker with this session id, if it still runs, and what it started."""
    # Its name follows the id, which tells it from the owner looking into the same session.
    worker = re.compile(rf"--(session-id|resume) {re.escape(session)} --name autopilot: ")

    def workers():
        rows = (line.split(None, 2) for line in shell.run("ps", "-axww", "-o", "pid=,pgid=,command=")[1].splitlines())
        # A worker leads its own group. Anything else that only mentions the id is left alone.
        return [int(r[1]) for r in rows if len(r) == 3 and r[0] == r[1] and worker.search(r[2])]

    started = [group for worker in workers() for group in groups_under(worker)]
    for sig in (signal.SIGTERM, signal.SIGKILL):
        kill_groups(workers(), sig)
        end = time.monotonic() + GRACE
        while workers() and time.monotonic() < end:
            time.sleep(0.1)
    kill_groups(started, signal.SIGKILL)


def groups_under(pid):
    """The process groups of what this process started. A worker's shells each have one of their own."""
    rows = [[int(n) for n in line.split()] for line in shell.run("ps", "-ax", "-o", "pid=,ppid=,pgid=")[1].splitlines()]
    found, groups = {pid}, set()
    while more := [(child, group) for child, parent, group in rows if parent in found and child not in found]:
        found |= {child for child, _ in more}
        groups |= {group for _, group in more}
    return groups


def kill_groups(groups, sig):
    for group in groups:
        try:
            os.killpg(group, sig)
        except (ProcessLookupError, PermissionError):  # gone, which macOS also says as "not permitted"
            pass


def keep_awake():
    """Keeps the Mac awake until this script ends, if it is on power."""
    try:
        subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:  # not a Mac
        pass


def worker_settings(session="none"):
    """The settings as text, with the real places of the guard, and of this session's pause file and the owner's note to it."""
    places = {"AUTOPILOT": str(store.ROOT), "PAUSE": str(store.PAUSES / session), "NOTE": str(store.note(session))}
    return re.sub("AUTOPILOT|PAUSE|NOTE", lambda m: places[m[0]], (store.ROOT / "agents" / "worker-settings.json").read_text())


def stop(worker):
    """End the worker and what it started: ask first, then kill. Returns what it printed."""
    started, out = groups_under(worker.pid), None
    for sig in (signal.SIGTERM, signal.SIGKILL):
        kill_groups([worker.pid], sig)
        try:
            out = worker.communicate(timeout=GRACE)[0]
            break
        except subprocess.TimeoutExpired:
            pass
    kill_groups(started, signal.SIGKILL)
    if out is None:  # something it started held its output open until now
        try:
            out = worker.communicate(timeout=1)[0]
        except subprocess.TimeoutExpired:
            pass
    return out or ""


def has_report(out):
    """Whether this is the answer of a worker that came to its end by itself."""
    try:
        data = json.loads(out)
        return bool(data.get("structured_output")) and not data.get("is_error")
    except (ValueError, AttributeError):
        return False


class Paused(str):
    """Why a worker was paused."""


class Cut(str):
    """Why a worker was ended at once."""


class Runaway(str):
    """Why a worker was stopped for good: it used the plan too fast."""


def launch(kind, hours, pause, sampler):
    """Run the worker to its end, or until it pauses, and measure it. Returns (its report or None, the models used, what
    went wrong or None). What went wrong is a Paused, a Cut, a Runaway or a Lost, if it was that."""
    task = kind.task
    task["session_cost"] = 0  # as long as Claude isn't started
    if why := kind.get_ready():
        return None, [], why
    # Changes that were sent to a finished session are reported on the whole PR, whatever was in it.
    form = SOLVED if kind.conflict else report_of([m["id"] for m in task["group"]]) if task["group"] and not kind.round else REPORT
    cmd = [*shell.claude(), "--json-schema", json.dumps(form),
           "--model", task["model"], "--effort", task["effort"],
           "--resume" if kind.resumes else "--session-id", kind.session, "--name", f"autopilot: {task['id']}",
           *([] if kind.resumes else ["--worktree", kind.tree.name]),  # a resumed session goes back to its own
           "--permission-mode", "auto", "--permission-prompts", "none",
           "--settings", worker_settings(kind.session), "--strict-mcp-config",
           # Claude Code takes up the hooks of whatever is checked out, and runs them.
           *(["--setting-sources", "user"] if kind.foreign else [])]
    try:
        p = subprocess.Popen(cmd, cwd=kind.repo, text=True, start_new_session=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=shell.clean_env() | {"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": str(WAIT * 1000)})
    except OSError as err:  # a failure, not a stop: trying again and again would not help
        return None, [], f"the worker can't start: {err}"
    del task["session_cost"]
    sampler.begin(p.pid)
    said, end = kind.message(), time.monotonic() + hours * 3600 - kind.seconds
    try:
        while True:
            try:
                out, err = p.communicate(said, timeout=max(0, min(LOOK, end - time.monotonic())))
                break
            except subprocess.TimeoutExpired:
                said = None  # it has that already
            if time.monotonic() >= end:
                stop(p)
                return None, [], f"stopped after {hours} hours"
            if pause.now.exists():  # before the two below, which can take most of a minute
                out, err = stop(p), ""
                if has_report(out):  # it was just done
                    break
                return None, [], Cut(store.BY_OWNER)
            if why := pause.brake.look():
                stop(p)
                return None, [], Runaway(why)
            pause.look()
            sampler.look()
    except BaseException:
        stop(p)
        raise
    try:
        data = json.loads(out)
    except ValueError:
        why = (err or out).strip()[-500:] or f"exit code {p.returncode}"
        if not kind.resumes:
            return None, [], why
        if "No conversation found" in why or not follow_up.remembered(kind.session):
            return None, [], kinds.Gone(why)
        return None, [], kinds.Killed(f"its worker was ended from outside ({signal.Signals(-p.returncode).name})") if p.returncode < 0 and kind.starts_over else kinds.Lost(why)
    models = sorted(data.get("modelUsage", {}))
    task["session_cost"] = data.get("total_cost_usd")  # the session's total so far. What this run cost is in its `spent` line
    if data.get("stop_reason") == "tool_deferred":
        return None, models, Paused(pause.why or "a hook asked for it")
    if data.get("stop_reason") == "tool_deferred_unavailable":
        return None, models, kinds.Lost(str(data.get("result"))[-500:])
    # An API error, such as a usage limit, can still exit 0: is_error is what tells.
    if data.get("is_error"):
        return None, models, str(data.get("result") or data.get("subtype"))[-500:]
    report = data.get("structured_output")
    return report, models, None if report else "the worker gave no report"


def end_on_signals():
    """A stop from outside ends the worker too, and is written down."""
    signals = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)

    def interrupted(number, frame):
        for sig in signals:
            signal.signal(sig, signal.SIG_IGN)
        sys.exit(f"stopped from outside ({signal.Signals(number).name})")

    for sig in signals:
        signal.signal(sig, interrupted)


def pick(run, skip, only):
    """What to run, as tasks.pick() gives it. Looking takes seconds, and the owner may have removed or edited the
    task meanwhile: then it looks again."""
    while True:
        found = tasks.pick(run, skip, only)
        task = found["next"]
        if not task:
            return found
        try:
            text = taskfile.whole_text(task["id"])
        except FileNotFoundError:
            continue
        if taskfile.version(text, history.retries(task["id"])) == task["version"]:
            return found


def how_it_ended(report, error, broke, by_owner, starts_over):
    """(its status, what went wrong or None, whether the owner cut it off before its next step)"""
    # Only a stop is free. A mistake would come back, so it has to count as a failure.
    if report:
        return report["status"], error, False
    if isinstance(error, Cut):
        return "paused", error, True
    if isinstance(error, Paused):
        return "paused", error, False
    if isinstance(error, Runaway):
        return "runaway", error, False
    if isinstance(error, kinds.Lost) and starts_over:  # on the branch it left
        return "stopped", f"its session can't go on: {error}", False
    if isinstance(broke, (SystemExit, KeyboardInterrupt)) or isinstance(error, kinds.Killed):
        status = "stopped"
    else:
        status = "limited" if USAGE_LIMIT.search(error) else "failed"
    if by_owner and status != "failed":
        return "paused", error, True  # it must not start again by itself
    return status, error, False


def work(run, skip=(), only=None):
    """Runs the next task to its end, or this one next to whatever runs. Returns its result, or why nothing runs."""
    config, by_hand, read = store.load_config(), run.endswith(store.BY_HAND), None
    end_on_signals()
    if by_hand:  # before the locks: these two can take a minute, and another start would have to wait for them
        together.go_on(config)
        stacking.catch_up(config)  # `watch` does this itself, all the time, but it may be off
        read = usage.reading()
    start = store.take_lock(IN_TURN, store.START)  # until the claim is written
    if not start:
        return {"next": None, "reason": "another task is still starting. Try again in a moment" if by_hand else "another run is at work"}
    with start:
        lock = store.take_lock(shared=True)  # until this returns
        if not lock:
            return {"next": None, "reason": just_updated(config) if by_hand else "another run is at work"}
        with lock:
            tidy(config)
            if why := not_now(config, by_hand):
                return {"next": None, "reason": why}
            found = pick(run, skip, only)
            if not found["next"]:
                return found
            with store.own_lock() as own:
                try:
                    result = run_task(config, run, found["next"], read, start, own)
                finally:  # also when it was stopped from outside
                    costs.save()
            return {**result, "attempt": found["next"]["attempt"], "held": found["held"]}


def not_now(config, by_hand):
    """Why no task may start now, whichever it is, or None."""
    others = history.running(config)
    if by_hand:  # that `watch` knows only one running task, and could push to the PR another one works on
        return just_updated(config) if others and store.old_watch() else None
    if others:
        return "another run is at work"
    if store.controls()["held"]:
        return "the owner switched autopilot off on the page"
    why = history.stopped_itself()
    return why and f"it stopped itself, because {why}"


def just_updated(config):
    """A program from before several tasks could run at once is still at work."""
    others = history.running(config)
    return (f"autopilot was just updated, and its old version is still at work. Run this one when {say.quoted(others) or 'the running task'} "
            f"{'have' if len(others) > 1 else 'has'} ended")


def run_task(config, run, task, read, start, own):
    """Starts or goes on with this task's session, and writes down its claim and its result. `read` is how much of the plan
    is used, if the owner started it. Once its claim is there, it lets go of the lock `start`. `own` says that it is alive."""
    kind, by_hand = kinds.kind_of(config, task), run.endswith(store.BY_HAND)
    pause = pausing.Pause(config, kind.session, by_hand, kind.since)
    if by_hand:
        pause.check(read)
        if pause.full:
            raise store.Refused(f"{task['id']} can't run now: it would pause at once, because {pause.full}")
    same = {"task": task["id"], "repo": task["repo"], "version": task["version"], "session": kind.session}
    if task.get("type"):
        same["task_type"] = task["type"]  # `type` says what kind of line this is
    if task.get("ready_made"):
        same["ready_made"] = task["ready_made"]
    if task["base"]:
        same["base"] = task["base"]
    if kind.round:
        same["round"] = kind.round
    if task["group"]:
        same["group"] = {m["id"]: m["version"] for m in task["group"]}
        same["types"] = {m["id"]: m.get("type") or "" for m in task["group"]}
        if made := {m["id"]: m["ready_made"] for m in task["group"] if m.get("ready_made")}:
            same["ready_mades"] = made
    same |= kind.marks
    broke, begun, sampler = None, time.monotonic(), sampling.Sampler(kind.session, config["features"]["measure"])
    kind.begin(claim := {"type": "claim", "origin": "worker", "run": run, "branch": kind.branch, "pid": os.getpid(), "lock": Path(own.name).name, **same, "model": task["model"], "effort": task["effort"], "seconds": kind.seconds, "clock": begun, "notes": True})
    start.close()  # the next one can be chosen now
    keep_awake()
    try:
        report, models, error = launch(kind, config["limits"]["worker_hours"], pause, sampler)
    except BaseException as err:  # stopped from outside, or a mistake in this script
        report, models, error, broke = None, [], str(err) or repr(err), err
    by_owner = pause.asked.exists() or isinstance(error, Cut)  # "Don't pause" may have been pressed while it was being ended
    pause.clear()
    grouped = bool(report and task["group"] and not kind.round)
    if grouped:
        report = groups.settle(report, {m["id"]: m["after"] for m in task["group"]})

    lost, killed = isinstance(error, kinds.Gone) and kind.starts_over, isinstance(error, kinds.Killed)
    if isinstance(kind, kinds.Again) and isinstance(error, kinds.Lost) and not lost:
        error = str(error)  # its session is there, so this was its one attempt. Else it would try for ever
    status, error, cut = how_it_ended(report, error, broke, by_owner, kind.starts_over)
    alone = bool(report and auto_merge.of_run(claim))  # it may merge without the owner, so the report doesn't say where its work is
    branch = github.own_branch(kind.repo, kind.left_on, report["branch"] if report and not alone else None)
    link = github.PR_URL.search(report["pr"]) if report else None
    found = github.find_pr(kind.repo, branch) if alone else None
    pr = found or (link[0] if link else None if status in ("stopped", "paused") else github.find_pr(kind.repo, branch))
    branch, pr = kind.lands(branch, pr)
    if grouped:
        try:
            groups.check_commits(kind.repo, task["base"]["head"] if task["base"] else github.main_ref(kind.repo), branch, report, same["types"])
        except (RuntimeError, OSError) as err:  # only a hint for the owner
            print(f"can't look at its commits: {err!r}", file=sys.stderr)
    result = {**same, "status": status, "error": error, "branch": branch, "pr": pr,
              "head": shell.git(kind.repo, "rev-parse", "--verify", "--quiet", branch)[1] or None,
              "model": task["model"], "effort": task["effort"], "models": sorted({*models, *kind.models}), "report": report}
    if peak := sampler.peak():
        result["peak"] = peak
    if task.get("session_cost") is not None:  # none from a run that was killed
        result["session_cost"] = round(task["session_cost"], 4)
    # A usage limit says nothing about a session that went on, so it is kept. The step it paused at may be done
    # by now, so it needs a word to go on.
    kept = status == "limited" and kind.keeps
    if status == "paused" or kept:  # how long it has worked, for `worker_hours`
        result |= {"seconds": round(kind.seconds + time.monotonic() - begun), "by_owner": by_owner, "cut": cut or kept}
        if by_owner:
            result["error"] = store.BY_OWNER
    if lost:  # so it isn't tried again in that session
        result["lost"] = True
    if killed:  # twice in a row, and it waits for the owner
        result["killed"] = True
    if status == "done" and not kind.round:  # a follow-up keeps what its first result said
        result |= fits.look(kind.repo, task, result)
    if (pause.asked.exists() or pause.now.exists()) and result["status"] in ("paused", "stopped", "limited"):  # pressed since it ended: it must not start by itself
        result = {"seconds": round(kind.seconds + time.monotonic() - begun), "cut": result["status"] != "paused"} | result | {"status": "paused", "error": store.BY_OWNER, "by_owner": True}
    store.append({"type": "result", **result})
    pause.clear()
    if "seconds" not in result:  # its session doesn't go on, so nobody would read it. After the result, so that none comes later
        store.note(kind.session).unlink(missing_ok=True)
    Path(own.name).unlink(missing_ok=True)
    if grouped:
        finish_group(task, report)
    elif history.over(result):
        decisions.put_away(task["id"])
    if kind.conflict and report:  # so that the page knows at once whether a stacked PR still conflicts, and those on it get the merge
        stacking.catch_up(config)
    if broke:
        raise broke
    return result


def finish_group(task, report):
    """A group ends with its first report. A task that was left out goes on alone, where the group was in line."""
    done = [name for name, s in report["tasks"].items() if s["status"] == "done"]
    for name in (task["id"], *done):
        decisions.put_away(name)
    if task["id"] in (names := store.load_order()):
        store.save_order(tasks.respot(names, [task["id"]], [m["id"] for m in task["group"] if m["id"] not in done]))


def run_now(name):
    """One task, because the owner asks for it."""
    found = work(f"{datetime.now():%Y-%m-%d}{store.BY_HAND}", only=name)
    if "status" not in found:
        raise store.Refused(found["reason"])
    return found
