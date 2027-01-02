"""What a worker does now and everything it wrote and ran, read from what Claude Code keeps of its session. What a step holds is in inside.py.

It reads a session once, then only what is new, and forgets it when nobody has asked for ten minutes. It keeps no copy of it. A
line of a kind it doesn't know is passed over, as Claude Code may change what it keeps. All words go through `hide` before they are cut.
"""
import json
import re
import shlex
import threading
import time
from datetime import datetime
from pathlib import Path

import claude
import history
import inside
import store
import transcript
from hide import hide
from spent import model_name, so_far

LONGEST = 100  # characters of a line
LAST = 5  # steps that show, and notes
COUNTED = 30  # seconds until what a session cost so far is worked out again
LONG_THOUGHT = 30  # seconds from which on a thought has a line of its own
FORGET = 600  # seconds
KEPT = 30  # days until Claude Code deletes a session, unless the owner set another time
KNOWN = ("user", "assistant", "attachment", "queue-operation")  # kinds of lines that say the format is still the one we know
AGENT, REPORT, HANDBACK = ("Agent", "Task"), "StructuredOutput", "SubagentHandback"
THINKING = "Thinking, or writing its next step"
ENDED = re.compile(r"\s*<task-notification>.*?<task-id>([^<]+)</task-id>.*?<status>(\w*)", re.S)
IN_BACKGROUND = re.compile(r"(?:Command running in background with ID: |Command did not complete within .{1,60} moved to the background \(ID: )(\w+)")
REFUSED = "Autopilot rule:"  # what agents/guard.py says of a step that it refuses
NOT_RUN = "A PreToolUse hook deferred this call"  # what it gets for the steps beside the one it paused at
GO_THERE = re.compile(r"""\s*cd\s+(?:"[^"]*"|'[^']*'|[^\s;&]+)\s*(?:&&|;|\n)\s*""")

# What a command is called, if the worker didn't say. Only what stands where a command begins counts, and not `a|b` in a search. The first that fits is taken.
# The empty group is where that part begins.
BEGINS = r"(?:^|[&;\n(]|\|\||\|(?=\s)|\bdo\s|\bthen\s)\s?()(?:\w+=\S*\s+)*(?:(?:timeout|time|nice)\s+(?:[\d.]+\w?\s+)?)?(?:(?:uv|poetry|pipx)\s+run\s+|npx\s+|bunx\s+)?"
TEST, BUILD, EDIT, READ, CI, OTHER, STARTS = "test", "build", "edit", "read", "ci", "other", "agent"  # the sorts of steps, for where the time went
COMMANDS = [(re.compile(BEGINS + rf"(?:{what})(?![\w-])"), line, *sort) for what, line, *sort in (
    (r"gh pr create", "Opening a PR"),
    (r"gh pr checks|gh run watch", "Waiting for the checks of its PR", CI),
    (r"gh pr (?:view|diff|list)", "Looking at a PR"),
    (r"git (?:-C \S+ )?push", "Pushing its work"),
    (r"git (?:-C \S+ )?commit", "Committing its work"),
    (r"(?:npm|pnpm|yarn|bun|deno) (?:run )?test[\w:-]*|(?:vitest|jest|playwright test|pytest|rspec|phpunit|go test|cargo test|swift test|make test"
     r"|mvn test|xcodebuild test|(?:\./)?gradlew? test)|python3? (?:-m (?:pytest|unittest)|\S*tests?/\S+\.py|\S*test_\w+\.py)", "Running the tests", TEST),
    (r"tsc|mypy|pyright|(?:npm|pnpm|yarn|bun) (?:run )?(?:typecheck|type-check)", "Running the type check", TEST),
    (r"eslint|ruff|biome|(?:npm|pnpm|yarn|bun) (?:run )?lint", "Running the linter", TEST),
    (r"(?:npm|pnpm|yarn|bun|deno) (?:run )?build[\w:-]*|(?:vite|next|astro|cargo|go|swift|docker|dotnet|make|xcodebuild) build|webpack|rollup|esbuild|tsup|make all|cmake --build"
     r"|(?:\./)?gradlew? (?:build|assemble\w*)|mvn (?:package|install|compile)|python3? -m build", "Building it", BUILD))]
