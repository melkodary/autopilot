"""The mockups in a task's PR: the .html files it adds or changes under a mockups/ folder, read without checking anything out.

A mockup is code that a worker wrote, so ui.py serves it with SANDBOX. That gives it an origin of its own: the page's
actions refuse it, and it can't read what the page's other addresses say. It can't even ask them, as it may only load
from https, and the page isn't on that.
"""
import re
from pathlib import Path

import github
import history
import shell

SANDBOX = "sandbox allow-scripts; default-src https: data: blob: 'unsafe-inline' 'unsafe-eval'"
IS_ONE = re.compile(r"(?:.*/)?mockups/.+\.html", re.I)
found = {}  # {the link of a PR: its mockups as they were last listed}


def work(config, task):
    """(the repo on this Mac, the link of the PR) of a task that has one, or None."""
    result = history.last_results().get(task) or {}
    pr = result.get("pr") or ""
    return (Path(config["root"]) / result["repo"], pr) if github.PR_URL.fullmatch(pr) else None


def on_github(pr):
    _, _, _, owner, name, _, number = pr.split("/")
    return f"repos/{owner}/{name}", number


def of(config, task):
    """[{path, blob}] of this task's PR as it is now, also once it is merged. None if GitHub can't be read."""
    if not (at := work(config, task)):
        return []
    repo, pr = at
    name, number = on_github(pr)
    code, out = shell.gh(repo, "api", f"{name}/pulls/{number}/files", "--paginate", "--jq", ".[] | [.status, .sha, .filename] | @tsv")
    if code:
        return None
    files = [line.split("\t", 2) for line in out.splitlines()]
    found[pr] = [{"path": path, "blob": blob} for how, blob, path in files if how != "removed" and IS_ONE.fullmatch(path)]
    return found[pr]


def read(config, task, blob):
    """The text of this mockup, or None if it isn't one of this task's. The worker made it on this Mac, so git mostly has
    it. GitHub keeps it too, also after the branch is deleted."""
    if not (at := work(config, task)):
        return None
    repo, pr = at
    if not any(m["blob"] == blob for m in found.get(pr) or of(config, task) or []):
        return None
    code, text = shell.git(repo, "cat-file", "blob", blob)
    if code:
        code, text = shell.gh(repo, "api", f"{on_github(pr)[0]}/git/blobs/{blob}", "-H", "Accept: application/vnd.github.raw+json")
    return None if code else text
