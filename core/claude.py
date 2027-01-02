"""Claude Code, as one of the agents that agent.py describes: its commands, its answers, its files and its settings.

What it keeps of a session is in transcript.py. Only this file and that one know how any of it looks.
"""
import json
import os
import re
import shlex
import signal
import subprocess
from contextlib import suppress
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import store
import transcript
from agent import ASKED, OWN, UNKNOWN, USAGE, Agent, File, Request, Result, Subagent, Total

SETTINGS = Path(os.environ.get("AUTOPILOT_SETTINGS", Path.home() / ".claude" / "settings.json"))
WAIT = 60 * 60  # seconds Claude Code waits for agents in the background once a worker has nothing else to do. By itself it stops them after 10 minutes
PATIENCE = 20  # seconds that listing the open sessions gets
USAGE_LIMIT = re.compile(r"\b(usage|session|weekly|5-hour|rate)[ _]limit|hit your [\w\s-]*limit", re.I)
GONE = re.compile("No conversation found", re.I)
RESETS = re.compile(r"resets (?:(\w{3} \d+) at )?(\d+)(?::(\d\d))?(am|pm) \(([\w/+-]+)\)")
LABELS = {"five_hour": "Current session", "weekly": "Current week (all models)", "fable": "Current week (Fable)"}  # in `claude /usage`
BRANCH = re.compile(rb'"gitBranch":\s*"')
# What a Total says of a model, by Claude Code's names. `write` is all that was written to the cache, and `write_1h` the
# part of it that is kept for an hour.
TOLD = {"cost": "costUSD", "in": "inputTokens", "write": "cacheCreationInputTokens", "write_1h": "cacheCreationEphemeral1hInputTokens",
        "read": "cacheReadInputTokens", "out": "outputTokens"}


def program():
    return os.environ.get("AUTOPILOT_CLAUDE", "claude")


def headless():
    return [program(), "-p", "--output-format", "json"]