SORTS = {**dict.fromkeys(("Edit", "Write", "MultiEdit", "NotebookEdit"), EDIT), **dict.fromkeys(("Read", "Grep", "Glob", "WebFetch", "WebSearch"), READ), **dict.fromkeys(AGENT, STARTS)}
SEARCHES, READS = re.compile(r"\s*(?:git )?(?:rg|grep|find)\s"), re.compile(r"\s*(?:cat|head|tail|less|ls|sed -n)(?![\w-]|\s*[<>])")
HEREDOC = re.compile(r"(<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n).*?(?:\n\s*\2\b|\Z)", re.S)  # a text inside a command, which isn't one
# What a command only reads with, in each of its parts. What is in quotes, or goes nowhere, says nothing about that.
QUOTED, NOWHERE = re.compile(r'"(?:\\.|[^"\\])*"|\'[^\']*\'', re.S), re.compile(r"\d?>&\d|[\d&]?>\s*/dev/null")
ONLY_READS = re.compile(r"\s*(?:(?:git )?(?:rg|grep|find)|cat|head|tail|less|ls|sed -n|cd|echo|printf|pwd|wc|sort|uniq|cut|tr|jq|nl|stat|file|tree|which|true)(?![\w-])")
PREPARES = re.compile(r"(?:set|export|source|\.|cd|mkdir|sleep)\s[^;&|\n]*(?:&&|;|\n)\s*")  # what only comes before the command that matters
# The name of a command, for how often it ran. It is that of the part that matters: its first word, or more of them where that says too little.
# First comments go. Then what can't split a command into parts, or is no part of one, is blanked out: what is quoted, arithmetic,
# `[[ … ]]` and the values of an array.
COMMENT = re.compile(r"""(\$'(?:\\.|[^'\\])*'|\\.|"(?:\\.|[^"\\])*"|'[^']*')|(?<![^\s;&|()])#[^\n]*""", re.S)
MASKED = re.compile(r"""\$'(?:\\.|[^'\\])*'|\\.|"(?:\\.|[^"\\])*"|'[^']*'""", re.S)
NO_PART = re.compile(r"\(\(.{0,200}?\)\)|\[\[.{0,500}?\]\]|(?<!\w)\w+\+?=\([^()]*\)", re.S)  # bounded, as a text can be long
BACKSLASHED = re.compile(r"(<<-?\s*\\(\w+)[^\n]*\n).*?(?:\n\2(?!\S)|\Z)", re.S)  # a heredoc that HEREDOC doesn't know, for the name only
BETWEEN = re.compile(r"&&|\|\||\$\(|[;|\n()`]|(?<![<>])&(?!>)")
LEADS = re.compile(r"\s*(?:[{}!]|then|else|do|if|elif|while|until)(?!\S)")  # words of a loop or a condition, with a command after them
NO_COMMAND = re.compile(r"(?:for|case|select|done|fi|esac|read|test|\[)(?!\S)|\w+\+?=\S*$")  # or with none, and an assignment alone
ONLY_PREPARES = re.compile(r"(?:set|unset|export|local|declare|source|\.|cd|pushd|popd|mkdir|mktemp|sleep|wait|trap|shift|break|continue|exit|return|false|:"
                           r"|date|basename|dirname|realpath|git rev-parse)(?!\S)")
BEFORE = re.compile(r"""[\s({!]*(?:\w+=(?:"[^"]*"|'[^']*'|[^\s"'])*\s+|(?:timeout|time|nice|env|sudo)\s+(?:[\d.]+\w?\s+)?)*""")
MORE_OF = {"npm", "pnpm", "yarn", "bun", "deno", "npx", "bunx", "git", "gh", "cargo", "go", "swift", "docker", "dotnet", "make", "uv", "poetry", "pipx", "pip", "pip3", "brew", "mvn",
           "gradle", "gradlew", "xcodebuild", "xcrun", "node", "python", "python3", "bash", "sh", "zsh", "ruby", "bundle", "rails", "php", "kubectl", "terraform"}
AND_MORE = {"run", "exec", "-m"}  # where the next word is what it does
TAKES_ONE = {"-C", "--prefix", "--cwd", "--dir", "--filter", "--repo", "-R"}  # options with a value of their own


def one_line(text):
    """Hidden first, then cut."""
    return cut(hide(text))


def cut(text):
    text = " ".join(text.split())
    return text if len(text) <= LONGEST else text[:LONGEST - 1] + "\u2026"


class Said:
    """What else is in a session: a `text` that it wrote, a `thought`, which has only a length, or a `task`, which is what it was told."""

    def __init__(self, kind, at, text="", took=None):
        self.kind, self.at, self.text, self.took = kind, at, text, took


