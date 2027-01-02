"""What the page shows of finished and stuck tasks: what needs the owner, what was done lately, and the changes that were sent."""
from pathlib import Path

import abilities
import again
import auto_merge
import decisions
import follow_up
import github
import history
import look
import onward
import say
import session
import stacking
import store
from common import PARTS, group_sections, ms, name, sections, title, when

RECENT = 5


def stacked(repo, result):
    """What the owner should know about the PR this one was built on, or nothing."""
    if not result.get("base") or result["pr"] == result["base"]["pr"]:
        return ""
    pr, where, said = github.pr_view(repo, result["pr"]), github.ground(repo, result["base"]), stacking.latest(result)
    if not pr or not where:
        return f"Built on {name(result['base']['task'], result['repo'])}. Nobody has looked at it on GitHub yet, so check that one before you merge."
    now, below = where
    title = name(now["task"], result["repo"])
    if pr["state"] == "merged":
        state = (github.ground(repo, result) or (now, {"state": "open"}))[1]
        return {"merged": "It is merged.", "open": f"It was merged into {title}, and gets to main with that one."}.get(
            state["state"], "It was merged into a branch that doesn't get to main any more, so it is not on main. Open a new PR from its branch. To give it up, remove its worktree and its branch on this Mac.")
    if below["state"] in ("closed", "stranded"):
        text = f"Built on {title}, " + ("which you closed without merging" if below["state"] == "closed" else "which never got to main") + ", so its changes are in here too."
        return text + (" Point it at main on GitHub before you merge it, or it won't get there." if pr["into"] in stacking.chain(result["base"]) else "")
    target = "main" if below["state"] == "merged" else below["branch"]
    text = f"Built on {title}, " + ("which is merged." if target == "main" else "which goes to main first.")
    if pr["into"] != target and pr["into"] in stacking.chain(result["base"]):
        text = f"Don't merge it yet: it still goes into the branch of a PR that is merged already. Autopilot points it at {'main' if target == 'main' else title} within minutes, unless it is off."
    how = said and said["how"]
    if how == "conflict":  # on a finished one, "Resolve conflicts" is beside it
        text += " It conflicts with what changed there since." + " Queue a task that links this PR to resolve it." * (result["status"] != "done")
    elif how == "failed":
        text += f" Autopilot could not update it: {said['onto']}."
    elif how == "updated" and when(said) >= when(result):  # a follow-up reports on what it found
        text += " Autopilot has merged what changed there into it since, so the reported checks are from before that."
    return text


def where(repo, result):
    """Where the work is, if the PR doesn't say it all."""
    return stacked(repo, result) if result.get("pr") else f"On the branch {result['branch']}." if result.get("branch") else ""


