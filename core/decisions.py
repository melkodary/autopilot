"""What the owner thinks of the decisions that a finished task's worker made: `local/decisions/<session>.json`. And sending
the changes to that session, or asking it to solve the PR's conflicts, and taking that back.

It holds {"decisions": {number: {"mark": "kept"} or {"mark": "change", "want": their words, "task": the new task that
makes the change, if there is one, "round": the follow-up it was last sent with, "late": whether that one made it only after the
merge}}}. A decision that isn't in it is still open.
Its number is its place in the reports of its session, one after the other. asking.py keeps its questions in the same file.
"""
import fcntl
import json
from contextlib import contextmanager

import follow_up
import history
import store

FOLDER = store.LOCAL / "decisions"
STOPPED = "You stopped it."  # why a question has no answer


def cards_of(result):
    """The session whose decisions the owner can go through, or None. Only a finished task has them."""
    # A task of a group has none of its own: they are numbered through on the group, which has the session.
    return result["session"] if result["status"] == "done" and decided(result) and not result.get("of") else None


def decided(result):
    return (result.get("report") or {}).get("decisions") or []


def whole(session):
    return store.read_json(FOLDER / f"{session}.json") or {}


def read(session):
    return whole(session).get("decisions", {})


def broken(session):
    """Whether what is kept of it is there and can't be read."""
    file = FOLDER / f"{session}.json"
    return file.exists() and store.read_json(file) is None


def is_open(question):
    """Whether it still has to be answered."""
    return "a" not in question and "failed" not in question


def talk(kept, number):
    """What was asked about this decision and answered, for the session that wasn't part of it."""
    return [{k: q[k] for k in ("q", "a", "change")} for q in kept.get("asked", []) if str(q["number"]) == number and "a" in q]


def outcomes():
    """{(session, round): {number: whether that change was made}}, for each follow-up with a report."""
    return {(e["session"], e["round"]): {str(a["decision"]): a["done"] for a in e["report"].get("asked") or []}
            for e in store.events("result") if e.get("round") and e.get("report")}


def mark_of(session, number, kept, ended):
    """Its mark as the owner sees it. `ended` is what outcomes() gave: what a follow-up did is known from its report."""
    d = kept.get(number)
    if not d:
        return "open"
    if d.get("task"):
        return "task"
    made = ended.get((session, d.get("round")))
    return d["mark"] if made is None else "changed" if made.get(number) else "not"