class Step:
    """One thing that a worker or a subagent did."""
    kind = "step"

    def __init__(self, id, name, at, asked, tree, answer):
        self.id, self.name, self.at, self.answer = id, name, at, answer
        self.ended, self.failed, self.not_run = None, False, False
        self.answered = None  # where in the file its result is
        self.stops = asked.get("task_id") if name == "TaskStop" else None
        self.refused = False
        self.line, self.code, self.sort, self.named = called(name, asked, tree)


def called(name, asked, tree):
    """(what a step is called, the command under it or nothing, its sort, the name of its command or nothing)"""
    def given(key):
        return asked[key] if isinstance(asked.get(key), str) else ""

    def path(key):
        return shorter(given(key), tree)

    def quoted(key):
        return f"\u201c{given(key)}\u201d"
    if name == "Bash":
        return command(shorter(given("command"), tree), given("description"))
    line = {"Read": lambda: f"Reading {path('file_path')}", "Write": lambda: f"Writing {path('file_path')}",
            "Edit": lambda: f"Editing {path('file_path')}", "MultiEdit": lambda: f"Editing {path('file_path')}",
            "NotebookEdit": lambda: f"Editing {path('notebook_path')}", "Grep": lambda: f"Searching the files for {quoted('pattern')}",
            "Glob": lambda: f"Looking for files named {quoted('pattern')}", "WebFetch": lambda: f"Reading {given('url')}",
            "WebSearch": lambda: f"Searching the web for {quoted('query')}", "Skill": lambda: f"Loading the skill {given('skill')}",
            "ToolSearch": lambda: "Looking for a tool", "SendMessage": lambda: "Writing to a subagent", "TaskStop": lambda: "Stopping what runs in the background",
            REPORT: lambda: "Writing its report", HANDBACK: lambda: "Handing back its report",
            **dict.fromkeys(AGENT, lambda: f"Starting a subagent: {given('description')}")}.get(name)
    return one_line(line() if line else given("description") or f"Using {name}"), "", SORTS.get(name, OTHER), ""


def command(text, description):
    text = GO_THERE.sub("", text, count=1) if GO_THERE.match(text) else text
    hidden = hide(text)
    code = cut(hidden)
    alone = "\n".join(filter(None, map(str.strip, HEREDOC.sub(r"\1", hidden).split("\n"))))
    parts, alone = alone, alone[BEFORE.match(alone).end():]  # `parts` keeps the start, such as `out=$(`, for the name
    fits = [(line, *sort) for what, line, *sort in COMMANDS if what.search(alone)]
    sorts = [sort for _, *of in fits for sort in of]
    about = next((s for s in (TEST, BUILD, CI) if s in sorts), READ if only_reads(alone) else OTHER)
    about = about, called_after(parts, about)
    if description.strip():
        return one_line(description), code, *about
    if fits:
        return fits[0][0], code, *about
    if SEARCHES.match(hidden):
        return "Searching the files", code, *about
    if READS.match(hidden):
        return "Reading files", code, *about
    return cut(f"Running {hidden}"), "", *about


def only_reads(text):
    text = NOWHERE.sub("", QUOTED.sub("x", text))
    return ">" not in text and all(ONLY_READS.match(part) for part in re.split(r"&&|\|\||[;|\n]", text) if part.strip())


def called_after(text, sort):
    """The name of the part that makes it a test, a build or a wait for CI. Else of the first that does more than read or prepare,
    else of the first that reads. `text` is hidden already."""
    if sort in (TEST, BUILD, CI):
        # Also without its start, which the sort is decided on: BEGINS can't pass each, such as `env CI=1`.
        skipped = BEFORE.match(text).end()
        starts = [at + found.start(1) for what, _, *of in COMMANDS if of == [sort] for at in (0, skipped) if (found := what.search(text[at:]))]
        if starts and (name := named(NOWHERE.sub(" ", text[min(starts):]))):
            return name
    text = COMMENT.sub(lambda m: m[1] or " ", BACKSLASHED.sub(r"\1", text))
    masked = MASKED.sub(lambda m: "x" * len(m[0]), text)
    for no_part in (NOWHERE, NO_PART):
        masked = no_part.sub(lambda m: " " * len(m[0]), masked)
    reads, at = "", 0
    depth, waits, busy = 0, False, False  # how deep in loops, and whether one of them waits, or reads too
    for between in [*BETWEEN.finditer(masked), None]:
        start, end = at, between.start() if between else len(masked)
        at = between.end() if between else end
        part = masked[start:end]
        while word := LEADS.match(part):
            depth += word[0].strip() == "do"
            start, part = start + word.end(), part[word.end():]
        skipped = BEFORE.match(part).end()
        start, part = start + skipped, part[skipped:].rstrip()
        depth -= part.split()[:1] == ["done"]
        waits = waits or depth > 0 and part.split()[:1] == ["sleep"]
        if not part or NO_COMMAND.match(part) or ONLY_PREPARES.match(part):
            continue
        name = named(NOWHERE.sub(" ", text[start:end]))
        if name and (">" in part or not ONLY_READS.match(part)):
            return name
        reads, busy = reads or name, busy or depth > 0 and name not in ("", "echo", "printf", "true")
    if waits and not busy:
        return "a loop"
    return reads or named(text)


