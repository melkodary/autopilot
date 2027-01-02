"""The bell: what happened since the owner last looked. All of it comes from the ledger, so it never asks git or GitHub."""
import json
import threading
from contextlib import suppress

import brake
import groups
import history
import say
import store
from common import basics, ms, title, when
from nights import KEPT as NIGHTS, day, days

SEEN = store.LOCAL / "bell.json"  # {"seen": how many lines of the ledger the owner has seen}. Not in the ledger: `watch` looks at the whole queue when that changes
ROWS = 20  # what came earlier fills the list up to so many
SESSION = {"stopped": "Stopped", "goes on": "Still going", "uses a lot": "Using a lot"}
changing = threading.Lock()


# What was seen

def keep(seen):
    store.write_whole(SEEN, json.dumps({"seen": seen}))


def read():
    """The ledger, and how much of it was seen. Only for who has `changing`, or a longer ledger could be taken for a shorter one. Without the
    file all of it counts as seen, and so does one that is shorter than that: the owner put back an old copy."""
    log, kept = store.events(), store.read_json(SEEN)
    seen = kept.get("seen") if isinstance(kept, dict) else None
    if type(seen) is int and 0 <= seen <= len(log):
        return log, seen
    with suppress(OSError):  # such as a full disk: the next look tries it again
        keep(len(log))
    return log, len(log)


def begin():
    """As the page's server starts: what ends from now on is new, also if nobody opens the page before that."""
    with changing:
        read()


def looked(upto):
    """The owner saw the list that went up to this line. An older list, in a tab that was open for long, takes nothing back."""
    with changing:
        log, seen = read()
        if (now := min(upto, len(log))) > seen:
            keep(now)


# What happened

def happened(log):
    """[(the number of its line, what makes its row)], the latest first. A task has one row, for how its latest run ended, and none while it
    runs again. So have a group and a session."""
    found, runs, counts, sent = {}, {}, {}, {}
    stops, holds = history.stops(log)
    for n, e in enumerate(log, 1):
        if e["type"] == "changes":
            sent[e["session"], e["round"]] = e
        elif e["type"] == "claim":
            night = day(e["run"])
            counts[night] = counts.get(night, 0) + 1
            runs[e["session"]] = {"night": night, "n": counts[night], "follows": sent.get((e["session"], e.get("round")))}
            for task in (e["task"], *(e.get("group", ()) if not e.get("round") else ())):  # a group takes the place of its tasks
                found.pop(task, None)
        elif e["type"] == "result" and e["session"] in runs:
            run = runs[e["session"]]
            if not (e["status"] == "paused" and e.get("by_owner")):
                found[e["task"]] = (n, 0), ended, (e, run)
            if n - 1 in stops:
                found["itself", n] = (n, 1), itself, (e, run, stops[n - 1], holds and n - 1 == max(stops))
        elif e["type"] == "brake" and e.get("what") in SESSION:
            found["session", e["session"]] = (n, 0), of_session, (e,)
    return sorted(found.values(), key=lambda row: row[0], reverse=True)


def ended(e, run, latest):
    """How a run of a task, a group or a follow-up ended, in the words of the Mac's notification."""
    report, follows, task, status = e.get("report") or {}, run["follows"], e["task"], e["status"]
    sections = {} if follows else report.get("tasks") or {}
    asks = [id for id in e.get("group", ()) if id in sections and sections[id]["status"] == "blocked" and not sections[id].get("back")]
    if follows and report:
        status, came = "done", latest.get(task, {}).get("came")
        text = say.came(came) if came else report.get("built") or ""
    elif sections:
        status, task, text = "blocked" if asks else status, (asks or [task])[0], groups.tally(sections)
    elif status == "paused":
        text = f"Paused, because {e['error']}."
    else:
        text = (report.get("question") or {}).get("ask") or report.get("built") or say.upper(e.get("error") or "")
    return {"word": say.label(status), "name": basics(e["task"], e["repo"], follows, title(e))["name"], "text": text,
            "task": task, "night": run["night"], "n": run["n"], "session": None}


def itself(e, run, why, holds, latest):
    return {"word": "Stopped itself", "name": "Autopilot", "text": f"{say.upper(why)}." + " Nothing starts until you switch it on." * holds,
            "task": None, "night": run["night"], "n": None, "session": None}


def of_session(e, latest):
    used = f" {brake.told(e['what'], brake.spending(e['dollars'], e['agents']))}." if "dollars" in e else ""
    return {"word": SESSION[e["what"]], "name": e["title"], "text": f"Your session.{used}",
            "task": None, "night": None, "n": None, "session": e["session"]}


def answer():
    """The rows, and up to which line of the ledger they go."""
    with changing:
        log, seen = read()
    kept, latest = days(), history.last_results()
    first = kept[-1] if len(kept) == NIGHTS else ""  # the page keeps none from before it

    def shown(of):
        e, *more = of
        return more[0]["night"] in kept if more else f"{when(e).astimezone():%Y-%m-%d}" >= first
    rows = [(place, make, of) for place, make, of in happened(log) if shown(of)]
    new = sum(n > seen for (n, _), _, _ in rows)
    return {"upto": len(log), "rows": [{"id": f"{n}-{part}", "at": ms(when(of[0])), "new": n > seen, **make(*of, latest)} for (n, part), make, of in rows[:max(new, ROWS)]]}
