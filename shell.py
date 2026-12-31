"""The other programs autopilot calls: git, gh and Claude Code."""
import os
import signal
import subprocess

PATIENCE = 120  # seconds a command such as `git fetch` gets


def run(*cmd, cwd=None):
    """(its exit code, what it printed). One that hangs, as after a sleep, is ended with what it started."""
    p = subprocess.Popen(cmd, cwd=cwd, text=True, start_new_session=True,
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


def git(repo, *args):
    return run("git", *args, cwd=repo)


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
