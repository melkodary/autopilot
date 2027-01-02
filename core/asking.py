"""Questions to the session that made a decision. A copy of it answers, which can only read files: `autopilot.py ask`.

They are kept in `local/decisions/<session>.json`, beside what the owner thinks of the decisions:
{"asked": [{"number": the decision, "q": the question, "at": when, "began": when its answer was begun, "was": what the decision was marked with when it was asked, if anything, then "a": the answer,
"change": what it suggests, "took": there and true if the owner asked for that change, so the decision was marked with it, "answered": when, or "failed": why there is none, "blind": whether it couldn't see the files, "seen": whether the owner saw the answer}],
"copy": {"id": its session, "ready": whether it has answered, "runs": how many runs the real session had by then}}.

Each question starts a process, which outlives the page. They take turns, and each answers all that is open in its session.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import brake
import decisions
import follow_up
import github
import history
import pausing
import shell
import store
import usage
import worker

PATIENCE = float(os.environ.get("AUTOPILOT_ANSWER", 300))  # seconds an answer may take
LOOK = .3  # seconds between looks at whether the owner stopped it
FRESH = 60  # seconds a reading of the usage is good for, so that later questions don't wait for one
ANSWER = worker.fields(
    answer=worker.text("your answer to the owner, at most 120 words"),
    change=worker.text("if the owner asked for it to be done another way, or your answer suggests that: the change as one sentence, as an "
                       "instruction that can be carried out as it stands, such as: List them oldest first. Else empty"),
    took={"enum": ["answer", "choice"], "description": "choice if the owner told you to do it another way, or agreed to what you suggested. "
                                                       "answer if they asked, wondered or compared, want it left as it is, only acknowledge, and whenever in doubt"})
CUT_OFF = "It was cut off before it could answer."
GONE = re.compile("No conversation found", re.I)


# What the page does

def ask(task, session, number, words="", again=None):
    """Puts a question to the session, or the one at this place `again`, and starts what answers it."""
    at = time.time()
    config = store.load_config()

    def check():
        result = decisions.check(task, session)
        if type(number) is not int or not 0 < number <= len(decisions.decided(result)):
            raise store.Refused("there is no such decision")
        decisions.refuse_sent(task, "asked")
    check()
    if again is None and not words.strip():
        raise store.Refused("write a question first")
    if not follow_up.remembered(session):
        raise store.Refused(f"{follow_up.FORGOTTEN}, so it can't be asked any more")
    if why := full(config):
        raise store.Refused(f"not asked, because {why}")
    answering = alive(session)
    with holding(session) as lock:
        with decisions.keeping(session) as kept:
            check()  # again: reading the usage takes seconds
            asked = kept.setdefault("asked", [])
            was = {"was": d} if (d := kept["decisions"].get(str(number))) else {}
            if again is None:
                asked.append({"number": number, "q": words.strip(), "at": at} | was)
            else:
                old = asked[again] if type(again) is int and 0 <= again < len(asked) else {}
                if old.get("number") != number or "a" in old or decisions.is_open(old) and answering:
                    raise store.Refused("that question is asked already")
                asked[again] = {"number": number, "q": old["q"], "at": at} | was
        # It gets the lock too, so the question counts as being answered from now until that process is gone.
        subprocess.Popen([sys.executable, str(store.ROOT / "autopilot.py"), "ask", "--", session], pass_fds=[lock.fileno()], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop(task, session, number, place):
    """Ends one question. What answers it notices that by itself."""
    decisions.check(task, session)
    with decisions.keeping(session) as kept:
        asked = kept.get("asked", [])
        if type(place) is int and 0 <= place < len(asked) and asked[place]["number"] == number and decisions.is_open(asked[place]):
            asked[place]["failed"] = decisions.STOPPED


def saw(task, session, number):
    """The owner opened the card, so its answers are no news any more."""
    decisions.check(task, session)
    with decisions.keeping(session) as kept:
        for q in kept.get("asked", []):
            if q["number"] == number and "a" in q:
                q["seen"] = True


def threads(session):
    """{number: its questions, oldest first, each with its `place` in the file}, as the page shows them."""
    asked, found = decisions.whole(session).get("asked", []), {}
    if any(decisions.is_open(q) for q in asked) and not alive(session):
        asked = cut_off(session, asked)
    for place, q in enumerate(asked):
        found.setdefault(str(q["number"]), []).append({k: v for k, v in q.items() if k != "was"} | {"place": place})
    return found


def cut_off(session, seen):
    """What answered these is gone, so those still open get no answer. Its Claude may be left, which nobody watches any more."""
    if copy := decisions.whole(session).get("copy"):
        worker.stop_session(copy["id"])
    with decisions.keeping(session) as kept:
        for q, before in zip(kept["asked"], seen, strict=False):
            if decisions.is_open(q) and q == before:  # else it was answered just before, or asked again since
                q["failed"] = CUT_OFF
        return kept["asked"]


def full(config):
    """Why nothing can be asked now: the usage is over a mark for pausing, or can't be read. Else None."""
    saved = usage.last_saved()
    if saved and 0 <= time.time() - datetime.fromisoformat(saved["at"]).timestamp() < FRESH and not pausing.over(config["limits"], saved["usage"]):
        return None
    found = usage.live(datetime.now().astimezone())
    if not found:
        return "your usage can't be read"
    usage.save(found)
    return pausing.over(config["limits"], {k: used for k, (used, _) in found.items()})