def named(text):
    """`npm test -- a` is npm test, and `npm run build` all three. `text` is hidden already."""
    text = "\n".join(line for line in text.split("\n") if not line.startswith("#"))
    while more := PREPARES.match(text, BEFORE.match(text).end()):
        text = text[more.end():]
    words = re.split(r"[;&|<>()\n]", text[BEFORE.match(text).end():], maxsplit=1)[0].replace('"', " ").replace("'", " ").split()
    if not words:
        return ""
    found, rest = words[:1], iter(words[1:])
    if (program := Path(words[0]).name) in MORE_OF:
        for word in rest:
            if word in TAKES_ONE or word == "-c" and program == "git":
                next(rest, "")
            elif word in ("-c", "-e"):  # what follows is a program of its own
                found.append(word)
                break
            elif word in AND_MORE or not word.startswith("-"):
                found.append(word)
                if word not in AND_MORE:
                    break
    return cut(" ".join(found))


def shorter(text, tree):
    """Paths as seen from the worktree, or with ~."""
    for folder, short in ((f"{tree}/", ""), (str(tree), "."), (f"{Path.home()}/", "~/")):
        text = text.replace(folder, short)
    return text


class File:
    """What one file says: that of the worker, or of a subagent."""

    def __init__(self, path, tree):
        self.path, self.tree = path, tree
        self.begin()

    def begin(self):
        self.steps, self.by_id = [], {}
        self.items, self.place = [], 0  # all that shows, each at its number, and where in the file the line begins that is being read
        self.known = self.any = False
        self.newest = self.said = self.last = 0  # when its newest line is from, its newest answer, and what it may be thinking about
        self.paused_at, self.paused = None, 0  # the step that a pause held back, until it goes on without it, and when that was
        self.told = 0  # when it was last sent a message
        self.times, self.wakes, self.ends, self.broke = [], [], [], set()  # when each line is from, when it was told or said something, [(what ended, when)], and what of that failed
        self.over, self.background = {}, {}  # {what runs in the background, or the step that began it: when it ended}, {its id: its step}

    def read(self, reader):
        lines, anew = reader.new(self.path)
        if anew:
            self.begin()
        place = reader.read_to[self.path] - sum(len(line) + 1 for line in lines)
        for line in lines:
            self.any, self.place = True, place
            place += len(line) + 1
            try:
                self.take(json.loads(line))
            except (ValueError, KeyError, TypeError, AttributeError):
                pass  # not as we know it

    def add(self, item, at):
        """Its number is its place among them, which only grow. `written` is when its line was, and `place` where that is."""
        item.n, item.place, item.written = len(self.items), self.place, at
        self.items.append(item)

    def take(self, line):
        kind, at = line["type"], datetime.fromisoformat(line["timestamp"]).timestamp() if line.get("timestamp") else 0
        self.newest = max(self.newest, at)
        if at:
            self.times.append(at)
        if kind not in KNOWN or not at:
            return
        if kind == "queue-operation":
            self.known = True
            return self.heard(line.get("content"), at)
        if kind == "attachment":
            self.known = True
            about = line["attachment"]
            if about["type"] == "hook_deferred_tool":
                self.paused_at, self.paused = about["toolUseID"], at
            return self.heard(about.get("prompt"), at)
        said = line["message"]["content"]
        self.known = True
        if isinstance(said, str):
            if not self.heard(said, at):
                self.told = at
                self.wakes.append(at)
                if not line.get("isMeta"):
                    self.last, self.paused_at = at, None
                    if kind == "user" and inside.told(line):
                        self.add(Said("task", at), at)
            return
        if kind == "user" and inside.told(line):
            self.add(Said("task", at), at)
        for part in said:
            if part["type"] == "tool_use" and part["id"] not in self.by_id:
                self.wake(at)
                step = self.by_id[part["id"]] = Step(part["id"], str(part["name"]), at, part["input"] if isinstance(part["input"], dict) else {}, self.tree, line["message"].get("id"))
                self.steps.append(step)
                self.add(step, at)
                held = self.by_id.get(self.paused_at)
                # A subagent's report woke it, and it went on with something else. The rest of the same answer can also come after the pause.
                if held and not held.ended and at > self.paused and step.answer != held.answer:
                    held.not_run, self.paused_at = True, None
            elif part["type"] == "tool_result" and part["tool_use_id"] in self.by_id:
                self.last = at
                self.result(self.by_id[part["tool_use_id"]], part, line.get("toolUseResult"), at)
            elif part["type"] == "text" and not line.get("isMeta"):
                self.last = at
                if kind == "assistant":
                    self.wake(at)
                    if text := hide(part["text"]).strip():
                        self.add(Said("text", at, text[:inside.MOST]), at)
            elif part["type"] == "thinking" and (took := line.get("thinkingDurationMs") or 0) >= LONG_THOUGHT * 1000:
                self.add(Said("thought", at - took / 1000, took=took), at)

    def wake(self, at):
        self.said = max(self.said, at)
        self.wakes.append(at)

    def end(self, what, at):
        self.over[what] = at
        self.ends.append((what, at))

    def heard(self, text, at):
        """Whether this says that something in the background ended."""
        ended = ENDED.match(text) if isinstance(text, str) else None
        if ended:
            self.end(ended[1].strip(), at)
            if ended[2] == "failed":
                self.broke.add(ended[1].strip())
        return bool(ended)

    def result(self, step, part, more, at):
        text = part.get("content")
        if isinstance(text, list):
            text = "".join(p.get("text") or "" for p in text if p.get("type") == "text")
        text, more = text or "", more if isinstance(more, dict) else {}
        step.ended, step.failed, step.not_run, step.answered = at, bool(part.get("is_error")), text.startswith(NOT_RUN), self.place
        step.refused = step.failed and REFUSED in text
        if step.name in AGENT and not (more.get("isAsync") or more.get("status") == "async_launched" or text.startswith(("Async agent launched", "Fork started"))):
            self.end(step.id, at)
        elif step.stops and not step.failed:
            self.end(step.stops, at)
        elif step.name == "Bash" and (task := more.get("backgroundTaskId") or not more and (found := IN_BACKGROUND.match(text)) and found[1]):
            self.background[task] = step

    def open(self, since):
        """The steps without a result that it is at. One from before it went on was cut off, unless the pause held it back."""
        return [s for s in self.steps if not s.ended and not s.not_run and (s.at >= since or s.id == self.paused_at)]


