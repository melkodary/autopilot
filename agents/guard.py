#!/usr/bin/env python3
"""PreToolUse hook for workers: refuses pushes to the default branch, and merges. It also pauses a worker, and hands it
what the owner tells it.

It reads the command the way a shell does, so text inside a commit message or a PR body is left alone, and what
runs inside a "$(...)" is not. It catches a worker that forgets or misreads the rule. It is not a sandbox: a script
the worker writes and runs is not seen here. A command that it can't read at all is refused.

To pause, it defers the main session's next step once the file it is given exists. Claude then ends,
and the same session can go on later with that step. Subagents go on, or their work would be lost,
and so does the report.

A note is the second file it is given. The main session gets its words before its next step, which goes on as usual.
"""
import json
import os
import re
import subprocess
import sys
import time

DEFAULT = ("main", "master")
SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "fish")
STARTS = ("{", "!", "if", "then", "elif", "else", "while", "until", "do", "time")  # words that a command can follow
BEFORE = (*STARTS, "env", "sudo", "command", "exec", "nohup", "timeout", "xargs")
MERGES = "The owner merges. Push your own branch instead."
DEPLOYS = "Skip that step and put it in your report."
ON_MAIN = "no pushing to the default branch."
REDIRECT = re.compile(r"&?[<>]+[&|]?")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s();<>|&'\"\\]+))")
SETS = re.compile(r"(\w+)=(.*)", re.S)
# Of `gh api`: what takes a value, which of those send something, and what merges or writes a branch in GraphQL.
API_VALUES = ("-X", "--method", "-f", "--raw-field", "-F", "--field", "-H", "--header", "--input", "-q", "--jq", "-t", "--template",
              "--hostname", "--cache", "-p", "--preview", "-R", "--repo")
API_FIELDS = ("-f", "--raw-field", "-F", "--field", "--input")
API_MERGES = re.compile(r"/merges?\b|mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch|\bupdateRefs?\b")


NOTE = "A note from the owner, who is watching this run. Take it into account from here on, and say in your report what you did about it:"


def refuse(why, instead=MERGES):
    print(f"Autopilot rule: {why} {instead}", file=sys.stderr)
    sys.exit(2)


def ask_git(cwd, *args):
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return p.stdout.strip() if p.returncode == 0 else ""


class Operator(str):
    """What stands between commands, or a redirect."""


class Inner(list):
    """The tokens of a command that runs inside another one, as in "$(...)"."""


