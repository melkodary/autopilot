"""The commands that change the queue, and which task runs next."""
import json
import os
import re
import tomllib
import unicodedata
from datetime import datetime
from pathlib import Path

import decisions
import github
import look
import shell
import store
import taskfile


def listing():
    config = store.load_config()
    now = store.running(config)
    return {"running": now and now["task"],
            "tasks": [{k: t.get(k) for k in ("id", "type", "repo", "instruction", "sources", "model", "effort")} | {"state": t["state"].text}
                      for t in look.look(config)]}


def can_start(task):
    """Whether it is ready, or paused and goes on by itself. The run decides when."""
    return task["state"].kind in (look.Kind.READY, look.Kind.PAUSED)


def plan(ready, claims, run_id):
    """The ready tasks in the order a run takes them: first what was paused, since it has begun. Then the changes
    that were sent to a finished task, then the ones the owner put in order. For the rest, it finishes the repo it is
    on, then goes to the one left longest, oldest task first."""
    rank = {name: i for i, name in enumerate(store.load_order())}
    begun = {c["repo"] for c in claims if c["run"] == run_id}
    seen = {c["repo"]: c["at"] for c in claims}
    order = sorted((t for t in ready if t.get("paused")), key=lambda t: t["paused"]["at"])
    order += sorted((t for t in ready if t.get("round") and not t.get("paused")), key=lambda t: t["round"]["at"])
    left = [t for t in ready if not t.get("paused") and not t.get("round")]
    while left:
        task = min(left, key=lambda t: (rank.get(t["id"], len(rank)), t["repo"] not in begun, seen.get(t["repo"], "")))
        left.remove(task)
        order.append(task)
        begun.add(task["repo"])
    return order


def pick(run, skip=(), only=None):
    """What this run takes next, without the models to skip. Or this one task, if the owner asks for it."""
    config = store.load_config()
    now = store.running(config)

    def chosen(task, held):
        return {"next": {k: task[k] for k in ("id", "type", "repo", "instruction", "sources", "model", "effort", "version",
                                              "attempt", "earlier")}
                | {k: task.get(k) for k in ("paused", "base", "round")}, "held": held}

    if now:
        return {"next": None, "reason": f"a worker is still running: {now['task']}"}
    if only:
        task = next((t for t in look.look(config) if t["id"] == only), None)
        if not task:
            raise store.Refused(f"no task called {only} is in the queue")
        if not task.get("able"):
            raise store.Refused(f"{only} can't run now: {task['state']}")
        return chosen(task, [])
    held, ready = [], []
    for t in look.look(config):
        if not can_start(t):
            held.append(f"{t['id']}: {t['state']}")
        elif any(name in t["model"] for name in skip):
            held.append(f"{t['id']}: {t['model']} is over its usage limit")
        else:
            ready.append(t)
    if not ready:
        return {"next": None, "reason": "nothing ready", "held": held}

    return chosen(plan(ready, store.events("claim"), run)[0], held)


def slug(name):
    """Safe in a file name and a branch: "Café, 2nd try" is "cafe-2nd-try"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60].rstrip("-")


def known_tasks():
    return {p.stem for p in store.QUEUE.glob("*.toml")} | {e["task"] for e in store.events("claim")}


def check_after(names):
    if unknown := set(names) - known_tasks():
        raise store.Refused(f"no known task to run after: {', '.join(sorted(unknown))}")


def check_sources(config, repo, sources):
    """Refuses a source that could never be read. Returns the files that aren't on main yet."""
    paths = [s for s in sources if not taskfile.LINK.fullmatch(s)]
    if outside := [p for p in paths if p.startswith(("/", ".."))]:
        raise store.Refused(f"give the file's path from the repo's root, not {outside[0]}")
    if not paths:
        return []
    path = Path(config["root"]) / repo
    ref, waits = github.main_ref(path), []
    # A file may only be in the worktree this is run from, if that is a checkout of the same repo.
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    same_repo = shell.run("git", *common)[1] == shell.git(path, *common)[1]
    here = Path(shell.run("git", "rev-parse", "--show-toplevel")[1]) if same_repo else path
    for file in paths:
        code, on_main = shell.git(path, "rev-parse", "--verify", "--quiet", f"{ref}:{file}")
        local = next((p for p in (here / file, path / file) if p.is_file()), None)
        if code:
            if not local and not shell.git(path, "log", "--all", "-1", "--format=%h", "--", file)[1]:
                raise store.Refused(f"no such file in {repo}: {file} (give its path from the repo's root, or a full link)")
            waits.append(file)
        elif local and shell.git(path, "hash-object", str(local))[1] != on_main:
            # Queued now, the worker would read the older text.
            raise store.Refused(f"{local} differs from the one on {ref}. Get it there first, then queue it.")
    return waits


