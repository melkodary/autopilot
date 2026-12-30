"""Keeps a PR that was built on another one up to date, once that one changes or is merged.

It points the PR at the branch it now has to go into, and adds a merge commit, as "Update branch" on GitHub
does. It never forces a push. What git can't merge by itself is left for the owner, and written down.
"""
import fcntl
import sys
from pathlib import Path

import autopilot as ap

over = set()  # sessions whose PR is merged, so nobody has to ask GitHub again


def catch_up(config):
    """Brings what changed below into each open PR that is stacked. Lowest first, so it goes all the way up."""
    root, last = Path(config["root"]), {}
    for r in ap.events("result"):
        last[r["task"]] = r
    todo = [r for r in last.values() if r.get("base") and r.get("pr") and r["status"] in ("done", "partial") and r["session"] not in over]
    if not todo:
        return
    now = ap.running(config)
    at_work = [s for t in ap.load_tasks(config) if now and t["id"] == now["task"] for s in t.get("sources", [])]
    with (ap.LOCAL / "stack.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # `watch` and a run started by hand would both push the same
        for r in todo:
            if now and now["task"] == r["task"] or any((m := ap.PR_URL.match(s)) and m[0] == r["pr"] for s in at_work):
                continue  # a push would come between what the worker commits and pushes
            if r["pr"] == r["base"]["pr"]:
                continue  # it worked on the PR below itself
            try:
                one(root / r["repo"], r)
            except Exception as err:  # it is tried again later, and must not keep tasks from starting
                print(f"{r['task']}: {err!r}", file=sys.stderr, flush=True)
                note(r, "failed", str(err))


def one(repo, result):
    pr = ap.pr_view(repo, result["pr"])
    if not pr:
        return
    if pr["state"] != "open":  # a closed one may be opened again
        if pr["state"] == "merged":
            over.add(result["session"])
        return
    base = result["base"]
    now, below = ap.ground(repo, base) or (None, None)
    if not below or below["state"] in ("closed", "stranded") or below["state"] == "merged" and not below["commit"]:
        return
    merged = below["state"] == "merged"
    if merged and below["into"] != "main":
        return  # into a branch we know nothing about
    target = "main" if merged else below["branch"]
    # Only the PR's own branch, as GitHub names it: the worker's word is not enough to push on.
    if pr["fork"] or pr["branch"] in {"main", "master", target} | chain(base):
        raise RuntimeError(f"it is on {pr['branch']}, which autopilot doesn't push to")
    if pr["into"] != target:
        # First, because merging it into a branch that is merged already would lose it.
        if pr["into"] not in chain(base):
            return  # the owner pointed it elsewhere
        if ap.gh(repo, "pr", "edit", result["pr"], "--base", target)[0]:
            raise RuntimeError(f"can't point it at {target}")

    onto = ap.git(repo, "rev-parse", ap.main_ref(repo))[1] if merged else ap.fetch_branch(repo, target)
    head = ap.fetch_branch(repo, pr["branch"])
    if not head or not onto:
        raise RuntimeError("can't fetch its branches")

    def within(commit, other):
        return ap.git(repo, "merge-base", "--is-ancestor", commit, other)[0] == 0
    if not within(below["commit"] if merged else onto, head):
        # A squash gives the branch below the same changes in another commit. So compare from the last commit
        # of the PR it was built on that this one has, or git would see every change twice. Unless it already
        # has newer commits of the branch below: then that would undo what was removed there.
        plain = ap.git(repo, "merge-base", onto, head)[1]
        # If the PR it was built on went into a lower one, and this has that already, the lower one tells.
        own = ap.pr_view(repo, base["pr"])
        old = now if own and own["commit"] and within(own["commit"], head) else base
        shared = ""
        for known in (last_commit(repo, old), old["head"]):
            newer = ap.git(repo, "merge-base", known, head)[1]
            if newer and (not shared or within(shared, newer)):  # not after a forced push there
                shared = newer
        start = [f"--merge-base={shared}"] if shared and within(plain, shared) else []
        code, tree = ap.git(repo, "merge-tree", "--write-tree", *start, head, onto)
        if code == 1:
            return note(result, "conflict", onto)
        if code:
            raise RuntimeError("git can't merge what changed below")
        code, commit = ap.git(repo, "commit-tree", tree, "-p", head, "-p", onto, "-m", f"Merge {target} into {pr['branch']}")
        # Its hooks would check the owner's checkout, not this commit. GitHub checks the PR.
        if code or ap.git(repo, "push", "--quiet", "--no-verify", "origin", f"{commit}:refs/heads/{pr['branch']}")[0]:
            raise RuntimeError("can't push the update")
        note(result, "updated", onto)
    elif (said := latest(result)) and said["how"] in ("conflict", "failed"):
        note(result, "solved", onto)


def chain(base):
    """The branches of this PR and those below it."""
    return {base["branch"]} | (chain(base["base"]) if base.get("base") else set())


def last_commit(repo, base):
    """The last commit of a PR. GitHub keeps it after the branch is gone."""
    ref = f"refs/remotes/origin/pr/{base['pr'].rsplit('/', 1)[1]}"
    if ap.git(repo, "fetch", "--quiet", "origin", f"+refs/pull/{base['pr'].rsplit('/', 1)[1]}/head:{ref}")[0] == 0:
        return ap.git(repo, "rev-parse", ref)[1]
    known = ap.git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{base['branch']}")[1]
    return ap.fetch_branch(repo, base["branch"]) or known or base["head"]


def latest(result):
    """What was last written down about this PR and the ones below it, or None."""
    return next((e for e in reversed(ap.events("stack")) if e["session"] == result["session"]), None)


def note(result, how, onto):
    said = latest(result)
    if not said or (said["how"], said["onto"]) != (how, onto):
        ap.append({"type": "stack", "task": result["task"], "session": result["session"], "how": how, "onto": onto})
