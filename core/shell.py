"""The other programs autopilot calls: git, gh and Claude Code."""
import json
import os
import re
import shutil
import signal
import subprocess
import threading

PATIENCE = 120  # seconds a command such as `git fetch` gets


def run(*cmd, cwd=None):
    """(its exit code, what it printed). One that hangs, as after a sleep, is ended with what it started."""
    p = subprocess.Popen(cmd, cwd=cwd, text=True, errors="replace", start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        out = p.communicate(timeout=PATIENCE)[0].strip()
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, ""
    finally:
        if p.returncode is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()


here = threading.local()  # `heard` is what git answered in this reading, and `known` what it answered in the one before


def git(repo, *args):
    """What git answers. While the page shows what is known, that is what it answered last time, if it was asked."""
    key, known, heard = json.dumps([str(repo), *args]), getattr(here, "known", None), getattr(here, "heard", None)
    if known is not None and key in known:
        return tuple(known[key])
    answer = run("git", *args, cwd=repo)
    if heard is not None:
        heard[key] = answer
    return answer


def gh(repo, *args):
    try:
        return run("gh", *args, cwd=repo)
    except OSError:  # not installed, or not on this PATH
        return 127, ""


def claude():
    return [os.environ.get("AUTOPILOT_CLAUDE", "claude"), "-p", "--output-format", "json"]


def clean_env():
    """Without the settings of the Claude session this may be running in."""
    return {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}


NODE = 22, 22  # the oldest that the page's packages work with


def has_node():
    """Whether the page can be built here."""
    if not shutil.which("npm") or not shutil.which("node"):
        return False
    try:
        found = re.match(r"v(\d+)\.(\d+)", run("node", "--version")[1])
    except OSError:
        return False
    return bool(found) and tuple(map(int, found.groups())) >= NODE
