"""Where a task's work is: its PR on GitHub, or its branch in the repo."""
import json
import re
import threading
import time
from concurrent.futures import Future
from contextlib import contextmanager

import shell
import store

PR_URL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+")
ANY_PR = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", re.I)  # also in a text, and as somebody may write it
AT_ONCE = 8  # questions to GitHub at the same time
# {the link of a merged PR: what GitHub said of it}. That stays as it is, so nobody has to ask again. It is kept on disk
# because a PR that can't be read counts as open: after a restart, a bad connection would bring all of them back.
MERGED = store.LOCAL / "merged.json"
SEEN = store.LOCAL / "seen.json"  # {the link of a PR: what GitHub last said of it}. Only for the page to show
FOUND = store.LOCAL / "found.json"  # {repo: {branch: the link of its PR}}, where the result doesn't name it. Only for that too
GIT = store.LOCAL / "git.json"  # what git answered when the page last worked out the queue, so that it can show that without git
WAYS = {"merge": "mergeCommitAllowed", "rebase": "rebaseMergeAllowed", "squash": "squashMergeAllowed"}  # the first two keep the commits
HOME = 60  # seconds that what read_home() read is good for
homes = {}  # {repo: (when, what it read)}
writing = threading.Lock()
here = threading.local()  # the reading that this thread is in


@contextmanager
def reading(shown=False, saved=False, part=False):
    """Until this ends, each PR and each main is asked about only once, and what ask_ahead() named is asked at the same
    time. Only for looking: what changes meanwhile doesn't show. One inside another is part of it.

    `shown` is only for showing, never for what starts or pushes something. Then GitHub is asked nothing: each PR is as it
    was last seen, and one that nobody looked at yet counts as open. With `saved` too, what git answered last time is used
    again, because on a busy Mac each program takes seconds to start. A `part` of the queue is not kept for that."""
    if getattr(here, "asked", None) is not None:
        yield
        return
    here.asked, here.room, here.shown = {}, threading.Semaphore(AT_ONCE), shown
    shell.here.known, shell.here.heard = (store.read_json(GIT) or {}) if saved else None, {} if shown and not saved and not part else None
    try:
        yield
        if shown and not saved and not part:
            keep(GIT, shell.here.heard)
    finally:
        shell.here.known = shell.here.heard = None
        for answer in here.asked.values():
            answer.cancel()  # unless it is on its way already
        here.asked = here.room = None
        here.shown = False


def from_disk():
    return getattr(here, "shown", False)


def begin(ask, repo, *args):
    """Its answer in this reading, which may still be on its way."""
    key = ask, repo, *args
    if key not in here.asked:
        here.asked[key] = Future()
        # Not a ThreadPoolExecutor: Python waits for its threads, so a call that hangs would keep autopilot from stopping.
        threading.Thread(target=find, args=(here.asked[key], here.room, *key), daemon=True).start()
    return here.asked[key]


def find(answer, room, ask, *args):
    with room:
        if answer.set_running_or_notify_cancel():
            try:
                answer.set_result(ask(*args))
            except BaseException as err:  # for whoever needs the answer
                answer.set_exception(err)


def once(ask, *args):
    return ask(*args) if getattr(here, "asked", None) is None else begin(ask, *args).result()


def ask_ahead(mains, results):
    """Begins to read the main of these repos, and the PRs of these results with those below them: [(repo, result)]."""
    if from_disk():
        return
    for repo in mains:
        begin(ask_main, repo)
    merged = known()
    for repo, r in results:
        while r:
            if r.get("pr") and r["pr"] not in merged:
                begin(ask_pr, repo, r["pr"])
            r = r.get("base")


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
    return ask_main(repo) if from_disk() else once(ask_main, repo)


def ask_main(repo):
    if shell.git(repo, "remote", "get-url", "origin")[0]:
        return "main"
    if from_disk():
        if shell.git(repo, "rev-parse", "--verify", "--quiet", "origin/main")[0]:
            raise RuntimeError("its main was never fetched")
        return "origin/main"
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
    """The link of the branch's latest PR, or None, also if GitHub didn't answer."""
    return look_for_pr(repo, branch)[1]


def look_for_pr(repo, branch):
    """(whether GitHub answered, the link of the branch's latest PR or None). Anybody can give a branch of their fork the same name, so
    those don't count."""
    code, out = shell.gh(repo, "pr", "list", "--head", branch, "--state", "all", "--limit", "30", "--json", "url,isCrossRepository,headRepositoryOwner")
    own = re.search(r"github\.com[:/]([\w.-]+)/", shell.git(repo, "remote", "get-url", "origin")[1])  # the checkout may be a fork itself
    try:
        return (True, next((pr["url"] for pr in json.loads(out) if not pr["isCrossRepository"] or own and own[1] == pr["headRepositoryOwner"]["login"]), None)) if code == 0 else (False, None)
    except (ValueError, KeyError, TypeError):
        return False, None


def read_home(repo, fresh=False):
    """The name of this checkout's repo on GitHub and how PRs are merged there, or None. It hardly ever changes, so what is only shown or
    waits has it from up to a minute ago. What merges or pushes needs it `fresh`."""
    when, home = homes.get(str(repo), (0, None))
    if home and not fresh and time.monotonic() - when < HOME:
        return home
    code, out = shell.gh(repo, "repo", "view", "--json", ",".join(("nameWithOwner", "viewerDefaultMergeMethod", *WAYS.values())))
    try:
        home = json.loads(out) if code == 0 else None
    except ValueError:
        home = None
    if home:
        homes[str(repo)] = time.monotonic(), home
    return home