class Session:
    def __init__(self, path, tree):
        self.path, self.tree, self.lock = path, tree, threading.Lock()
        self.reader, self.main, self.agents = transcript.Reader(), File(path, tree), {}  # {the small file of a subagent: what its own says}
        self.timer = None
        self.cost, self.counted = "", None  # what it cost so far, and when that was worked out

    def so_far(self, began):
        """What it cost until now. `began` is when each of its runs did."""
        if self.counted is None or time.monotonic() - self.counted >= COUNTED:
            self.cost = so_far(self.path.stem, began)
            self.counted = time.monotonic()
        return self.cost

    def now(self, went_on):
        """What it does now. `went_on` is when each run in this session began, the latest at the end."""
        since = went_on[-1]
        self.main.read(self.reader)
        if not self.main.known:
            return {"state": "unread" if self.main.any else "starting"}
        working = self.working(since)
        files, over = [self.main, *self.agents.values()], self.over()
        agents = []
        for meta, about, file in working:
            stopped = stopped_at(meta, about, over)
            if not ended(file, stopped):  # what it was at when it was stopped is over, also if it went on since
                agents.append({"id": meta.name, "role": one_line(about["description"]), "on": one_line(model_name(str(about.get("model") or ""))), "newest": ms(file.newest),
                               **doing(file, [*went_on, stopped] if stopped > since else went_on)})
        commands = [(task, step) for task, step in self.main.background.items() if task not in over and step.at >= since]
        ends = [(s.ended, file is not self.main) for file in files for s in file.steps if s.ended and s.ended >= since]
        last = max(ends, default=(None, False))
        return {"state": "now", **doing(self.main, went_on, agents, commands), "agents": agents,
                "commands": [{"id": task, "line": step.line, "code": step.code, "from": ms(step.at)} for task, step in commands],
                "steps": [about_step(n, s, self.main, went_on) for n, s in list(enumerate(self.main.steps))[-LAST:]],
                "newest": ms(max(since, *(f.newest for f in files))), "ended": last[0] and ms(last[0]), "by_agent": last[1], "again": len(went_on) > 1}

    def cut_off(self, went_on):
        """What the subagents are called that never answered, of those at work since then."""
        self.main.read(self.reader)
        found, over = self.working(went_on), self.over()
        agents = [about_agent(meta, about, file, stopped_at(meta, about, over), went_on, False) for meta, about, file in found]
        return [a["role"] for a in agents if a["how"] == "cut"]

    def over(self):
        """{what ran in the background, or the step that began it: when it ended}, by all of its files."""
        over = {}
        for file in [self.main, *self.agents.values()]:
            for what, at in file.over.items():
                over[what] = max(at, over.get(what, 0))
        return over

    def whole(self, agent, after, runs, at_work, waits):
        """A short line for each thing it wrote and ran, from the place `after` in its file on, and how the earlier steps are now that may
        have changed since. Of a subagent if `agent` names one that is there. `runs` are the ledger's, the latest at the end, and `waits` is
        whether its task is paused and goes on with it."""
        went_on = [when(r.claim) for r in runs]
        self.main.read(self.reader)
        if not self.main.known:
            return {"state": "starting" if at_work and not self.main.any else "unread"}
        found, over = self.working(0), self.over()
        agents = [about_agent(meta, about, file, stopped_at(meta, about, over), went_on[-1], at_work) for meta, about, file in found]
        file, works, held = self.main, at_work, waits and not at_work
        if agent:
            n = next((n for n, a in enumerate(agents) if a["id"] == agent), None)
            if n is None:
                return None
            file, works, held = found[n][2], agents[n]["how"] == "working", False
        end, began_by = self.reader.read_to[file.path], {about.get("toolUseId"): a for (_, about, _), a in zip(found, agents, strict=True)}
        anew = not 0 < after <= end
        running = {s.id for s in file.open(went_on[-1])} if works else set()

        def line(item):
            said = {"n": item.n, "kind": item.kind, "at": ms(item.at)}
            if item.kind != "step":
                return said | ({"text": item.text} if item.kind == "text" else {"took": item.took} if item.kind == "thought" else {})
            how = ("cut" if item.not_run else "failed" if item.failed else "passed" if item.ended else "running" if item.id in running
                   else "held" if held and item.id == file.paused_at else "cut")
            return said | {"line": item.line, "how": how, "took": ms(item.ended - began(item, went_on)) if item.ended else None,
                           "agent": began_by.get(item.id), "report": item.name == REPORT}
        return {"state": "there", "anew": anew, "at": end, "live": works, "steps": len(file.steps), "agents": agents, "all": len(self.main.steps),
                "items": [line(i) for i in file.items if anew or i.place >= after],
                "changed": [] if anew else [line(s) for s in file.steps if s.place < after and (not s.ended or s.answered >= after or s.name in AGENT)],
                "breaks": [] if agent else breaks(runs, file.items, waits)}

    def step(self, agent, n, whole):
        """What the thing with this number holds: what was asked and what came back. None if there is no such thing."""
        self.main.read(self.reader)
        file = self.main if not agent else next((f for meta, _, f in self.working(0) if name_of(meta) == agent), None)
        if not file or not 0 <= n < len(file.items):
            return None
        item = file.items[n]
        if item.kind not in ("step", "task"):
            return None
        return {"parts": inside.of(item, file.path, self.path.with_suffix("") / "tool-results", whole), "not_run": item.kind == "step" and item.not_run}

    def working(self, since):
        """[(its small file, what that says, what it did)] of each subagent that had a new line since then, the first one first."""
        found = []
        for meta in transcript.agents(self.path):
            try:
                about = json.loads(meta.read_text())
                if not isinstance(about.get("description"), str):  # not one that the worker started
                    continue
                file = self.agents.setdefault(meta, File(transcript.lines_of(meta), self.tree))
                file.read(self.reader)
            except (OSError, ValueError, AttributeError):
                continue  # it is just being made
            if file.newest >= since:
                found.append((meta, about, file))
        return sorted(found, key=lambda f: (f[2].steps[0].at if f[2].steps else f[2].newest, f[0].name))


