"""One task file in local/queue/: what may be in it, and how it is read and written."""
import hashlib
import json
import re
import tomllib

import store

MODELS = ("fable", "opus", "sonnet", "haiku")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
LINK = re.compile(r"https?://\S+")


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


def write_task(name, data):
    def toml(value):
        if hasattr(value, "isoformat"):  # a date, which TOML writes without quotes
            return value.isoformat()
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = [f"{key} = {toml(data[key])}" for key in ("repo", "task", "sources", "queued", "after", "stack") if key in data]
    if data.get("orchestrator"):
        lines += ["", "[orchestrator]", *(f"{key} = {toml(value)}" for key, value in data["orchestrator"].items())]
    store.QUEUE.mkdir(exist_ok=True)
    store.write_whole(store.QUEUE / f"{name}.toml", "\n".join([*lines, ""]))
