"""Where a task's work is: its PR on GitHub, or its branch in the repo."""
import json
import re
import time

import shell

PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")


def fetch(repo, what):
    """Whether it was fetched. Of several at once in one repo, only one gets through when the branch has moved."""
    for wait in (0, 0.1, 0.3):
        time.sleep(wait)
        code = shell.git(repo, "fetch", "--quiet", "origin", what)[0]
        if code in (0, 124):  # 124: it hung, as without a connection
            break
    return code == 0


def main_ref(repo):
    """The latest main: GitHub's, or the local one in a repo with no remote."""
    if shell.git(repo, "remote", "get-url", "origin")[0]:
        return "main"
    if not fetch(repo, "main"):
        raise RuntimeError("git fetch failed")
    return "origin/main"


def own_branch(cwd, branch, reported=None):
    """The branch the work is on. The worker may have named its own: without a report, its worktree still tells."""
    tree = cwd / ".claude" / "worktrees" / branch.removeprefix("worktree-")
    for name in (reported, tree.is_dir() and shell.git(tree, "branch", "--show-current")[1]):
        if name and shell.git(cwd, "rev-parse", "--verify", "--quiet", name)[0] == 0:
            return name
    return branch


def find_pr(repo, branch):
    code, url = shell.gh(repo, "pr", "list", "--head", branch, "--state", "all", "--limit", "1", "--json", "url", "-q", ".[0].url")
    return url if code == 0 and url else None


def is_on(repo, ref, commit):
    """Whether ref has everything the commit has, also after a squash merge."""
    if shell.git(repo, "merge-base", "--is-ancestor", commit, ref)[0] == 0:
        return True
    code, tree = shell.git(repo, "merge-tree", "--write-tree", ref, commit)
    return code == 0 and tree == shell.git(repo, "rev-parse", f"{ref}^{{tree}}")[1]


def pr_view(repo, pr):
    """{state, branch, into, commit, at, fork}: the branch it is on and the one it goes into, its merge commit and
    when it was merged. None if it can't be read."""
    code, out = shell.gh(repo, "pr", "view", pr, "--json", "state,headRefName,baseRefName,mergeCommit,mergedAt,isCrossRepository")
    try:
        found = json.loads(out) if code == 0 else {}
        return {"state": found["state"].lower(), "branch": found["headRefName"], "into": found["baseRefName"],
                "commit": (found["mergeCommit"] or {}).get("oid"), "at": found["mergedAt"] or "", "fork": found["isCrossRepository"]}
    except (ValueError, KeyError):
        return None


def ground(repo, base):
    """Where the work of this PR is now: (the PR, what GitHub says of it). That is another one further down if
    it was merged into that. The state is "stranded" if it went into a branch that had been merged already
    or was given up, so it never gets to main. None if GitHub can't tell."""
    found = pr_view(repo, base["pr"])
    below = base.get("base")
    while found and found["state"] == "merged" and below:
        if found["into"] != below["branch"]:  # further down, or main
            below = below.get("base")
            continue
        under = pr_view(repo, below["pr"])
        if under and (under["state"] == "closed" or under["state"] == "merged" and under["at"] < found["at"]):
            return base, found | {"state": "stranded"}
        base, found, below = below, under, below.get("base")
    return found and (base, found)


def review_state(repo, ref, event):
    """merged | open | closed, for a result that left a PR or a branch."""
    branch = event.get("branch")
    pr = event.get("pr") or (find_pr(repo, branch) if branch and ref == "origin/main" else None)
    if pr and event.get("base"):
        state = (ground(repo, event) or (None, {"state": "open"}))[1]["state"]
        if state != "stranded":
            return state
        pr = None  # GitHub calls it merged, but only its branch can tell when it is on main
    if pr:
        code, state = shell.gh(repo, "pr", "view", pr, "--json", "state", "-q", ".state")
        return state.lower() if code == 0 and state else "open"
    exists = branch and shell.git(repo, "rev-parse", "--verify", "--quiet", branch)[0] == 0
    commit = branch if exists else event.get("head")
    if commit and is_on(repo, ref, commit):
        return "merged"
    return "open" if exists else "closed"


def fetch_branch(repo, branch):
    """The commit GitHub has for this branch, or None."""
    ref = f"refs/remotes/origin/{branch}"
    if not fetch(repo, f"+refs/heads/{branch}:{ref}"):
        return None
    return shell.git(repo, "rev-parse", "--verify", "--quiet", ref)[1] or None


def top_of(repo, results):
    """What a task that comes after all these open PRs can start from: the one that holds the others. Or
    None. As {task, session, branch, pr, head, base}."""
    found = []
    for r in results:
        now, view = ground(repo, r) or (r, None)
        if not view or view["state"] != "open" or view["fork"]:
            return None
        found.append(({**{k: now[k] for k in ("task", "session", "pr")}, "branch": view["branch"],
                       "head": fetch_branch(repo, view["branch"]), "base": now.get("base")}))
    for one in found:
        if all(o["head"] and one["head"] and shell.git(repo, "merge-base", "--is-ancestor", o["head"], one["head"])[0] == 0 for o in found):
            return one
    return None
