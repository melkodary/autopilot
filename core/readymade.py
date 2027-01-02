"""Ready-made tasks: a text that is kept in a file, to queue with one press for any repo. And where each is for a repo.

The examples are in `ready-made/`, and the owner's own in `local/ready-made/`. Of two with one file name the owner's counts. That name,
without its ending, is what a task made from it keeps as `ready_made`. What the owner removed is in `local/ready-made/removed/`, and an
example with a file there isn't shown.
"""
import re
import tomllib
from datetime import datetime
from pathlib import Path

import github
import history
import store
import taskfile

FOLDERS = EXAMPLES, OWN = store.ROOT / "ready-made", store.LOCAL / "ready-made"
REMOVED = OWN / "removed"
TYPES = ("research", "spec", "custom")
FIELDS = {"name", "gives", "type", "task", "sources", "orchestrator"}
LONGEST = {"name": 40, "gives": 60}
DIFFERS = {"build": "a build needs a spec", "review": "a review needs a PR"}


def problem(data):
    """What is wrong with what is in a file, or None."""
    if unknown := set(data) - FIELDS:
        return f"unknown field: {', '.join(sorted(unknown))}"
    for key, most in LONGEST.items():
        if not isinstance(data.get(key, ""), str) or len(data.get(key, "")) > most:
            return f"{key} must be text of at most {most} characters"
    if not re.search("[a-z0-9]", data.get("name", ""), re.I):
        return "name needs a letter a to z or a digit"
    kind = data.get("type")
    if not isinstance(kind, str) or kind not in (*TYPES, *DIFFERS):
        return f"type must be one of {', '.join(TYPES)}"
    if kind in DIFFERS:
        return f"{DIFFERS[kind]}, which is another one each time, so it can't be ready-made"
    chosen = data.get("orchestrator", {})
    if isinstance(chosen, dict) and (unknown := set(chosen) - {"model", "effort"}):  # also what was written below it by mistake
        return f"unknown field in orchestrator: {', '.join(sorted(unknown))}"
    if wrong := taskfile.field_problem({k: v for k, v in data.items() if k not in LONGEST} | {"repo": "any"}):
        return wrong
    return taskfile.model_problem({}, chosen.get("model", taskfile.MODELS[0]), chosen.get("effort", taskfile.EFFORTS[0]))


def read(path):
    try:
        text = path.read_text()
        data = tomllib.loads(text)
    except (OSError, ValueError) as err:
        return {"file": str(path), "problem": f"can't read the file: {err}"}
    if wrong := problem(data):
        return {"file": str(path), "problem": wrong}
    return {"file": str(path), "problem": None, "name": data["name"].strip(), "gives": data.get("gives", "").strip(),
            "type": data["type"], "task": data["task"].strip(), "sources": data.get("sources", []), "orchestrator": data.get("orchestrator", {}), "text": text}


def files(folder):
    return {f.stem: f for f in folder.glob("*.toml") if not f.name.startswith(".")}  # an editor's own files


def same_as(ids):
    """Whether a file has one of these names. macOS takes two names that differ only in case for one file."""
    names = {id.casefold() for id in ids}
    return lambda id: id.casefold() in names


def every():
    """{its id: its fields, or only its file and its `problem`}, in the order of their names."""
    own = files(OWN)
    hidden = same_as([*files(REMOVED), *own])
    found = {id: read(file) for id, file in ({id: f for id, f in files(EXAMPLES).items() if not hidden(id)} | own).items()}
    if "new" in found:
        found["new"] = {"file": found["new"]["file"], "problem": "give the file another name than new.toml: the page has its form for a new one at that address"}
    return dict(sorted(found.items(), key=lambda f: (f[1].get("name", f[0]).casefold(), f[0])))


def one(id):
    """The ready-made task with this id, which is only ever looked up. So nothing outside the folders is read."""
    found = every().get(id)
    if not found:
        raise store.Refused(f"there is no ready-made task called {id}")
    if found["problem"]:
        raise store.Refused(f"the ready-made task {id} can't be used: {found['problem']}")
    return found


def removed():
    """The examples that the owner removed and can put back: {the example's id: the file that is kept of it}."""
    kept, has_own = {id.casefold(): f for id, f in files(REMOVED).items()}, same_as(files(OWN))
    return {id: kept[id.casefold()] for id in files(EXAMPLES) if id.casefold() in kept and not has_own(id)}


def written(data):
    """The file of a ready-made task. Its text is on lines of its own, as the owner may go on with it by hand."""
    task = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", lambda c: f"\\u{ord(c[0]):04x}", data["task"].replace("\\", "\\\\")).replace('"""', '""\\"')
    lines = [f"{key} = {taskfile.toml(data[key])}" for key in ("name", "gives", "type") if data[key]]
    lines += [f'task = """\n{task}\n"""', f"sources = {taskfile.toml(data['sources'])}"]
    if data["orchestrator"]:
        lines += ["", "[orchestrator]", *(f"{key} = {taskfile.toml(value)}" for key, value in data["orchestrator"].items())]
    return "\n".join([*lines, ""])