def name_of(meta):
    """What a subagent is called in an address, and where the worker's file says that it ended."""
    return meta.name.removeprefix("agent-").removesuffix(".meta.json")


def stopped_at(meta, about, over):
    return max(over.get(name_of(meta), 0), over.get(about.get("toolUseId"), 0))


def about_agent(meta, about, file, stopped, since, at_work):
    """A subagent in one line. One that neither ended nor works any more was cut off."""
    how = "ended" if ended(file, stopped) else "working" if at_work and file.newest >= since else "cut"
    at = file.items[0].at if file.items else file.newest
    return {"id": name_of(meta), "role": one_line(about["description"]), "on": one_line(model_name(str(about.get("model") or ""))),
            "steps": len(file.steps), "how": how, "took": ms(max(0, file.newest - at))}


def breaks(runs, items, waits):
    """Where the session stood still: when and why it stopped, when it went on, and the number of the first thing after that."""
    found = []
    for run, later in zip(runs, [*runs[1:], None], strict=True):
        result = run.result or {}
        if not later and not waits and result.get("status") != "paused":
            continue
        on, sent = later and when(later.claim), later and not later.resumed and later.changes
        found.append({"how": result.get("status") or "stopped", "why": one_line(result.get("error") or ""), "at": result and ms(when(result)) or None, "on": on and ms(on), "waits": not later and waits,
                      "sent": "conflict" if sent and sent.get("conflict") else len(sent["changes"]) if sent else None,
                      "before": next((i.n for i in items if i.written >= on), len(items)) if on else len(items)})
    return found


