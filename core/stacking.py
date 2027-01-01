"""Keeps a PR that was built on another one up to date, once that one changes or is merged.

It points the PR at the branch it now has to go into, and adds a merge commit, as "Update branch" on GitHub
does. It never forces a push. What git can't merge by itself is left for the owner, and written down.
"""
import fcntl
import sys
from pathlib import Path
from typing import NamedTuple

import github
import shell
import history
import store
import taskfile

over = set()  # sessions whose PR is merged, so nobody has to ask GitHub again


def at_work(config):
    """{each running task: the links of the PRs it names and of its own from before}."""
    now = history.running(config)
    if not now:
        return {}
    last, sources = history.last_results(), {t["id"]: t.get("sources", []) for t in taskfile.load_tasks(config)}
    named = {c["task"]: [m[0] for s in sources.get(c["task"], []) if (m := github.PR_URL.match(s))] for c in now}
    return {task: links + ([own] if (own := last.get(task, {}).get("pr")) else []) for task, links in named.items()}


def catch_up(config):
    """Brings what changed below into each open PR that is stacked. Lowest first, so it goes all the way up."""
    root = Path(config["root"])
    todo, seen = [], set()
    for r in history.last_results().values():  # the tasks of a group share a PR, which is updated once
        if r.get("base") and r.get("pr") and r["status"] in ("done", "partial") and r["session"] not in over and r["pr"] not in seen \
                and r["pr"] != r["base"]["pr"]:  # else it worked on the PR below itself
            todo.append(r)
            seen.add(r["pr"])
    if not todo:
        return
    busy = at_work(config)
    begun = {task for task, f in history.sent().items() if f["began"]}  # paused or cut off, with work that isn't pushed yet
    with (store.LOCAL / "stack.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # `watch` and a run started by hand would both push the same
        for r in todo:
            if r["task"] in busy or any(r["pr"] in links for links in busy.values()) or r["task"] in begun or r.get("of") in begun:
                continue  # a push would come between what the worker commits and pushes
            try:
                one(root / r["repo"], r)
            except Exception as err:  # it is tried again later, and must not keep tasks from starting
                print(f"{r['task']}: {err!r}", file=sys.stderr, flush=True)
                note(r, "failed", str(err))


def one(repo, result):
    pr = github.pr_view(repo, result["pr"])
    if not pr:
        return
    if pr["state"] != "open":  # a closed one may be opened again
        if pr["state"] == "merged":
            over.add(result["session"])
        return
    base = result["base"]
    if not (found := under(repo, base)):
        return
    now, below, merged, target = found
    # Only the PR's own branch, as GitHub names it: the worker's word is not enough to push on.
    if pr["fork"] or pr["branch"] in {"main", "master", target} | chain(base):
        raise RuntimeError(f"it is on {pr['branch']}, which autopilot doesn't push to")
    if pr["into"] != target:
        # First, because merging it into a branch that is merged already would lose it.
        if pr["into"] not in chain(base):
            return  # the owner pointed it elsewhere
        check_ours(repo, result)
        if shell.gh(repo, "pr", "edit", result["pr"], "--base", target)[0]:
            raise RuntimeError(f"can't point it at {target}")

    head, onto = tips(repo, pr, target)
    if not within(repo, below["commit"] if merged else onto, head):
        check_ours(repo, result)
        code, tree = try_merge(repo, head, onto, shared(repo, base, now, head, onto))
        if code == 1:
            return note(result, "conflict", onto)
        if code:
            raise RuntimeError("git can't merge what changed below")
        code, commit = shell.git(repo, "commit-tree", tree, "-p", head, "-p", onto, "-m", f"Merge {target} into {pr['branch']}")
        # Its hooks would check the owner's checkout, not this commit. GitHub checks the PR.
        if code or shell.git(repo, "push", "--quiet", "--no-verify", "origin", f"{commit}:refs/heads/{pr['branch']}")[0]:
            raise RuntimeError("can't push the update")
        note(result, "updated", onto)
    elif (said := latest(result)) and said["how"] in ("conflict", "failed"):
        note(result, "solved", onto)


def built_on(result):
    """The PR that the one of this result is built on, or None. A task that only worked on it, such as a review, doesn't know
    that, but the one that made it does."""
    return next((r["base"] for r in (result, *history.last_results().values())
                 if r.get("base") and r.get("pr") == result["pr"] and r["base"]["pr"] != result["pr"]), None)


def check_ours(repo, result):
    """Its link is only the worker's word too, and a branch of another repo may have the name of one here."""
    if not github.is_ours(repo, result["pr"]):
        raise RuntimeError("its PR isn't in the GitHub repo of your checkout, or that can't be read")


def under(repo, base):
    """What a PR that was built on this one has to take in now: (the PR below, what GitHub says of it, whether that is
    merged, the branch to merge), or None if nothing can be."""
    now, below = github.ground(repo, base) or (None, None)
    if not below or below["state"] in ("closed", "stranded") or below["state"] == "merged" and not below["commit"]:
        return None
    merged = below["state"] == "merged"
    if merged and below["into"] != "main":
        return None  # into a branch we know nothing about
    return now, below, merged, "main" if merged else below["branch"]


def tips(repo, pr, target):
    """The last commits of this PR and of the branch it takes in."""
    onto = shell.git(repo, "rev-parse", github.main_ref(repo))[1] if target == "main" else github.fetch_branch(repo, target)
    head = github.fetch_branch(repo, pr["branch"])
    if not head or not onto:
        raise RuntimeError("can't fetch its branches")
    return head, onto


def within(repo, commit, other):
    return shell.git(repo, "merge-base", "--is-ancestor", commit, other)[0] == 0


def shared(repo, base, now, head, onto):
    """The commit to compare the two sides from, or "" for the one that git takes. `now` is where the work of `base` is."""
    # A squash gives the branch below the same changes in another commit. So compare from the last commit
    # of the PR it was built on that this one has, or git would see every change twice. Unless it already
    # has newer commits of the branch below: then that would undo what was removed there.
    plain = shell.git(repo, "merge-base", onto, head)[1]
    # If the PR it was built on went into a lower one, and this has that already, the lower one tells.
    own = github.pr_view(repo, base["pr"])
    old = now if own and own["commit"] and within(repo, own["commit"], head) else base
    found = ""
    for known in (last_commit(repo, old), old["head"]):
        newer = shell.git(repo, "merge-base", known, head)[1]
        if newer and (not found or within(repo, found, newer)):  # not after a forced push there
            found = newer
    return found if found and within(repo, plain, found) else ""


def try_merge(repo, head, onto, start):
    """(0 if git can merge them by itself and 1 if they conflict, the merged files). It touches no branch and no checkout."""
    return shell.git(repo, "merge-tree", "--write-tree", *([f"--merge-base={start}"] if start else []), head, onto)


class Sides(NamedTuple):
    """What an open PR takes in when its conflicts are solved."""
    own: str  # its own branch
    target: str  # the branch it takes in
    start: str  # the commit to compare from, or "" for the one that git takes
    below: str  # the link of the PR it is built on, if that counts. Else ""
    clash: bool  # whether git finds a conflict


def sides(repo, result):
    """The sides of this result's PR, as they are on GitHub now. Raises RuntimeError if that can't be told."""
    pr = github.pr_view(repo, result["pr"])
    if not pr:
        raise RuntimeError("GitHub can't be read now")
    if pr["state"] != "open" or pr["fork"]:
        raise RuntimeError("its PR is from a fork" if pr["fork"] else f"its PR is {pr['state']}")
    check_ours(repo, result)
    base = built_on(result)
    found = under(repo, base) if base else None
    if found and pr["into"] not in {found[3]} | chain(base):
        found = None  # the owner pointed it elsewhere
    target = found[3] if found else pr["into"]
    head, onto = tips(repo, pr, target)
    # What is merged below is in there already, if this has that commit.
    start = shared(repo, base, found[0], head, onto) if found and not within(repo, found[1]["commit"] if found[2] else onto, head) else ""
    code, _ = try_merge(repo, head, onto, start)
    if code not in (0, 1):
        raise RuntimeError("git can't compare it with the branch it goes into")
    if start == shell.git(repo, "merge-base", onto, head)[1]:
        start = ""  # git takes that one anyway
    return Sides(pr["branch"], target, start, base["pr"] if found else "", code == 1)


def chain(base):
    """The branches of this PR and those below it."""
    return {base["branch"]} | (chain(base["base"]) if base.get("base") else set())


def last_commit(repo, base):
    """The last commit of a PR. GitHub keeps it after the branch is gone."""
    ref = f"refs/remotes/origin/pr/{base['pr'].rsplit('/', 1)[1]}"
    if shell.git(repo, "fetch", "--quiet", "origin", f"+refs/pull/{base['pr'].rsplit('/', 1)[1]}/head:{ref}")[0] == 0:
        return shell.git(repo, "rev-parse", ref)[1]
    known = shell.git(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{base['branch']}")[1]
    return github.fetch_branch(repo, base["branch"]) or known or base["head"]


def latest(result):
    """What was last written down about this PR and the ones below it, or None."""
    return next((e for e in reversed(store.events("stack")) if e["session"] == result["session"]), None)


def note(result, how, onto):
    said = latest(result)
    if not said or (said["how"], said["onto"]) != (how, onto):
        store.append({"type": "stack", "task": result["task"], "session": result["session"], "how": how, "onto": onto})