def free_id(base):
    """What the file of a new one is called: `base`, or that with a number if it is taken. One that was removed keeps its name, and `new` is an address of the page."""
    taken = same_as(["new", *(id for folder in (*FOLDERS, REMOVED) for id in files(folder))])
    id, n = base, 2
    while taken(id):
        id, n = f"{base}-{n}", n + 1
    return id


def write(id, data):
    if not data["task"]:
        raise store.Refused("the text is empty: say what to do")
    if wrong := problem(data):
        raise store.Refused(wrong)
    OWN.mkdir(parents=True, exist_ok=True)
    store.write_whole(OWN / f"{id}.toml", written(data))


@store.alone
def add(data, base):
    """Writes a new one, and returns its id. `base` is its name as a file can have it."""
    id = free_id(base)
    write(id, data)
    return id


@store.alone
def edit(id, data, is_same):
    """Writes the owner's text for this one, if `is_same` says of its file's text that it is what the owner began with.
    An example is never changed: the owner gets a file of their own, which counts from then on."""
    now = every().get(id)
    if not now:
        raise store.Refused("this ready-made task was removed elsewhere since you began. What you typed is still here")
    if now["problem"] or not is_same(now["text"]):
        raise store.Refused("this file was changed elsewhere since you began. What you typed is still here")
    if any(now[key] != value for key, value in data.items()):  # else an example goes on following updates, and a file keeps its comments
        write(id, data)


@store.alone
def remove(id):
    """Moves the owner's file to `removed/`, or copies the example there. One that is there already gets the date in its name."""
    found = every().get(id)
    if not found:
        raise store.Refused(f"there is no ready-made task called {id}")
    REMOVED.mkdir(parents=True, exist_ok=True)
    file, kept = Path(found["file"]), REMOVED / f"{id}.toml"
    if kept.exists():
        base = older = f"{id}-{datetime.now():%Y%m%d-%H%M%S}"
        n = 2
        while (REMOVED / f"{older}.toml").exists():
            older, n = f"{base}-{n}", n + 1
        kept.rename(REMOVED / f"{older}.toml")
    if file.parent == OWN:
        file.rename(kept)
    else:
        store.write_whole(kept, file.read_text())


@store.alone
def put_back():
    """All examples that were removed, as the owner left them. One that is as the example is now has no file of its own, so that it follows updates."""
    examples = files(EXAMPLES)
    for id, file in removed().items():
        if file.read_bytes() == examples[id].read_bytes():
            file.unlink()
        else:
            file.rename(OWN / file.name)


def listing():
    found = every().items()
    return {"ready_made": [{"id": id, **{k: m[k] for k in ("name", "gives", "type", "file")}} for id, m in found if not m["problem"]],
            "cannot_be_used": [{"id": id, **{k: m[k] for k in ("problem", "file")}} for id, m in found if m["problem"]]}


def queued():
    """{(ready-made, repo): the task in the queue that was made from it}. Also one whose file was broken by hand since."""
    found = {}
    for path in store.QUEUE.glob("*.toml"):
        try:
            data = tomllib.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(data.get("ready_made"), str) and isinstance(data.get("repo"), str):
            found[data["ready_made"], data["repo"]] = path.stem
    return found


def places(config):
    """{(ready-made, repo): {"task": the one that is queued, runs or waits for the owner, or its group, "last": when it last ran, as the
    ledger has it}}, each only if there is one. It is meant for a github.reading(shown=True): GitHub is asked nothing."""
    found, refs, root = {}, {}, Path(config["root"])
    groups = {t["id"]: t["in_group"] for t in taskfile.load_tasks(config) if t.get("in_group")}
    here = queued()  # before the ledger: a run that ends writes its result first and then moves its file, so it is in one of them
    left = {e["session"] for e in store.events("leave")}
    for r in history.last_results().values():
        for id in {r.get("ready_made"), *r.get("ready_mades", {}).values()} - {None}:
            place = found.setdefault((id, r["repo"]), {})
            place["last"] = max(place.get("last", ""), r["at"])
        if r.get("ready_made") and r["status"] == "done" and (
                r["session"] not in left if r.get("only_report") else github.outcome(root, refs, r) == "open"):
            found[r["ready_made"], r["repo"]]["task"] = r.get("of") or r["task"]
    for key, task in here.items():
        found.setdefault(key, {})["task"] = groups.get(task, task)
    return found


def refuse_second(config, id, made, repo):
    """One at a time for each repo, or two would make the same changes."""
    with github.reading(shown=True, part=True):
        task = places(config).get((id, repo), {}).get("task")
    if task:
        raise store.Refused(f"\u201c{made['name']}\u201d is there for {repo} already: {task} is in the queue or waits for you")
