"""Going on in the session of a finished task, to make the changes the owner wants or to solve its PR's conflicts: whether that is still possible, its
worktree if that is gone, and what the session is told.
"""
import fcntl
from pathlib import Path

import agent
import brake
import github
import shell
import store

FORGOTTEN = "Claude Code deleted the session that made this"
CUT_OFF = "You were cut off while you made these changes. Look at what is there, then finish them and report.\n\n"
CUT_OFF_SOLVING = "You were cut off while you solved these conflicts. Look at what is there, then finish them and report.\n\n"
HALF_MERGED = ("Your worktree holds a merge that isn't committed, from a run that ended in the middle of it. It may miss what the other side "
               "changed. So undo it with `git merge --abort` before anything else, and begin it again only if this asks for a merge.\n\n")


def tree_name(task, session):
    return f"autopilot-{task[:50]}-{session[:4]}"


def tree_of(repo, task, session):
    return repo / ".claude" / "worktrees" / tree_name(task, session)


def remembered(session):
    """Whether the agent still has the session. If that can't be told, the run has to find out."""
    return agent.of().remembers(session) is not False


def hindrance(repo, result):
    """Why the session of this result, whose PR counts as open, can't go on: (what is wrong, in words), or None. Only "switch"
    is for the owner to solve. After the others a new task is the way."""
    if not remembered(result["session"]):
        return "session", FORGOTTEN
    if result.get("base") and result.get("pr"):  # merged into the one below, it counts as open until that is merged too
        pr = github.pr_view(repo, result["pr"])
        if pr and pr["state"] != "open":
            return pr["state"], f"its PR is {pr['state']}"
    if tree_of(repo, result["task"], result["session"]).is_dir():
        return None
    branch = result["branch"]
    if where := open_in(repo, branch):
        return "switch", ("Switch your checkout to another branch first" if where.resolve() == repo.resolve() else
                          f"Its branch {branch} is open in the worktree {where.name}. Switch that to another branch first")
    if shell.git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] and not github.fetch_branch(repo, branch):
        return "branch", "Its worktree and its branch are gone, here and on GitHub"
    return None


def open_in(repo, branch):
    """The checkout that has this branch open, or None. One whose folder is gone doesn't count."""
    for block in shell.git(repo, "worktree", "list", "--porcelain")[1].split("\n\n"):
        lines = block.splitlines()
        if f"branch refs/heads/{branch}" in lines and (path := Path(lines[0].removeprefix("worktree "))).is_dir():
            return path
    return None


def bring_back(repo, task, session, branch):
    """Makes the session's worktree again from its branch, if it is gone. Returns why it can't, or None. A question and the
    follow-up may both need it, so the second waits for the first."""
    with (store.LOCAL / "worktrees.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        tree = tree_of(repo, task, session)
        return None if tree.is_dir() else make_tree(repo, tree, branch)


def make_tree(repo, tree, branch):
    shell.git(repo, "worktree", "unlock", str(tree))  # git keeps what is known of a locked one, also without its folder
    shell.git(repo, "worktree", "prune")
    there = shell.git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] == 0
    if not there and not github.fetch_branch(repo, branch):
        return "its worktree and its branch are gone"
    start = [str(tree), branch] if there else ["--no-track", "-b", branch, str(tree), f"origin/{branch}"]
    return f"can't make its worktree again from {branch}" if shell.git(repo, "worktree", "add", "--quiet", *start)[0] else None


def move_up(repo, tree, branch, head):
    """If GitHub rewrote this branch, as it may for what is left of a stack, moves the session's worktree to what is there now. `head` is
    the last commit of its last result. Returns why it can't be moved, or None."""
    now = github.fetch_branch(repo, branch)
    here = shell.git(tree, "rev-parse", "HEAD")[1]

    def within(one, other):
        return shell.git(repo, "merge-base", "--is-ancestor", one, other)[0] == 0
    if not now or not head or within(head, now) or within(now, here) or within(now, head):
        return None
    code, changed = shell.git(tree, "status", "--porcelain")
    if code or changed:
        return "Its branch was rewritten on GitHub, and its worktree has changes that aren\u2019t committed."
    if here != head:
        return "Its branch was rewritten on GitHub, and its worktree has commits that aren\u2019t there."
    return None if shell.git(tree, "reset", "--quiet", "--keep", now)[0] == 0 else "Its branch was rewritten on GitHub, and its worktree can\u2019t be moved there."


def half_merged(tree):
    """What the session has to know first if an earlier run left a merge that isn't committed. That may have been of another round."""
    return HALF_MERGED if shell.git(tree, "rev-parse", "--verify", "--quiet", "MERGE_HEAD")[0] == 0 else ""


def message(sent, pr, cut):
    """What the session is told. It is told again after it was cut off."""
    lines = [CUT_OFF * bool(cut) + (store.ROOT / "agents" / "changes.md").read_text().strip(), "", "# The changes", "",
             f"They go into {pr}." if pr else "There is no PR, so they go on your branch."]
    for c in sent["changes"]:
        lines += ["", f"Decision {c['decision']}: {c['what']}", f"The owner wants: {c['want']}"]
        if c.get("talk"):
            lines += ["Before that, the owner asked a copy of you about it:"]
        for t in c.get("talk") or []:
            lines += [f"- They asked: {t['q']}", f"  The copy said: {t['a']}", *([f"  It suggested: {t['change']}"] if t["change"] else [])]
    return "\n".join(lines)


def solve(sent, pr, sides, cut):
    """What the session is told when its PR has conflicts. `sides` is what stacking.py says of them."""
    other, first = f"origin/{sides.target}", ["git fetch origin", f"git merge origin/{sides.own}"]  # first what its own branch got meanwhile
    lines = [CUT_OFF_SOLVING * bool(cut) + (store.ROOT / "agents" / "conflicts.md").read_text().strip(), "", "# The merge", "",
             f"{pr} has to take in `{sides.target}`. Merge that, also if GitHub names another branch, and leave it to autopilot where the PR goes."]
    if sides.start:
        lines += [f"Your PR was built on {sides.below}, whose changes are in `{other}` as other commits. A plain merge would show each of them as a "
                  "conflict. So begin the merge as below. Its last part compares from the last commit that both sides share:",
                  "", "```", *first, f"git merge-base --is-ancestor {other} HEAD || {{ git merge --no-commit --no-ff -s ours {other} && git merge-recursive {sides.start} -- HEAD {other}; }}", "```", "",
                  f"If you have merged `{other}` already, this does nothing, and only testing and pushing is left. "
                  f"Never commit after only the `-s ours` part: that would drop all that is new in `{other}`. Then solve what is marked, `git add` it and `git commit`."]
    else:
        lines += ["", "```", *first, f"git merge {other}", "```"]
    if words := sent["conflict"]["words"]:
        lines += ["", "# What the owner says", "", "You left a conflict to them. They want it like this:", "", words]
    return "\n".join(lines)


def reading(session):
    """What it costs to read the session again, in dollars at API prices, or None. Its last request tells how long it is."""
    last = agent.of().last_request(session)
    if not last:
        return None
    again = last._replace(input=0, cache_write=0, cache_write_long=last.input + last.cache_write + last.cache_write_long + last.cache_read, cache_read=0,
                          output=0, fast=False, cost=None)
    return round(brake.cost(again, store.load_config().get("prices")), 2) or None
