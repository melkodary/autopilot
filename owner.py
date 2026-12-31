"""Whether the owner is working, from the times in Claude Code's transcripts."""
import os
import re
import time
from datetime import datetime
from pathlib import Path

import store

TRANSCRIPTS = Path(os.environ.get("AUTOPILOT_TRANSCRIPTS", Path.home() / ".claude" / "projects"))
AWAY = 30  # minutes without a request before the owner counts as away
REQUEST = re.compile(rb'"type":\s*"(?:user|assistant)"')
TIME = re.compile(rb'"timestamp":\s*"([^"]+)"')


def last_request(path):
    """When this transcript's last request was. Reads only its times, never what was said."""
    changed = path.stat().st_mtime
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 1_000_000))
        for line in reversed(f.read().splitlines()):
            if REQUEST.search(line) and (found := TIME.findall(line)):
                try:
                    return min(changed, datetime.fromisoformat(found[-1].decode()).timestamp())
                except ValueError:
                    break
    return changed  # it changed and doesn't say why, so it counts as work


def active(minutes):
    """Whether the owner used Claude Code in the last minutes. Raises OSError if that can't be told."""
    since, seen = time.time() - minutes * 60, False
    workers = {c["session"] for c in store.events("claim")}

    def fail(err):
        raise err
    for folder, folders, files in os.walk(TRANSCRIPTS, onerror=fail):
        for file in files:
            if not file.endswith(".jsonl"):
                continue
            seen = True
            path = Path(folder, file)
            inside = path.relative_to(TRANSCRIPTS)
            # A worker, its subagents, or a session started in a worker's worktree.
            if workers & {inside.stem, *inside.parts} or "-worktrees-autopilot-" in inside.parts[0]:
                continue
            try:
                if path.stat().st_mtime > since and last_request(path) > since:
                    return True
            except FileNotFoundError:
                pass  # cleaned up meanwhile
    if not seen:
        raise FileNotFoundError("there are no transcripts")
    return False