def cards(config, queued, seen):
    """`seen` is the look that gave what is `queued`. What needs the owner, what was merged or closed lately, the merged research and specs whose next step is offered, what became of
    each finished task: {task: merged, open or closed}, and the finished ones whose changes were sent: {task: its card}."""
    root, states, needs, recent, offered = Path(config["root"]), {t["id"]: t["state"] for t in queued}, [], [], []
    steps, later = onward.Steps(config), {}  # and when something was last done with a finished task
    refs = steps.refs
    became, sent, follow_ups = {}, {}, history.follow_ups()
    states_of = {t["id"]: t for t in queued}
    switched, by_itself = auto_merge.lines(), {e["pr"].lower(): e for e in store.events("merge") if e.get("auto")}
    left = {e["session"] for e in store.events("leave")}  # the reports the owner has read and put away
    stuck = {t["id"]: {"task": t["id"], "task_type": t.get("type", ""), "repo": t["repo"], "status": "failed", "error": "It stopped without leaving a result."}
             | ({"group": {m["id"]: "" for m in t["members"]}} if "members" in t else {})
             for t in queued if t["state"].kind in look.STUCK}
    for r in (stuck | steps.last).values():
        report = sections(r)
        told = {"reported": bool(r.get("report")), **{k: report[k] for k in PARTS}, "branch": r.get("branch"), "type": r.get("task_type", ""),
                "only_report": bool(r.get("only_report")), "auto_merge": bool(states_of.get(r["task"], {}).get("auto_merge")) if r["task"] in stuck else auto_merge.of_run(r, switched)}
        if r["task"] in stuck:
            told["can_merge"] = auto_merge.can_switch(states_of[r["task"]])
        elif r["status"] == "done" and r.get("pr") and r["task"] not in follow_ups and auto_merge.may_run(r):
            told["can_merge"] = not auto_merge.is_over(r)
        if "group" in r:
            told |= {"group": True, "sections": group_sections(r, r), "changes": []}  # each task has its own
        called_it = title(r)
        only_report = r.get("only_report") and r["status"] == "done"  # nothing to merge, and no need to ask anyone
        ended = r["status"] == "done" and ("merged" if only_report else github.outcome(root, refs, r))
        if ended and r.get("of"):  # it is in its group's row
            became[r["task"]] = ended
            continue
        if ended:
            became[r["task"]] = ended
            told["cards"] = decisions.cards_of(r)
            follows = follow_ups.get(r["task"])
            if follows and follows["over"] in (None, "failed"):
                told["sent"] = about_sent(follows)
            if r.get("came"):
                told["came"] = {"text": say.came(r["came"]), "at": ms(when(r)), "conflict": "conflicts" in r["came"]}
            if follows and follows.get("conflict") and follows["over"] != "made":  # so that it isn't lost when nothing came of it
                told["answer"] = follows["conflict"]["words"]
            if follows and not follows["over"]:
                t = states_of.get(r["task"], {})
                sent[r["task"]] = {"id": r["task"], "name": called_it, "repo": r["repo"], "pr": r.get("pr"), "built": report["built"], **told,
                                   "hindered": hindered(t.get("hindered"), t["state"].text) if t.get("hindered") else None}
                continue
        unread = only_report and r["session"] not in left
        if ended in ("merged", "closed") and not unread:
            left_work, auto = r.get("pr") or r.get("branch"), by_itself.get((r.get("pr") or "").lower())
            nothing = only_report or onward.came_to_nothing(r)
            if at := steps.moved(r):
                later[r["task"]] = ms(at)
            (offered if steps.offers(r) else recent).append({"id": r["task"], "built": report["built"], "name": called_it, "repo": r["repo"], "pr": r.get("pr"), "at": ms(when(r)), **told,
                           "how": "done" if nothing else "merged" if ended == "merged" else "closed without a merge" if left_work else "done"}
                | ({"by_itself": True, "not_pulled": auto.get("not_pulled", "")} if auto else {}))
        elif ended or r["task"] in stuck:
            # `at` is when it ended, which is when it began to need the owner. A stuck task without a result has none.
            card = {"task": r["task"], "repo": r["repo"], "name": called_it, "title": called_it, "pr": r.get("pr"), "at": ms(when(r)) if r.get("at") else None, **told}
            if unread:
                needs.append(card | {"kind": "To read", "text": report["built"]})
                continue
            if ended:
                card["next"] = steps.after(r)
            needs.append(card | need(look.Kind.DONE if ended else states[r["task"]].kind, r, report, root / r["repo"]))
            if not ended:
                needs[-1]["go_on"] = going_on(seen, states_of[r["task"]], r)
                if needs[-1]["go_on"]["can"] and needs[-1]["kind"] == "Question":
                    needs[-1]["hint"] = ""  # the answer can be given on the card
            if ended and (told["cards"] or r.get("pr")):
                needs[-1] |= {"session": r["session"], **can_go_on(root / r["repo"], r)}
    # Merged or put away on this page: it may have finished long before.
    for e in store.events():
        if e["type"] in ("merge", "leave"):  # what is left may be one task of a group, whose row it moves
            row = steps.last.get(e["task"], {}).get("of") or e["task"]
            later[row] = max(later.get(row, 0), ms(when(e)))
    recent = sorted(reversed(recent), key=lambda r: -max(r["at"], later.get(r["id"], 0)))  # of two in the same second, the later one first
    kinds = ("Too fast", "Question", "Review", "To read", "Partly done", "Failed")
    needs.sort(key=lambda n: kinds.index(n["kind"]))
    recent = recent[:RECENT]
    offered.sort(key=lambda r: -max(r["at"], later.get(r["id"], 0)))
    for t in [*recent, *offered]:
        t["next"] = steps.after(steps.last[t["id"]])
    for t in [*needs, *recent, *offered, *sent.values()]:
        if session := t.get("cards") or t.get("session"):  # whether it can be asked, and what reading it again costs
            t |= {"forgotten": not follow_up.remembered(session), "reading": follow_up.reading(session)}
    lines = stacking.stacks(steps.last, lambda r: stacking.standing(root / r["repo"], r))
    for t in [*needs, *recent, *offered, *sent.values()]:
        t |= in_stack(root, lines, steps.last, t.get("task") or t["id"])
    return needs, recent, offered, became, sent