# Whether something answers. A lock goes with its process, however that ends.

def lock_of(session):
    decisions.FOLDER.mkdir(exist_ok=True)
    return (decisions.FOLDER / f".{session}.lock").open("a")


@contextmanager
def holding(session):
    with lock_of(session) as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        yield lock


def alive(session):
    """Whether a process is there to answer."""
    with decisions.locked(), lock_of(session) as lock:  # one look at a time, or two would see each other
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
        except BlockingIOError:
            return True


def wait_until_over(session, patience=2 * worker.GRACE):
    """After its questions were stopped: until the process that answered them is gone."""
    end = time.monotonic() + patience
    while alive(session) and time.monotonic() < end:
        time.sleep(.1)


# The process that answers

def answer(session):
    """Answers what is open in this session, one after the other."""
    if not re.fullmatch(r"[\w-]+", session) or not (decisions.FOLDER / f"{session}.json").exists():
        raise store.Refused("nothing was asked in that session")
    worker.end_on_signals()
    with holding(session), (decisions.FOLDER / ".asking").open("a") as turn:
        while not my_turn(turn):
            if not any(decisions.is_open(q) for q in decisions.whole(session).get("asked", [])):
                return {"answered": 0}  # all were stopped while they waited
            time.sleep(LOOK)
        with decisions.keeping(session) as kept:
            for q in kept.get("asked", []):
                if decisions.is_open(q) and "began" in q:  # by a process that is gone: this one has the turn
                    q["failed"] = CUT_OFF
        count = 0
        while found := begin(session):
            place, q = found
            try:
                said = answer_one(session, place, q)
            except Exception as err:  # a mistake here must not leave the question open
                print(f"can't answer: {err!r}", file=sys.stderr)
                said = {"failed": f"It could not be asked: {err}"}
            with decisions.keeping(session) as kept:  # so that nothing comes between the mark and the answer
                now = kept["asked"][place]
                if said and now["at"] == q["at"] and decisions.is_open(now):
                    if said.get("took") and not take(session, kept, now, said["change"]):
                        del said["took"]
                    now |= said
            count += 1
    return {"answered": count}


def take(session, kept, q, change):
    """Marks the decision with what the owner asked for, and says whether it did. If not, the answer only suggests it."""
    # A mark that was made while this was on its way is newer. One that an earlier request made is not.
    now = kept["decisions"].get(str(q["number"]))
    earlier = [{"mark": "change", "want": o["change"]} for o in kept["asked"] if o["number"] == q["number"] and o.get("took") and o["at"] < q["at"]]
    if now != q.get("was") and now not in earlier:
        return False
    try:
        task = (result_of(session) or {}).get("task")
        decisions.check(task, session)
        decisions.put(task, kept["decisions"], q["number"], "change", change)
    except Exception as err:  # the answer is kept all the same
        print(f"not marked: {err}", file=sys.stderr)
        return False
    return True


def result_of(session):
    """The latest report of the task whose decisions are kept under this session, or None."""
    return next((r for r in history.last_results().values() if decisions.cards_of(r) == session), None)


def my_turn(turn):
    try:
        fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def files_of(repo, result, session):
    """Where its files are: its worktree, made again if that is gone, or None."""
    tree, branch, pr = follow_up.tree_of(repo, result["task"], session), result.get("branch"), result.get("pr")
    if not tree.is_dir() and branch:
        # Without a PR of its own on main, a result counts as given up once its branch is gone here. Asking must not change that.
        here = shell.git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")[0] == 0
        if here or pr and (not result.get("base") or (github.pr_view(repo, pr) or {}).get("state") == "open"):
            follow_up.bring_back(repo, result["task"], session, branch)
    return tree if tree.is_dir() else None


def begin(session):
    """The open question that was asked first, and its place."""
    with decisions.keeping(session) as kept:
        waits = [(q["at"], place) for place, q in enumerate(kept.get("asked", [])) if decisions.is_open(q)]
        if not waits:
            return None
        place = min(waits)[1]
        kept["asked"][place]["began"] = time.time()
        return place, dict(kept["asked"][place])


def still(session, place, q):
    """Whether this is still to be answered. Once stopped, it may have been asked again."""
    now = decisions.whole(session).get("asked", [])[place]
    return now["at"] == q["at"] and decisions.is_open(now)