class Reader:
    """Takes a command line apart into words, Operators and Inner commands. In a word, "$()" stands for what an
    inner command prints."""

    def __init__(self, text):
        self.text, self.at = text, 0

    def read(self, closes=""):
        """The tokens until the end, or until the bracket that closes this command."""
        text, found, word, depth = self.text, [], None, 0
        line, waiting = [], []  # the words of this pipeline, and what is given to a pipeline as its input: [(line, text)]
        heredocs, here = [], False  # [(line, how it ends, whether tabs before that count, whether it is plain text)]

        def end_word():
            nonlocal word, here
            if word is not None:
                found.append(word)
                if here:
                    waiting.append((line, word))
                line.append(word)
                word, here = None, False

        def end_line():
            """What a shell gets as its input, it runs."""
            for words, given in waiting:
                if gives_shell(words):
                    found.append(Inner(read(given)))
            waiting.clear()

        while self.at < len(text):
            char = text[self.at]
            if char in " \t\r":
                end_word()
                self.at += 1
            elif text.startswith("\\\n", self.at):  # the line goes on
                self.at += 2
            elif char == "#" and word is None:
                end = text.find("\n", self.at)
                self.at = len(text) if end < 0 else end
            elif redirect := REDIRECT.match(text, self.at):
                if word and word.isdigit():  # its number is no argument
                    word = None
                end_word()
                if (start := HEREDOC.match(text, self.at)) and not text.startswith("<<<", self.at):
                    heredocs.append((line, start[2] or start[3] or start[4], start[1], bool(start[2] or start[3]) or "\\" in start[0]))
                    self.at = start.end()
                elif text.startswith(("<(", ">("), self.at):
                    self.at += 2
                    found.append(Inner(self.read(")")))
                    word = "$()"
                else:
                    found.append(Operator(redirect[0]))
                    here = redirect[0] == "<<<"
                    self.at = redirect.end()
            elif char in "();|&\n":
                end_word()
                self.at += 1
                if char == ")" and closes and not depth:
                    end_line()
                    return found
                depth += {"(": 1, ")": -1}.get(char, 0)
                found.append(Operator(char))
                if char == "|" and not text.startswith("|", self.at) and text[self.at - 2:self.at] != "||":
                    if line and os.path.basename(line[0]) in ("echo", "printf"):
                        waiting.append((line, " ".join(line[1:])))
                    line.append("|")
                else:
                    line = []
                if char == "\n":
                    for of, ends, tabs, plain in heredocs:
                        self.heredoc(of, ends, tabs, plain, found, waiting)
                    heredocs = []
                    end_line()
            else:
                word = (word or "") + self.piece(found)
        end_word()
        end_line()
        return found

    def heredoc(self, line, ends, tabs, plain, found, waiting):
        end = re.compile(("^\t*" if tabs else "^") + re.escape(ends) + "$", re.M).search(self.text, self.at)
        if not end:  # then it is no heredoc, as in "$((1 << 2))"
            return
        body = self.text[self.at:end.start()]
        self.at = min(end.end() + 1, len(self.text))
        waiting.append((line, body))
        if not plain:  # the shell runs what is in its "$(...)", and quotes mean nothing there
            inside = Reader(body)
            while inside.at < len(body):
                inside.in_quotes(found)

    def piece(self, found):
        """The next part of a word, without its quotes."""
        text, char = self.text, self.text[self.at]
        if char == "'":
            end = text.index("'", self.at + 1)
            part, self.at = text[self.at + 1:end], end + 1
            return part
        if char == '"':
            self.at, part = self.at + 1, ""
            while text[self.at:self.at + 1] != '"':
                part += self.in_quotes(found)
            self.at += 1
            return part
        return self.in_quotes(found, bare=True)

    def in_quotes(self, found, bare=False):
        """The next character as it is inside double quotes, or `bare`, outside them."""
        text, at = self.text, self.at
        if at >= len(text):
            raise ValueError("a quote that is never closed")
        self.at += 1
        if text[at] == "\\" and at + 1 < len(text):
            self.at += 1
            after = text[at + 1]
            return "" if after == "\n" else after if bare or after in '$`"\\' else text[at:at + 2]
        if text[at] == "`":
            end = re.compile(r"(?:[^`\\]|\\.)*", re.S).match(text, self.at).end()
            if end >= len(text):
                raise ValueError("a backtick that is never closed")
            found.append(Inner(read(re.sub(r"\\([`$\\])", r"\1", text[self.at:end]))))
            self.at = end + 1
            return "$()"
        if text.startswith("$(", at):
            self.at += 1
            found.append(Inner(self.read(")")))
            return "$()"
        return text[at]


def gives_shell(words):
    """Whether one of the commands of this pipeline is a shell, which then runs its input."""
    first = True
    for word in words:
        if first and os.path.basename(word) in SHELLS:
            return True
        first = word == "|" or first and (word in BEFORE or "=" in word or word[:1] in "-0123456789")
    return False


def read(command):
    try:
        return Reader(command).read()
    except ValueError:  # quotes that don't pair up: read it as if there were none
        return Reader(re.sub("[\"'`]", "", command)).read()


