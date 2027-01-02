"""Measures what a worker takes from this Mac: the CPU and memory of it and of everything it started, in `local/samples/`.

`work` looks here while its worker runs. A mistake here must not cost the worker its work, so nothing of this is raised.
page/used.py reads what is kept.
"""
import json
import os
import re
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import store

EVERY = float(os.environ.get("AUTOPILOT_SAMPLE", 10))  # seconds
SAMPLES = store.LOCAL / "samples"  # a file for each session
KEPT = 30 * 24 * 3600  # seconds
PATIENCE = 5  # seconds that `ps` gets: nobody looks after the worker meanwhile
RUNS_OTHERS = ("node", "python", "python3", "bun", "deno")  # their first argument says what it is
SCRIPT = re.compile(r"(?:\.{0,2}/|[\w@.-]+/)*[\w@.+-]+\.(?:py|[cm]?[jt]sx?)|(?:\.{0,2}/)[\w@.+/-]+|[\w@./-]*node_modules/[\w@./-]+")  # and not a value, which could be a secret


class Sampler:
    """Measures one worker. `on` is the owner's setting."""

    def __init__(self, session, on):
        self.file, self.on, self.pid, self.next, self.most = SAMPLES / f"{session}.jsonl", on, None, 0, {}
        if on:
            self.safely(clear_old)

    def begin(self, pid):
        """The worker is there."""
        self.pid, self.next = pid, time.monotonic() + min(EVERY, 1)

    def look(self):
        if self.on and self.pid and time.monotonic() >= self.next:
            self.next = time.monotonic() + EVERY
            self.safely(self.measure)

    @staticmethod
    def safely(what):
        try:
            what()
        except Exception as err:  # `ps` that fails, a full disk: the next look is soon
            with suppress(OSError, ValueError):  # the log may be on that full disk too
                print(f"can't measure the worker: {err!r}", file=sys.stderr)

    def measure(self):
        found = under(self.pid, ask("ps", "-axww", "-o", "pid=,ppid=,%cpu=,rss=,command="))
        if not found:  # it has just ended
            return
        line = {"t": round(time.time()), **sums(found), "load": round(os.getloadavg()[0], 1)}
        if (free := free_mb()) is not None:
            line["free_mb"] = free
        # Before it is written: the peak is known also where that can't be.
        for key, better in (("cpu", max), ("mb", max), ("load", max), ("free_mb", min)):
            if key in line:
                self.most[key] = better(line[key], self.most.get(key, line[key]))
        self.file.parent.mkdir(exist_ok=True)
        with self.file.open("a") as f:
            f.write(json.dumps(line) + "\n")

    def peak(self):
        """The most of it, and the least free memory, or {} if nothing was measured."""
        return dict(self.most)


def ask(*cmd):
    """What a program of this Mac prints."""
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace", timeout=PATIENCE, check=True).stdout


def clear_old():
    for file in SAMPLES.glob("*.jsonl"):
        if file.stat().st_mtime < time.time() - KEPT:
            file.unlink(missing_ok=True)


def under(pid, out):
    """[(CPU, KB, command)] of this process and everything under it, from what `ps` printed."""
    rows, below = {}, {}
    for line in out.splitlines():
        part = line.split(None, 4)
        if len(part) < 4:
            continue
        child, parent = int(part[0]), int(part[1])
        rows[child] = float(part[2].replace(",", ".")), int(part[3]), part[4] if len(part) > 4 else ""
        below.setdefault(parent, []).append(child)
    found, left = [], [pid] if pid in rows else []
    while left:
        one = left.pop()
        found.append(rows[one])
        left += below.pop(one, [])
    return found


def sums(found):
    """What these take together, and the program that used the most CPU: its name, how many of it there are, and their sums."""
    by_name = {}
    for cpu, kb, command in found:
        of = by_name.setdefault(program(command), [0, 0, 0])
        for n, more in enumerate((1, cpu, kb)):
            of[n] += more
    name, (count, cpu, kb) = max(by_name.items(), key=lambda one: one[1][1:])
    return {"cpu": round(sum(f[0] for f in found), 1), "mb": round(sum(f[1] for f in found) / 1024), "top": [name, count, round(cpu, 1), round(kb / 1024)]}


def program(command):
    """The name of a program, without its folder. A path with a space in it gets a wrong one."""
    first, *rest = command.split() or [""]
    name, after = Path(first).name, ""
    if name.lower() in RUNS_OTHERS:
        for word in rest:
            if word in ("-c", "-e", "-p", "--eval", "--print"):  # a program in words, which may hold anything
                break
            if SCRIPT.fullmatch(word) or after == "-m" and re.fullmatch(r"[\w.]+", word):
                return Path(word).name
            if not word.startswith("-") and not after:
                break
            after = word if word.startswith("-") else ""
    return name


def free_mb():
    """The memory that programs can still get, in MB, or None where it can't be read. macOS keeps hardly any without a use, so what it can
    take back at once counts too, as Linux does."""
    try:
        if sys.platform == "darwin":
            out = ask("vm_stat")
            pages = sum(int(re.search(rf"Pages {kind}:\s+(\d+)", out)[1]) for kind in ("free", "inactive", "speculative"))
            return round(pages * int(re.search(r"page size of (\d+)", out)[1]) / 2 ** 20)
        return round(int(re.search(r"^MemAvailable:\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M)[1]) / 1024)
    except (OSError, subprocess.SubprocessError, TypeError, ValueError):
        return None
