"""Stand-ins for `claude`, `gh` and macOS, and the folders each test gets for itself."""
import atexit
import functools
import importlib
import json
import os
import py_compile
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATIENCE = 50  # seconds until a test gives up. Below the minute that `watch` waits after a failed start, or a test would sit that out
PATHS = [str(ROOT), str(ROOT / "core"), str(ROOT / "page")]

CLAUDE = r'''#!/usr/bin/env python3
import datetime, json, os, signal, subprocess, sys, time
a, home, mode = sys.argv, os.environ["AUTOPILOT_HOME"], os.environ.get("FAKE", "done")
if os.path.exists(home + "/fake"):
    mode = open(home + "/fake").read()
if a[1:] == ["agents", "--json"]:  # the open sessions. Each of these files is there if a test wants it
    if os.path.exists(home + "/agents-hang"):
        open(home + "/agents-hang", "w").write(str(os.getpid()))
        time.sleep(60)
    if os.path.exists(home + "/agents-error"):
        sys.exit(open(home + "/agents-error").read())
    print(open(home + "/agents.json").read() if os.path.exists(home + "/agents.json") else "[]")
    sys.exit()
if "/usage" in a:
    open(home + "/usage-args", "w").write(json.dumps(a))
    print(json.dumps({"result": open(home + "/usage").read()}))
    sys.exit()
said = sys.stdin.read()
task = a[a.index("--name") + 1].removeprefix("autopilot: ")
if os.path.exists(home + "/fake-" + task):  # of several at once, each can do something else
    mode = open(home + "/fake-" + task).read()

def mark(name, text=""):
    """For the test to see, also of this task alone."""
    for file in (name, name + "-" + task):
        open(home + "/" + file, "w").write(text)

def told_to_finish():
    return os.path.exists(home + "/finish") or os.path.exists(home + "/finish-" + task)

more = json.load(open(home + "/report.json")) if os.path.exists(home + "/report.json") else {}  # what else the worker reports
open(home + "/calls", "a").write(json.dumps({"args": a, "said": said, "cwd": os.getcwd(), "waits": os.environ.get("CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS")}) + "\n")

if "--tools" in a:  # a copy that answers a question
    mode = open(home + "/asked").read() if os.path.exists(home + "/asked") else ""
    of = a[a.index("--resume") + 1]
    copy = a[a.index("--session-id") + 1] if "--fork-session" in a else of
    if not os.path.exists(home + "/session-" + of):
        sys.exit("No conversation found with session ID: " + of)
    if copy != of:  # with all that was in the first one
        open(home + "/session-" + copy, "w").close()
        folder = os.environ["AUTOPILOT_TRANSCRIPTS"] + "/p/"
        open(folder + copy + ".jsonl", "w").write(open(folder + of + ".jsonl").read())
    open(home + "/answering", "w").write(str(os.getpid()))
    while "wait" in mode and not mode.startswith("error:") and os.path.isdir(home) and not os.path.exists(home + "/reply"):
        time.sleep(0.05)
    if mode.startswith("dies:"):
        sys.exit(mode[5:])
    if mode.startswith("error:"):
        print(json.dumps({"is_error": True, "result": mode[6:]}))
    else:
        print(json.dumps({"structured_output": {"answer": "To " + said.splitlines()[-1], "change": "" if "empty" in mode else "Do so",
                                                "took": "choice" if "choice" in mode else "answer"}}))
    sys.exit()

def spend():
    """Writes what this run uses to its session, as Claude does: what comes first in `spends`, if a test wrote that. Opus 5.6 costs
    $20 per million tokens written. Returns what it prints of it."""
    if not os.path.exists(home + "/spends") or not (spends := json.load(open(home + "/spends"))):
        return {}
    now, session = spends.pop(0), a[a.index("--resume" if "--resume" in a else "--session-id") + 1]
    json.dump(spends, open(home + "/spends", "w"))
    path = os.environ["AUTOPILOT_TRANSCRIPTS"] + "/p/" + session
    os.makedirs(path + "/subagents", exist_ok=True)
    at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def write(file, *lines):
        open(file, "a").write("".join(json.dumps(line) + "\n" for line in lines))

    def asked(dollars):
        return {"type": "assistant", "timestamp": at, "message": {"id": os.urandom(4).hex(), "model": "claude-opus-5-6", "usage": {"output_tokens": round(dollars * 50000)}}}
    write(path + ".jsonl", {"type": "user", "timestamp": at}, *([asked(now["lead"])] if "lead" in now else []))
    for role, dollars in now.get("agents", {}).items():
        open(path + f"/subagents/agent-{role}.meta.json", "w").write(json.dumps({"agentType": "general-purpose", "description": role, "model": "opus", "effort": "high"}))
        write(path + f"/subagents/agent-{role}.jsonl", asked(dollars))
    if "told" in now:
        write(path + ".jsonl", {"type": "cost-state", "totalCostUSD": now["told"], "modelUsage": {"claude-opus-5-6": {"costUSD": now["told"], "outputTokens": 9}}})
    return {"total_cost_usd": now["says"]} if "says" in now else {}

spent = spend()

def step(tool, **who):
    """Asks the hook in the settings, as Claude does before each step. False if it is held back."""
    hook = json.loads(a[a.index("--settings") + 1])["hooks"]["PreToolUse"][0]
    if tool != hook.get("matcher", tool):
        return True
    p = subprocess.run(hook["hooks"][0]["command"], shell=True, input=json.dumps({"tool_name": tool, "tool_input": {}, **who}), capture_output=True, text=True, check=True)
    return '"defer"' not in p.stdout

def steps(name, branch):
    """Works in small steps, until it is told to finish or to pause."""
    while mode != "report" and not told_to_finish():
        time.sleep(0.05)
        mark("working")
        if not step("Read"):
            if step("Read", agent_id="a1"):  # Claude waits for these before it ends
                open(home + "/agent", "w").write("finished")
            print(json.dumps(spent | {"is_error": False, "stop_reason": "tool_deferred", "result": "", "modelUsage": {"n": {}}}))
            sys.exit()
    while mode == "report" and not os.path.exists(home + "/pause/" + session):
        mark("working")
        time.sleep(0.05)
    if not step("StructuredOutput"):
        sys.exit("the report was held back")

if "--resume" in a:
    session = a[a.index("--resume") + 1]
    mark("pid", str(os.getpid()))
    if not os.path.exists(home + "/session-" + session):
        sys.exit("No conversation found with session ID: " + session)
    name, branch, *cut = open(home + "/session-" + session).read().split()
    if cut and not said:
        sys.exit("Error: No deferred tool marker found in the resumed session.")
    if mode in ("steps", "report"):
        steps(name, branch)
        mode = "done"
    if mode == "wait":
        mark("working")
        time.sleep(60)
    if mode == "done" and os.path.exists(home + "/solve"):  # solves the conflicts as it was told to: {path: what both sides come to}
        def git(*args):
            return subprocess.run(["git", "-C", ".claude/worktrees/" + name, *args], check=True, capture_output=True, text=True).stdout
        subprocess.run(said.split("```")[1], shell=True, cwd=".claude/worktrees/" + name, capture_output=True)
        open(home + "/marked", "w").write(git("diff", "--name-only", "--diff-filter=U") + git("diff"))
        for path, text in json.load(open(home + "/solve")).items():
            open(f".claude/worktrees/{name}/{path}", "w").write(text)
        git("add", ".")
        git("commit", "-q", "--no-edit")
        git("push", "-q", "origin", "HEAD:" + branch)
    if mode == "done":
        print(json.dumps(spent | {"modelUsage": {"m": {}}, "structured_output": {
            "status": mode, "branch": branch, "pr": os.environ.get("PR", ""), "built": "x", "split": "Alone: small", "changes": [], "checks": [], "decisions": [], "noticed": [],
            "left": [], "question": {"ask": "", "why": "", "recommend": ""}} | more}))
    else:
        print(json.dumps(spent | {"is_error": True, "result": mode.removeprefix("error:")}))
    sys.exit()
open(home + "/brief", "w").write(said)
open(home + "/args", "w").write(" ".join(a))
mark("pid", str(os.getpid()))
if mode == "deaf":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
name = a[a.index("--worktree") + 1]
tree, branch = ".claude/worktrees/" + name, os.environ.get("BRANCH", "worktree-" + name)
if os.path.exists(home + "/branch"):
    branch = open(home + "/branch").read()
if os.path.isdir(tree):  # Claude goes on in one that is there
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=tree, text=True).strip()
else:
    subprocess.run(["git", "worktree", "add", "-q", "-b", branch, tree], check=True)
def git(*args):
    subprocess.run(["git", *args], cwd=tree, check=True)

if os.path.exists(home + "/merge-main"):  # takes in what main got meanwhile
    git("fetch", "-q", "origin")
    git("merge", "-q", "--no-edit", "origin/main")
if mode not in ("blocked", "empty"):
    # Two files of its own, or the ones a test wants changed: {path: text}.
    files = json.load(open(home + "/files")) if os.path.exists(home + "/files") else {f"{name}-{n}.txt": "x\n" for n in "12"}
    for path, text in files.items():
        os.makedirs(os.path.dirname(f"{tree}/{path}"), exist_ok=True)
        open(f"{tree}/{path}", "w").write(text)
        git("add", ".")
        git("commit", "-qm", "w")
    for task, said_of in more.get("tasks", {}).items():  # of a group: a commit for each task it could do
        if said_of["status"] != "blocked" and not said_of.get("no_commit"):
            for path, text in (said_of.get("files") or {f"{name}-{task}.txt": "x\n"}).items():
                os.makedirs(os.path.dirname(f"{tree}/{path}"), exist_ok=True)
                open(f"{tree}/{path}", "w").write(text)
            git("add", ".")
            git("commit", "-qm", f"w\n\nAutopilot-Task: {task}")
if os.path.exists(home + "/push"):
    git("push", "-q", "origin", branch)
if mode == "done":  # it can be resumed later
    open(home + "/session-" + a[a.index("--session-id") + 1], "w").write(name + " " + branch)
if mode in ("steps", "report"):
    session = a[a.index("--session-id") + 1]
    open(home + "/session-" + session, "w").write(name + " " + branch)
    steps(name, branch)
    mode = "done"
if mode in ("slow", "deaf"):
    mark("working")
    time.sleep(60)
if mode == "late":  # its report comes as it is asked to end
    mark("working")
    signal.signal(signal.SIGTERM, lambda *_: None)
    signal.pause()
    mode = "done"
if mode == "stubborn":  # with a command in a group of its own, as Claude Code's shells are
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    shell = subprocess.Popen(["sleep", "61"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    open(home + "/shell", "w").write(str(shell.pid))
    mark("working")
    time.sleep(60)
if mode == "wait":
    open(home + "/session-" + a[a.index("--session-id") + 1], "w").write(name + " " + branch + " cut")
    mark("working")
    while not told_to_finish():
        time.sleep(0.05)
    mode = "done"
if mode.startswith("held:"):  # so that several end together
    mark("working")
    while not told_to_finish():
        time.sleep(0.05)
    mode = mode[5:]
if mode.startswith("error:"):
    print(json.dumps(spent | {"is_error": True, "result": mode[6:]}))
elif mode == "empty":
    print(json.dumps({"result": "hi"}))
else:
    print(json.dumps(spent | {"modelUsage": {"m": {}}, "structured_output": {
        "status": mode, "branch": branch, "pr": os.environ.get("PR", ""), "built": "x", "split": "Alone: small", "changes": [], "checks": [], "decisions": [], "noticed": [],
        "left": list(filter(None, [os.environ.get("LEFT")])), "question": {"ask": "", "why": "", "recommend": ""}} | more}))
'''

