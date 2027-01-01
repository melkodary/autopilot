"""Keeps a PR that was built on another one up to date, once that one changes or is merged.

It points the PR at the branch it now has to go into, and adds a merge commit, as "Update branch" on GitHub
does. It never forces a push. What git can't merge by itself is left for the owner, and written down.
"""
import fcntl
import sys
from pathlib import Path

import github
import say
import shell
import history
import store
import taskfile

PATIENCE = 30  # seconds to wait for a task that is being started
over = set()  # sessions whose PR is merged, so nobody has to ask GitHub again


def prs_of(repo, names, sources, branches):
    """The PRs a task works on, as links in small letters: those its sources link, its own from an earlier run, and what
    GitHub has for its branches. One that it opened in this run, or before it was paused, isn't in the ledger. `names` is
    the task, and for a group also those in it: it goes on with what each of them left."""
    links = [m[0] for s in sources if (m := github.PR_URL.match(s))]
    last = history.last_results()
    links += [*(last.get(name, {}).get("pr") for name in names), *(github.find_pr(repo, b) for b in dict.fromkeys(branches))]
    return {link.lower() for link in links if link}


def at_work(config):
    """[(claim, the PRs it works on)] for every task a worker is at. One that began again also works on what an earlier try left."""
    def names(claim):
        return [claim["task"], *claim.get("group", {})]

    def branches(repo, claim):
        return [github.own_branch(repo, claim["branch"]), *(b for name in names(claim) for b in history.branches(name) if b != claim["branch"])]
    now = history.unfinished(config)
    sources = {t["id"]: t.get("sources", []) for t in taskfile.load_tasks(config)} if now else {}
    return [(c, prs_of(repo, names(c), sources.get(c["task"], []), branches(repo, c)))
            for c in now for repo in [Path(config["root"]) / c["repo"]]]


def same_pr(config, task):
    """Why this task, as look() gives it, can't run beside the others: one of them works on the same PR. Or None."""
    if not (others := at_work(config)):
        return None
    branches = [b for b in [(task.get("paused") or {}).get("branch"), *task["earlier"]] if b]
    names = [task["id"], *(m["id"] for m in task.get("members") or [])]
    mine = prs_of(Path(config["root"]) / task["repo"], names, task["sources"], branches)
    return next((f"{say.quoted([claim])} is working on the same PR, #{min(both).rsplit('/', 1)[1]}. Run this one when that no longer runs"
                 for claim, prs in others if (both := mine & prs)), None)


def taken(result, others):
    """Whether a worker is at this PR, or will go on with it: a push would come between what it commits and pushes."""
    task = result.get("of") or result["task"]  # changes are sent to a group, not to the tasks it did
    sent = history.sent().get(task)  # paused or cut off, with work that isn't pushed yet
    return bool(sent and sent["began"]) or any(c["task"] == task or result["pr"].lower() in prs for c, prs in others)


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
    others = at_work(config)
    with (store.LOCAL / "stack.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return  # `watch` and a run started by hand would both push the same
        for r in todo:
            if taken(r, others):
                continue
            try:
                one(config, root / r["repo"], r)
            except Exception as err:  # it is tried again later, and must not keep tasks from starting
                print(f"{r['task']}: {err!r}", file=sys.stderr, flush=True)
                note(r, "failed", str(err))


def one(config, repo, result):
    pr = github.pr_view(repo, result["pr"])
    if not pr:
        return
    if pr["state"] != "open":  # a closed one may be opened again
        if pr["state"] == "merged":
            over.add(result["session"])
        return
    base = result["base"]
    now, below = github.ground(repo, base) or (None, None)
    if not below or below["state"] in ("closed", "stranded") or below["state"] == "merged" and not below["commit"]:
        return
    merged = below["state"] == "merged"
    if merged and below["into"] != "main":
        return  # into a branch we know nothing about
    target = "main" if merged else below["branch"]
    # Only the PR's own branch, as GitHub names it: the worker's word is not enough to push on.
    if pr["fork"] or pr["branch"] in {"main", "master", target} | chain(base):
        raise RuntimeError(f"it is on {pr['branch']}, which autopilot doesn't push to")
    def check():
        """Its link is only the worker's word too, and a branch of another repo may have the name of one here."""
        if not github.is_ours(repo, result["pr"]):
            raise RuntimeError("its PR isn't in the GitHub repo of your checkout, or that can't be read")
    if pr["into"] != target:
        # First, because merging it into a branch that is merged already would lose it.
        if pr["into"] not in chain(base):
            return  # the owner pointed it elsewhere
        check()
        if shell.gh(repo, "pr", "edit", result["pr"], "--base", target)[0]:
            raise RuntimeError(f"can't point it at {target}")

    onto = shell.git(repo, "rev-parse", github.main_ref(repo))[1] if merged else github.fetch_branch(repo, target)
    head = github.fetch_branch(repo, pr["branch"])
    if not head or not onto:
        raise RuntimeError("can't fetch its branches")

    def within(commit, other):
        return shell.git(repo, "merge-base", "--is-ancestor", commit, other)[0] == 0
    if not within(below["commit"] if merged else onto, head):
        check()
        # A squash gives the branch below the same changes in another commit. So compare from the last commit
        # of the PR it was built on that this one has, or git would see every change twice. Unless it already
        # has newer commits of the branch below: then that would undo what was removed there.
        plain = shell.git(repo, "merge-base", onto, head)[1]
        # If the PR it was built on went into a lower one, and this has that already, the lower one tells.
        own = github.pr_view(repo, base["pr"])
        old = now if own and own["commit"] and within(own["commit"], head) else base
        shared = ""
        for known in (last_commit(repo, old), old["head"]):
            newer = shell.git(repo, "merge-base", known, head)[1]
            if newer and (not shared or within(shared, newer)):  # not after a forced push there
                shared = newer
        start = [f"--merge-base={shared}"] if shared and within(plain, shared) else []
        code, tree = shell.git(repo, "merge-tree", "--write-tree", *start, head, onto)
        if code == 1:
            return note(result, "conflict", onto)
        if code:
            raise RuntimeError("git can't merge what changed below")
        code, commit = shell.git(repo, "commit-tree", tree, "-p", head, "-p", onto, "-m", f"Merge {target} into {pr['branch']}")
        # A task may have started since, whose own push this one would get in the way of. None starts while this has the lock.
        if not (still := store.take_lock(PATIENCE, store.START)):
            return  # it is tried again later
        with still:
            if taken(result, at_work(config)):
                return
            # Its hooks would check the owner's checkout, not this commit. GitHub checks the PR.
            if code or shell.git(repo, "push", "--quiet", "--no-verify", "origin", f"{commit}:refs/heads/{pr['branch']}")[0]:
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
    if github.fetch(repo, f"+refs/pull/{base['pr'].rsplit('/', 1)[1]}/head:{ref}"):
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