def tidy(source):
    return source if taskfile.LINK.fullmatch(source) else os.path.normpath(source)


def add(repo, id, type=None, task="", sources=(), after=(), stack=None, model=None, effort=None):
    if not type:
        gives = "".join(f"\n  {name:9} {what}" for name, what in taskfile.TYPES.items())
        raise store.Refused(f"say what type of task it is, with --type. What each gives:{gives}")
    if problem := taskfile.unknown_type(type):
        raise store.Refused(problem)
    config = store.load_config()
    about = next((r for r in config["repos"] if r["name"] == repo), None)
    if not about:
        raise store.Refused(f"{repo} is not in config.json. Known: {', '.join(r['name'] for r in config['repos'])}")
    model, effort = model or config["orchestrator"]["model"], effort or config["orchestrator"]["effort"]
    if problem := taskfile.model_problem(about, model, effort):
        raise store.Refused(problem)
    check_after(after)
    sources = [tidy(s) for s in sources]
    if problem := taskfile.type_problem(type, sources):
        raise store.Refused(problem)
    if not (task := task if task.strip() else taskfile.written_text(type, sources)):
        raise store.Refused("the task is empty: say what to do")
    waits = check_sources(config, repo, sources)
    base = slug(id)
    if not base:
        raise store.Refused("the name needs letters a to z or digits")
    known, name, n = known_tasks(), base, 2
    while name in known:
        name, n = f"{base}-{n}", n + 1
    data = {"type": type, "repo": repo, "task": task, "sources": sources, "queued": datetime.now().replace(microsecond=0)}
    if after:
        data["after"] = after
        if stack is None:  # not said, so as the owner set it. Only a task in the same repo leaves a branch to start from
            repos = {e["task"]: e["repo"] for e in store.events("claim")} | {t["id"]: t["repo"] for t in taskfile.load_tasks(config)}
            stack = config["features"]["stack_by_default"] and repo in {repos.get(a) for a in after}
        if stack:
            data["stack"] = True
    taskfile.write_task(name, data | {"orchestrator": {"model": model, "effort": effort}})
    return {"queued": name, "file": str(store.QUEUE / f"{name}.toml"), "model": model, "effort": effort,
            "stack": data.get("stack", False), "waits_for_main": waits}


