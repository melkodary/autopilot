"""The guard, and rules about the repo's own files."""
import ast
import json
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from base import Base, PATHS, ROOT


class Guard(Base):
    def verdicts(self, commands, cwd):
        """[(command, exit code, errors)] of the hook. It is run as a program of its own is, but all in one copy of Python."""
        calls = self.dir / "calls.json"  # too long for a command on Linux
        calls.write_text(json.dumps([json.dumps({"cwd": str(cwd), "tool_input": {"command": command}}) for command in commands]))
        code = f"""import contextlib, io, json, runpy, sys
said = []
for call in json.load(open({str(calls)!r})):
    sys.stdin, sys.argv, code = io.StringIO(call), [{str(ROOT / "agents" / "guard.py")!r}], 0
    with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
        try:
            runpy.run_path(sys.argv[0], run_name="__main__")
        except SystemExit as end:
            code = end.code or 0
        except BaseException as crash:
            code = 1
            print(repr(crash), file=err)
    said.append((code, err.getvalue()))
print(json.dumps(said))"""
        return [(command, *got) for command, got in zip(commands, json.loads(self.run_code(code)), strict=True)]

    def check(self, code, commands, cwd):
        for command, got, err in self.verdicts(commands, cwd):
            with self.subTest(command):
                self.assertEqual(got, code, err)

    def setUp(self):
        super().setUp()
        self.main, self.tree = self.root / "one", self.root / "tree"
        self.remote("one")
        self.git("one", "worktree", "add", "-q", "-b", "feat", str(self.tree))

    def test_refused_from_the_workers_branch(self):
        self.check(2, [
            "git push origin main", "git push origin HEAD:main", "git push origin +feat:refs/heads/main", "git push --all",
            "git push origin --mirror", "git push --tags", "git -c a=b push origin main", "git -C . push origin main",
            "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :", "git push -o x origin main",
            "true && git push origin main", "x=$(git push origin main)", "GIT_X=1 git push origin main",
            "timeout 60 git push origin main", "bash -c 'git push origin main'", "eval git push origin main",
            "bash <<EOF\ngit push origin main\nEOF", "git push \\\n origin main", "echo don't; git push origin main",
            f"cd {self.main} && git push", f"git -C {self.main} push", f"git -C {self.main} push origin HEAD",
            "git checkout main && git push", "git switch main; git push origin HEAD", "gh pr merge 5", "gh pr merge --auto",
            "gh -R o/r pr merge 5 --squash", "gh api -X PUT repos/o/r/pulls/5/merge",
            "gh api graphql -f query='mutation { mergePullRequest(input: {}) { x } }'"], self.tree)

    def test_refused_inside_other_commands(self):
        self.check(2, [
            "x=`git push origin main`", "echo \"done: `git push origin main`\"", 'out="$(git push origin main 2>&1)"; echo "$out"',
            'echo "a $(cd . && echo "b $(git push origin main)")"', "cat <(git push origin main)", "cat <<EOF\n$(git push origin main)\nEOF",
            "cat <<EOF | bash\ngit push origin main\nEOF", "bash <<'EOF'\ngit push origin main\nEOF", "bash <<< 'git push origin main'",
            "echo 'git push origin main' | sh", "dash -c 'git push origin main'", "echo \"$(cat <<'EOF'\nDon't\nEOF\n)\" && git push origin main",
            'git commit -m "x\n# y" && git push origin main', "echo \"<<EOF\"\ngit push origin main\nEOF",
            "B=main; git push origin $B", "B=main && git push origin HEAD:${B}", "export B=main\ngit push origin \"HEAD:$B\"",
            "git \\\n  push origin main", "git -C . \\\n  push origin main", "gh pr \\\n  merge 5 --squash", "gh \\\n  pr merge 5",
            f"cd . && \\\n  cd {self.main} && git push", "gh api \\\n  --method PUT \\\n  repos/o/r/contents/a.txt \\\n  -f message=x -f content=eA==",
            f"{{ cd {self.main} && git push; }}", f"time cd {self.main} && git push", "for b in feat main; do git push origin $b; done",
            "cat <<EOF | sudo -n bash\ngit push origin main\nEOF", "if true; then bash <<EOF\ngit push origin main\nEOF\nfi",
            "git --config-env a=B push origin main", "git send-pack origin HEAD:main", "git subtree push --prefix docs origin main",
            "git -c remote.origin.push=HEAD:refs/heads/main push", "git -c push.default=matching push",
            "git -c push.default=upstream -c branch.feat.remote=origin -c branch.feat.merge=refs/heads/main push"], self.tree)
        self.check(2, ["git push origin `git branch --show-current`", "B=$(git branch --show-current); git push origin $B", "git push \\\n  origin"], self.main)

    def test_refused_on_github(self):
        (self.tree / "main.json").write_text('{"branch": "main"}')
        self.check(2, [
            "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=a", "gh api --method=PATCH /repos/o/r/git/refs/heads/main -f sha=a",
            "gh api -XPUT repos/o/r/contents/a.txt -f message=x -f content=eA==", "gh api -X DELETE repos/o/r/contents/a.txt -fbranch=main",
            "gh api repos/o/r/merges -f base=main -f head=feat", "gh api graphql -f query='mutation { enqueuePullRequest(input: {}) { x } }'",
            "gh api graphql -f query='mutation { updateRef(input: {}) { x } }'", "gh api graphql -F b=main -f query='mutation { createCommitOnBranch(input: {}) { x } }'",
            "gh workflow run deploy.yml", "gh -R o/r workflow run deploy.yml", "gh -R o/r release create v1", "gh api repos/o/r/releases -f tag_name=v1", "gh api https://api.github.com/repos/o/r/releases -f tag_name=v1",
            "gh api -X PUT repos/o/r/contents/a.txt --input -", "gh api -X PUT repos/o/r/contents/a.txt --input main.json",
            "gh api repos/o/r/actions/workflows/1/dispatches -f ref=main", "gh api repos/o/r/dispatches -f event_type=x",
            "gh api repos/o/r/stacks -F 'pull_requests[]=5' -F 'pull_requests[]=6'", "gh api -X POST repos/o/r/stacks/3/unstack", "gh api --method POST /repos/o/r/stacks/3/add -F 'pull_requests[]=7'",
            "gh api -X PUT repos/o/r/pulls/5/merge-async -f merge_action=direct_merge"], self.tree)

    def test_a_fork_is_not_checked_out(self):
        ours, fork = "https://github.com/o/one/pull/1", "https://github.com/o/one/pull/2"
        elsewhere = "https://github.com/o/two/pull/1"
        self.prs({ours: ["a", "OPEN"], fork: ["b", "OPEN"], elsewhere: ["c", "OPEN"]})
        (self.home / "github.json").write_text(json.dumps({"forks": [fork], "name": "o/one"}))
        self.check(0, [f"gh pr checkout {ours}", "gh pr checkout 1", "gh pr checkout -b x 1", "git fetch origin pull/1/head:x", "git fetch origin feat", f"gh pr diff {fork}", f"gh pr view {fork}"], self.tree)
        self.check(2, [f"gh pr checkout {fork}", f"gh co {fork}", f"gh -R o/one pr checkout {fork}", "gh pr checkout https://github.com/o/one/pull/3",
                       f"gh pr checkout {elsewhere}", "git fetch origin pull/2/head && git checkout FETCH_HEAD", "git fetch origin +refs/pull/2/head:refs/x"], self.tree)

    def test_refused_when_it_cannot_be_read(self):
        """Claude Code runs the command after a hook that crashed."""
        self.check(2, ["eval " * 1500 + "git push origin main", "$(" * 1500], self.tree)

    def test_refused_from_main(self):
        self.check(2, [
            "git push", "git push origin", "git push origin HEAD", "git push -u origin HEAD", "git push origin @",
            "git push origin 2>&1", "git push 2>&1 | tail -3", "git push origin HEAD > out.txt",
            'git push origin "$(git branch --show-current)"', "git push origin $(git branch --show-current)",
            "git checkout docs/a.md && git push"], self.main)

    def test_refused_when_the_settings_send_a_branch_to_main(self):
        self.git("one", "config", "push.default", "upstream")
        self.git("one", "branch", "-q", "--set-upstream-to=origin/main", "feat")
        self.check(2, ["git push"], self.tree)

    def test_allowed(self):
        (self.tree / "feat.json").write_text('{"branch": "feat"}')
        self.check(0, [
            "git push", "git push -u origin HEAD", "git push origin feat 2>&1 | tail -5", "git push origin HEAD:feat",
            "git push --force-with-lease origin feat", 'git push origin "$(git branch --show-current)"',
            "git fetch origin main && git rebase origin/main && git push", "git push origin feat/main",
            f"(cd {self.main} && git log -1); git push", f"cd {self.main} && git status",
            'gh pr create --title "Fix merge conflict handling" --body "Run the migration before merge"',
            'git commit -m "docs: explain git push to main"', "git commit -m 'git push origin main is refused'",
            "gh pr create --body \"$(cat <<'EOF'\nDon't run\ngit push origin main\nor gh pr merge 5\nEOF\n)\"",
            "cat > notes.md <<EOF\ngit push origin main\nEOF", "git stash push -m main", "grep -rn 'gh pr merge' .",
            "gh pr view 5 --json mergeable", "gh pr checks 5", "echo done # don't push",
            "gh pr create --body \"$(cat <<'EOF'\nIt's (not) `git push origin main`\n# gh pr merge 5\nEOF\n)\" && git push",
            "git commit -F - <<'EOF'\nRefuse `git push origin main` and $(gh pr merge 5)\nEOF", 'git commit -m "no \\`git push origin main\\`"',
            "git push -u origin \\\n  feat", "git push origin feat \\\n  2>&1 | tail -3", "git push -u origin feat \\\n  && gh pr create --fill",
            "git push -u origin HEAD \\\n  --force-with-lease", "echo 'never git push origin main' | grep -c bash",
            "cat <<'EOF' > docs/bash\ngit push origin main\nEOF", "gh release ls", "gh release create --help", "for b in a feat; do git push origin $b; done",
            "gh api -X PUT repos/o/r/contents/a.txt --input feat.json", "gh api -X DELETE 'repos/o/r/contents/a.txt?branch=feat&sha=a'",
            "echo $((1 << 2)) && git push", "B=feat; git push origin $B", 'git push origin "$(git branch --show-current)" 2>&1 | tail -3',
            "for f in *.md; do echo \"$f\"; done", "case x in x) echo main;; esac", "gh release list", "gh -R o/r release view v1",
            "gh api repos/o/r/contents/a.txt", "gh api 'repos/o/r/contents/a.txt?ref=main'", "gh api -X PUT repos/o/r/contents/a.txt -f branch=feat -f content=eA==",
            "gh api repos/o/r/git/refs/heads/main", "gh api repos/o/r/actions/runs", "gh api 'repos/o/r/stacks?pull_request=5'", "gh api repos/o/r/releases --jq '.[0]'",
            "gh api repos/o/r/pulls/5/comments -f body='not for main'"], self.tree)

    def test_allowed_after_leaving_main(self):
        self.check(0, ["git switch -c new && git push -u origin HEAD", "git checkout -b new; git push origin new"], self.main)