@contextmanager
def locked():
    """Held for an instant by whatever marks, sends or takes back, and by a run that begins to make the changes."""
    FOLDER.mkdir(exist_ok=True)
    with (FOLDER / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextmanager
def keeping(session):
    """All that is kept of this session, to change it. Nothing else writes meanwhile, and nothing is written after an error."""
    with locked():
        file = FOLDER / f"{session}.json"
        if broken(session):
            raise store.Refused(f"{file.name} in local/decisions can't be read. Mend or remove it first")
        kept = {"decisions": {}} | whole(session)
        yield kept
        store.write_whole(file, json.dumps(kept, indent=1, ensure_ascii=False) + "\n")


@contextmanager
def changing(session):
    """The same, only for what the owner thinks of the decisions."""
    with keeping(session) as kept:
        yield kept["decisions"]


def check(task, session):
    """The report the page showed must still be the latest. This also keeps odd names out of the file's path."""
    result = history.last_results().get(task)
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
        put(task, kept, number, mark, want)
    return kept


def put(task, kept, number, mark, want=""):
    """The marking itself, for one who is changing what is kept."""
    refuse_sent(task, "marked")
    if new := kept.get(str(number), {}).get("task"):
        raise store.Refused(f"the task {new} makes this change already. Edit or remove that one")
    kept.pop(str(number), None)
    if mark != "open":
        kept[str(number)] = {"mark": mark} | ({"want": want.strip()} if mark == "change" else {})


def hand_over(task, session, asked, add):
    """Adds the task that makes these changes, {number: the words it was given}, and notes on each which task that is.
    It holds the lock while it adds, so that two forms can't send the same change."""
    check(task, session)
    with changing(session) as kept:
        being_made(task)
        if history.sent().get(task, {}).get("conflict"):
            refuse_sent(task, "put in a new task")  # both would work on the same PR
        found, ended = [kept.get(n) or {} for n in asked], outcomes()
        if any(d.get("task") for d in found):
            raise store.Refused("one of these changes is in a new task already. Go back to the decisions")
        if not found or [d.get("want") for d in found] != list(asked.values()) or any(mark_of(session, n, kept, ended) != "change" for n in asked):
            raise store.Refused("what you want changed is different by now. Go back to the decisions")
        new = add()
        for d in found:
            d["task"] = new
        take_back_failed(task)


def take_back_failed(task):
    """Its session couldn't make the changes, and now a new task does."""
    while (sent := history.follow_ups().get(task)) and sent["over"] in (None, "failed") and not sent.get("conflict"):
        back(sent)


def let_go(task):
    """A new task was removed, so the changes in it are still to be made."""
    for file in FOLDER.glob("*.json"):
        if any(d.get("task") == task for d in read(file.stem).values()):
            with changing(file.stem) as kept:
                for d in kept.values():
                    if d.get("task") == task:
                        del d["task"]


def let_go_of_round(session, number):
    """What this follow-up changed came after the merge, so it is on no main and still to be made. `late` says so."""
    with changing(session) as kept:
        for d in kept.values():
            if d.get("round") == number and not d.get("task"):
                del d["round"]
                d["late"] = True


def refuse_sent(task, what):
    """Refuses to have something "marked" or "asked" while the session has something to do."""
    if sent := history.sent().get(task):
        raise store.Refused(f"its session was asked to resolve the conflicts of its PR, so nothing can be {what} now. Take that back first, or wait until it is done"
                            if sent.get("conflict") else f"the changes are sent, so nothing can be {what} now. Take them back first, or wait until they are made")


def refuse_merging(result):
    if (result.get("pr") or "").lower() in history.being_merged():
        raise store.Refused("GitHub may be merging its PR now. Wait until that is over")


def being_made(task):
    if history.is_busy(store.load_config(), task):
        raise store.Refused("the changes are being made now. Pause that first")


def send(task, session, asked):
    """Sends all changes, {number: the owner's words as the page showed them}, to the session that made the decisions. That
    puts its task back in the queue. A question that is still open is stopped. Returns the number of this round."""
    check(task, session)
    with keeping(session) as all_kept:
        kept = all_kept["decisions"]
        if (out := history.sent().get(task)) and not out.get("conflict"):
            raise store.Refused("the changes are sent already")
        refuse_sent(task, "sent")
        ended = outcomes()
        mine = {n: d for n, d in kept.items() if mark_of(session, n, kept, ended) == "change"}
        if not mine or {n: d["want"] for n, d in mine.items()} != asked:
            raise store.Refused("what you want changed is different by now. Look at it again first")
        file, queued = store.FINISHED / f"{task}.toml", store.QUEUE / f"{task}.toml"
        if not file.exists() or queued.exists():
            raise store.Refused("its task file isn't with the finished ones any more. Queue the changes as a new task")
        refuse_merging(history.last_results()[task])
        if not follow_up.remembered(session):
            raise store.Refused(f"{follow_up.FORGOTTEN}. Queue the changes as a new task")
        decided_now = decided(history.last_results()[task])
        number = next_round(session)
        stop_questions(all_kept)
        store.append({"type": "changes", "task": task, "session": session, "round": number, "changes": [
            {"decision": int(n), "what": decided_now[int(n) - 1]["what"], "want": mine[n]["want"], "talk": talk(all_kept, n)} for n in sorted(mine, key=int)]})
        for d in mine.values():
            d["round"] = number
        file.rename(queued)
    return number


def next_round(session):
    return 1 + sum(e["session"] == session for e in store.events("changes"))


def stop_questions(kept):
    """A copy can't answer while the session itself goes on."""
    for q in kept.get("asked", []):
        if is_open(q):
            q["failed"] = STOPPED


def send_conflicts(task, session, words=""):
    """Asks the session of a finished task to solve the conflicts of its PR: a follow-up too, but without changes to decisions.
    What the owner marked stays as it is. `words` is what they say about a conflict that was left to them."""
    result = history.last_results().get(task)
    if not result or result["status"] != "done" or result.get("of") or not result.get("pr") or not session or result["session"] != session:
        raise store.Refused("this task has another report by now. Reload the page")
    with keeping(session) as kept:
        if task in history.sent():
            raise store.Refused("something was sent to its session already. Wait until that is done, or take it back first")
        file, queued = store.FINISHED / f"{task}.toml", store.QUEUE / f"{task}.toml"
        if not file.exists() or queued.exists():
            raise store.Refused("its task file isn't with the finished ones any more. Queue a task that links this PR")
        refuse_merging(result)
        if not follow_up.remembered(session):
            raise store.Refused(f"{follow_up.FORGOTTEN}. Queue a task that links this PR")
        number = next_round(session)
        stop_questions(kept)
        store.append({"type": "changes", "task": task, "session": session, "round": number, "changes": [], "conflict": {"words": words.strip()}})
        file.rename(queued)
    return number


def take_back(task):
    """The changes aren't made, or not again after they failed. Marks and words stay."""
    with locked():
        sent = history.follow_ups().get(task)
        if not sent or sent["over"] in ("made", "back"):
            raise store.Refused("there are no changes to take back")
        being_made(task)
        back(sent)


def back(sent):
    store.append({"type": "changes_back", **{k: sent[k] for k in ("task", "session", "round")}})
    put_away(sent["task"])


def put_away(task):
    """Its follow-up is over, so its file goes back to the finished ones."""
    file = store.QUEUE / f"{task}.toml"
    if file.exists():
        store.FINISHED.mkdir(exist_ok=True)
        file.rename(store.FINISHED / file.name)
