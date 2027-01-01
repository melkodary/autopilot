"""The sessions of Claude Code that are open on this Mac, in the owner's repos.

`watch` asks Claude Code for them every 30 seconds and keeps what it says in `local/sessions.json`, and the page reads that:
{"at": when, "sessions": [{"id", "name", "state", "since", "cwd", "repo"}], "others": how many are open elsewhere,
"unread": how many couldn't be read, "failed": why the last look failed, if it did}. After a failed one the rest is from the last
good one. Of the sessions elsewhere only the number is kept.
"""
import json
import os
import re
import signal
import subprocess
import time
from contextlib import suppress
from pathlib import Path

import shell
import store

KEPT = store.LOCAL / "sessions.json"
CHECK = float(os.environ.get("AUTOPILOT_SESSIONS", 30))  # seconds between looks
PATIENCE = 20  # seconds the command gets
OWN = "autopilot: "  # how the name of each session begins that autopilot starts itself
ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
STATES = {"busy": "Working", "working": "Working", "waiting": "Waits for you", "blocked": "Waits for you", "idle": "Idle", "done": "Idle"}


def keep_looking():
    """For a thread of `watch`, whose own looks can wait minutes for GitHub."""
    while True:
        try:
            look()
        except (Exception, SystemExit) as err:  # a config being edited, a full disk: the next look is soon
            print(f"can't list the open sessions: {err!r}", flush=True)
        time.sleep(CHECK)


def look():
    listed, why = read()
    found = None if why else sort_out(listed)
    if listed and found["unread"] == len(listed):
        why = "None of the sessions in it could be read"
    store.write_whole(KEPT, json.dumps(kept() | {"failed": why} if why else found))


def kept():
    return store.read_json(KEPT) or {}


def read():
    """(the list, None), or (None, why it can't be read)."""
    try:
        p = subprocess.Popen([os.environ.get("AUTOPILOT_CLAUDE", "claude"), "agents", "--json"], env=shell.clean_env(), text=True, errors="replace",
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as err:
        return None, f"Claude Code can't be started: {err.strerror or err}"
    with p:
        try:
            out, wrong = p.communicate(timeout=PATIENCE)
        except subprocess.TimeoutExpired:
            return None, f"It took over {PATIENCE:g} seconds"
        finally:
            if p.returncode is None:
                with suppress(OSError):  # it ended just now
                    os.killpg(p.pid, signal.SIGKILL)  # with what it started
    # A list in a form that isn't known may name sessions outside the repos, so that is never repeated.
    words = "" if out.lstrip().startswith(("[", "{")) else out
    if p.returncode:
        return None, first_line(wrong) or first_line(words) or f"It ended with exit code {p.returncode}"
    try:
        if isinstance(listed := json.loads(out), list):
            return listed, None
    except ValueError:
        pass
    return None, first_line(words) or "It didn't give a list"


def first_line(text):
    return next((line.strip()[:200] for line in text.splitlines() if line.strip()), "")


def sort_out(listed):
    """What to keep of them."""
    config, started = store.load_config(), set(autopilots())  # a session's line is there before it starts
    root = Path(config["root"])
    repos = {(root / r["name"]).resolve(): r["name"] for r in config["repos"]}
    found, others, unread = [], 0, 0
    for entry in listed:
        cwd = entry.get("cwd") if isinstance(entry, dict) else None
        if not isinstance(cwd, str) or not os.path.isabs(cwd) or "\0" in cwd:
            unread += 1
            continue
        id, name, since = entry.get("sessionId"), entry.get("name"), entry.get("startedAt")
        id = id if isinstance(id, str) and ID.fullmatch(id) else None
        name = name.strip() if isinstance(name, str) else ""
        if name.startswith(OWN) and id not in started:  # it only reads the usage, and is gone in seconds
            continue
        folder = Path(cwd).resolve()
        repo = next((repos[f] for f in (folder, *folder.parents) if f in repos), None)
        if not repo:
            others += 1
            continue
        found.append({"id": id, "name": name, "state": state(entry), "cwd": cwd, "repo": repo,
                      "since": int(since) if type(since) in (int, float) and 0 < since < 1e14 else None})
    return {"at": time.time(), "sessions": found, "others": others, "unread": unread}


def state(entry):
    """A background session can have a `state` and a `status`, and then the first one counts."""
    said = entry.get("state") or entry.get("status")
    return STATES.get(said, "Open") if isinstance(said, str) else "Open"


def autopilots():
    """{session: its latest claim} of those that autopilot started. One that answers a question has the claim of the session it was
    asked of, with the task it was asked about and `asked`."""
    found = {}
    for e in store.events():
        if e["type"] == "claim":
            found[e["session"]] = e
        elif e["type"] == "copy":
            found[e["copy"]] = {"repo": found.get(e["session"], {}).get("repo", ""), "task": e["task"], "asked": True}
    return found