def is_ours(repo, pr):
    """Whether the PR is in the GitHub repo of this checkout. Not if that can't be told."""
    ours = (read_home(repo, fresh=True) or {}).get("nameWithOwner")
    return bool(ours) and ours.lower() == ANY_PR.search(pr)[1].lower()


def unnamed_pr(repo, branch):
    """The link of the PR of a result that doesn't name one."""
    return pr_of_branch(repo, branch)[1]


def pr_of_branch(repo, branch):
    """What look_for_pr() says, which is kept for the page. While that is only shown, it is what was kept, and GitHub didn't answer."""
    kept = (store.read_json(FOUND) or {}).get(repo.name, {}).get(branch)
    if from_disk():
        return False, kept
    answered, pr = look_for_pr(repo, branch)
    if pr and pr != kept:
        with writing:
            found = store.read_json(FOUND) or {}
            keep(FOUND, found | {repo.name: found.get(repo.name, {}) | {branch: pr}})
    return answered, pr


def is_on(repo, ref, commit):
    """Whether ref has everything the commit has, also after a squash merge."""
    if shell.git(repo, "merge-base", "--is-ancestor", commit, ref)[0] == 0:
        return True
    code, tree = shell.git(repo, "merge-tree", "--write-tree", ref, commit)
    return code == 0 and tree == shell.git(repo, "rev-parse", f"{ref}^{{tree}}")[1]


def pr_view(repo, pr):
    """{state, branch, into, commit, at, fork, head, sure}: the branch it is on and the one it goes or went into, its merge commit and
    when it was merged, and its last commit, for a merged one the last that was merged. One kept from before has no `head`. One that
    didn't go into main is `sure` if the merge itself was asked where it went, which wasn't always done. None if it can't be read."""
    view = known().get(pr)
    if view and (view["into"] == "main" or view.get("sure") or from_disk()):
        return view
    if from_disk():
        return seen().get(pr)
    return once(ask_pr, repo, pr) or view


def keep(path, what):
    try:
        store.write_whole(path, json.dumps(what, indent=1) + "\n")
    except OSError:  # such as a full disk
        pass


def known():
    return store.read_json(MERGED) or {}


def seen():
    return store.read_json(SEEN) or {}


def remember(pr, view):
    with writing:  # two programs at the same time may lose one, which is then as it was until it is asked about again
        if (kept := known().get(pr)) and kept["into"] == "main":
            view = kept  # what is asked just after a merge may be from before it
        if view["state"] == "merged" and view["commit"]:
            keep(MERGED, known() | {pr: view})
        keep(SEEN, seen() | {pr: view})


def ask_pr(repo, pr):
    code, out = shell.gh(repo, "pr", "view", pr, "--json", "state,headRefName,headRefOid,baseRefName,mergeCommit,mergedAt,isCrossRepository")
    try:
        found = json.loads(out) if code == 0 else {}
        view = {"state": found["state"].lower(), "branch": found["headRefName"], "into": found["baseRefName"],
                "commit": (found["mergeCommit"] or {}).get("oid"), "at": found["mergedAt"] or "", "fork": found["isCrossRepository"], "head": found["headRefOid"]}
    except (ValueError, KeyError):
        return None
    if view["state"] == "merged" and view["into"] != "main" and not (view := view | {"into": went_into(repo, pr, view["into"]), "sure": True})["into"]:
        return None  # what is kept of a merged one is never asked about again
    remember(pr, view)
    return view


def went_into(repo, pr, named):
    """The branch that this merged PR went into, or None if that can't be read. Of one that was merged in a stack, GitHub goes on
    naming the branch below as its base, and only the merge itself says main. If GitHub knows of no merge, it is the base that it `named`."""
    code, out = shell.gh(repo, "api", "graphql", "-F", f"url={pr}", "-f", "query=query($url:URI!){resource(url:$url){... on PullRequest{"
                         "timelineItems(last:1,itemTypes:MERGED_EVENT){nodes{... on MergedEvent{mergeRefName}}}}}}")
    try:
        if code:
            return None
        merges = json.loads(out)["data"]["resource"]["timelineItems"]["nodes"]
        return merges[0]["mergeRefName"] if merges else named
    except (ValueError, KeyError, TypeError):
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
    if event.get("only_report"):  # there is nothing to merge
        return "merged"
    branch = event.get("branch")
    pr = event.get("pr") or (unnamed_pr(repo, branch) if branch and ref == "origin/main" else None)
    if pr and event.get("base"):
        state = (ground(repo, event) or (None, {"state": "open"}))[1]["state"]
        if state != "stranded":
            return state
        pr = None  # GitHub calls it merged, but only its branch can tell when it is on main
    if pr:
        return (pr_view(repo, pr) or {"state": "open"})["state"]
    exists = branch and shell.git(repo, "rev-parse", "--verify", "--quiet", branch)[0] == 0
    commit = branch if exists else event.get("head")
    if commit and is_on(repo, ref, commit):
        return "merged"
    return "open" if exists else "closed"


def outcome(root, refs, result):
    """merged | open | closed, for a finished result. `refs` is {repo: its main}, which this adds to."""
    repo = result["repo"]
    if (not result.get("pr") or result.get("base")) and repo not in refs:
        try:
            refs[repo] = main_ref(root / repo)
        except (RuntimeError, OSError):
            return "open"  # can't tell now, so keep showing it
    return review_state(root / repo, refs.get(repo), result)


def fetch_branch(repo, branch):
    """The commit GitHub has for this branch, or None."""
    ref = f"refs/remotes/origin/{branch}"
    if not from_disk() and not fetch(repo, f"+refs/heads/{branch}:{ref}"):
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
