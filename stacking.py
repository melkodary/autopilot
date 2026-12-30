"""Keeps a PR that was built on another one up to date, once that one changes or is merged.

It only adds a merge commit, as "Update branch" on GitHub does, and never forces a push. What git can't
merge by itself is left for the owner, and written down.
"""
import sys
from pathlib import Path

import autopilot as ap


def catch_up(config):
    """Brings what changed below into each open PR that is stacked. Lowest first, so it goes all the way up."""
    root, last = Path(config["root"]), {}
    for r in ap.events("result"):
        last[r["task"]] = r
    now = ap.running(config)
    for r in last.values():
        if r.get("base") and r.get("pr") and r["status"] in ("done", "partial") and not (now and now["task"] == r["task"]):
            try:
                one(root / r["repo"], r)
            except (OSError, RuntimeError) as err:  # it is tried again later, and must not keep tasks from starting
                print(f"{r['task']}: {err}", file=sys.stderr, flush=True)


def one(repo, result):
    base = result["base"]
    pr = ap.pr_view(repo, result["pr"])
    if not pr or pr["state"] != "open":
        return
    below = ap.pr_view(repo, base["pr"])
    if not below or below["state"] == "closed":
        return
    known = ap.git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{base['branch']}")[1] or base["head"]
    if below["state"] == "merged":
        if below["into"] != "main" or not below["commit"]:
            return  # it went into the PR below it, which is still to be merged
        onto, what = ap.git(repo, "rev-parse", ap.main_ref(repo))[1], "main"
        has = below["commit"]
    else:
        onto = has = ap.fetch_branch(repo, base["branch"])
        what = base["branch"]
    head = ap.fetch_branch(repo, result["branch"])
    if not head or not onto:
        return

    def holds(commit):
        return ap.git(repo, "merge-base", "--is-ancestor", commit, head)[0] == 0
    if not holds(has):
        # A squash gives main the same changes in another commit. So compare from the last commit of the
        # PR below that this one has, or git would see every change twice.
        shared = ap.git(repo, "merge-base", known, head)[1]
        code, tree = ap.git(repo, "merge-tree", "--write-tree", f"--merge-base={shared}", head, onto)
        if code:
            return note(result, "conflict", onto)
        code, commit = ap.git(repo, "commit-tree", tree, "-p", head, "-p", onto, "-m", f"Merge {what} into {result['branch']}")
        if code or ap.git(repo, "push", "--quiet", "origin", f"{commit}:refs/heads/{result['branch']}")[0]:
            raise RuntimeError("can't push the update")
        note(result, "updated", onto)
    elif (said := latest(result)) and said["how"] == "conflict":
        note(result, "solved", onto)
    if below["state"] == "merged" and pr["into"] == base["branch"]:
        ap.gh(repo, "pr", "edit", result["pr"], "--base", "main")


def latest(result):
    """What was last written down about this PR and the one below it, or None."""
    return next((e for e in reversed(ap.events("stack")) if e["session"] == result["session"]), None)


def note(result, how, onto):
    said = latest(result)
    if not said or (said["how"], said["onto"]) != (how, onto):
        ap.append({"type": "stack", "task": result["task"], "session": result["session"], "how": how, "onto": onto})