GH = r'''#!/usr/bin/env python3
import json, os, re, subprocess, sys
home = os.environ["AUTOPILOT_HOME"]
file = home + "/prs.json"
prs = json.load(open(file))  # url: [branch, state, the branch it goes into, its merge commit, when it was merged]
more = json.load(open(home + "/github.json")) if os.path.exists(home + "/github.json") else {}  # what else GitHub says

def hub(*args, repo="one"):
    return subprocess.check_output(["git", "-C", home + "/../" + repo + ".git", *args], text=True).strip()
if sys.argv[1:3] == ["api", "graphql"] and "MERGED_EVENT" in sys.argv[-1]:  # where a PR really went
    if "no-target" in more:
        sys.exit("HTTP 502")
    url = sys.argv[sys.argv.index("-F") + 1].removeprefix("url=")
    went = json.load(open(home + "/went.json")) if os.path.exists(home + "/went.json") else {}
    merges = [] if "no-event" in more else [{"mergeRefName": went.get(url, (prs[url] + ["main"])[2])}]
    print(json.dumps({"data": {"resource": {"timelineItems": {"nodes": merges}}}}))
    sys.exit()
if sys.argv[1:3] == ["api", "graphql"]:  # the files in some folders of main, or when some files were last changed
    name = os.path.basename(os.getcwd())
    open(home + "/asked-github", "a").write(name + "\n")
    if name in more.get("down", []):
        sys.exit("HTTP 502")
    found, last = {"url": "https://github.com/o/" + name, "ref": {"target": {"oid": hub("rev-parse", "main", repo=name)}}}, r'("(?:[^"\\]|\\.)*")'
    for key, folder in re.findall(r"(f\d+):object\(expression:" + last, sys.argv[-1]):
        entries, folder = [], json.loads(folder)
        if subprocess.run(["git", "-C", home + "/../" + name + ".git", "rev-parse", "-q", "--verify", folder], capture_output=True).returncode == 0:
            for line in filter(None, hub("ls-tree", "-z", folder, repo=name).split("\0")):
                (_, kind, oid), path = line.split("\t")[0].split(), line.split("\t")[1]
                entries.append({"name": path, "type": kind, "oid": oid, "object": {"text": hub("cat-file", "blob", oid, repo=name)} if kind == "blob" else {}})
        found[key] = {"entries": entries} if entries else None
    if "history" in sys.argv[-1] and "no-dates" in more:
        sys.exit("HTTP 504")
    for key, path in re.findall(r"(f\d+):history\(first:1,path:" + last, sys.argv[-1]):
        found["ref"]["target"][key] = {"nodes": [{"committedDate": hub("log", "-1", "--format=%cI", "main", "--", json.loads(path), repo=name)}]}
    print(json.dumps({"data": {"repository": found}}))
    sys.exit()
def kept(name):
    return json.load(open(home + "/" + name)) if os.path.exists(home + "/" + name) else {}
def keep(name, what):
    json.dump(what, open(home + "/" + name, "w"))
def squash(name, number, below, how):
    """One PR of a stack goes to main. GitHub goes on naming the branch below as where it went."""
    pr = prs[f"https://github.com/o/{name}/pull/{number}"]
    tree = hub("merge-tree", "--write-tree", *([f"--merge-base={below}"] if below else []), "main", pr[0], repo=name)
    head = hub("rev-parse", pr[0], repo=name)
    commit = hub("commit-tree", tree, "-p", "main", *(["-p", head] if how == "merge" else []), "-m", f"#{number}", repo=name)
    hub("update-ref", "refs/heads/main", commit, repo=name)
    pr[1:] = ["MERGED", (pr + ["main"])[2], commit, "2026-01-01T00:00:0%dZ" % (number % 10), head]
    keep("went.json", kept("went.json") | {f"https://github.com/o/{name}/pull/{number}": "main"})
    return head
if sys.argv[1:3] == ["api", "-i"]:  # GitHub's stacks, and merging one
    method, path, fields = sys.argv[4], sys.argv[5], sys.argv[8:]
    assert sys.argv[6:8] == ["-H", "X-GitHub-Api-Version: 2026-03-10"], sys.argv
    open(home + "/stack-calls", "a").write(json.dumps([method, path.split("/", 3)[3], *fields[1::2]]) + "\n")
    def says(code, said=None):
        print(f"HTTP/2.0 {code} X\nContent-Type: application/json\n" + ("" if said is None else "\n" + json.dumps(said)))
        sys.exit(code >= 400)
    def shown(number):
        out = []
        for n in there[number]:
            branch, state, into, commit, at, head = (lambda pr: pr + ["main", None, None, None][len(pr) - 2:])(prs[f"https://github.com/o/{name}/pull/{n}"])
            out.append({"number": n, "state": "open" if state == "OPEN" else "closed", "merged_at": at, "head": {"ref": branch, "sha": head or hub("rev-parse", branch, repo=name)}})
        return {"number": int(number), "open": True, "base": {"ref": more.get("stack-base", "main")}, "created_at": made["at"], "pull_requests": out}
    _, _, name, what, *rest = path.split("/")
    there, ops, made = kept("stacks.json"), kept("ops.json"), {"at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if what.startswith("stacks?"):
        number = int(what.split("=")[1])
        says(200, [shown(n) for n, all in there.items() if number in all])
    if what == "stacks" and not rest:
        if "late-push" in more:  # a worker was faster
            branch = prs[more["late-push"]][0]
            hub("update-ref", f"refs/heads/{branch}", hub("commit-tree", branch + "^{tree}", "-p", branch, "-m", "late", repo=name), repo=name)
        if "stack-refuse" in more or "-f" in fields:
            says(422, {"message": "Validation Failed", "errors": [more.get("stack-refuse", "Numbers, please.")], "status": "422"})
        number = str(70 + len(there))
        there[number] = [int(f.split("=")[1]) for f in fields[1::2]]
        keep("stacks.json", there)
        if "make-lost" in more:
            sys.exit("timeout")
        says(201, shown(number))
    if what == "stacks":
        if "undo-fails" in more or any(op["over"] is None for op in ops.values()):
            says(409, {"message": "Being modified.", "status": "409"})
        merged = [n for n in there[rest[0]] if prs[f"https://github.com/o/{name}/pull/{n}"][1] == "MERGED"]
        there.pop(rest[0])
        keep("stacks.json", there | ({rest[0]: merged} if merged else {}))
        there[rest[0]] = merged
        says(200, shown(rest[0])) if merged else says(204)
    def state(op):
        if op["over"] is None and "slow" not in more:  # it is done now
            below, todo = None, [n for n in op["all"] if prs[f"https://github.com/o/{name}/pull/{n}"][1] == "OPEN"]
            stop = more.get("stop-after", len(todo))
            for n in todo[:stop]:
                below = squash(name, n, below, op["how"])
            op["over"] = "merged" if stop >= len(todo) else "failed"
            json.dump(prs, open(file, "w"))
            keep("ops.json", ops)
        return {"status": op["over"] or "pending", "details": {"message": more.get("says", "Base branch was modified."), **({"uuid": op["uuid"]} if op["over"] is None else {})}}
    number = int(rest[0])
    if method == "PUT" and "then" in more and os.path.exists(home + "/asked-once"):  # what it says to the second try
        says(more["then"], {"message": "You have exceeded a secondary rate limit.", "status": str(more["then"])})
    if method == "PUT":
        open(home + "/asked-once", "w")
        given = dict(f.split("=", 1) for f in fields[1::2])
        assert given["merge_action"] == "direct_merge"
        all = next(all for all in there.values() if number in all)
        if given["sha"] != hub("rev-parse", prs[f"https://github.com/o/{name}/pull/{number}"][0], repo=name):
            says(422, {"message": "Head branch was modified.", "status": "422"})
        op = next((op for op in ops.values() if op["over"] is None), None)
        code = 409 if op else 202
        if "MERGED" in prs[f"https://github.com/o/{name}/pull/{number}"]:
            says(200, {"status": "merged", "details": {"message": "x"}})
        op = op or {"uuid": "u%d" % len(ops), "all": all[:all.index(number) + 1], "how": given["merge_method"], "over": None}
        ops[op["uuid"]] = op
        keep("ops.json", ops)
        if "lost" in more:
            if "slow" not in more:
                state(op)
            if more["lost"] == "all":  # and from now on nothing can be read
                keep("github.json", more | {"no-prs": True})
            sys.exit("timeout")
        said = {"status": "pending", "details": {"message": "x", "uuid": op["uuid"]}}
        says(code, said)
    op = ops.get(rest[2]) if "not-found" not in more else None
    says(200, state(op)) if op else says(404, {"message": "Not Found", "status": "404"})
if sys.argv[1] == "repo":
    print(json.dumps({"nameWithOwner": more.get("name", "o/" + os.path.basename(os.getcwd())), "viewerDefaultMergeMethod": more.get("method", "SQUASH")}
                     | {f"{w}Allowed": w in more.get("allowed", ["mergeCommit", "rebaseMerge", "squashMerge"]) for w in ("mergeCommit", "rebaseMerge", "squashMerge")}))
    sys.exit()
if sys.argv[1] == "api" and sys.argv[2].endswith("/files"):
    _, _, name, _, number, _ = sys.argv[2].split("/")
    branch, _, into = (prs[f"https://github.com/o/{name}/pull/{number}"] + ["main"])[:3]
    words = {"A": "added", "D": "removed"}
    for line in hub("diff", "--name-status", "--no-renames", f"{into}...{branch}", repo=name).splitlines():
        how, path = line.split("\t")
        blob = [] if ".sha" not in sys.argv[-1] else ["" if how == "D" else hub("rev-parse", f"{branch}:{path}", repo=name)]
        print("\t".join([words.get(how, "modified"), *blob, path]))
    sys.exit()
if sys.argv[1] == "api" and "/git/blobs/" in sys.argv[2]:
    print(hub("cat-file", "blob", sys.argv[2].split("/")[-1], repo=sys.argv[2].split("/")[2]))
    sys.exit()
if sys.argv[1] == "api" and sys.argv[2].endswith("/rules/branches/main"):
    print(json.dumps(more.get("rules", [])))
    sys.exit()
if sys.argv[1] == "api" and sys.argv[2].endswith("/protection"):
    print(json.dumps(more.get("protection", {"message": "Branch not protected"})))
    sys.exit("protection" not in more)
if sys.argv[1] == "api" and sys.argv[2] != "-X":  # the PR itself
    print(json.dumps({"rebaseable": more.get("rebaseable", True)}))
    sys.exit()
if sys.argv[1] == "api":  # merges it in the way that was asked for
    open(home + "/merges", "a").write(json.dumps(sys.argv) + "\n")
    _, _, name, _, number, _ = sys.argv[4].split("/")
    pr = prs[f"https://github.com/o/{name}/pull/{number}"]
    if any(int(number) in all for all in kept("stacks.json").values()):
        print(json.dumps({"message": "This PR is in a stack.", "status": "405"}))
        sys.exit(1)
    if "refuse" in more or f"sha={hub('rev-parse', pr[0], repo=name)}" not in sys.argv:
        print(json.dumps({"message": more.get("refuse", "Head branch was modified."), "status": more.get("status", "409")}))
        sys.exit(1)
    tree = hub("merge-tree", "--write-tree", "main", pr[0], repo=name)
    commit = hub("commit-tree", tree, "-p", "main", "-m", "squashed", repo=name)
    if "merge_method=merge" in sys.argv:
        commit = hub("commit-tree", tree, "-p", "main", "-p", pr[0], "-m", "merged", repo=name)
    if "merge_method=rebase" in sys.argv:
        commit = hub("rev-parse", "main", repo=name)
        for one in hub("rev-list", "--reverse", f"main..{pr[0]}", repo=name).split():
            tree = hub("merge-tree", "--write-tree", "--merge-base", one + "^", commit, one, repo=name)
            commit = hub("commit-tree", tree, "-p", commit, "-m", hub("log", "-1", "--format=%B", one, repo=name), repo=name)
    hub("update-ref", "refs/heads/main", commit, repo=name)
    pr[1:] = ["MERGED", "main", commit, "2026-01-01T00:00:00Z"]
    json.dump(prs, open(file, "w"))
    print("cut o" if "lost" in more else json.dumps({"sha": commit, "merged": True}))
    sys.exit("lost" in more)
if sys.argv[2] == "edit":
    if os.path.exists(os.environ["AUTOPILOT_HOME"] + "/no-edit"):
        sys.exit(1)
    prs[sys.argv[3]][2] = sys.argv[sys.argv.index("--base") + 1]
    json.dump(prs, open(file, "w"))
elif sys.argv[2] == "view":
    if sys.argv[3].isdigit():
        sys.argv[3] = f"https://github.com/{more.get('name')}/pull/{sys.argv[3]}"
    if sys.argv[3] not in prs or "no-prs" in more:
        sys.exit(1)
    if "mergeStateStatus" in sys.argv[-1]:
        branch, state, into = (prs[sys.argv[3]] + ["main"])[:3]
        name, number = sys.argv[3].split("/")[4::2]
        print(json.dumps({"number": int(number), "url": sys.argv[3], "state": state, "isDraft": False, "headRefName": branch, "baseRefName": into, "headRefOid": hub("rev-parse", branch, repo=name),
                          "mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN", "statusCheckRollup": [], "isCrossRepository": False} | more.get("pr", {}) | more.get("prs", {}).get(number, {})))
        sys.exit()
    if "-q" not in sys.argv:
        pr = prs[sys.argv[3]]
        branch, state, into, commit, at, head = pr + ["main", None, None, None][len(pr) - 2:]
        print(json.dumps({"state": state, "headRefName": branch, "headRefOid": head, "baseRefName": into, "mergeCommit": commit and {"oid": commit},
                          "mergedAt": at, "url": sys.argv[3], "isCrossRepository": sys.argv[3] in more.get("forks", [])}))
        sys.exit()
    print(prs[sys.argv[3]][1])
else:
    branch = sys.argv[sys.argv.index("--head") + 1]
    print(json.dumps([{"url": u, "isCrossRepository": u in more.get("forks", []), "headRepositoryOwner": {"login": "them"}} for u, pr in prs.items() if pr[0] == branch]))
'''