class GuardPauses(Base):
    def test_only_the_main_sessions_next_step_is_deferred(self):
        file = self.home / "it's asked"

        def ask(tool, **who):
            call = json.dumps({"cwd": str(self.root), "tool_name": tool, "tool_input": {"command": "git push origin main"} if tool == "Bash" else {}, **who})
            p = subprocess.run([sys.executable, ROOT / "agents" / "guard.py", file], input=call, env=self.env, capture_output=True, text=True)
            return p.returncode, json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] if p.stdout else None
        self.assertEqual((ask("Read"), ask("Bash")), ((0, None), (2, None)))
        file.touch()
        for tool in ("Read", "Bash", "Agent", "Edit", "Skill"):
            self.assertEqual(ask(tool), (0, "defer"), tool)
        self.assertEqual(ask("StructuredOutput"), (0, None))
        self.assertEqual((ask("Read", agent_id="a"), ask("Bash", agent_id="a")), ((0, None), (2, None)))


class GuardNotes(Base):
    """The owner's note reaches the worker itself, and never stands in the way of a step."""
    WORDS = "Check the \u201ctitles\u201d too"

    def setUp(self):
        super().setUp()
        self.pause, self.note = self.home / "s", self.home / "it's notes" / "s"
        self.note.parent.mkdir()

    def write(self, text=None):
        self.note.write_text(json.dumps({"at": 1, "words": self.WORDS}) if text is None else text)

    def ask(self, *places, tool="Read", command=None, **who):
        call = json.dumps({"cwd": str(self.root), "tool_name": tool, "tool_input": {"command": command} if command else {}, **who})
        p = subprocess.run([sys.executable, ROOT / "agents" / "guard.py", *(places or (self.pause, self.note))], input=call, env=self.env, capture_output=True, text=True)
        return p.returncode, json.loads(p.stdout)["hookSpecificOutput"] if p.stdout else None, p.stderr

    def waits(self):
        return [p.name for p in self.note.parent.iterdir()] == ["s"]

    def test_it_is_handed_over_once(self):
        self.write()
        code, said, _ = self.ask(tool="Bash", command="echo hi")
        self.assertEqual((code, said.keys()), (0, {"hookEventName", "additionalContext"}))  # no word on whether the step may run
        self.assertTrue(said["additionalContext"].startswith("A note from the owner") and said["additionalContext"].endswith(self.WORDS))
        self.assertRegex([p.name for p in self.note.parent.iterdir()][0], r"^s\.\d{13}$")
        self.assertEqual(self.ask(), (0, None, ""))

    def test_of_several_steps_at_once_one_hands_it_over(self):
        self.write()
        with ThreadPoolExecutor(6) as pool:
            said = list(pool.map(lambda _: self.ask(), range(6)))
        self.assertEqual(({code for code, *_ in said}, len([s for _, s, _ in said if s])), ({0}, 1))

    def test_when_it_goes_on_waiting(self):
        self.write()
        self.assertEqual(self.ask(agent_id="a"), (0, None, ""))
        self.assertEqual(self.ask(tool="StructuredOutput"), (0, None, ""))
        code, said, err = self.ask(tool="Bash", command="git push origin main")
        self.assertEqual((code, said), (2, None))
        self.assertIn("Autopilot rule:", err)
        asked = self.home / "s.asked"
        asked.touch()
        self.assertEqual(self.ask(), (0, None, ""))
        self.pause.touch()
        self.assertEqual(self.ask()[1]["permissionDecision"], "defer")
        self.assertTrue(self.waits())
        self.assertEqual(self.ask(self.pause)[1]["permissionDecision"], "defer")  # of a worker from before notes
        self.pause.unlink()
        self.assertEqual(self.ask(self.pause), (0, None, ""))
        self.assertEqual(self.ask(self.pause, tool="Bash", command="git push origin main")[0], 2)
        self.assertTrue(self.waits())

    def test_a_place_that_was_not_filled_in_is_left_alone(self):
        """Right after an update, an older program starts a worker with the new settings."""
        call = json.dumps({"tool_name": "Read", "tool_input": {}})
        (self.root / "NOTE").write_text("the repo's own")
        subprocess.run([sys.executable, ROOT / "agents" / "guard.py", self.pause, "NOTE"], input=call, env=self.env, cwd=self.root, text=True, check=True)
        self.assertEqual((self.root / "NOTE").read_text(), "the repo's own")

    def test_a_note_that_cannot_be_read_blocks_nothing(self):
        for text in ("", "{", "[]", "{}"):
            self.write(text)
            self.assertEqual(self.ask(), (0, None, ""), text)
        self.write()
        self.note.parent.chmod(0o500)
        self.addCleanup(self.note.parent.chmod, 0o700)
        self.assertEqual(self.ask(), (0, None, ""))


