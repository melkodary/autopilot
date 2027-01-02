"""Where Claude Code keeps what a session did, and reading only what is new there.

A session has one file, and a folder of the same name with a file for each of its subagents. Claude Code calls the format
internal, so whoever reads the lines has to go on when one isn't as expected.
"""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

TRANSCRIPTS = Path(os.environ.get("AUTOPILOT_TRANSCRIPTS", Path.home() / ".claude" / "projects"))
REQUEST = re.compile(rb'"type":\s*"(?:user|assistant)"')
TIME = re.compile(rb'"timestamp":\s*"([^"]+)"')


def of(session):
    """The file of this session, or None once Claude Code has deleted it."""
    return next(TRANSCRIPTS.glob(f"*/{session}.jsonl"), None)


def files(sessions=None):
    """The files of these sessions and of their subagents, or every one there is."""
    if sessions is None:
        return [Path(folder, file) for folder, _, names in os.walk(TRANSCRIPTS) for file in names if file.endswith(".jsonl")]
    return [p for s in sessions for p in (*TRANSCRIPTS.glob(f"*/{s}.jsonl"), *TRANSCRIPTS.glob(f"*/{s}/**/*.jsonl"))]


def whose(path):
    """(the session of this file, which of its subagents it is of or ""). A subagent's is in a folder named after its session."""
    inside = path.relative_to(TRANSCRIPTS).parts
    return (inside[1], "/".join(inside[2:]).removesuffix(".jsonl")) if len(inside) > 2 else (path.stem, "")


def born(path):
    """When the file was made, where the system keeps that."""
    stat = path.stat()
    return getattr(stat, "st_birthtime", stat.st_mtime)


def agents(path):
    """For each subagent of the session with this file, the small file that says what it is."""
    return path.with_suffix("").glob("subagents/**/*.meta.json")


def lines_of(meta):
    """The file with what this subagent did."""
    return meta.with_name(meta.name.replace(".meta.json", ".jsonl"))


def about(path):
    """What the worker started this subagent for, or {}."""
    meta = path.with_name(f"{path.stem}.meta.json")
    said = json.loads(meta.read_text()) if meta.exists() else {}
    return {"role": said["description"], "kind": said.get("agentType"), "model": said.get("model"), "effort": said.get("effort")} if said.get("description") else {}


def last_used(path):
    """When this file's last request was. Reads only its times, never what was said."""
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


def begins(path, at):
    """The time of the first line after this place that has one, or now: then it has to look further back."""
    with path.open("rb") as f:
        f.seek(at)
        f.readline()
        for line in f:
            try:
                return datetime.fromisoformat(json.loads(line)["timestamp"]).timestamp()
            except (ValueError, KeyError, TypeError):
                pass
    return time.time()


class Reader:
    """Remembers how far it has read each file."""

    def __init__(self):
        self.read_to = {}  # {path: bytes}

    def new(self, path, begin=lambda size: 0):
        """(the whole lines that were added since the last time, whether it began anew). `begin` tells where to, from the size
        of a file that is new here or became shorter."""
        size, at = path.stat().st_size, self.read_to.get(path)
        anew = at is None or at > size
        if anew:
            at = begin(size)
        if at == size:
            self.read_to[path] = at
            return [], anew
        with path.open("rb") as f:
            f.seek(at)
            new = f.read(size - at)
        whole = new[:new.rfind(b"\n") + 1]  # the last line may still be being written
        self.read_to[path] = at + len(whole)
        return whole.split(b"\n")[:-1], anew
