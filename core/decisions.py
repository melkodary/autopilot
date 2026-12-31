"""What the owner thinks of the decisions that a finished task's worker made: `local/decisions/<session>.json`.

It holds {"decisions": {number: {"mark": "kept"} or {"mark": "change", "want": their words, "task": the new task that
makes the change, if there is one}}}. A decision that isn't in it is still open. Its number is its place in the report.
"""
import fcntl
import json
from contextlib import contextmanager

import store

FOLDER = store.LOCAL / "decisions"


def cards_of(result):
    """The session whose decisions the owner can go through, or None. Only a finished task has them."""
    return result["session"] if result["status"] == "done" and decided(result) else None


def decided(result):
    return (result.get("report") or {}).get("decisions") or []


def read(session):
    return (store.read_json(FOLDER / f"{session}.json") or {}).get("decisions", {})


@contextmanager
def changing(session):
    """What is kept of this session, to change it. Nothing else writes meanwhile, and nothing is written after an error."""
    FOLDER.mkdir(exist_ok=True)
    with (FOLDER / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        file = FOLDER / f"{session}.json"
        if file.exists() and store.read_json(file) is None:
            raise store.Refused(f"{file.name} in local/decisions can't be read. Mend or remove it first")
        kept = read(session)
        yield kept
        store.write_whole(file, json.dumps({"decisions": kept}, indent=1, ensure_ascii=False) + "\n")


def check(task, session):
    """The report the page showed must still be the latest. This also keeps odd names out of the file's path."""
    result = store.last_results().get(task)
    if not result or cards_of(result) != session or not session:
        raise store.Refused("this task has another report by now. Reload the page")
    return result


def decide(task, session, number, mark, want=""):
    """Marks one decision as "kept" or "change", or opens it again. Returns what is kept of them all."""
    if type(number) is not int or not 0 < number <= len(decided(check(task, session))):
        raise store.Refused("there is no such decision")
    if mark not in ("open", "kept", "change"):
        raise store.Refused("there is no such mark")
    if mark == "change" and not want.strip():
        raise store.Refused("say how you want it")
    with changing(session) as kept:
        if new := kept.get(str(number), {}).get("task"):
            raise store.Refused(f"the task {new} makes this change already. Edit or remove that one")
        kept.pop(str(number), None)
        if mark != "open":
            kept[str(number)] = {"mark": mark} | ({"want": want.strip()} if mark == "change" else {})
    return kept


def hand_over(task, session, asked, add):
    """Adds the task that makes these changes, {number: the words it was given}, and notes on each which task that is.
    It holds the lock while it adds, so that two forms can't send the same change."""
    check(task, session)
    with changing(session) as kept:
        found = [kept.get(n) or {} for n in asked]
        if any(d.get("task") for d in found):
            raise store.Refused("one of these changes is in a new task already. Go back to the decisions")
        if not found or [d.get("want") for d in found] != list(asked.values()):
            raise store.Refused("what you want changed is different by now. Go back to the decisions")
        new = add()
        for d in found:
            d["task"] = new


def let_go(task):
    """A new task was removed, so the changes in it are still to be made."""
    for file in FOLDER.glob("*.json"):
        if any(d.get("task") == task for d in read(file.stem).values()):
            with changing(file.stem) as kept:
                for d in kept.values():
                    if d.get("task") == task:
                        del d["task"]