def when(event):
    return datetime.fromisoformat(event["at"]).timestamp()


def ended(file, stopped):
    """Whether this subagent handed back its report or was stopped then. One that was sent another message goes on."""
    if file.steps and file.steps[-1].name == HANDBACK and not file.steps[-1].failed and max(file.said, file.told) <= file.steps[-1].at:
        return True
    return stopped > 0 and stopped >= max(file.said, file.told)


def doing(file, went_on, agents=(), commands=()):
    """What it is at: the line, the command under it, how many steps are after it, and since when."""
    since = went_on[-1]
    steps = file.open(since)
    waits = [s for s in steps if s.name in AGENT]
    if file.steps and file.steps[-1].name == REPORT and not file.steps[-1].failed and (file.steps[-1] in steps or (file.steps[-1].ended or 0) >= since):
        return said("Finishing", began(file.steps[-1], went_on))
    if own := [s for s in steps if s not in waits]:
        return said(own[0].line, began(own[0], went_on), code=own[0].code, more=len(steps) - 1)
    if waits:
        n = max(len(waits), len(agents))
        return said(f"Waiting for {n} subagent{'s' * (n != 1)}", began(waits[0], went_on))
    at = max(since, file.last)
    if agents or commands:
        names = [f"{len(agents)} subagent{'s' * (len(agents) != 1)}"] * bool(agents) + (
            [f"{len(commands)} commands" if len(commands) > 1 else commands[0][1].code or commands[0][1].line.removeprefix("Running ")] if commands else [])
        return said(one_line(f"Waiting for {' and '.join(names)}"), at, unsure=True)
    return said(THINKING, at)


def said(line, at, code="", more=0, unsure=False):
    return {"line": line, "code": code, "more": more, "from": ms(at), "unsure": unsure}


def began(step, went_on):
    """When it began, or went on after a pause in its middle."""
    return max([step.at, *(at for at in went_on if step.at < at <= (step.ended or float("inf")))])


def about_step(n, step, file, went_on):
    at = began(step, went_on)
    how = "cut" if step.not_run or not step.ended and step not in file.open(went_on[-1]) else "failed" if step.failed else "passed" if step.ended else "running"
    return {"n": n, "at": ms(step.at if how == "cut" else at), "line": step.line, "code": step.code, "how": how, "took": ms(step.ended - at) if step.ended else None}


def ms(seconds):
    return round(seconds * 1000)


sessions, guard = {}, threading.Lock()


def forget(id):
    with guard:
        sessions.pop(id, None)


def opened(path, claim):
    """The session with this file, read before or not. It is forgotten when nobody asks for it any more."""
    id = claim["session"]
    with guard:
        session = sessions.get(id)
        if not session or session.path != path:
            session = sessions[id] = Session(path, folder(store.load_config(), claim))
        if session.timer:
            session.timer.cancel()
        session.timer = threading.Timer(FORGET, forget, [id])
        session.timer.daemon = True
        session.timer.start()
    return session


