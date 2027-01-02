"""One task file in local/queue/: what may be in it, and how it is read and written.

A group is a task whose work is other tasks. Its file names them in `group`, and theirs stay as they are.
"""
import hashlib
import json
import re
import tomllib

import github
import history
import say
import store

MODELS = ("fable", "opus", "sonnet", "haiku")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
LINK = re.compile(r"https?://\S+")
# What a task can be, and what each gives. Each has its brief in agents/types/.
TYPES = {"research": "a file in docs/research/ with what was found, and where",
         "spec": "a spec file, with mockups if it has a screen",
         "build": "the working change, from a spec in its sources",
         "review": "fixes pushed to the branch of an open PR in its sources",
         "custom": "whatever the task says it should be"}


def models(config):
    """What the page offers, with the owner's own default if that is another one."""
    return list(dict.fromkeys([*MODELS, config["orchestrator"]["model"]]))


def model_problem(repo, model, effort):
    if model not in MODELS and not re.fullmatch(r"claude-[a-z0-9.-]+", model):
        return f"unknown model {model}"
    if effort not in EFFORTS:
        return f"unknown effort {effort}"
    if any(name in model for name in repo.get("not_as_orchestrator", [])):
        return f"{repo['name']}'s guide does not let {model} implement"
    return None


def rank(model):
    """0 is the strongest. A full name ranks by the family in it, and an unknown one as the strongest."""
    return next((i for i, family in enumerate(MODELS) if family in model), 0)


def is_group(data):
    names = data.get("group")
    return isinstance(names, list) and len(names) > 0 and all(isinstance(n, str) for n in names)


def uses(task):
    """Every model that works on this task: who leads it, and for a group what its tasks are set to."""
    return [task["model"], *(m["model"] for m in task.get("members") or [])]


def unknown_type(type):
    return None if type in TYPES else f"unknown type {type}: use one of {', '.join(TYPES)}"


def type_problem(type, sources):
    """Why a task of this type can't be done with these sources, or None. One without a type has no rules."""
    if not type:
        return None
    if problem := unknown_type(type):
        return problem
    if type == "build" and not sources:
        return "a build needs its spec in the sources. For a change without one, use custom"
    if type == "review" and not any(github.PR_URL.match(s) for s in sources):
        return "a review needs the link of a GitHub PR in its sources"
    return None


def written_text(type, sources):
    """The text of a task whose owner left it empty, if its type says enough by itself. Else nothing."""
    if type == "build":
        return "Build this spec."
    if type == "review":
        return "Review this PR and fix the real problems."
    return "Write a spec for the idea in the sources." if type == "spec" and sources else ""