def answer_one(session, place, q):
    """What to keep of it: the answer, or why there is none. None if the owner stopped it."""
    config = store.load_config()
    result = result_of(session)
    if not result:
        return {"failed": "This task has another report by now."}
    repo = Path(config["root"]) / result["repo"]
    tree = files_of(repo, result, session)
    if not still(session, place, q):
        return None
    runs = sum(c["session"] == session for c in store.events("claim"))
    for _ in range(2):
        copy = decisions.whole(session).get("copy") or {}
        if copy:
            worker.stop_session(copy["id"])  # left by a process that was killed
        # After a follow-up the old one doesn't know the changes. One that never answered may hold only a part of the session.
        new = not copy.get("ready") or copy["runs"] != runs or not follow_up.remembered(copy["id"])
        if new:
            copy = {"id": str(uuid.uuid4()), "ready": False, "runs": runs}
            store.append({"type": "copy", "task": result["task"], "session": session, "copy": copy["id"]})
            keep_copy(session, copy)
        said, error = run(config, result, session, copy["id"], new, message(result, session, q, new, tree), tree or repo,
                          lambda: still(session, place, q))
        if new or not error or not GONE.search(error):
            break
        keep_copy(session, None)  # only the copy is gone
    if said:
        keep_copy(session, copy | {"ready": True})
        change = said["change"].strip()
        return ({"a": said["answer"].strip(), "change": change, "answered": time.time()} | ({} if tree else {"blind": True})
                | ({"took": True} if said.get("took") == "choice" and change else {}))
    return error and {"failed": in_words(error)}


def keep_copy(session, copy):
    with decisions.keeping(session) as kept:
        kept["copy"] = copy


def message(result, session, q, new, tree):
    """What the copy is told. A new one also gets what was said so far, by the one before it."""
    decided, kept = decisions.decided(result), decisions.whole(session)
    asked = kept.get("asked", [])
    lines = []
    if new:
        lines = [(store.ROOT / "agents" / "question.md").read_text().strip(), ""]
        before = [o for o in asked if "a" in o]
        if before:
            lines += ["# What was said before", "", "Another copy of you answered these."]
            marks = kept.get("decisions", {})
            for o in sorted(before, key=lambda o: o["at"]):
                stands = marks.get(str(o["number"]), {}).get("want") == o["change"]
                told = ("Taken as their choice" if stands else "Taken as their choice, not marked now") if o.get("took") else "It suggested"
                lines += ["", f"About decision {o['number']}, the owner asked: {o['q']}", f"The answer: {o['a']}", *([f"{told}: {o['change']}"] if o["change"] else [])]
            lines += [""]
    if not tree:
        lines += ["Your worktree and its branch can't be opened any more. You are in the owner's own checkout, where the files may not be as you left them. "
                  "Say so if your answer depends on them.", ""]
    d = decided[q["number"] - 1]
    lines += [f"# About decision {q['number']}", "", d["what"], *([f"Why: {d['why']}"] if d.get("why") else []), *([f"The other way: {d['other_way']}"] if d.get("other_way") else []),
              "", "The owner says:", "", q["q"]]
    return "\n".join(lines)


def run(config, result, session, copy, new, said, cwd, wanted):
    """(what it answered or None, what went wrong or None). Both are None if the owner stopped it."""
    cmd = [*shell.claude(), "--json-schema", json.dumps(ANSWER), *(["--model", result["model"]] if result.get("model") else []), "--effort", "low",
           *(["--resume", session, "--fork-session", "--session-id", copy] if new else ["--resume", copy]), "--name", "autopilot: a question",
           "--tools", "Read,Grep,Glob", "--permission-prompts", "none", "--strict-mcp-config"]
    watched = brake.Worker(config, copy, time.time())  # not from before: it holds what the session itself used
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=shell.clean_env(), text=True, start_new_session=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as err:
        return None, f"Claude Code can't start: {err}"
    end = time.monotonic() + PATIENCE
    try:
        while True:
            try:
                out, err = p.communicate(said, timeout=LOOK)
                break
            except subprocess.TimeoutExpired:
                said = None  # it has that already
            if not wanted():
                worker.stop(p)
                return None, None
            if time.monotonic() >= end:
                worker.stop(p)
                return None, f"It took longer than {PATIENCE / 60:g} minutes, so it was stopped."
            if why := watched.look():
                worker.stop(p)
                return None, f"Autopilot stopped it, because {why}."
    except BaseException:
        worker.stop(p)
        raise
    try:
        data = json.loads(out)
    except ValueError:
        return None, (err or out).strip()[-500:] or f"exit code {p.returncode}"
    if data.get("is_error"):
        return None, str(data.get("result") or data.get("subtype"))[-500:]
    found = data.get("structured_output")
    return (found, None) if found else (None, "It gave no answer.")


def in_words(error):
    """What went wrong, for the thread."""
    if GONE.search(error):
        return f"{follow_up.FORGOTTEN}, so it can't be asked any more."
    if not worker.USAGE_LIMIT.search(error):
        return error
    now = datetime.now().astimezone()
    reset = usage.reset_time(error, now)
    if not reset:
        resets = [at for used, at in (usage.live(now) or {}).values() if used >= 99 and at]
        reset = max(resets, default=None)
    return "You hit a usage limit before it could answer." + (f" It resets on {usage.on(reset)}." if reset else "")
