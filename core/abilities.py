"""What a task can do on the page, for one that a worker did and for a session of the owner's that they adopted.

It is worked out each time it is asked, and never kept. Each ability is YES, NO if the task never had it, or LOST if it had it: the page
leaves out the control of one that is NO, and shows that of one that is LOST in grey, with the reason.
"""
from pathlib import Path
from typing import NamedTuple

import follow_up
import store

YES, NO, LOST = "yes", "no", "lost"
NAMES = {"history": "History and statistics", "merge": "PR tracking and merge", "report": "Report and decisions", "follow_up": "Follow-up"}
OUTSIDE = "Started outside autopilot"


class Ability(NamedTuple):
    can: str
    why: str = ""  # in words
    kind: str | None = None  # of a follow-up that can't be: what is in the way, as follow_up.hindrance() names it


def of(config, event, prs=(), branch=None):
    """{each of NAMES: an Ability} of the task with this claim, or this result if it has one. `prs` and `branch` are those of an adopted one, as
    adopted.py gives them."""
    return of_adopted(config, event, prs, branch) if event.get("origin") == "adopted" else of_worker(Path(config["root"]) / event["repo"], event)


def of_worker(repo, event):
    return {"history": Ability(YES), "merge": Ability(YES) if event.get("pr") else Ability(NO, "It has no PR."),
            "report": Ability(YES) if event.get("report") else Ability(NO, "It hasn\u2019t reported yet."), "follow_up": going_on(repo, event)}


def going_on(repo, event):
    if event.get("status") != "done":
        return Ability(NO, "It isn\u2019t done yet.")
    try:
        why = follow_up.hindrance(repo, event)
    except OSError:  # its repo is gone
        why = None
    if not why and not (store.FINISHED / f"{event['task']}.toml").exists():
        why = "file", "its task file isn't with the finished ones any more"
    return Ability(LOST, why[1], why[0]) if why else Ability(YES)


def of_adopted(config, event, prs, branch):
    gone = event.get("why") == "gone"
    return {"history": Ability(LOST, "Claude Code has no file of its session, so its cost and its PRs aren\u2019t known.") if gone else
            Ability(YES, "It is in the nights once it is over. Its cost is counted apart from the workers\u2019."),
            "merge": merging(config, event["repo"], prs, branch),
            "report": Ability(NO, "A session that autopilot didn\u2019t start was never asked for a report."), "follow_up": Ability(NO, OUTSIDE)}


def merging(config, repo, prs, branch):
    if not prs:
        return Ability(NO, "No PR yet: its folder is on main." if branch == "main" else "No PR yet.")
    left = [p for p in prs if p["state"] in ("open", None)]  # nobody has looked yet at one without a state
    if not left:
        return Ability(NO, "None of its PRs is open.")
    if repo not in [r["name"] for r in config["repos"]]:
        return Ability(LOST, f"The repo {repo} isn\u2019t in config.json any more.")
    if any(p["state"] is None for p in left):
        return Ability(YES, "An open PR can be merged from here, once GitHub has said how it is.")
    if len(prs) == 1:
        return Ability(YES, f"PR {left[0]['number']} is open, and can be merged from here.")
    one = "The one that is open" if len(left) == 1 else "All of them are open, and each" if len(left) == len(prs) else f"The {len(left)} that are open"
    return Ability(YES, f"It has {len(prs)} PRs. {one} can be merged from here.")