def field_problem(data):
    """What is wrong with a task file's fields, which the owner may have edited by hand."""
    grouped = "group" in data
    fields = {"repo", "task", "queued", "orchestrator"} | ({"group"} if grouped else {"type", "sources", "after", "stack", "ready_made"})
    if unknown := set(data) - fields:
        return f"unknown field: {', '.join(sorted(unknown))}"
    if grouped and not is_group(data):
        return 'group must be a list of tasks, such as ["a", "b"]'
    for key in ("repo",) if grouped and "task" not in data else ("repo", "task"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            return f"{key} must be text"
    for key in ("type", "ready_made"):
        if not isinstance(data.get(key, ""), str):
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


def combined(text, members):
    """What a group's version is worked out from: its own file and those of its tasks. Of a task it is its file."""
    return text + "".join(members)


def whole_text(name):
    """combined() as the files are now."""
    text = (store.QUEUE / f"{name}.toml").read_text()
    try:
        names = tomllib.loads(text).get("group")
    except ValueError:
        return text
    if not is_group({"group": names}) or name in history.sent():
        return text
    files = (store.QUEUE / f"{n}.toml" for n in dict.fromkeys(names))
    return combined(text, (f.read_text() for f in files if f.exists()))


def load_tasks(config):
    """Every task file, oldest first. One that can't be used carries a `problem`."""
    repos, tasks = {r["name"]: r for r in config["repos"]}, []
    for path in store.QUEUE.glob("*.toml"):
        task = {"id": path.stem, "repo": None, "queued": ""}
        tasks.append(task)
        try:
            text = path.read_text()
            data = tomllib.loads(text)
            if is_group(data):  # also with a problem, so that its tasks wait with it
                task |= {"group": list(dict.fromkeys(data["group"])), "queued": str(data.get("queued", "")), "text": text}
            if problem := field_problem(data):
                task["problem"] = f"can't use the task file: {problem}"
                continue
            chosen = config["orchestrator"] | data.get("orchestrator", {})
            task |= {"type": data.get("type", ""), "repo": data["repo"], "instruction": data.get("task", ""), "sources": data.get("sources", []),
                     "queued": str(data.get("queued", "")), "after": data.get("after", []),
                     "stack": data.get("stack", False), "model": chosen["model"], "effort": chosen["effort"], "text": text,
                     "whole": text, "chosen": data.get("orchestrator", {}), "ready_made": data.get("ready_made")}
            task["stacks"] = set(task["after"]) if task["stack"] else set()  # of `after`, those it may start from the open PR of
        except (OSError, ValueError) as err:
            task["problem"] = f"can't read the task file: {err!r}"
            continue
        repo = repos.get(task["repo"])
        task["problem"] = None if repo and "group" in task else \
            model_problem(repo, task["model"], task["effort"]) if repo else "repo not in config.json"
        if not task["problem"] and (problem := type_problem(task["type"], task["sources"])):
            task["problem"] = f"can't use the task file: {problem}"
    join_groups(repos, tasks)
    return sorted(tasks, key=lambda t: (t["queued"], t["id"]))


def join_groups(repos, tasks):
    """Gives each group what its tasks have, and marks them as in it. A name with no file is passed over, and a group
    with one task left is no group, so that task runs on its own."""
    by_id = {t["id"]: t for t in tasks}
    sent = history.sent()
    for g in sorted((t for t in tasks if "group" in t), key=lambda t: (t["queued"], t["id"])):
        if g["id"] in sent:  # done: what is left of it is its session, and its tasks are finished
            continue
        members = [by_id[n] for n in g["group"] if n in by_id]
        if len(members) < 2:
            tasks.remove(g)
            continue
        problem = g.get("problem") or next((why for m in members if (why := member_problem(g, m))), None)
        title = say.group_title([m["id"] for m in members], g["repo"] or members[0]["repo"] or "")
        for m in members:
            if "in_group" not in m:
                m |= {"in_group": g["id"], "group_title": title, "group_problem": problem}
        if not problem:
            problem = lead(repos[g["repo"]], g, members)
        g |= {"problem": problem, "title": title}
        g.setdefault("members", members)


def member_problem(group, member):
    name = member["id"]
    if "group" in member:
        return f"{name} is a group itself"
    if member.get("in_group"):
        return f"{name} is in another group"
    if member["problem"]:
        return f"{name}: {member['problem']}"
    if member["repo"] != group["repo"]:
        return f"{name} is a task of {member['repo']}, and a group is for one repo"
    if any(github.PR_URL.match(s) for s in member["sources"]):
        return f"{name} works on a PR that is there already, which a group can't hold yet"
    return None


def between(after, names, groups=None):
    """A task outside these that one of them waits for, and that waits for one of them, or None. `after` is
    {task: what it waits for}, and `groups` is {task: the other group it is in}, which waits as one. Such a group
    could never start."""
    node = {t: g for t, g in (groups or {}).items() if t not in names}
    joined = {}
    for task, befores in after.items():
        here = joined.setdefault(node.get(task, task), [])
        here += [node.get(b, b) for b in befores if node.get(b, b) != node.get(task, task)]
    after = joined

    def reach(start):
        found = list(after.get(start, []))
        for name in found:  # grows as it goes
            found += [a for a in after.get(name, []) if a not in found]
        return found
    return next((o for n in names for o in reach(n) if o not in names and set(reach(o)) & set(names)), None)


def in_order(members):
    """As given, but what one of them needs goes first."""
    left, found = list(members), []
    while left:
        names = {m["id"] for m in left}
        found.append(left.pop(next((i for i, m in enumerate(left) if not names & set(m["after"]) - {m["id"]}), 0)))
    return found


def strongest(members):
    """The strongest model and the highest effort that is set for any of these tasks."""
    return {"model": min((m["model"] for m in members), key=rank), "effort": max((m["effort"] for m in members), key=EFFORTS.index)}


def lead(repo, group, members):
    """What the group takes from its tasks. Returns its problem, or None."""
    names = [m["id"] for m in members]
    members = in_order(members)
    outside = list(dict.fromkeys(a for m in members for a in m["after"] if a not in names))
    leads = strongest(members) | {k: v for k, v in group.get("chosen", {}).items() if v}
    group |= {"members": members, "sources": list(dict.fromkeys(s for m in members for s in m["sources"])), "after": outside,
              "stacks": {a for a in outside if all(m["stack"] for m in members if a in m["after"])},
              "queued": min(m["queued"] for m in members), "model": leads["model"], "effort": leads["effort"],
              "whole": combined(group["text"], (m["text"] for m in (next(x for x in members if x["id"] == n) for n in names)))}
    group["stack"] = bool(group["stacks"])
    return model_problem(repo, leads["model"], leads["effort"])


def write_task(name, data):
    def toml(value):
        if hasattr(value, "isoformat"):  # a date, which TOML writes without quotes
            return value.isoformat()
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = [f"{key} = {toml(data[key])}" for key in ("type", "repo", "group", "task", "sources", "queued", "after", "stack", "ready_made") if key in data]
    if data.get("orchestrator"):
        lines += ["", "[orchestrator]", *(f"{key} = {toml(value)}" for key, value in data["orchestrator"].items())]
    store.QUEUE.mkdir(exist_ok=True)
    store.write_whole(store.QUEUE / f"{name}.toml", "\n".join([*lines, ""]))
