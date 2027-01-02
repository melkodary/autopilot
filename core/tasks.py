"""The commands that change the queue, and which task runs next."""
import json
import os
import re
import tomllib
import unicodedata
from datetime import datetime
from pathlib import Path

import auto_merge
import decisions
import github
import groups
import history
import look
import readymade
import say
import shell
import stacking
import store
import taskfile


def listing():
    config = store.load_config()
    return {"running": [c["task"] for c in history.running(config)],
            "tasks": [{k: t.get(k) for k in ("id", "type", "repo", "instruction", "sources", "model", "effort")} | {"state": t["state"].text}
                      | ({"tasks": [m["id"] for m in t["members"]]} if "members" in t else {})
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
    order = history.first_paused(t for t in ready if t.get("paused"))
    order += sorted((t for t in ready if t.get("round") and not t.get("paused")), key=lambda t: t["round"]["at"])
    left = [t for t in ready if not t.get("paused") and not t.get("round")]
    while left:
        task = min(left, key=lambda t: (rank.get(t["id"], len(rank)), t["repo"] not in begun, seen.get(t["repo"], "")))
        left.remove(task)
        order.append(task)
        begun.add(task["repo"])
    return order


def pick(run, skip=(), only=None):
    """What this run takes next, without the models to skip, if nothing runs. Or this one task, if the owner asks for it."""
    config = store.load_config()

    def chosen(task, held):
        group = [{k: m[k] for k in ("id", "type", "instruction", "sources", "model", "effort", "after", "ready_made")}
                 | {"version": taskfile.version(m["text"], history.retries(m["id"]))} for m in task.get("members") or []]
        return {"next": {k: task[k] for k in ("id", "type", "repo", "instruction", "sources", "model", "effort", "version",
                                              "attempt", "earlier")}
                | {k: task.get(k) for k in ("paused", "again", "base", "round", "committed", "shared", "ready_made")} | {"group": group}
                | {"own": {b: list(names) for b, names in (task.get("own") or {}).items() if b in task["earlier"]}, "sig": "" if "members" in task else auto_merge.of_task(task)}, "held": held}

    if only:
        task = next((t for t in look.look(config) if t["id"] == only), None)
        if not task:
            raise store.Refused(f"no task called {only} is in the queue")
        refuse_grouped(task, "run")
        if not task.get("able"):
            raise store.Refused(f"{only} can't run now: {task['state']}")
        if why := stacking.same_pr(config, task):
            raise store.Refused(why)
        if why := stacking.in_merge(config, task):
            raise store.Refused(f"{only} can't run now: {why}")
        return chosen(task, [])
    if now := [c["task"] for c in history.running(config)]:
        return {"next": None, "reason": f"{'workers are' if len(now) > 1 else 'a worker is'} still running: {say.listed(now)}"}
    held, ready = [], []
    for t in look.look(config):
        if not can_start(t):
            held.append(f"{t['id']}: {t['state']}")
        elif over := next((model for model in taskfile.uses(t) for name in skip if name in model), None):
            held.append(f"{t['id']}: {over} is over its usage limit")
        elif why := stacking.in_merge(config, t):
            held.append(f"{t['id']}: {why}")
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
    claims = store.events("claim", adopted=True)  # an adopted session has its name for good too
    # A task of a group has no claim of its own, and its name must not be given again.
    return {p.stem for p in store.QUEUE.glob("*.toml")} | {e["task"] for e in claims} | {n for e in claims for n in e.get("group", {})}


def check_after(config, names):
    own = {e["task"] for e in store.events("claim", adopted=True) if e.get("origin") == "adopted"}
    if yours := next((n for n in names if n in own), None):
        raise store.Refused(f"{yours} is a session of yours that you adopted, and no task can run after that")
    if unknown := set(names) - known_tasks():
        raise store.Refused(f"no known task to run after: {', '.join(sorted(unknown))}")
    grouped = {c["task"]: list(c["group"]) for c in store.events("claim") if "group" in c}
    grouped |= {t["id"]: t["group"] for t in taskfile.load_tasks(config) if "group" in t}
    if group := next((n for n in names if n in grouped), None):
        raise store.Refused(f"{group} is a group: name the task that is needed, one of {', '.join(grouped[group])}")


def refuse_grouped(task, how):
    if group := task.get("in_group"):
        raise store.Refused(f"{task['id']} is in the group {group}: {how} that one, or take it out first")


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


def add(repo, id=None, type=None, task="", sources=(), after=(), stack=None, model=None, effort=None, ready_made=None):
    if ready_made is not None:
        if given := [name for name, value in (("id", id), ("type", type), ("task", task), ("source", sources)) if value]:
            raise store.Refused(f"a ready-made task has its own {' and '.join(given)}: leave out {' and '.join(f'--{name}' for name in given)}")
        return add_ready_made(repo, ready_made, after, stack, model, effort)
    if id is None:
        raise store.Refused("give the task a short name, with --id")
    return write_new(repo, id, type, task, sources, after, stack, model, effort)


@store.alone
def add_ready_made(repo, ready_made, after, stack, model, effort):
    """Only this kind is added alone, so that two presses can't queue two: decisions.hand_over() adds the others while it holds a lock
    of its own, which remove() takes the other way round."""
    made, config = readymade.one(ready_made), store.load_config()
    about_repo(config, repo)
    readymade.refuse_second(config, ready_made, made, repo)
    now, room = datetime.now(), 60 - len(f"{slug(repo)}--31-dec")  # as long as a name may be. What is cut is never the day
    id = f"{slug(repo)}-{slug(made['name'])[:max(room, 10)].rstrip('-')}-{now.day}-{now:%b}".lower()
    chosen = made["orchestrator"]
    return write_new(repo, id, made["type"], made["task"], made["sources"], after, stack, model or chosen.get("model"), effort or chosen.get("effort"), ready_made)


def undo(name):
    """Takes a task back that was queued just now. Not one that began since: remove() would give up its work if it is paused."""
    if any(name in (c["task"], *c.get("group", {})) for c in store.events("claim")):
        raise store.Refused("it has started, so it can't be taken back")
    return remove(name)


def about_repo(config, repo):
    about = next((r for r in config["repos"] if r["name"] == repo), None)
    if not about:
        raise store.Refused(f"{repo} is not in config.json. Known: {', '.join(r['name'] for r in config['repos'])}")
    return about


def write_new(repo, id, type, task, sources, after, stack, model, effort, ready_made=None):
    if not type:
        gives = "".join(f"\n  {name:9} {what}" for name, what in taskfile.TYPES.items())
        raise store.Refused(f"say what type of task it is, with --type. What each gives:{gives}")
    if problem := taskfile.unknown_type(type):
        raise store.Refused(problem)
    config = store.load_config()
    about = about_repo(config, repo)
    model, effort = model or config["orchestrator"]["model"], effort or config["orchestrator"]["effort"]
    if problem := taskfile.model_problem(about, model, effort):
        raise store.Refused(problem)
    check_after(config, after)
    sources = [tidy(s) for s in sources]
    if problem := taskfile.type_problem(type, sources):
        raise store.Refused(problem)
    if not (task := task if task.strip() else taskfile.written_text(type, sources)):
        raise store.Refused("the task is empty: say what to do")
    waits = check_sources(config, repo, sources)
    base = id if ready_made else slug(id)  # that one is safe already, and its day must not be cut
    if not base:
        raise store.Refused("the name needs letters a to z or digits")
    known, name, n = known_tasks(), base, 2
    while name in known:
        name, n = f"{base}-{n}", n + 1
    data = {"type": type, "repo": repo, "task": task, "sources": sources, "queued": datetime.now().replace(microsecond=0)}
    if ready_made:
        data["ready_made"] = ready_made
    if after:
        data["after"] = after
        if stack is None:  # not said, so as the owner set it. Only a task in the same repo leaves a branch to start from
            claims = store.events("claim")
            repos = {n: e["repo"] for e in claims for n in (e["task"], *e.get("group", {}))} | {t["id"]: t["repo"] for t in taskfile.load_tasks(config)}
            stack = config["features"]["stack_by_default"] and repo in {repos.get(a) for a in after}
        if stack:
            data["stack"] = True
    auto_merge.turn(name, data, False)  # a task removed earlier may have left its switch on under this name
    taskfile.write_task(name, data | {"orchestrator": {"model": model, "effort": effort}})
    return {"queued": name, "file": str(store.QUEUE / f"{name}.toml"), "model": model, "effort": effort,
            "stack": data.get("stack", False), "waits_for_main": waits}


@store.alone
def edit(name, type=None, task=None, sources=None, after=None, stack=None, model=None, effort=None, by_itself=None):
    """Changes what is given and leaves the rest. Its repo and name stay: its history hangs on them. `by_itself` is the switch
    to merge by itself, which only the page gives. Without it, a new type, text or source turns that off."""
    config = store.load_config()
    queued = {t["id"]: t for t in taskfile.load_tasks(config)}
    old = queued.get(name)
    if not old:
        raise store.Refused(f"no task called {name} is in the queue")
    if history.is_busy(config, name):
        raise store.Refused("that task is running")
    if name in history.sent():
        raise store.Refused("changes were sent to that task. Take them back first")
    if paused(queued, name):
        raise store.Refused("that task is paused. Run it now to go on, or remove it to give up what it was doing")
    if group := old.get("in_group"):
        if (busy := history.is_busy(config, group)) or paused(queued, group):
            raise store.Refused(f"that task is in the group {group}, which is {'running' if busy else 'paused'}")
    if "group" in old and (type is not None or sources is not None or after is not None or stack is not None):
        raise store.Refused("those belong to the tasks of a group. It has only a text, a model and an effort")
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
    if "group" in data:  # its text is only what holds for all of its tasks, so it can be empty
        if task is not None and task.strip() != data.get("task", "").strip():
            if task.strip():
                data["task"] = task
            else:
                del data["task"]
    elif task is not None and task.strip() != data["task"].strip():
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
        check_after(config, set(after) - set(had))
        ahead = list(after)
        for before_it in ahead:  # grows as it goes: everything the task would wait for
            if before_it == name:
                raise store.Refused(f"{name} would wait for itself")
            ahead += [a for a in queued.get(before_it, {}).get("after", []) if a not in ahead]
        if after != had:
            data["after"] = after
            waits = {i: t.get("after", []) for i, t in queued.items() if "group" not in t} | {name: after}
            grouped = {m["id"]: t["id"] for t in queued.values() if "members" in t for m in t["members"]}
            for g in (t for t in queued.values() if "members" in t):
                if outside := taskfile.between(waits, [m["id"] for m in g["members"]], grouped):
                    raise store.Refused(f"then the group {g['id']} could never start: one of its tasks would wait for "
                                        f"{outside}, which waits for one of them")
    if stack is not None:
        data["stack"] = stack
    if not data.get("stack") or not data.get("after"):  # waiting is the default
        data.pop("stack", None)
    given = {k: v for k, v in (("model", model), ("effort", effort)) if v is not None}
    if "group" in old:  # an empty one is worked out from its tasks again
        chosen = {k: v for k, v in (data.pop("orchestrator", {}) | given).items() if v}
        usable = [m for m in old["members"] if not m["problem"]]
        leads = (taskfile.strongest(usable) if usable else config["orchestrator"]) | chosen
    else:
        leads = {k: given.get(k) or old[k] for k in ("model", "effort")}
        chosen = data.get("orchestrator", {}) | {k: v for k, v in leads.items() if v != old[k]}
    if problem := taskfile.model_problem(repo, leads["model"], leads["effort"]):
        raise store.Refused(problem)
    if chosen:
        data["orchestrator"] = chosen
    off = by_itself is None and auto_merge.is_on(old) and auto_merge.lines()[name]["of"] != auto_merge.of_file(data)
    if by_itself is not None or off:  # also so that it stays off when the old text comes back
        auto_merge.turn(name, data, bool(by_itself))
    if json.dumps(data, default=str) == before:
        return {"edited": None, "reason": "nothing changed"}
    taskfile.write_task(name, data)
    return {"edited": name} | ({"auto_merge": "It doesn't merge by itself any more, as it says something else now. The page can switch that on again"} if off else {})


def paused(queued, name):
    """Whether it is paused in a session that its file still fits."""
    held, task = history.paused().get(name), queued.get(name)
    return bool(held and task and held["version"] == taskfile.version(task.get("whole", task.get("text")), history.retries(name)))


@store.alone
def order(names):
    here = {p.stem for p in store.QUEUE.glob("*.toml")}
    if unknown := [n for n in names if n not in here]:
        raise store.Refused(f"no task called {unknown[0]} is in the queue")
    for task in taskfile.load_tasks(store.load_config()):
        if task["id"] in names:
            refuse_grouped(task, "order")
    whole = list(dict.fromkeys([*names, *(n for n in store.load_order() if n in here)]))
    store.save_order(whole)
    return {"order": whole}


@store.alone
def retry(name, session=None, words=""):
    """A fresh start, whose brief has the owner's words. With the session of its last run, it goes on in that, which is told only those."""
    found = look.survey(store.load_config())
    task = next((t for t in found.tasks if t["id"] == name), None)
    if not task:
        raise store.Refused(f"no task called {name} is in the queue")
    refuse_grouped(task, "retry")
    if task["state"].kind not in look.STUCK:
        raise store.Refused(f"{name} isn't stuck: {task['state']}")
    words = words.strip()
    if session:
        if why := found.no_going_on(task):
            raise store.Refused(f"it can't go on in its session. {why}")
        if found.last[name]["session"] != session:
            raise store.Refused(f"{name} has run again since. Reload the page")
        if not words:
            raise store.Refused("say what the session is told")
    version = taskfile.version(task["whole"], history.retries(name) + 1)
    store.append({"type": "retry", "task": name} | ({"session": session} if session else {}) | ({"words": words, "version": version} if words else {}))
    return {"retried": name}


@store.alone
def remove(name):
    config = store.load_config()
    file = store.QUEUE / f"{name}.toml"
    if name not in {p.stem for p in store.QUEUE.glob("*.toml")}:
        raise store.Refused(f"no task called {name} is in the queue")
    if history.is_busy(config, name):
        raise store.Refused("that task is running")
    if name in history.sent():  # the task itself is done
        decisions.take_back(name)
        return {"removed": name, "kept_as": str(store.FINISHED / file.name)}
    queued = taskfile.load_tasks(config)
    task = next(t for t in [*queued, {"id": name}] if t["id"] == name)
    if "group" in task:
        raise store.Refused(f"{name} is a group, and removing it would take several tasks out. Break it up first, with ungroup")
    if needing := [t["id"] for t in queued if "group" not in t and name in t.get("after", [])]:
        raise store.Refused(f"first remove {', '.join(needing)}, which would wait for {name} forever")
    if "in_group" in task:
        ungroup(name)
    kept = put_out(name)
    if name in (names := store.load_order()):  # a later task may get this name
        store.save_order([n for n in names if n != name])
    decisions.let_go(name)
    return {"removed": name, "kept_as": str(kept)}


@store.alone
def restore(kept):
    """Puts a removed task back into the queue, at the end of the line. `kept` is the name of its file in the removed folder."""
    found = re.fullmatch(r"(.+)-(\d{8}-\d{6})\.toml", kept)
    file = store.REMOVED / kept
    if not found or "/" in kept or not file.is_file():
        raise store.Refused("there is no removed task to put back under that name")
    name, removed = found[1], datetime.strptime(found[2], "%Y%m%d-%H%M%S").astimezone()
    # Not by known_tasks(), which would refuse every task that ever ran.
    claimed = any(name in (c["task"], *c.get("group", {})) and datetime.fromisoformat(c["at"]) >= removed
                  for c in store.events("claim", adopted=True))
    if claimed or (store.QUEUE / f"{name}.toml").exists():
        raise store.Refused(f"a task called {name} is in the queue again")
    names = line(store.load_config())
    try:
        os.link(file, store.QUEUE / f"{name}.toml")  # unlike a rename, it fails if one was written there since the check
    except FileExistsError:
        raise store.Refused(f"a task called {name} is in the queue again") from None
    file.unlink()
    store.save_order([*(n for n in names if n != name), name])
    return {"restored": name}


def put_out(name):
    """Moves a task's file out of the queue, and returns where it is kept."""
    store.REMOVED.mkdir(exist_ok=True)
    kept = store.REMOVED / f"{name}-{datetime.now():%Y%m%d-%H%M%S}.toml"
    (store.QUEUE / f"{name}.toml").rename(kept)
    return kept


def line(config):
    """The names in the order the owner sees them: what is ready to run, then the rest that they had put in order."""
    ready = [t["id"] for t in plan([t for t in look.look(config) if t["state"].kind == look.Kind.READY], store.events("claim"),
                                   f"{datetime.now():%Y-%m-%d}")]
    return list(dict.fromkeys([*ready, *store.load_order()]))


def respot(names, gone, instead):
    """The line with `instead` where the first of `gone` stood."""
    at = min(names.index(n) for n in gone if n in names)
    rest = [n for n in names if n not in gone]
    return [*rest[:at], *instead, *rest[at:]]


GROUP_STUCK = {look.Kind.RUNNING: "is running", look.Kind.PAUSED: "is paused", look.Kind.HELD: "is paused"}


def unfit(task):
    """Why a task, or a group, can't go into a group now: what follows its name. Or None."""
    state = task["state"]
    if state.kind == look.Kind.PROBLEM:
        return f"can't be used: {state}"
    if state.kind in GROUP_STUCK:
        return f"{GROUP_STUCK[state.kind]}, and has a session of its own"
    if task.get("round") or task.get("paused") or task.get("again"):
        return "has a session of its own"
    if state.kind in look.STUCK:
        return f"waits for you: {state}. Try it again or edit it first"
    if "group" not in task and any(github.PR_URL.match(s) for s in task["sources"]):
        return "works on a PR that is there already, which a group can't hold yet"
    return None


def gather(config, seen, names):
    """What a group of these would be made of: (the groups among them, all its tasks). Refuses what can't be one group."""
    members, joined = [], []
    for name in dict.fromkeys(names):
        found = seen.get(name)
        if not found:
            raise store.Refused(f"no task called {name} is in the queue")
        if history.is_busy(config, name):  # its script may be gone while its worker still is at it
            raise store.Refused(f"{name} is running, and has a session of its own")
        if "group" in found:
            joined.append(found)
            members += [seen[m] for m in found["group"] if m in seen]
        else:
            refuse_grouped(found, "name")
            members.append(found)
    members = list({m["id"]: m for m in members}.values())
    for t in [*joined, *(m for m in members if not m.get("in_group"))]:
        if why := unfit(t):
            raise store.Refused(f"{t['id']} {why}")
    if len(members) < 2:
        raise store.Refused("a group needs two tasks or more")
    if len(repos := {m["repo"] for m in members}) > 1:
        raise store.Refused(f"one group works in one repo, and these are of {' and '.join(sorted(repos))}")
    after = {i: t.get("after", []) for i, t in seen.items() if "group" not in t}
    elsewhere = {m: t["id"] for t in seen.values() if "members" in t and t not in joined for m in t["group"]}
    if outside := taskfile.between(after, [m["id"] for m in members], elsewhere):
        raise store.Refused(f"they can't start as one group: one of them waits for {outside}, which waits for another. Add {outside} to it")
    return joined, members


def draft(config, members, chosen):
    """The group that these tasks would be, as load_tasks() gives one. `chosen` is what is set for the group itself."""
    repo = members[0]["repo"]
    made = {"id": "", "repo": repo, "text": "", "chosen": chosen}
    if problem := taskfile.lead(next(r for r in config["repos"] if r["name"] == repo), made, members):
        raise store.Refused(problem)
    return made


def would_be(names):
    """What group() would make of these, without making it. It refuses what group() refuses."""
    config = store.load_config()
    found = look.survey(config)
    joined, members = gather(config, {t["id"]: t for t in found.tasks}, names)
    made = draft(config, members, joined[0]["chosen"] if joined else {})
    return made | {"held_by": found.held_by(made)}


@store.alone
def group(names, task=None, model=None, effort=None):
    """Makes one group of these tasks, in this order. Where one of the names is a group, the others join it."""
    config = store.load_config()
    seen = {t["id"]: t for t in look.look(config)}
    joined, members = gather(config, seen, names)
    into = joined[0] if joined else None
    repo, ids = members[0]["repo"], [m["id"] for m in members]
    name = into["id"] if into else None
    if not name:
        base = slug(f"{repo}-group-{ids[0].removeprefix(f'{repo}-')}")
        known, name, n = known_tasks(), base, 2
        while name in known:
            name, n = f"{base}-{n}", n + 1
    data = tomllib.loads(into["text"]) if into else {"repo": repo, "queued": datetime.now().replace(microsecond=0)}
    data["group"] = ids
    if task is not None:
        data["task"] = task
    if not data.get("task", "").strip():
        data.pop("task", None)
    chosen = data.get("orchestrator", {}) | {k: v for k, v in (("model", model), ("effort", effort)) if v}
    if chosen:
        data["orchestrator"] = chosen
    draft(config, members, chosen)
    stands, gone = line(config), [*ids, *(g["id"] for g in joined)]
    ordered = store.load_order()
    taskfile.write_task(name, data)
    for other in joined:
        if other["id"] != name:
            put_out(other["id"])
    if set(gone) & set(ordered):  # else it counts as queued when its oldest task was
        store.save_order(respot(stands, gone, [name]))
    made = next(t for t in look.look(config) if t["id"] == name)
    return {"grouped": name, "tasks": [m["id"] for m in made["members"]], "model": made["model"], "effort": made["effort"],
            "state": made["state"].text, "warnings": groups.warnings(made, str)}


@store.alone
def arrange(name, names):
    """Puts the tasks of a group in this order. What one of them needs still goes first, so the answer has the order it got."""
    config = store.load_config()
    queued = {t["id"]: t for t in taskfile.load_tasks(config)}
    group = queued.get(name, {})
    if "members" not in group:
        raise store.Refused(f"no group called {name} is in the queue")
    if group["problem"]:
        raise store.Refused(f"{name} can't be used: {group['problem']}")
    if (busy := history.is_busy(config, name)) or paused(queued, name):
        raise store.Refused(f"that group is {'running' if busy else 'paused'}")
    now = {m["id"]: m for m in group["members"]}
    wanted = dict.fromkeys([*(n for n in names if n in now), *now])  # one may have joined since the page was read
    ids = [m["id"] for m in taskfile.in_order([now[n] for n in wanted])]
    if ids != list(now):  # a changed file is a fresh start
        taskfile.write_task(name, tomllib.loads(group["text"]) | {"group": ids})
    return {"order": ids}


@store.alone
def ungroup(name):
    """A group is broken up, and its tasks are back in line where it was. A task is taken out, and stands right after it."""
    config = store.load_config()
    queued = {t["id"]: t for t in taskfile.load_tasks(config)}
    task = queued.get(name)
    if not task or "group" not in task and "in_group" not in task:
        raise store.Refused(f"{name} is neither a group nor in one")
    group = name if "group" in task else task["in_group"]
    if name in history.sent():
        raise store.Refused("changes were sent to that group. Take them back first")
    if history.is_busy(config, group):
        raise store.Refused("that group is running")
    if group != name and paused(queued, group):
        raise store.Refused(f"the group {group} is paused. Break it up to give up its session")
    data = tomllib.loads(queued[group]["text"])
    ids = [i for i in data["group"] if i in queued]
    left = [] if group == name else [i for i in ids if i != name]
    if len(left) > 1:
        waits = {i: t.get("after", []) for i, t in queued.items() if "group" not in t}
        grouped = {m["id"]: t["id"] for t in queued.values() if "members" in t for m in t["members"]}
        if outside := taskfile.between(waits, left, {k: v for k, v in grouped.items() if k != name}):
            raise store.Refused(f"without {name} the group {group} could never start: it would wait for {outside}, "
                                "which waits for one of its tasks. Break it up instead")
    stands = line(config)
    if len(left) < 2:
        put_out(group)
        instead = [*left, name] if left else ids
    else:
        taskfile.write_task(group, data | {"group": left})
        instead = [group, name]
    if group in stands:
        store.save_order(respot(stands, [group, *ids], instead))
    return {"ungrouped": name, "tasks": ids if group == name else [name], "group": group if len(left) > 1 else None}