class Sizes(Base):
    def test_docs_over_their_limit_fail(self):
        repo = self.dir / "docs-repo"
        (repo / "pkg").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", repo], check=True)

        def check():
            r = subprocess.run([sys.executable, ROOT / "skills/docs-guardrails/check_sizes.py"], cwd=repo / "pkg",
                               capture_output=True, text=True)
            return r.returncode, r.stdout
        code, out = check()
        self.assertEqual(code, 1)
        self.assertIn("nothing was checked", out)
        (repo / "AGENTS.md").write_text("x" * 8000)
        self.assertEqual(check()[0], 0)
        (repo / "pkg/AGENTS.md").write_text("x" * 8001)
        (repo / ".gitignore").write_text("skip/\n")
        (repo / "skip").mkdir()
        (repo / "skip/AGENTS.md").write_text("x" * 9000)
        code, out = check()
        self.assertEqual(code, 1)
        self.assertIn("pkg/AGENTS.md: 8,001 bytes", out)
        self.assertIn("2 files checked, 1 over", out)


class Rules(unittest.TestCase):
    """Rules about the repo's own files."""

    def files(self, *patterns):
        names = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", *patterns], cwd=ROOT, text=True)
        return {n: (ROOT / n).read_text(errors="ignore") for n in names.splitlines() if (ROOT / n).is_file()}

    def test_nothing_private_is_in_the_files(self):
        private = [r"(?<![\w.])/(?:Users|home)/\w+"]
        # Only the owner's own checkout knows the names. This finds it from a worktree too.
        shared = subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, text=True)
        config = Path(shared.strip()).parent / "local" / "config.json"
        if config.exists():
            examples = {r["name"] for r in json.loads((ROOT / "config.example.json").read_text())["repos"]}
            own = config.parent.parent.name  # autopilot may work on itself, and its own name is no secret
            names = {r["name"] for r in json.loads(config.read_text())["repos"]} - examples - {own}
            private += [rf"(?i:\b{re.escape(n)}\b)" for n in names]
        for name, text in self.files().items():
            self.assertIsNone(re.search("|".join(private), text), name)

    def test_only_the_standard_library_is_imported(self):
        files = self.files("*.py")
        self.assertIn("autopilot.py", files)
        allowed = sys.stdlib_module_names | {Path(n).stem for n in files}
        for name, text in files.items():
            for node in ast.walk(ast.parse(text)):
                found = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module] if isinstance(node, ast.ImportFrom) else []
                self.assertLessEqual({m.partition(".")[0] for m in found}, allowed, name)

    def test_every_type_has_a_brief_and_a_name_and_an_icon_on_the_page(self):
        sys.path[:0] = PATHS
        import taskfile
        names = (ROOT / "page/src/parts/types.ts").read_text()
        icons = re.search(r"const ICONS = \{(.*?)\n\}\n", (ROOT / "page/src/parts/Icon.tsx").read_text(), re.S)[1]
        for kind in taskfile.TYPES:
            self.assertTrue((ROOT / "agents" / "types" / f"{kind}.md").is_file(), kind)
            self.assertRegex(names, rf"(?m)^  {kind}: \{{name: '")
            self.assertRegex(icons, rf"(?m)^  {kind}: <")

    def test_only_one_place_knows_claude_code(self):
        """What it calls its files, its answers and its options is behind the interface in core/agent.py."""
        its = ("TRANSCRIPTS", "CLAUDE_CODE_", '"cost-state"', "AUTOPILOT_CLAUDE", "structured_output", "tool_deferred", "--resume", '/usage"')
        files = self.files("core/*.py")
        self.assertIn("core/claude.py", files)
        for name, text in files.items():
            if name not in ("core/claude.py", "core/transcript.py"):
                found = {word for word in its if word in text} - ({"AUTOPILOT_CLAUDE"} if name == "core/always.py" else set())  # it passes that on
                self.assertEqual(found, set(), name)

    def test_the_page_never_puts_text_in_as_html(self):
        """Names and texts come from tasks and PRs."""
        files = self.files("page/src", "page/index.html")
        self.assertIn("page/src/main.tsx", files)
        for name, text in files.items():
            self.assertNotRegex(text, r"dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write", name)

    def test_the_packages_of_the_page_have_exact_versions(self):
        """And each one has its checksum, and runs nothing as it is installed."""
        asked = json.loads((ROOT / "page/package.json").read_text())
        for name, version in (asked["dependencies"] | asked["devDependencies"]).items():
            self.assertRegex(version, r"^\d+\.\d+\.\d+$", name)
        packages = json.loads((ROOT / "page/package-lock.json").read_text())["packages"]
        self.assertTrue(packages.keys() > {""})
        for name, of in packages.items():
            if name:
                self.assertTrue(of["integrity"].startswith("sha512-") and of["resolved"].startswith("https://registry.npmjs.org/"), name)
        self.assertLessEqual({"ignore-scripts=true", "save-exact=true"}, set((ROOT / "page/.npmrc").read_text().splitlines()))

    def test_nothing_that_is_built_or_installed_is_committed(self):
        names = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "page"], cwd=ROOT, text=True).splitlines()
        self.assertEqual([n for n in names if n.endswith(".js") or n.startswith(("page/built/", "page/node_modules/"))], [])

    def test_every_colour_of_the_page_can_be_read(self):
        """Each colour that text has, on each ground it can stand on, by night and by day: a contrast of 4.5 to 1."""
        style = "".join(f.read_text() for f in (ROOT / "page/src").rglob("*.css"))
        pairs = {name: both for name, *both in re.findall(r"--(\w+):light-dark\((#\w+),(#\w+)\)", style)}

        def light(colour):
            parts = [int(colour[i:i + 2] if len(colour) == 7 else colour[i // 2 + 1] * 2, 16) / 255 for i in (1, 3, 5)]
            r, g, b = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
            return 0.2126 * r + 0.7152 * g + 0.0722 * b
        texts, grounds = ("text", "soft", "green", "amber", "blue", "red", "purple", "build", "spec", "review"), ("ground", "panel", "raised")
        self.assertLessEqual({*texts, *grounds}, pairs.keys())
        for look in (0, 1):
            for text in texts:
                for ground in grounds:
                    a, b = sorted((light(pairs[text][look]), light(pairs[ground][look])), reverse=True)
                    self.assertGreaterEqual((a + 0.05) / (b + 0.05), 4.5, f"{text} on {ground}, {('light', 'dark')[look]}")
            # A type tag, and the menu's amber and green counts, stand on a tint: a little of their own colour on the panel.
            self.assertIn("currentColor 8%,var(--panel)", style)
            for text in ("soft", "amber", "green", "purple", "build", "spec", "review"):
                tint = 0.08 * light(pairs[text][look]) + 0.92 * light(pairs["panel"][look])  # close enough to mixing the colours
                a, b = sorted((light(pairs[text][look]), tint), reverse=True)
                self.assertGreaterEqual((a + 0.05) / (b + 0.05), 4.5, f"{text} on its tint, {('light', 'dark')[look]}")
            # The rows of a stack stand on a little blue, and what is merged says so in purple.
            self.assertIn("var(--blue) 7%,var(--panel)", style)
            tint = 0.07 * light(pairs["blue"][look]) + 0.93 * light(pairs["panel"][look])
            for text, ground in (*((t, tint) for t in ("text", "soft", "green", "amber", "blue", "red")), ("purple", light(pairs["panel"][look])), ("purple", light(pairs["raised"][look]))):
                a, b = sorted((light(pairs[text][look]), ground), reverse=True)
                self.assertGreaterEqual((a + 0.05) / (b + 0.05), 4.5, f"{text} in a stack, {('light', 'dark')[look]}")
            # The main button's words are in the ground's colour, on the accent.
            a, b = sorted((light(pairs["ground"][look]), light(pairs["green"][look])), reverse=True)
            self.assertGreaterEqual((a + 0.05) / (b + 0.05), 4.5, "the main button")

    def test_the_page_knows_every_status(self):
        sys.path[:0] = PATHS
        import say
        import worker
        lines = re.findall(r"^\s+status = (.*)$", (ROOT / "core" / "worker.py").read_text(), re.M)
        given = {s for line in lines for s in re.findall(r'(?<!\[)"(\w+)"', line)}
        given |= set(re.findall(r'^\s+return "(\w+)", ', (ROOT / "core" / "worker.py").read_text(), re.M))
        self.assertLessEqual({"limited", "paused", "runaway", "stopped"}, given)
        given |= set(worker.REPORT["properties"]["status"]["enum"])
        self.assertLessEqual(given, set(say.STATUSES))
        colours = re.search(r"const TONE\b.*? = \{(.*?)\}", (ROOT / "page/src/lib/text.ts").read_text())[1]
        self.assertLessEqual({say.label(s) for s in say.STATUSES}, {a or b for a, b in re.findall(r"(?:'([^']+)'|(\w+)): '", colours)})
