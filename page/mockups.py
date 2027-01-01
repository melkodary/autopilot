"""The mockups in a task's PR: the .html files it adds or changes under a mockups/ folder, read without checking anything out.

A mockup is code that a worker wrote, so ui.py serves it with SANDBOX. That gives it an origin of its own: the page's
actions refuse it, and it can't read what the page's other addresses say. It may only load from https, which the page
isn't on, and ui.py refuses a frame that goes to one of those addresses by itself.
"""
import re
from pathlib import Path

import github
import history
import shell
import store

SANDBOX = "sandbox allow-scripts; default-src https: data: blob: 'unsafe-inline' 'unsafe-eval'"
IS_ONE = re.compile(r"(?:.*/)?mockups/.+\.html", re.I)
found = {}  # {the link of a PR: its mockups as they were last listed}


def work(config, task, number):
    """(the repo on this Mac, the link of the PR) of the task's PR with this number, or None. An earlier run of it may
    have left another PR than the latest."""
    last = history.last_results().get(task)  # also of a task that was done in a group
    for result in [*([last] if last else []), *(e for e in store.events("result") if e["task"] == task)]:
        pr = result.get("pr") or ""
        if github.PR_URL.fullmatch(pr) and pr.endswith(f"/pull/{number}"):
            return Path(config["root"]) / result["repo"], pr
    return None


def on_github(pr):
    _, _, _, owner, name, _, number = pr.split("/")
    return f"repos/{owner}/{name}", number


def of(config, task, number):
    """[{path, blob}] of this PR of the task as it is now, also once it is merged. None if GitHub can't be read."""
    if not (at := work(config, task, number)):
        return []
    repo, pr = at
    name, number = on_github(pr)
    code, out = shell.gh(repo, "api", f"{name}/pulls/{number}/files", "--paginate", "--jq", ".[] | [.status, .sha, .filename] | @tsv")
    if code:
        return None
    files = [line.split("\t", 2) for line in out.split("\n") if line]
    found[pr] = [{"path": path, "blob": blob} for how, blob, path in files if how != "removed" and IS_ONE.fullmatch(path)]
    return found[pr]


def read(config, task, number, blob):
    """The text of this mockup, or None if it isn't one of this task's. The worker made it on this Mac, so git mostly has
    it. GitHub keeps it too, also after the branch is deleted."""
    if not (at := work(config, task, number)):
        return None
    repo, pr = at
    if not any(m["blob"] == blob for m in found.get(pr) or of(config, task, number) or []):
        return None
    code, text = shell.git(repo, "cat-file", "blob", blob)
    if code:
        code, text = shell.gh(repo, "api", f"{on_github(pr)[0]}/git/blobs/{blob}", "-H", "Accept: application/vnd.github.raw+json")
    return None if code else text