def live(id):
    """What the worker with this session does now, or None if no worker has it. The ID only ever gets compared with the ledger's."""
    claims = [c for c in store.events("claim") if c["session"] == id]
    if not claims:
        return None
    path, known = transcript.of(claims[-1]["session"]), of_run(claims[-1])
    if not path:
        return {"state": "starting", "cost": "", **known}
    session = opened(path, claims[-1])
    with session.lock:
        cost = session.so_far([datetime.fromisoformat(c["at"]) for c in claims]) if store.load_config()["features"]["cost_so_far"] else ""
        return {**session.now([when(c) for c in claims]), "cost": cost, **known}


def of_run(claim):
    """What autopilot itself knows of the run that began with this claim."""
    clock = time.monotonic() - claim.get("clock", float("inf"))  # stands still while the Mac sleeps, as the time a worker gets does
    worked = claim.get("seconds", 0) + (clock if clock >= 0 else time.time() - when(claim))
    return {"worked": ms(worked), "left": ms(max(0, store.load_config()["limits"]["worker_hours"] * 3600 - worked)), "notes": notes(claim["session"]),
            "stopping": store.stop_now(claim["session"]).exists(), "can_tell": bool(claim.get("notes")) and store.load_config()["features"]["notes"]}


def notes(id):
    """What the owner told this session lately, the oldest first, and when it read each."""
    found = []
    for file in [store.note(id), *store.NOTES.glob(f"{id}.*")]:
        read, said = file.name.removeprefix(id).removeprefix("."), store.read_json(file)
        if isinstance(said, dict) and {"at", "words"} <= said.keys() and (not read or read.isdigit()):
            found.append({"words": said["words"], "at": said["at"], "read": int(read) if read else None})
    return sorted(found, key=lambda note: note["at"])[-LAST:]


def cut_off(id):
    """What the subagents are called that the task's last run in this session started and that never answered. What it did before a pause is part
    of that run."""
    claims = [c for c in store.events("claim") if c["session"] == id]
    path = claims and transcript.of(id)
    if not path:
        return []
    session = opened(path, claims[-1])
    with session.lock:
        return session.cut_off(when(next(c for c in claims if c.get("version") == claims[-1].get("version"))))


def whole(id, agent, after):
    """Everything that the worker with this session wrote and ran, or its subagent. None if there is no such one."""
    runs = [r for r in history.runs() if r.claim["session"] == id]
    if not runs:
        return None
    claim, at_work = runs[-1].claim, any(c["session"] == id for c in history.running(store.load_config()))
    path = transcript.of(claim["session"])
    if not path:
        return {"state": "starting" if at_work else "gone"}
    session = opened(path, claim)
    waits = bool(runs[-1].result) and history.paused().get(claim["task"]) == runs[-1].result  # else another session did the task since
    with session.lock:
        return session.whole(agent, after, runs, at_work, waits)


def step(id, agent, n, whole):
    """What one step of it holds."""
    claim = next((c for c in reversed(store.events("claim")) if c["session"] == id), None)
    path = claim and transcript.of(claim["session"])
    if not path:
        return None
    session = opened(path, claim)
    with session.lock:
        return session.step(agent, n, whole)


def folder(config, claim):
    """The worktree of this run."""
    return Path(config["root"]) / claim["repo"] / ".claude" / "worktrees" / claim["branch"].removeprefix("worktree-")


def about(config, claim, running=False):
    """For each run: its session, the command that opens a copy of it, and until when Claude Code keeps it. Without a command it is gone.
    The command never opens the session itself: a paused task couldn't go on after that. In plan mode the copy changes no files."""
    path = transcript.of(claim["session"])
    if not path and not running:
        return {"session": claim["session"], "command": "", "kept": None}
    tree = folder(config, claim)
    command = f"cd {shlex.quote(str(tree if tree.is_dir() else tree.parents[2]))} && claude --resume {shlex.quote(claim['session'])} --fork-session --permission-mode plan"
    try:
        kept = path and ms(path.stat().st_mtime + days_kept() * 24 * 3600)
    except OSError:  # deleted just now
        kept = None
    return {"session": claim["session"], "command": command, "kept": kept}


def days_kept():
    try:
        days = json.loads(claude.SETTINGS.read_text()).get("cleanupPeriodDays")
        return days if type(days) in (int, float) and 0 < days < 100_000 else KEPT
    except (OSError, ValueError, AttributeError):
        return KEPT