def edit(name, type=None, task=None, sources=None, after=None, stack=None, model=None, effort=None):
    """Changes what is given and leaves the rest. Its repo and name stay: its history hangs on them."""
    config = store.load_config()
    now = store.running(config)
    queued = {t["id"]: t for t in taskfile.load_tasks(config)}
    old = queued.get(name)
    if not old:
        raise store.Refused(f"no task called {name} is in the queue")
    if now and now["task"] == name:
        raise store.Refused("that task is running")
    if name in store.sent():
        raise store.Refused("changes were sent to that task. Take them back first")
    if (held := store.paused().get(name)) and held["version"] == taskfile.version(old.get("text"), store.retries(name)):
        raise store.Refused("that task is paused. Run it now to go on, or remove it to give up what it was doing")
    repo = next((r for r in config["repos"] if r["name"] == old["repo"]), None)
    if not repo:  # also when the file can't be read
        raise store.Refused(old["problem"])
    data = tomllib.loads(old["text"])
    before = json.dumps(data, default=str)
    old_type, old_sources = data.get("type"), data.get("sources", [])
    if type is not None:
        if problem := taskfile.unknown_type(type):
            raise store.Refused(problem)
        data["type"] = type
    # Only what is new is checked: a source that changed meanwhile must not stop an answer.
    if sources is not None:
        had = data.get("sources", [])
        sources = [s if s in had else tidy(s) for s in sources if s]
        check_sources(config, repo["name"], [s for s in sources if s not in had])
        if sources != had:
            data["sources"] = sources
    kind, now_sources = data.get("type"), data.get("sources", [])
    if problem := taskfile.type_problem(kind, now_sources):
        raise store.Refused(problem)
    written, had_written = taskfile.written_text(kind, now_sources), taskfile.written_text(old_type, old_sources)
    if task is not None and task.strip() != data["task"].strip():
        if not (text := task if task.strip() else written):
            raise store.Refused("the task is empty: say what to do")
        data["task"] = text
    elif had_written and data["task"].strip() == had_written:
        if written:
            data["task"] = written  # it was written for the old type
        elif kind == "spec":
            raise store.Refused("the task is empty: say what to do")  # it only pointed at the sources
    if after is not None:
        had, after = data.get("after", []), [a for a in after if a]
        check_after(set(after) - set(had))
        ahead = list(after)
        for before_it in ahead:  # grows as it goes: everything the task would wait for
            if before_it == name:
                raise store.Refused(f"{name} would wait for itself")
            ahead += [a for a in queued.get(before_it, {}).get("after", []) if a not in ahead]
        if after != had:
            data["after"] = after
    if stack is not None:
        data["stack"] = stack
    if not data.get("stack") or not data.get("after"):  # waiting is the default
        data.pop("stack", None)
    model, effort = model or old["model"], effort or old["effort"]
    if problem := taskfile.model_problem(repo, model, effort):
        raise store.Refused(problem)
    changed = {k: v for k, v in (("model", model), ("effort", effort)) if v != old[k]}
    if changed:
        data["orchestrator"] = data.get("orchestrator", {}) | changed
    if json.dumps(data, default=str) == before:
        return {"edited": None, "reason": "nothing changed"}
    taskfile.write_task(name, data)
    return {"edited": name}


def order(names):
    here = {p.stem for p in store.QUEUE.glob("*.toml")}
    if unknown := [n for n in names if n not in here]:
        raise store.Refused(f"no task called {unknown[0]} is in the queue")
    whole = list(dict.fromkeys([*names, *(n for n in store.load_order() if n in here)]))
    store.save_order(whole)
    return {"order": whole}


def retry(name):
    task = next((t for t in look.look(store.load_config()) if t["id"] == name), None)
    if not task:
        raise store.Refused(f"no task called {name} is in the queue")
    if task["state"].kind not in look.STUCK:
        raise store.Refused(f"{name} isn't stuck: {task['state']}")
    store.append({"type": "retry", "task": name})
    return {"retried": name}


def remove(name):
    config = store.load_config()
    file, now = store.QUEUE / f"{name}.toml", store.running(config)
    if name not in {p.stem for p in store.QUEUE.glob("*.toml")}:
        raise store.Refused(f"no task called {name} is in the queue")
    if now and now["task"] == name:
        raise store.Refused("that task is running")
    if name in store.sent():  # the task itself is done
        decisions.take_back(name)
        return {"removed": name, "kept_as": str(store.FINISHED / file.name)}
    if needing := [t["id"] for t in taskfile.load_tasks(config) if name in t.get("after", [])]:
        raise store.Refused(f"first remove {', '.join(needing)}, which would wait for {name} forever")
    store.REMOVED.mkdir(exist_ok=True)
    kept = store.REMOVED / f"{name}-{datetime.now():%Y%m%d-%H%M%S}.toml"
    file.rename(kept)
    if name in (names := store.load_order()):  # a later task may get this name
        store.save_order([n for n in names if n != name])
    decisions.let_go(name)
    return {"removed": name, "kept_as": str(kept)}