class Claude(Agent):
    MODELS = ("fable", "opus", "sonnet", "haiku")
    EFFORTS = ("low", "medium", "high", "xhigh", "max")
    PROGRAM = "claude"

    def __init__(self, name):
        super().__init__(name)
        self.titles = {}  # {session: (its file, how far that was read, title, folder)}
        self.files = {}  # {path: (its size and when it changed, its File)}

    # Its commands

    def work(self, job):
        return [*headless(), "--json-schema", json.dumps(job.form), "--model", job.model, "--effort", job.effort,
                "--resume" if job.resumes else "--session-id", job.session, "--name", f"{OWN}{job.name}",
                *([] if job.resumes else ["--worktree", job.worktree]),  # a resumed session goes back to its own
                "--permission-mode", "auto", "--permission-prompts", "none",
                "--settings", self.guard(job.session), "--strict-mcp-config",
                # Claude Code takes up the hooks of whatever is checked out, and runs them.
                *(["--setting-sources", "user"] if job.foreign else [])]

    def ask(self, question):
        q = question
        return [*headless(), "--json-schema", json.dumps(q.form), *(["--model", q.model] if q.model else []), "--effort", "low",
                *(["--resume", q.session, "--fork-session", "--session-id", q.copy] if q.new else ["--resume", q.copy]), "--name", ASKED,
                "--tools", "Read,Grep,Glob", "--permission-prompts", "none", "--strict-mcp-config"]

    def env(self, worker=False):
        """Without the settings of the Claude session this may be running in."""
        kept = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        return kept | ({"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": str(WAIT * 1000)} if worker else {})

    def guard(self, session):
        """The settings as text, with the real places of the guard, and of this session's pause file and the owner's note to it."""
        places = {"AUTOPILOT": str(store.ROOT), "PAUSE": str(store.PAUSES / session), "NOTE": str(store.note(session))}
        return re.sub("AUTOPILOT|PAUSE|NOTE", lambda m: places[m[0]], (store.ROOT / "agents" / "worker-settings.json").read_text())

    def runs(self, command, session):
        # Its name follows the id, which tells it from the owner looking into the same session.
        return bool(re.search(rf"--(session-id|resume) {re.escape(session)} --name {OWN}", command))

    def result(self, out, err, code, resumes):
        try:
            data = json.loads(out)
        except ValueError:
            why = (err or out).strip()[-500:] or f"exit code {code}"
            return failed(why, lost=resumes, gone=bool(GONE.search(why)), answered=False)
        said = {"models": tuple(sorted(data.get("modelUsage", {}))), "cost": data.get("total_cost_usd")}
        if data.get("stop_reason") == "tool_deferred":
            return Result(paused=True, **said)
        if data.get("stop_reason") == "tool_deferred_unavailable":
            return failed(str(data.get("result"))[-500:], lost=True, **said)
        # An API error, such as a usage limit, can still exit 0: is_error is what tells.
        if data.get("is_error"):
            why = str(data.get("result") or data.get("subtype"))[-500:]
            return failed(why, gone=bool(GONE.search(why)), **said)
        return Result(report=data.get("structured_output"), **said)

    # What its files say

    def reader(self, work=False):
        return Requests(work)

    def last_active(self, since, workers):
        """From the times in the files. An error that isn't only a file that was cleaned up is raised."""
        latest, seen = since, False

        def fail(err):
            if not isinstance(err, FileNotFoundError):  # else cleaned up meanwhile
                raise err
        for folder, _, files in os.walk(transcript.TRANSCRIPTS, onerror=fail):
            for file in files:
                if not file.endswith(".jsonl"):
                    continue
                seen = True
                path = Path(folder, file)
                inside = path.relative_to(transcript.TRANSCRIPTS)
                # A worker, a copy of one that answers questions, its subagents, or a session started in a worker's worktree.
                if workers & {inside.stem, *inside.parts} or "-worktrees-autopilot-" in inside.parts[0]:
                    continue
                try:
                    if path.stat().st_mtime > latest:  # else it can't hold a later one
                        latest = max(latest, transcript.last_used(path))
                except FileNotFoundError:
                    pass  # cleaned up meanwhile
        if not seen:
            raise FileNotFoundError("there are no transcripts")
        return latest if latest > since else None

    def remembers(self, session):
        return transcript.of(session) is not None if transcript.TRANSCRIPTS.is_dir() else None

    def changed(self, session):
        path = transcript.of(session)
        try:
            return path and path.stat().st_mtime
        except FileNotFoundError:  # deleted just now
            return None

    def last_request(self, session):
        """The last answer that has its use, also one of `<synthetic>`. None if that one can't be read."""
        try:
            with transcript.of(session).open("rb") as f:
                f.seek(max(0, f.seek(0, 2) - 1_000_000))
                for line in reversed(f.read().splitlines()):
                    if b'"usage"' in line and b'"assistant"' in line:
                        entry = json.loads(line)
                        at = entry.get("timestamp")
                        return request(entry | {"message": entry["message"] | {"id": "last"}}, at and datetime.fromisoformat(at), session)
        except UNKNOWN:  # gone, or cut off where the reading began
            pass
        return None

    def title(self, session):
        """Remembers it, and then reads only what is new: a file can have hundreds of megabytes."""
        path, at, title, folder = self.titles.get(session) or (None, 0, None, None)
        try:
            if not path or not path.exists() or path.stat().st_size < at:
                path, at, title, folder = transcript.of(session), 0, None, None
            if path:
                with path.open("rb") as f:
                    f.seek(at)
                    for line in f:
                        if not line.endswith(b"\n"):
                            break  # it is still being written
                        at += len(line)
                        title, folder = named(line, title, folder)
                self.titles[session] = path, at, title, folder
        except OSError:
            pass
        return title, folder

    def recorded(self, session, subagents=True):
        path = transcript.of(session)
        if not path:
            return None
        # The oldest first, because a copy of an agent has the requests of the first one too.
        others = sorted(path.with_suffix("").glob("subagents/**/*.jsonl"), key=transcript.born) if subagents else []
        return self.file(path), [Subagent(transcript.about(p), self.file(p), p.stem.removeprefix("agent-")) for p in others]

    def file(self, path):
        """What this file says, read again only when it has changed."""
        stat = path.stat()
        size = stat.st_size, stat.st_mtime_ns
        if self.files.get(path, (None,))[0] != size:
            self.files[path] = size, whole(path)
        return self.files[path][1]

    # What it says of itself

    def knows(self, model):
        return model in self.MODELS or bool(re.fullmatch(r"claude-[a-z0-9.-]+", model))

    def usage(self, now):
        try:
            p = subprocess.run([*headless(), "/usage", "--strict-mcp-config", "--no-session-persistence", "--name", USAGE], env=self.env(),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=40)
        except (OSError, ValueError, subprocess.TimeoutExpired) as err:  # ValueError: output that isn't text
            return None, repr(err)
        try:
            said = json.loads(p.stdout)["result"]
            if found := percents(said, now):
                return found, None
        except (ValueError, KeyError, TypeError):
            said = p.stdout
        return None, f"exit code {p.returncode}, said {said[:500]!r}, errors {p.stderr[-500:]!r}"

    def open_sessions(self):
        try:
            p = subprocess.Popen([program(), "agents", "--json"], env=self.env(), text=True, errors="replace",
                                 start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as err:
            return None, f"Claude Code can't be started: {err.strerror or err}"
        with p:
            try:
                out, wrong = p.communicate(timeout=PATIENCE)
            except subprocess.TimeoutExpired:
                return None, f"It took over {PATIENCE:g} seconds"
            finally:
                if p.returncode is None:
                    with suppress(OSError):  # it ended just now
                        os.killpg(p.pid, signal.SIGKILL)  # with what it started
        # What it prints may be a list in an unknown form, with sessions outside the repos. So only its errors are repeated.
        if p.returncode:
            return None, next((line.strip()[:200] for line in wrong.splitlines() if line.strip()), "") or f"It ended with exit code {p.returncode}"
        try:
            if isinstance(listed := json.loads(out), list):
                return listed, None
        except ValueError:
            pass
        return None, "It didn't give a list"

    # The hook in the owner's own settings

    def connected(self):
        """Whether the hook is there, and looks where this autopilot writes."""
        try:
            settings = json.loads(SETTINGS.read_text())
            there = [h.get("command") for g in settings.get("hooks", {}).get("PreToolUse", []) for h in g.get("hooks", [])]
            return hook() in there and not settings.get("disableAllHooks")
        except (OSError, ValueError):
            return False

    def connect(self, yes):
        """Adds the hook to the owner's settings for every session, or takes it out. The rest stays as it is."""
        file = SETTINGS.resolve()  # it may be a link into the owner's dotfiles
        settings = json.loads(file.read_text()) if file.exists() else {}
        hooks = settings.setdefault("hooks", {})
        groups = [left for g in hooks.get("PreToolUse", []) if (left := others(g))["hooks"] or left == g]
        if yes:
            groups.append({"hooks": [{"type": "command", "command": hook(), "timeout": 10}]})
        hooks["PreToolUse"] = groups
        if not groups:
            del hooks["PreToolUse"]
        if not hooks:
            del settings["hooks"]
        draft = file.with_name(f"{file.name}.autopilot")
        draft.touch(mode=0o600)
        draft.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
        if file.exists():
            draft.chmod(file.stat().st_mode & 0o777)
        draft.replace(file)


AGENT = Claude


def hook():
    """Does nothing while no session is stopped, or when this checkout is gone. It never fails: python3 exits
    with 2 for a file it can't read, and that would block every step of every session."""
    folder, script = shlex.quote(str(store.STOPPED)), shlex.quote(str(store.ROOT / "agents" / "stopped.py"))
    return f"if [ -d {folder} ] && [ -f {script} ]; then python3 {script} {folder} || true; fi"


def others(group):
    """The group without autopilot's hook, wherever that points."""
    return group | {"hooks": [h for h in group.get("hooks", []) if "agents/stopped.py" not in h.get("command", "")]}


# What its answers mean

def failed(why, **more):
    limited = bool(USAGE_LIMIT.search(why))
    return Result(error=why, limited=limited, resets=reset_time(why, datetime.now().astimezone()) if limited else None, **more)


def reset_time(line, now):
    """When the limit resets, or None if the line doesn't say it in a way we know."""
    m = RESETS.search(line)
    if not m:
        return None
    date, hour, minute, half, zone = m.groups()
    try:
        now = now.astimezone(ZoneInfo(zone))
        day = datetime.strptime(f"{date} {now.year}", "%b %d %Y") if date else now
        at = now.replace(month=day.month, day=day.day, hour=int(hour) % 12 + (12 if half == "pm" else 0),
                         minute=int(minute or 0), second=0, microsecond=0)
        if not date and at < now:
            at += timedelta(days=1)
        elif at < now - timedelta(days=1):  # January, read in December
            at = at.replace(year=at.year + 1)
        return at.astimezone()
    except (ValueError, KeyError, OSError):
        return None


def percents(text, now):
    """{limit: (percent, reset time or None)}, or None if the text isn't what we know."""
    found = {}
    for key, label in LABELS.items():
        if m := re.search(rf"^{re.escape(label)}: ([\d.]+)% used.*$", text, re.M):
            found[key] = float(m[1]), reset_time(m[0], now)
    return found if {"five_hour", "weekly"} <= found.keys() else None


# What a line of its files means

def request(entry, at, session, subagent=""):
    """What this line says of a request. Raises one of UNKNOWN if it isn't as expected."""
    message = entry["message"]
    used, model = message["usage"], message.get("model") or ""
    hour = (used.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    found = Request(message["id"], session, subagent, at, model, used.get("input_tokens") or 0, (used.get("cache_creation_input_tokens") or 0) - hour, hour,
                    used.get("cache_read_input_tokens") or 0, used.get("output_tokens") or 0, used.get("speed") == "fast")
    # Without an ID of its own, all requests would count as one.
    if not isinstance(found.id, str) or not found.id or not isinstance(model, str) or not isinstance(found.tokens + 0, (int, float)):
        raise TypeError("not as expected")
    return found


def named(line, title, folder):
    """(what the owner called the session, its folder), with what this line of its file says of them."""
    if b'"custom-title"' in line or b'"cwd"' in line and not folder:
        try:
            entry = json.loads(line)
            return entry.get("customTitle") or title, folder or os.path.basename(entry.get("cwd") or "")
        except (ValueError, AttributeError, TypeError):
            pass
    return title, folder


def whole(path):
    """All that this file says of its costs, as a File."""
    began, told, requests, odd, at = None, [], [], [], None
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"timestamp"' not in line and '"cost-state"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue  # being written now, or cut off
            if entry.get("type") == "cost-state" and at:
                if type(entry["totalCostUSD"]) not in (int, float):
                    raise ValueError("a cost that is no number")
                models = {model: {name: used.get(of) or 0 for name, of in TOLD.items()} for model, used in (entry.get("modelUsage") or {}).items()}
                told.append((at, Total(entry["totalCostUSD"], bool(entry.get("hasUnknownModelCost")), models)))
            if entry.get("timestamp"):
                at = datetime.fromisoformat(entry["timestamp"])
                began = began or at
                if entry.get("type") == "assistant":
                    try:
                        new = request(entry, at, *transcript.whose(path))
                    except UNKNOWN:
                        odd.append(at)
                        continue
                    if new.model != "<synthetic>":  # an error that Claude Code wrote down as an answer
                        requests.append(new)
    return File(began, told, requests, odd)


class Requests:
    """Reads only what is new in the files, and nothing that was said."""

    def __init__(self, work):
        self.lines, self.names, self.work = transcript.Reader(), {}, work
        self.made, self.last = {}, {}  # {session: its PRs' links} and {session: the last line with its branch}

    def new(self, since, sessions=None):
        lately = []
        for path in transcript.files(sessions):
            try:
                if path.stat().st_mtime > since:
                    lately.append((transcript.born(path), path))
            except OSError:
                pass  # cleaned up meanwhile
        for _, path in sorted(lately):
            try:
                yield from self.of(path, since)
            except OSError:
                pass

    def of(self, path, since):
        def begin(size):  # new here: only its end can be from lately
            back = 1 << 20
            while back < size and transcript.begins(path, size - back) > since:
                back *= 4
            return max(0, size - back)
        session, subagent = transcript.whose(path)
        for line in self.lines.new(path, begin)[0]:
            if not subagent:  # its file has a folder too, and no name of the session
                self.names[session] = named(line, *self.names.get(session, (None, None)))
            if self.work:
                self.note(line, session, subagent)
            if b'"usage"' not in line or b'"assistant"' not in line:
                continue
            try:
                entry = json.loads(line)
                at = datetime.fromisoformat(entry["timestamp"])
                if entry["type"] == "assistant" and at.timestamp() >= since:
                    found = request(entry, at, session, subagent)
                else:
                    continue
            except UNKNOWN:
                continue  # cut off, or not a request
            yield found

    def note(self, line, session, subagent):
        if b'"pr-link"' in line:
            try:
                entry = json.loads(line)
                if entry.get("type") == "pr-link" and isinstance(link := entry.get("prUrl"), str):
                    self.made.setdefault(session, {})[link] = True
            except (ValueError, AttributeError):
                pass
        if not subagent and BRANCH.search(line):  # a subagent may be on another one
            self.last[session] = line

    def links(self, session):
        return list(self.made.get(session, ()))

    def branch(self, session):
        try:
            found = json.loads(self.last[session]).get("gitBranch")
        except (KeyError, ValueError, AttributeError):
            return None
        return ("" if found == "HEAD" else found) if isinstance(found, str) else None  # HEAD: it was on no branch
