"""Ready-made tasks: a text that is kept in a file, to queue with one press for any repo. And where each is for a repo.

The examples are in `ready-made/`, and the owner's own in `local/ready-made/`. Of two with one file name the owner's counts. That name,
without its ending, is what a task made from it keeps as `ready_made`.
"""
import re
import tomllib
from pathlib import Path

import github
import history
import store
import taskfile

FOLDERS = (store.ROOT / "ready-made", store.LOCAL / "ready-made")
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
        data = tomllib.loads(path.read_text())
    except (OSError, ValueError) as err:
        return {"file": str(path), "problem": f"can't read the file: {err}"}
    if wrong := problem(data):
        return {"file": str(path), "problem": wrong}
    return {"file": str(path), "problem": None, "name": data["name"].strip(), "gives": data.get("gives", "").strip(),
            "type": data["type"], "task": data["task"].strip(), "sources": data.get("sources", []), "orchestrator": data.get("orchestrator", {})}


def every():
    """{its id: its fields, or only its file and its `problem`}, in the order of their names."""
    files = {f.stem: f for folder in FOLDERS for f in folder.glob("*.toml") if not f.name.startswith(".")}  # an editor's own files
    found = {id: read(file) for id, file in files.items()}
    return dict(sorted(found.items(), key=lambda f: (f[1].get("name", f[0]).casefold(), f[0])))


def one(id):
    """The ready-made task with this id, which is only ever looked up. So nothing outside the folders is read."""
    found = every().get(id)
    if not found:
        raise store.Refused(f"there is no ready-made task called {id}")
    if found["problem"]:
        raise store.Refused(f"the ready-made task {id} can't be used: {found['problem']}")
    return found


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
