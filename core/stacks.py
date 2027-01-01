"""GitHub's own stacks of PRs: finding, making and undoing one, and merging it. together.py decides when.

A merge goes on by itself on GitHub, and is asked about by its `uuid`, which GitHub forgets after 24 hours.
"""
import json
import re
import time

import shell

VERSION = "X-GitHub-Api-Version: 2026-03-10"


class Unclear(Exception):
    """GitHub gave no answer that says how it is."""


def call(repo, method, path, *fields):
    """(the HTTP status, what GitHub says). The status is 0 if its answer was lost or cut short."""
    _, out = shell.gh(repo, "api", "-i", "-X", method, path, "-H", VERSION, *fields)
    head, _, body = out.partition("\n\n")
    found = re.match(r"HTTP/\S+ (\d{3})", head)
    try:
        return (int(found[1]), json.loads(body) if body.strip() else {}) if found else (0, {})
    except ValueError:
        return 0, {}


def refused(code):
    return 400 <= code < 500


def words(said):
    """Why GitHub refused something, in its own words."""
    errors = [e.get("message") if isinstance(e, dict) else e for e in said.get("errors") or []] if isinstance(said.get("errors"), list) else []
    found = [(said.get("details") or {}).get("message") or said.get("message"), *errors]
    return " ".join(f"{w.strip().rstrip('.')}." for w in dict.fromkeys(filter(None, found)) if isinstance(w, str)) or "It gave no reason."


def find(repo, name, number):
    """The open stack that this PR is in, or None."""
    code, said = call(repo, "GET", f"repos/{name}/stacks?pull_request={number}")
    if code == 404:  # such as a GitHub without them
        return None
    if code != 200 or not isinstance(said, list):
        raise Unclear
    return next((s for s in said if s.get("open") is not False), None)


def numbers(stack):
    return [p["number"] for p in stack["pull_requests"]]


def is_open(pr):
    return pr["state"] == "open" and not pr.get("merged_at")


def make(repo, name, prs):
    """Makes a stack of these PRs, the lowest first: (the HTTP status, the stack or what GitHub says)."""
    code, said = call(repo, "POST", f"repos/{name}/stacks", *(part for n in prs for part in ("-F", f"pull_requests[]={n}")))
    if code == 201 or refused(code):
        return code, said
    found = find(repo, name, prs[0])  # its answer was lost. None of them was in a stack before
    if not found or numbers(found) != list(prs):
        raise Unclear
    return 201, found


def undo(repo, name, number):
    """Takes the PRs that aren't merged out of this stack. Returns whether none is left in it."""
    code, said = call(repo, "POST", f"repos/{name}/stacks/{number}/unstack")
    return code in (204, 404) or code == 200 and not any(map(is_open, said.get("pull_requests") or []))


def state(code, said):
    """(pending, merged, failed, forgotten or unclear, its uuid or why it failed)"""
    how, uuid = said.get("status"), (said.get("details") or {}).get("uuid")
    if code == 200 and how == "merged":
        return "merged", None
    if how == "failed":
        return "failed", words(said)
    if code in (200, 202, 409) and uuid:
        return "pending", uuid
    return "unclear", None


def begin(repo, name, number, head, how):
    """Has GitHub merge this PR, and with it every open one below it in its stack. Once an answer was lost, a refusal says nothing of
    what that try began."""
    lost = False
    for wait in (0, 2, 3):  # asked again, GitHub names the merge that runs, or says that it is done
        time.sleep(wait)
        code, said = call(repo, "PUT", f"repos/{name}/pulls/{number}/merge-async", "-f", f"sha={head}", "-f", f"merge_method={how}", "-f", "merge_action=direct_merge")
        found = state(code, said)
        if found[0] != "unclear":
            return found
        if refused(code) and code not in (408, 409) and not lost:  # 409: one is running
            return "failed", words(said)
        lost = True
    return "unclear", None


def look(repo, name, number, uuid):
    """How that merge is now."""
    code, said = call(repo, "GET", f"repos/{name}/pulls/{number}/merge-async/{uuid}")
    return ("forgotten", None) if code == 404 else ("pending", uuid) if said.get("status") in ("pending", "enqueued") else state(code, said)
