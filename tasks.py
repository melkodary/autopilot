"""The task files in local/queue/, what each task waits for, and the commands that change them."""
import hashlib
import json
import os
import re
import sys
import tomllib
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import github
import shell
import store

MODELS = ("fable", "opus", "sonnet", "haiku")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
STUCK = ("partial", "blocked", "failed", "runaway")  # how the state of a task that waits for the owner starts
DEEPEST = 3  # PRs that may be stacked, one on the other
LINK = re.compile(r"https?://\S+")


def model_problem(repo, model, effort):
    if model not in MODELS and not re.fullmatch(r"claude-[a-z0-9.-]+", model):
        return f"unknown model {model}"
    if effort not in EFFORTS:
        return f"unknown effort {effort}"
    if any(name in model for name in repo.get("not_as_orchestrator", [])):
        return f"{repo['name']}'s guide does not let {model} implement"
    return None


def field_problem(data):
    """What is wrong with a task file's fields, which the owner may have edited by hand."""
    if unknown := set(data) - {"repo", "task", "sources", "queued", "after", "stack", "orchestrator"}:
        return f"unknown field: {', '.join(sorted(unknown))}"
    for key in ("repo", "task"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            return f"{key} must be text"
    for key in ("sources", "after"):
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            return f'{key} must be a list, such as ["a", "b"]'
    if not isinstance(data.get("stack", False), bool):
        return "stack must be true or false"
    chosen = data.get("orchestrator", {})
    if not isinstance(chosen, dict) or not all(isinstance(v, str) for v in chosen.values()):
        return "orchestrator must hold a model and an effort, as text"
    return None


def version(text, retries):
    return hashlib.sha1(f"{text}{retries}".encode()).hexdigest()[:12]


def load_tasks(config):
    """Every task file, oldest first. One that can't be used carries a `problem`."""
    repos, tasks = {r["name"]: r for r in config["repos"]}, []
    for path in store.QUEUE.glob("*.toml"):
        task = {"id": path.stem, "repo": None, "queued": ""}
        tasks.append(task)
        try:
            text = path.read_text()
            data = tomllib.loads(text)
            if problem := field_problem(data):
                task["problem"] = f"can't use the task file: {problem}"
                continue
            chosen = config["orchestrator"] | data.get("orchestrator", {})
            task |= {"repo": data["repo"], "instruction": data["task"], "sources": data.get("sources", []),
                     "queued": str(data.get("queued", "")), "after": data.get("after", []),
                     "stack": data.get("stack", False), "model": chosen["model"], "effort": chosen["effort"], "text": text}
        except (OSError, ValueError) as err:
            task["problem"] = f"can't read the task file: {err!r}"
            continue
        repo = repos.get(task["repo"])
        task["problem"] = model_problem(repo, task["model"], task["effort"]) if repo else "repo not in config.json"
    return sorted(tasks, key=lambda t: (t["queued"], t["id"]))


def look(config):
    """Sets each task's `state`: "ready", or the reason it waits. One that is ready, or waits only
    for the owner's reviews, is `able` to run when they ask for it. So is a paused one, which has its
    last result as `paused`. It goes on by itself, unless the owner paused it."""
    root, limits = Path(config["root"]), config["limits"]
    claims, results, tasks = store.events("claim"), store.events("result"), load_tasks(config)
    retries = Counter(r["task"] for r in store.events("retry"))
    last = {r["task"]: r for r in results}
    ended = {c["session"]: r for c, r in store.runs()}  # how each session's latest run ended, or None
    excused = {s for s, r in ended.items() if r and r["status"] in store.FREE}
    waiting_to_go_on = store.paused()
    branches = {r["session"]: r["branch"] for r in results}
    refs, now = {}, store.running(config)

    def bottom(repo, id):
        """The lowest open PR of the stack this task's PR is in, and how many are open from there up to it."""
        deep, base = 1, last[id].get("base")
        while base and base["task"] in open_results[repo] and last[base["task"]]["session"] == base["session"]:
            id, deep, base = base["task"], deep + 1, last[base["task"]].get("base")
        return id, deep

    states = {}

    def reviewed(result):  # asked once, so that one failing call can't make it two things in one look
        if result["session"] not in states:
            states[result["session"]] = github.review_state(root / result["repo"], refs[result["repo"]], result)
        return states[result["session"]]

    usable = [t for t in tasks if not t["problem"]]
    needed = {t["repo"] for t in usable} | {last[i]["repo"] for t in usable for i in t["after"] if i in last}
    open_results = {}
    for name in needed:
        try:
            refs[name] = github.main_ref(root / name)
            open_results[name] = {i: r.get("pr") or i for i, r in last.items() if r["repo"] == name and r["status"] != "paused" and reviewed(r) == "open"}
        except (RuntimeError, OSError) as err:
            refs[name] = err

    def state(t):
        if t["problem"]:
            return t["problem"]
        if now and now["task"] == t["id"]:
            return "running"
        ref, repo = refs[t["repo"]], root / t["repo"]
        # An edited task, or a retry, is a new version, which gets a fresh start. A change in its sources
        # is not: a list of ideas changes with every new idea.
        t["version"] = version(t["text"], retries[t["id"]])
        held = waiting_to_go_on.get(t["id"])
        if held and held["version"] == t["version"]:  # else its file was changed by hand, which gives the session up
            t |= {"paused": held, "model": held["model"], "effort": held["effort"], "base": held.get("base")}
        if isinstance(ref, Exception):
            return str(ref)
        mine = [c for c in claims if c["task"] == t["id"]]
        left = dict.fromkeys(branches.get(c["session"], c["branch"]) for c in reversed(mine))
        t["earlier"] = [b for b in left if shell.git(repo, "rev-list", "--count", f"{ref}..{b}")[1] not in ("", "0")]
        tries = {c["session"] for c in mine if c["version"] == t["version"]} - excused
        t["attempt"] = len(tries) + 1
        if t.get("paused"):
            t["able"] = True
            return "paused by you" if held.get("by_owner") else f"paused, because {held['error']}"
        absent = [s for s in t["sources"] if not LINK.fullmatch(s) and shell.git(repo, "rev-parse", "--verify", "--quiet", f"{ref}:{s}")[0]]
        missing = f"waits for {', '.join(absent)} to reach main"
        if absent and not (t["stack"] and t["after"]):  # else the PR it starts from may have them
            return missing
        result = last.get(t["id"])
        if result and result["status"] == "done":
            return "done"
        if result and result["status"] in ("partial", "blocked") and result["version"] == t["version"]:
            return f"{result['status']}, waiting for you to edit it or try again"
        if result and result["status"] == "runaway" and result["version"] == t["version"]:
            return "runaway, waiting for you to try again"
        if [r.get("orphan") for r in results if r["task"] == t["id"] and r["version"] == t["version"]][-2:] == [True] * 2:
            return "failed to end twice, waiting for you"
        if len(tries) >= limits["attempts"]:
            return f"failed {len(tries)} times, waiting for you"
        below = []
        for before in t["after"]:
            result = last.get(before)
            if not result or result["status"] != "done":
                return f"waits for {before} to be done"
            if isinstance(refs[result["repo"]], Exception):
                return f"waits for {before}, which can't be checked: {refs[result['repo']]}"
            now_is = reviewed(result)
            if now_is == "open" and t["stack"] and result["repo"] == t["repo"] and result.get("pr"):
                below.append(result)
            elif now_is != "merged":
                return f"waits for {before} to be merged"
        mine_too = set()  # the stack it joins
        if below:
            base = github.top_of(repo, below)
            if not base:
                return f"waits for {below[0]['task']} to be merged, because it can't start from its PR"
            lowest, deep = bottom(t["repo"], base["task"])
            if deep >= DEEPEST:
                return f"waits for {lowest} to be merged, because {deep} PRs are stacked on each other"
            t["base"], mine_too = base, {open_results[t["repo"]][lowest]}
        if [s for s in absent if not below or shell.git(repo, "rev-parse", "--verify", "--quiet", f"{t['base']['head']}:{s}")[0]]:
            return missing
        t["able"] = True
        # A build and its review are one PR to read, and working on an open PR adds none. A task
        # that only mentions an open PR gets the same pass: at most one PR too many.
        own = {m[0] for s in t["sources"] if (m := github.PR_URL.match(s))}
        # A stack is one thing to review, so joining it adds none.
        there, lowest_of = open_results[t["repo"]], {}
        for i, pr in there.items():
            low = there[bottom(t["repo"], i)[0]]
            if low != pr or pr not in lowest_of:  # a review of a stacked PR doesn't know the stack
                lowest_of[pr] = low
        waiting = {lowest_of[pr] for i, pr in there.items() if i != t["id"]} - {lowest_of.get(pr, pr) for pr in own} - mine_too
        if len(waiting) >= limits["unreviewed_per_repo"]:
            return f"{len(waiting)} results in {t['repo']} wait for your review"
        return "ready"

    for t in tasks:
        t["state"] = state(t)
    return tasks


def cmd_list(args):
    config = store.load_config()
    now = store.running(config)
    return {"running": now and now["task"],
            "tasks": [{k: t.get(k) for k in ("id", "repo", "instruction", "sources", "model", "effort", "state")}
                      for t in look(config)]}


def can_start(task):
    """Whether it is ready, or paused and goes on by itself. The run decides when."""
    return task["state"] == "ready" or task["state"].startswith("paused, ")


def plan(ready, claims, run_id):
    """The ready tasks in the order a run takes them: first what was paused, since it has begun. Then the ones
    the owner put in order. For the rest, it finishes the repo it is on, then goes to the one left longest,
    oldest task first."""
    rank = {name: i for i, name in enumerate(store.load_order())}
    begun = {c["repo"] for c in claims if c["run"] == run_id}
    seen = {c["repo"]: c["at"] for c in claims}
    order = sorted((t for t in ready if t.get("paused")), key=lambda t: t["paused"]["at"])
    left = [t for t in ready if not t.get("paused")]
    while left:
        task = min(left, key=lambda t: (rank.get(t["id"], len(rank)), t["repo"] not in begun, seen.get(t["repo"], "")))
        left.remove(task)
        order.append(task)
        begun.add(task["repo"])
    return order


def cmd_next(args):
    config, only = store.load_config(), getattr(args, "only", None)
    now = store.running(config)

    def chosen(task, held):
        return {"next": {k: task[k] for k in ("id", "repo", "instruction", "sources", "model", "effort", "version",
                                              "attempt", "earlier")}
                | {"paused": task.get("paused"), "base": task.get("base")}, "held": held}

    if now:
        return {"next": None, "reason": f"a worker is still running: {now['task']}"}
    if only:
        task = next((t for t in look(config) if t["id"] == only), None)
        if not task:
            sys.exit(f"no task called {only} is in the queue")
        if not task.get("able"):
            sys.exit(f"{only} can't run now: {task['state']}")
        return chosen(task, [])
    held, ready = [], []
    for t in look(config):
        go = can_start(t)
        if go and any(name in t["model"] for name in args.skip):
            go, t["state"] = False, f"{t['model']} is over its usage limit"
        if go:
            ready.append(t)
        else:
            held.append(f"{t['id']}: {t['state']}")
    if not ready:
        return {"next": None, "reason": "nothing ready", "held": held}

    return chosen(plan(ready, store.events("claim"), args.run)[0], held)


def slug(name):
    """Safe in a file name and a branch: "Café, 2nd try" is "cafe-2nd-try"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")[:60].rstrip("-")


def known_tasks():
    return {p.stem for p in store.QUEUE.glob("*.toml")} | {e["task"] for e in store.events("claim")}


def check_after(names):
    if unknown := set(names) - known_tasks():
        sys.exit(f"no known task to run after: {', '.join(sorted(unknown))}")


def check_sources(config, repo, sources):
    """Refuses a source that could never be read. Returns the files that aren't on main yet."""
    paths = [s for s in sources if not LINK.fullmatch(s)]
    if outside := [p for p in paths if p.startswith(("/", ".."))]:
        sys.exit(f"give the file's path from the repo's root, not {outside[0]}")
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
                sys.exit(f"no such file in {repo}: {file} (give its path from the repo's root, or a full link)")
            waits.append(file)
        elif local and shell.git(path, "hash-object", str(local))[1] != on_main:
            # Queued now, the worker would read the older text.
            sys.exit(f"{local} differs from the one on {ref}. Get it there first, then queue it.")
    return waits


def tidy(source):
    return source if LINK.fullmatch(source) else os.path.normpath(source)


def write_task(name, data):
    """Writes the task file in one step, so nothing reads half of it."""
    def toml(value):
        if hasattr(value, "isoformat"):  # a date, which TOML writes without quotes
            return value.isoformat()
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = [f"{key} = {toml(data[key])}" for key in ("repo", "task", "sources", "queued", "after", "stack") if key in data]
    if data.get("orchestrator"):
        lines += ["", "[orchestrator]", *(f"{key} = {toml(value)}" for key, value in data["orchestrator"].items())]
    store.QUEUE.mkdir(exist_ok=True)
    draft = store.QUEUE / f"{name}.toml.new"
    draft.write_text("\n".join([*lines, ""]))
    draft.replace(store.QUEUE / f"{name}.toml")


def cmd_add(args):
    config = store.load_config()
    repo = next((r for r in config["repos"] if r["name"] == args.repo), None)
    if not repo:
        sys.exit(f"{args.repo} is not in config.json. Known: {', '.join(r['name'] for r in config['repos'])}")
    model, effort = args.model or config["orchestrator"]["model"], args.effort or config["orchestrator"]["effort"]
    if problem := model_problem(repo, model, effort):
        sys.exit(problem)
    check_after(args.after)
    if not args.task.strip():
        sys.exit("the task is empty: say what to do")
    sources = [tidy(s) for s in args.source]
    waits = check_sources(config, args.repo, sources)
    base = slug(args.id)
    if not base:
        sys.exit("the name needs letters a to z or digits")
    known, name, n = known_tasks(), base, 2
    while name in known:
        name, n = f"{base}-{n}", n + 1
    data = {"repo": args.repo, "task": args.task, "sources": sources, "queued": datetime.now().replace(microsecond=0)}
    if args.after:
        data["after"] = args.after
        if args.stack:
            data["stack"] = True
    write_task(name, data | {"orchestrator": {"model": model, "effort": effort}})
    return {"queued": name, "file": str(store.QUEUE / f"{name}.toml"), "model": model, "effort": effort,
            "waits_for_main": waits}


def cmd_edit(args):
    """Changes what is given and leaves the rest. Its repo and name stay: its history hangs on them."""
    config = store.load_config()
    now = store.running(config)
    tasks = {t["id"]: t for t in load_tasks(config)}
    task = tasks.get(args.name)
    if not task:
        sys.exit(f"no task called {args.name} is in the queue")
    if now and now["task"] == args.name:
        sys.exit("that task is running")
    if (held := store.paused().get(args.name)) and held["version"] == version(task.get("text"), sum(r["task"] == args.name for r in store.events("retry"))):
        sys.exit("that task is paused. Run it now to go on, or remove it to give up what it was doing")
    repo = next((r for r in config["repos"] if r["name"] == task["repo"]), None)
    if not repo:  # also when the file can't be read
        sys.exit(task["problem"])
    data = tomllib.loads(task["text"])
    before = json.dumps(data, default=str)
    if args.task is not None and args.task.strip() != data["task"].strip():
        if not args.task.strip():
            sys.exit("the task is empty: say what to do")
        data["task"] = args.task
    # Only what is new is checked: a source that changed meanwhile must not stop an answer.
    if args.source is not None:
        old = data.get("sources", [])
        sources = [s if s in old else tidy(s) for s in args.source if s]
        check_sources(config, repo["name"], [s for s in sources if s not in old])
        if sources != old:
            data["sources"] = sources
    if args.after is not None:
        old, after = data.get("after", []), [a for a in args.after if a]
        check_after(set(after) - set(old))
        ahead = list(after)
        for name in ahead:  # grows as it goes: everything the task would wait for
            if name == args.name:
                sys.exit(f"{args.name} would wait for itself")
            ahead += [a for a in tasks.get(name, {}).get("after", []) if a not in ahead]
        if after != old:
            data["after"] = after
    if args.stack is not None:
        data["stack"] = args.stack == "yes"
    if not data.get("stack") or not data.get("after"):  # waiting is the default
        data.pop("stack", None)
    model, effort = args.model or task["model"], args.effort or task["effort"]
    if problem := model_problem(repo, model, effort):
        sys.exit(problem)
    changed = {k: v for k, v in (("model", model), ("effort", effort)) if v != task[k]}
    if changed:
        data["orchestrator"] = data.get("orchestrator", {}) | changed
    if json.dumps(data, default=str) == before:
        return {"edited": None, "reason": "nothing changed"}
    write_task(args.name, data)
    return {"edited": args.name}


def cmd_order(args):
    here = {p.stem for p in store.QUEUE.glob("*.toml")}
    if unknown := [n for n in args.names if n not in here]:
        sys.exit(f"no task called {unknown[0]} is in the queue")
    order = list(dict.fromkeys([*args.names, *(n for n in store.load_order() if n in here)]))
    store.ORDER.write_text(json.dumps(order))
    return {"order": order}


def cmd_retry(args):
    task = next((t for t in look(store.load_config()) if t["id"] == args.name), None)
    if not task:
        sys.exit(f"no task called {args.name} is in the queue")
    if not task["state"].startswith(STUCK):
        sys.exit(f"{args.name} isn't stuck: {task['state']}")
    store.append({"type": "retry", "task": args.name})
    return {"retried": args.name}


def cmd_remove(args):
    config = store.load_config()
    file, now = store.QUEUE / f"{args.name}.toml", store.running(config)
    if args.name not in {p.stem for p in store.QUEUE.glob("*.toml")}:
        sys.exit(f"no task called {args.name} is in the queue")
    if now and now["task"] == args.name:
        sys.exit("that task is running")
    if needing := [t["id"] for t in load_tasks(config) if args.name in t.get("after", [])]:
        sys.exit(f"first remove {', '.join(needing)}, which would wait for {args.name} forever")
    store.REMOVED.mkdir(exist_ok=True)
    kept = store.REMOVED / f"{args.name}-{datetime.now():%Y%m%d-%H%M%S}.toml"
    file.rename(kept)
    if args.name in (order := store.load_order()):  # a later task may get this name
        store.ORDER.write_text(json.dumps([n for n in order if n != args.name]))
    return {"removed": args.name, "kept_as": str(kept)}
