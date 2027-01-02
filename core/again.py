"""What is said of how a task's last run ended: to its own session, which goes on and is told what went wrong, and to a fresh one."""
import say
import shell

OVER = "Look at what is there, then finish your task and report."


def sentence(text):
    """With a full stop, and never two."""
    return f"{(text or '').strip().rstrip('.')}."


def ending(result, yours=False):
    """How this run ended, in one sentence. `yours` is for the session that it was."""
    status, error, said = result["status"], sentence(result.get("error") or "it left no result"), result.get("report") or {}
    if status == "partial":
        return "You reported it partly done." if yours else sentence(f"The last run reported it partly done: {said.get('built') or 'it did not say what'}")
    if status == "blocked":
        ask = (said.get("question") or {}).get("ask") or "it did not say what"
        return f"{'You' if yours else 'The last run'} ended with a question: \u201c{ask}\u201d"
    if status == "runaway":
        return f"Autopilot stopped {'you' if yours else 'the last run'}, because {error}"
    return f"{'Your' if yours else 'The'} last run ended without a report: {error}"


def commits(repo, ref, result):
    """How many commits its branch has that main doesn't, without those of the PR it was built on."""
    without = [f"^{ref}", *([f"^{result['base']['head']}"] if (result.get("base") or {}).get("head") else [])]
    for name in (f"refs/heads/{result['branch']}", f"refs/remotes/origin/{result['branch']}") if result.get("branch") else ():
        code, n = shell.git(repo, "rev-list", "--count", name, *without)
        if code == 0 and n.isdigit():
            return int(n)
    return 0


def note(result, kept, cut):
    """What autopilot writes for the session before the owner changes it. `kept` is commits(), and `cut` what the agents are called that
    never answered."""
    lines = [ending(result, yours=True)]
    if cut:
        names, many = say.listed(cut), len(cut) > 1
        lines.append(f"The agent{'s' * many} you started, {names}, {'were' if many else 'was'} cut off and gave no answer.")
    if kept:
        lines.append(f"Your branch has {kept} commit{'s' * (kept != 1)}. Keep {'them' if kept != 1 else 'it'}, and don't redo what is done.")
    return "\n".join([*lines, OVER])
