#!/usr/bin/env python3
"""PreToolUse hook for workers: refuses pushes to the default branch, and merges. It also pauses a worker.

It reads the command the way a shell splits it, so text inside a commit message or a PR body
is left alone. It catches a worker that forgets or misreads the rule. It is not a sandbox: a
script the worker writes and runs, or a command built inside a quoted "$(...)", is not seen here.

To pause, it defers the main session's next step once the file it is given exists. Claude then ends,
and the same session can go on later with that step. Subagents go on, or their work would be lost,
and so does the report.
"""
import json
import os
import re
import shlex
import subprocess
import sys

DEFAULT = ("main", "master")
SHELLS = ("sh", "bash", "zsh")
SHELL_HEREDOC = re.compile(r"\b(sh|bash|zsh)\b[^|;&]*$")


def refuse(why):
    print(f"Autopilot rule: {why} The owner merges. Push your own branch instead.", file=sys.stderr)
    sys.exit(2)


def ask_git(cwd, *args):
    try:
        p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    except OSError:
        return ""
    return p.stdout.strip() if p.returncode == 0 else ""


def tokens(command):
    """The command's words and operators. Heredoc bodies are dropped, unless a shell runs them."""
    def heredoc(m):
        return m[0] if SHELL_HEREDOC.search(m[1]) else f"{m[1]} {m[4]}\n"

    command = command.replace("\\\n", " ")
    command = re.sub(r"(?m)^(.*?)<<-?[ \t]*(['\"]?)(\w+)\2(.*)\n(?:.*\n)*?[ \t]*\3[ \t]*$", heredoc, command)
    command = re.sub(r"(?m)^[ \t]*#.*$", "", command)
    lexer = shlex.shlex(command, posix=True, punctuation_chars="();<>|&\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    try:
        return list(lexer)
    except ValueError:  # quotes that don't pair up: split it roughly instead
        return [w.strip("\"'`") for w in re.findall(r"[();<>|&\n]+|[^\s();<>|&]+", command)]


class Shell:
    """Follows the folder and the branch through one command line."""

    def __init__(self, cwd):
        self.cwd, self.branches = cwd, {}

    def branch(self, cwd):
        return self.branches.get(cwd) or ask_git(cwd, "branch", "--show-current")

    def run(self, command):
        words, outer, skip = [], [], False
        for token in [*tokens(command), "\n"]:
            if not re.fullmatch(r"[();<>|&\n]+", token):
                if not skip:
                    words.append(token)
                skip = False
            elif "<" in token or ">" in token:  # a redirect: neither its number nor its target is an argument
                if words and words[-1].isdigit():
                    words.pop()
                skip = True
            else:
                self.simple(words)
                words, skip = [], False
                for char in token:
                    if char == "(":
                        outer.append(self.cwd)
                    elif char == ")" and outer:
                        self.cwd = outer.pop()

    def simple(self, words):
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
        if what[:2] == ["pr", "merge"]:
            refuse("no merging.")
        if what[:1] == ["api"] and re.search(r"/merges?\b|mergePullRequest|enablePullRequestAutoMerge", " ".join(args)):
            refuse("no merging.")

    def git(self, args):
        cwd, args = self.cwd, list(args)
        while args and args[0].startswith("-"):
            option = args.pop(0)
            if option in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and args:
                value = args.pop(0)
                cwd = self.folder(cwd, value) if option == "-C" else cwd
        if args[:1] == ["push"]:
            self.push(cwd, args[1:])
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

    def push(self, cwd, args):
        if {"--all", "--mirror", "--tags", "--branches"} & set(args):
            refuse("no pushing of everything, or of tags.")
        where = self.positional(args, ("-o", "--push-option", "--repo", "--receive-pack", "--exec"))
        current = self.branch(cwd)
        if len(where) < 2:  # git picks the target from its settings
            chosen = ask_git(cwd, "rev-parse", "--abbrev-ref", f"{current}@{{push}}")
            targets = [current, chosen.partition("/")[2]]
        else:
            targets = [spec.lstrip("+").rpartition(":")[2] for spec in where[1:]]
            if any("*" in t or not t for t in targets):
                refuse("no pushing of everything.")
            # A variable is nearly always the current branch.
            targets = [current if t in ("HEAD", "@") or "$" in t else t for t in targets]
        if any(t.removeprefix("refs/").removeprefix("heads/") in DEFAULT for t in targets):
            refuse("no pushing to the default branch.")


if __name__ == "__main__":
    data = json.load(sys.stdin)
    if sys.argv[1:] and os.path.exists(sys.argv[1]) and not data.get("agent_id") and data.get("tool_name") != "StructuredOutput":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "defer"}}))
        sys.exit()
    command = data.get("tool_input", {}).get("command")
    if isinstance(command, str):
        Shell(data.get("cwd") or os.getcwd()).run(command)
