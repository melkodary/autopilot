"""Every run that each task had, for the side of its screen. All of it is in the ledger, so also those from before the nights that the page keeps."""
import history
import say
import store
import transcript
from common import ms, when
from session import one_line


def tries(config):
    """{task: its runs, the latest first}. A run of a group is one of each task in it, and what it cost is the group's."""
    found, begun, saved = {}, set(), store.spent()
    now, there = {c["session"] for c in history.running(config)}, {p.stem for p in transcript.TRANSCRIPTS.glob("*/*.jsonl")}
    for n, run in enumerate(runs := history.runs()):
        c, r = run.claim, run.result or {}
        works = not r and c["session"] in now and not any(later.claim["session"] == c["session"] for later in runs[n + 1:])
        status = "done" if c.get("round") and r.get("report") else r.get("status") or ("running" if works else "failed")
        row = {"at": ms(when(c)), "why": one_line(r.get("error") or ""), "by_itself": not c["run"].endswith(store.BY_HAND), "went_on": c["session"] in begun,
               # When a worker was found left behind says nothing about when it stopped.
               "took": ms(when(r)) - ms(when(c)) if r and not r.get("orphan") else None, "session": c["session"], "there": c["session"] in there}
        cost = (saved.get((c["session"], c["at"])) or {}).get("cost")
        begun.add(c["session"])
        sections = (r.get("report") or {}).get("tasks") or {}
        for task in (c["task"], *(c.get("group", ()) if not c.get("round") else ())):
            mine, section = found.setdefault(task, []), sections.get(task) or {}
            how = "Back in line" if section.get("back") else say.label(section.get("status") or status)
            mine.insert(0, {"n": len(mine) + 1, "how": how, **row, "cost": cost if task == c["task"] else None})
    return found