def in_stack(root, lines, results, task):
    """What a card says of the PRs that this one is built on or under: `stacked` has their tasks, the one that is merged first at the
    front, and `on` is the name of the one below as long as that isn't merged."""
    found = {"stacked": lines[task]} if task in lines else {}
    below = stacking.parent(results, results[task]) if task in results and stacking.own_pr(results[task]) else None
    if below and (github.pr_view(root / below["repo"], below["pr"]) or {"state": "open"})["state"] == "open":
        found["on"] = title(below)
    return found


def about_sent(follows):
    """What the page says of changes that were sent: what they are, and how the last run ended."""
    last = follows["last"] or {}
    return {"n": len(follows["changes"]), "changes": {str(c["decision"]): c["want"] for c in follows["changes"]}, "conflict": bool(follows.get("conflict")), "failed": follows["over"] == "failed",
            "error": say.upper(last.get("error") or ""), "at": ms(when(last)) if last else None}


def hindered(kind, text):
    return {"kind": kind, "text": say.upper(text)}


def can_go_on(repo, result):
    """Whether changes, or its conflicts, can go to the session of this open result: why not, or None."""
    can = abilities.going_on(repo, result)
    return {"hindered": hindered(can.kind, can.why) if can.can == abilities.LOST else None}


def going_on(seen, t, r):
    """Whether this task, which waits for the owner, can go on in the session of its last run: why not, or what autopilot would tell it and what reading
    it again costs."""
    if why := seen.no_going_on(t):
        return {"can": False, "why": again.sentence(why), "note": "", "reading": None, "session": None}
    try:
        cut = session.cut_off(r["session"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):  # Claude Code may change what it keeps
        cut = []
    kept = again.commits(seen.root / r["repo"], seen.refs[r["repo"]], r)
    return {"can": True, "why": None, "note": again.note(r, kept, cut), "reading": follow_up.reading(r["session"]), "session": r["session"]}


def need(kind, r, report, repo):
    """What the card of a finished or stuck task says."""
    if kind == look.Kind.DONE:
        return {"kind": "Review", "text": report["built"], "hint": where(repo, r), "misfit": r.get("misfit", "")}
    if kind == look.Kind.BLOCKED:
        q = report["question"]
        return {"kind": "Question", "text": q["why"], "recommend": q["recommend"], "pr": None, "stuck": True,
                "hint": "Add your answer to the task and it runs again."} | ({"title": q["ask"]} if q["ask"] else {})
    if kind == look.Kind.PARTIAL:
        return {"kind": "Partly done", "text": report["built"], "stuck": True, "hint": where(repo, r)}
    if kind == look.Kind.RUNAWAY:
        return {"kind": "Too fast", "text": f"Autopilot stopped it, because {r['error']}. Nothing starts it again until you try again.",
                "hint": where(repo, r), "stuck": True}
    if kind == look.Kind.ORPHANED:
        return {"kind": "Failed", "text": "Autopilot was stopped twice while it ran, so it may be what stops it. Nothing starts it again until you try again.",
                "stuck": True}
    return {"kind": "Failed", "text": f"It failed and has no attempts left. The last error: {r['error']}", "stuck": True}