class Shell:
    """Follows the folder and the branch through one command line."""

    def __init__(self, cwd):
        self.cwd, self.branches, self.variables = cwd, {}, {}

    def branch(self, cwd):
        return self.branches.get(cwd) or ask_git(cwd, "branch", "--show-current")

    def run(self, command):
        self.follow(read(command))

    def follow(self, tokens):
        words, outer, skip = [], [], False
        for token in [*tokens, Operator("\n")]:
            if isinstance(token, Inner):
                before = self.cwd
                self.follow(token)
                self.cwd = before
            elif not isinstance(token, Operator):
                if not skip:
                    words.append(token)
                skip = False
            elif "<" in token or ">" in token:  # its target is no argument
                skip = True
            else:
                self.simple(words)
                words, skip = [], False
                if token == "(":
                    outer.append(self.cwd)
                elif token == ")" and outer:
                    self.cwd = outer.pop()

    def filled_in(self, word):
        """With the variables that this command line has set itself."""
        return re.sub(r"\$(?:(\w+)|\{(\w+)\})", lambda m: self.variables.get(m[1] or m[2], m[0]), word)

    def simple(self, words):
        words = [self.filled_in(w) for w in words]
        while words and words[0] in STARTS:
            words.pop(0)
        if words[:1] == ["for"] and words[2:3] == ["in"]:
            self.variables[words[1]] = next((w for w in words[3:] if w in DEFAULT), "$")
        for word in words:
            if found := SETS.fullmatch(word):
                self.variables[found[1]] = found[2]
            elif word not in ("export", "local", "readonly", "declare"):
                break
        names = [os.path.basename(w) for w in words]
        if words and words[0] in ("cd", "pushd"):
            target = next((w for w in words[1:] if not w.startswith("-")), "~")
            self.cwd = self.folder(self.cwd, target)
        if words and words[0] == "eval":
            self.run(" ".join(words[1:]))
        for i, name in enumerate(names):
            if name == "gh":
                self.gh(words[i + 1:])
            elif name == "git":
                self.git(words[i + 1:])
            elif name in SHELLS:
                flag = next((n for n in range(i + 1, len(words)) if re.fullmatch(r"-\w*c", words[n])), None)
                if flag and flag + 1 < len(words):
                    self.run(words[flag + 1])

    @staticmethod
    def folder(cwd, target):
        path = os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))
        return path if os.path.isdir(path) else cwd

    @staticmethod
    def positional(args, with_value):
        found, skip = [], False
        for a in args:
            if skip:
                skip = False
            elif a in with_value:
                skip = True
            elif not a.startswith("-"):
                found.append(a)
        return found

    def gh(self, args):
        what = self.positional(args, ("-R", "--repo"))
        if {"--help", "-h"} & set(args):
            return
        if what[:2] == ["pr", "merge"]:
            refuse("no merging.")
        if what[:2] == ["pr", "checkout"] or what[:1] == ["co"]:
            repo = next((["-R", b] for a, b in zip(args, args[1:]) if a in ("-R", "--repo")), [a for a in args if a.startswith("--repo=")])
            what = self.positional(args, ("-R", "--repo", "-b", "--branch"))
            self.check_out(self.cwd, what[2 if what[0] == "pr" else 1:][:1], *repo)
        if what[:2] == ["workflow", "run"]:
            refuse("no starting of workflows, which may deploy.", DEPLOYS)
        if what[:1] == ["release"] and what[1:2] not in (["list"], ["ls"], ["view"], ["download"]):
            refuse("no releases.", DEPLOYS)
        if what[:1] == ["api"]:
            self.api(args)

    @staticmethod
    def check_out(cwd, pr, *repo):
        """Claude Code runs the hooks of what is checked out, and those in a PR from elsewhere are somebody else's."""
        def ask(*args):
            p = subprocess.run(["gh", *args], cwd=cwd, capture_output=True, text=True, timeout=30)
            return json.loads(p.stdout)
        try:
            found, here = ask("pr", "view", *pr, *repo, "--json", "isCrossRepository,url"), ask("repo", "view", "--json", "nameWithOwner")
            ours = found["isCrossRepository"] is False and f"/{here['nameWithOwner']}/pull/".lower() in found["url"].lower()
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
            ours = False
        if not ours:
            refuse("no checking out or fetching of a PR from a fork or another repo, or of one that can't be read.", "Read it with gh pr diff.")

    def api(self, args):
        said = " ".join(args)
        if API_MERGES.search(said):
            refuse("no merging.")
        if "createCommitOnBranch" in said and re.search(r"\b(main|master)\b", said):
            refuse(ON_MAIN)
        where, _, asked = next(iter(self.positional(args, API_VALUES)[1:]), "").partition("?")
        where = where.strip("/")
        given = {}  # {flag: its values}, however they are written: -X PUT, -XPUT, --method=PUT
        for i, a in enumerate(args):
            flag = next((f for f in API_VALUES if a == f or a.startswith(f"{f}=" if f[1] == "-" else f)), None)
            if flag:
                given.setdefault(flag, []).append((args[i + 1] if i + 1 < len(args) else "") if a == flag else a[len(flag):].removeprefix("="))
        method = (given.get("-X", []) + given.get("--method", []) or ["POST" if given.keys() & set(API_FIELDS) else "GET"])[-1].upper()
        if method == "GET":
            return
        if re.search(r"(^|/)repos/[^/]+/[^/]+/stacks(/|$)", where):
            refuse("no making, changing or undoing of stacks.", "Autopilot does that when the owner merges.")
        if re.search(r"/git/refs/heads/(main|master)$", where):
            refuse(ON_MAIN)
        if re.search(r"/contents(/|$)", where):  # which goes to the default branch if none is named
            fields = [*asked.split("&"), *(v for f in API_FIELDS[:-1] for v in given.get(f, []))]
            for file in given.get("--input", []):
                try:
                    with open(os.path.join(self.cwd, file)) as body:
                        fields.append(f"branch={json.load(body)['branch']}")
                except (OSError, ValueError, KeyError, TypeError):  # such as "-", its own input
                    pass
            branch = next((v.partition("=")[2] for v in fields if v.startswith("branch=")), DEFAULT[0])
            if branch.removeprefix("refs/heads/") in DEFAULT:
                refuse("no writing to the default branch. Give another one with -f branch=.")
        if re.search(r"/dispatches$", where):
            refuse("no starting of workflows, which may deploy.", DEPLOYS)
        if re.search(r"(^|/)repos/[^/]+/[^/]+/releases(/|$)", where):
            refuse("no releases.", DEPLOYS)

    def git(self, args):
        cwd, args, settings = self.cwd, list(args), []
        while args and args[0].startswith("-"):
            option = args.pop(0)
            if option in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source") and args:
                value = args.pop(0)
                cwd = self.folder(cwd, value) if option == "-C" else cwd
                settings += ["-c", value] if option == "-c" else []
        if args[:1] in (["push"], ["send-pack"]):
            self.push(cwd, args[1:], settings)
        elif args[:2] == ["subtree", "push"]:
            self.push(cwd, args[2:], settings)
        elif args[:1] in (["fetch"], ["pull"]):
            for pr in re.findall(r"(?:^|[+/ ])pull/(\d+)/(?:head|merge)\b", " ".join(args[1:])):
                self.check_out(cwd, [pr])
        elif args and args[0] in ("checkout", "switch"):
            self.switch(cwd, args[1:])

    def switch(self, cwd, args):
        new = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-b", "-B", "-c", "-C", "--create", "--force-create")), None)
        names = [a for a in args if a == "-" or not a.startswith("-")]
        if new:
            self.branches[cwd] = new
        elif len(names) == 1 and "--" not in args:
            name = ask_git(cwd, "rev-parse", "--abbrev-ref", "@{-1}") if names[0] == "-" else names[0]
            if name in DEFAULT or ask_git(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
                self.branches[cwd] = name

    def push(self, cwd, args, settings):
        if {"--all", "--mirror", "--tags", "--branches"} & set(args):
            refuse("no pushing of everything, or of tags.")
        where = self.positional(args, ("-o", "--push-option", "--repo", "--receive-pack", "--exec", "-P", "--prefix"))
        current = self.branch(cwd)

        def into(spec):
            return spec.lstrip("+").rpartition(":")[2]
        if len(where) < 2:  # git picks the target from its settings
            chosen = ask_git(cwd, *settings, "rev-parse", "--abbrev-ref", f"{current}@{{push}}")
            specs = ask_git(cwd, *settings, "config", "--get-regexp", r"^remote\..*\.push$").splitlines()
            if not specs and ask_git(cwd, *settings, "config", "push.default") == "matching":
                refuse("no pushing of everything.")
            targets = [current, chosen.partition("/")[2], *(into(s.partition(" ")[2]) for s in specs)]
        else:
            targets = [into(spec) for spec in where[1:]]
            if any("*" in t or not t for t in targets):
                refuse("no pushing of everything.")
            # A variable that isn't set here is nearly always the current branch.
            targets = [current if t in ("HEAD", "@") or "$" in t else t for t in targets]
        if any(t.removeprefix("refs/").removeprefix("heads/") in DEFAULT for t in targets):
            refuse(ON_MAIN)


def hand_over(file):
    """Gives the worker the owner's note, if there is one. A mistake here must not block the step."""
    try:
        read = f"{file}.{time.time_ns() // 1_000_000}"
        os.rename(file, read)  # first, so that of two steps at once only one hands it over
        with open(read, encoding="utf-8") as f:
            words = json.load(f)["words"]
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": f"{NOTE}\n\n{words}"}}), flush=True)
    except Exception:  # mostly there is none
        pass


if __name__ == "__main__":
    data = json.load(sys.stdin)
    pause, note = [*sys.argv[1:3], None, None][:2]  # a worker from before an update gives no note
    own = not data.get("agent_id") and data.get("tool_name") != "StructuredOutput"
    if pause and own and os.path.exists(pause):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "defer"}}))
        sys.exit()
    command = data.get("tool_input", {}).get("command")
    if isinstance(command, str):
        try:
            Shell(data.get("cwd") or os.getcwd()).run(command)
        except Exception as err:  # Claude Code runs the command if a hook crashes
            refuse(f"it can't read this command ({type(err).__name__}).", "Split it into simpler ones.")
    # Once "Pause" is pressed a note waits too, until the worker goes on: the file above comes up to some seconds later.
    # Right after an update an older program leaves the word NOTE there, which could be a file of the repo.
    if note and os.path.isabs(note) and own and not os.path.exists(f"{pause}.asked"):
        hand_over(note)