# In place of launchctl, osascript and caffeinate: the tests must never reach the real ones.
MAC = r'''#!/usr/bin/env python3
import json, os, sys
name = os.path.basename(sys.argv[0])
with open(os.environ["AUTOPILOT_HOME"] + "/" + name, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
sys.exit(name == "launchctl" and sys.argv[1] == "print" or "refuse" in os.environ and sys.argv[1] == "bootstrap")
'''

STAND_INS = {"claude": CLAUDE, "gh": GH, "launchctl": MAC, "osascript": MAC, "caffeinate": MAC}
WHO = {"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "gc.auto", "GIT_CONFIG_VALUE_0": "0", "GIT_CONFIG_KEY_1": "maintenance.auto", "GIT_CONFIG_VALUE_1": "false",
       "GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{w}_{k}": "t@t" for w in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}
# What the commands use of Python itself. It is loaded once here, as loading it takes longer than most commands do.
LOADED = ("argparse", "concurrent.futures.thread", "contextlib", "datetime", "errno", "fcntl", "hashlib", "logging", "math", "plistlib", "shlex", "tomllib",
          "typing", "unicodedata", "urllib.request", "uuid", "zoneinfo")


@functools.cache
def made():
    """What every test starts with, made once: the stand-ins, compiled, and the two repos. Each test gets a copy."""
    temp = tempfile.TemporaryDirectory()
    owner = os.getpid()
    atexit.register(lambda: os.getpid() == owner and temp.cleanup())
    at = Path(temp.name).resolve()
    (at / "bin").mkdir()
    for name, text in STAND_INS.items():
        (at / f"stand_in_{name}.py").write_text(text)
        compiled = py_compile.compile(str(at / f"stand_in_{name}.py"), str(at / f"{name}.pyc"), doraise=True)
        (at / "bin" / name).write_text(f"#!{sys.executable} -S\nimport marshal\nexec(marshal.loads(open({compiled!r}, 'rb').read()[16:]))\n")
        (at / "bin" / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | WHO
    for name in ("one", "two"):
        (at / "root" / name / "docs").mkdir(parents=True)
        for spec in "abc":
            (at / "root" / name / f"docs/{spec}.md").write_text(f"# {name} {spec}\n")
        for args in (["init", "-q", "-b", "main", "--template="], ["add", "docs"], ["commit", "-qm", "docs"]):
            subprocess.run(["git", *args], cwd=at / "root" / name, env=env, check=True)
        for folder in ("info", "hooks"):
            (at / "root" / name / ".git" / folder).mkdir()
        (at / "root" / name / ".git/info/exclude").touch()
    for module in LOADED:
        importlib.import_module(module)
    return at


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.remove, temp)
        self.dir = Path(temp.name).resolve()
        self.home, self.root, bin = self.dir / "home", self.dir / "root", self.dir / "bin"
        self.home.mkdir()
        shutil.copytree(made() / "bin", bin)
        shutil.copytree(made() / "root", self.root)
        self.prs({})
        self.config = json.loads((ROOT / "config.example.json").read_text()) | {
            "root": str(self.root), "repos": [{"name": "one"}, {"name": "two", "not_as_orchestrator": ["fable"]}]}
        self.save_config()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))} | {
            "AUTOPILOT_HOME": str(self.home), "AUTOPILOT_AGENTS": str(self.dir / "agents"),
            "AUTOPILOT_SETTINGS": str(self.dir / "settings.json"), "AUTOPILOT_BRAKE": "0.2",
            "AUTOPILOT_TRANSCRIPTS": str(self.dir / "transcripts"), "PATH": f"{bin}:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1",
            **WHO}

    def remove(self, temp):
        """A worker that the test left behind may still write there, and the scripts that end with it."""
        end = time.time() + 20
        while True:
            try:
                return temp.cleanup()
            except OSError:
                if time.time() > end:
                    raise
            self.end_all()
            time.sleep(0.05)

    def end_all(self):
        """Ends every process that has this test's folder in its command."""
        for line in subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True).stdout.splitlines():
            if str(self.dir) in line:
                try:
                    os.kill(int(line.split()[0]), signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def copy(self, *without):
        """Autopilot's own files, to change them or to run them from somewhere else. The page in it is built already,
        so a test that changes what the page is made of needs stand-ins for npm and Vite."""
        copy = self.dir / "copy"
        for folder in ("core", "page"):
            shutil.copytree(ROOT / folder, copy / folder, ignore=shutil.ignore_patterns("__pycache__", "node_modules", *without))
        shutil.copy(ROOT / "autopilot.py", copy)
        return copy

    def repo(self, name):
        path = self.root / name
        (path / "docs").mkdir(parents=True)
        self.git(name, "init", "-q", "-b", "main")
        for spec in "abc":
            (path / f"docs/{spec}.md").write_text(f"# {name} {spec}\n")
        self.commit(name)

    def git(self, repo, *args):
        p = subprocess.run(["git", *args], cwd=self.root / repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def commit(self, repo):
        self.git(repo, "add", "docs")
        self.git(repo, "commit", "-qm", "docs")

    def write(self, repo, files, days=0):
        """Puts these files, {path: text}, on main, as if that was so many days ago. Without a text, one is removed."""
        for path, text in files.items():
            file = self.root / repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.unlink() if text is None else file.write_text(text)
        self.git(repo, "add", "-A", "docs")
        at = f"{int(time.time() - days * 86400 - 60)} +0000"
        subprocess.run(["git", "commit", "-qm", "docs"], cwd=self.root / repo, env=self.env | {"GIT_COMMITTER_DATE": at, "GIT_AUTHOR_DATE": at}, check=True)
        if (self.dir / f"{repo}.git").exists():
            self.git(repo, "push", "-q", "origin", "main")

    def remote(self, repo):
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.dir / f"{repo}.git"], check=True)
        self.git(repo, "remote", "add", "origin", str(self.dir / f"{repo}.git"))
        self.git(repo, "push", "-q", "origin", "main")

    def ends(self, url, state="MERGED", head=None):
        """This PR is merged or closed on GitHub, and nobody here knows yet. `head` is its last commit then, if more came later."""
        prs, hub = json.loads((self.home / "prs.json").read_text()), ["git", "-C", str(self.dir / "one.git")]

        def git(*args):
            return subprocess.check_output([*hub, *args], env=self.env, text=True).strip()
        branch, commit = prs[url][0], None
        if state == "MERGED":
            commit = git("commit-tree", git("merge-tree", "--write-tree", "main", head or branch), "-p", "main", "-m", "squashed")
            git("update-ref", "refs/heads/main", commit)
        self.prs(prs | {url: [branch, state, "main", commit, "2026-01-01T00:00:00Z", git("rev-parse", head or branch)]})

    def prs(self, prs):
        (self.home / "prs.json").write_text(json.dumps(prs))

    def save_config(self):
        draft = self.home / "config.draft"
        draft.write_text(json.dumps(self.config))
        draft.replace(self.home / "config.json")  # in one step: `watch` may be reading it

    def assertGone(self, pid):
        end = time.time() + 5
        while time.time() < end:
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
            if not state or state.startswith("Z"):
                return
            time.sleep(0.05)
        self.fail(f"process {pid} still runs")

    def feature(self, **features):
        self.config["features"] |= features
        self.save_config()

    def limit(self, **limits):
        self.config["limits"] |= limits
        self.save_config()

    def start(self, *args, grace=10, **env):
        code = f"import sys; sys.path.insert(0, {str(ROOT)!r}); import autopilot, worker; worker.GRACE = {grace}; autopilot.main()"
        return subprocess.Popen([sys.executable, "-c", code, *args], env=self.env | env, cwd=self.root / "one",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def call(self, *args, **options):
        code, out, err = self.forked(args, **options) if threading.active_count() == 1 else self.started(args, **options)
        return json.loads(out) if code == 0 else err.strip()

    def started(self, args, **options):
        p = self.start(*args, **options)
        out, err = p.communicate(timeout=PATIENCE)
        return p.returncode, out, err

    def forked(self, args, grace=10, **env):
        """What `start` does, sooner."""
        def command():
            sys.path.insert(0, str(ROOT))
            import autopilot
            import worker
            worker.GRACE = grace
            autopilot.main()
        return self.fork(command, args, self.env | env, self.root / "one")

    def run_code(self, code, *args, env=None, cwd=None):
        """What `python3 -c` prints for this code. It must not fail."""
        env = env or self.env
        if threading.active_count() > 1:
            return subprocess.check_output([sys.executable, "-c", code, *args], env=env, cwd=cwd, text=True)

        def run():
            main = sys.modules["__main__"] = types.ModuleType("__main__")
            exec(code, vars(main))
        status, out, err = self.fork(run, args, env, cwd)
        self.assertEqual(status, 0, err)
        return out

    def fork(self, run, args, env, cwd):
        """(exit code, output, errors) of `run` in a copy of this process, which has Python and its library loaded already.
        Autopilot's own files are loaded again there, as they read the environment then. Never with other threads: the copy would hang."""
        ended, held = os.pipe()  # closed when the copy ends
        with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
            pid = os.fork()
            if not pid:
                code = 1
                try:
                    for n, file in enumerate((out.fileno(), err.fileno(), held), 1):
                        os.dup2(file, n, inheritable=n < 3)
                    os.closerange(4, 1024)
                    code = self.run_here(run, args, env, cwd)
                finally:
                    os._exit(code)
            os.close(held)
            try:
                late = not select.select([ended], [], [], PATIENCE)[0]
                if late:
                    os.kill(pid, signal.SIGKILL)
            finally:
                os.close(ended)
                code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
            out.seek(0)
            err.seek(0)
            self.assertFalse(late, f"{args} took too long")
            return code, out.read(), err.read()

    def run_here(self, run, args, env, cwd):
        """Runs this as a program of its own would, and returns its exit code."""
        sys.stdout, sys.stderr = open(1, "w", closefd=False), open(2, "w", closefd=False)
        os.chdir(cwd or ".")
        os.environ.clear()
        os.environ.update(env)
        for name, module in list(sys.modules.items()):
            if str(getattr(module, "__file__", None) or "").startswith(str(ROOT)):
                del sys.modules[name]
        sys.path[:] = [p for p in sys.path if not p.startswith(str(ROOT))]
        sys.argv = ["-c", *args]
        code = 0
        try:
            run()
        except SystemExit as end:
            code = end.code if isinstance(end.code, int) else int(end.code is not None)
            if code and not isinstance(end.code, int):
                print(end.code, file=sys.stderr)
        except BaseException:
            traceback.print_exc()
            code = 1
        threading._shutdown()
        sys.stdout.flush()
        sys.stderr.flush()
        return code

    def add(self, id, *args, repo="one", source="docs/a.md", task="Build it.", type="custom"):
        return self.call("add", "--repo", repo, "--id", id, "--type", type, "--task", task, *(["--source", source] if source else []), *args)

    def work(self, fake="done", run="n", skip=(), **options):
        return self.call("work", "--run", run, *skip, FAKE=fake, **options)

    def states(self):
        return {t["id"]: t["state"] for t in self.call("list")["tasks"]}

    def ledger(self, kind="result"):
        return [e for e in map(json.loads, (self.home / "ledger.jsonl").read_text().splitlines()) if e["type"] == kind]

    def wait_for(self, name):
        end = time.time() + PATIENCE
        while not (self.home / name).exists():
            self.assertLess(time.time(), end, f"{name} never appeared")
            time.sleep(0.05)

    def alive(self):
        try:
            os.kill(int((self.home / "pid").read_text()), 0)
            return True
        except ProcessLookupError:
            return False
