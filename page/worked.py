"""Keeps where the time of each ended session went, in local/worked.json, as Claude Code deletes a session's files after some weeks.

An entry is added once a session has ended, and again when it went on and ended again. None is ever removed. Nothing of what the
worker or its agents were told or said is kept: only times, names of commands and the lines of its agents, with secrets hidden.
"""
import json
import sys
import time

import history
import session
import store
import transcript
import used

KEPT = store.LOCAL / "worked.json"
COMMANDS = 30  # the longest that are kept
EVERY = 600  # seconds


def entry(config, runs):
    """What is kept of the session of these runs, or None if its file is gone or isn't one that we know."""
    claim = runs[-1].claim
    if not (path := transcript.of(claim["session"])):
        return None
    its = session.Session(path, session.folder(config, claim))  # not `opened`, which holds on to it
    its.main.read(its.reader)
    if not its.main.known:
        return None
    said = used.Read(its, runs, False, 0)  # none is at work, so the time now says nothing
    time_of = used.summed(said.parts)
    return {"runs": len(runs), "at": runs[-1].result["at"], "repo": claim["repo"], "worked": sum(t["ms"] for t in time_of), "time": time_of,
            "agents": [{"id": a["id"], "role": a["line"], "time": a["time"], "parts": used.summed(a["parts"])} for a in said.agents],
            "commands": [{key: c[key] for key in ("name", "ran", "failed", "ms")} for c in used.commands(said.files, said.backgrounds, said.broke, [], said.runs)[:COMMANDS]]}


def poorer(new, old):
    """Whether something of the old entry is missing from the new one, as Claude Code had deleted a part of the session's files when it
    was read again. Going on only adds time and agents."""
    return new["worked"] < old["worked"] or not {a["id"] for a in old["agents"]} <= {a["id"] for a in new["agents"]}


def save():
    """Adds the sessions that have ended since the last time."""
    config = store.load_config()
    # One that is there and can't be read raises: writing over it would lose what it holds.
    found = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    sessions, added = {}, False
    for run in history.runs():
        sessions.setdefault(run.claim["session"], []).append(run)
    at_work = {c["session"] for c in history.running(config)}
    for id, runs in sessions.items():
        if not runs[-1].result or id in at_work or id in found and found[id]["runs"] >= len(runs):
            continue
        try:
            new = entry(config, runs)
        except Exception as err:  # only its kind: the message may hold what was read
            print(f"can't keep where the time of session {id} went: {type(err).__name__}", file=sys.stderr, flush=True)
            continue
        if new and not (id in found and poorer(new, found[id])):
            found[id], added = new, True
    if added:
        store.write_whole(KEPT, json.dumps(found))


def keep():
    """Saves now and then again and again, and never ends."""
    while True:
        try:
            save()
        except Exception as err:
            print(f"can't keep where the time went: {type(err).__name__}", file=sys.stderr, flush=True)
        time.sleep(EVERY)
