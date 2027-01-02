"""The ideas: every spec and research file on main that isn't built yet, whoever wrote it.

GitHub is asked for them through `gh`, or git in a repo that has no remote, and the last reading is kept on disk. What state a file is
in is worked out from that, the queue and the ledger, each time the page asks.
"""
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import github
import onward
import say
import shell
import store
import tasks

FOLDERS = {"spec": "docs/specs", "research": "docs/research"}  # where they are, unless config.json names others for the repo
READ = store.LOCAL / "ideas.json"  # {repo: its last reading}
FRESH, AGAIN = 600, 60  # seconds that a reading is good for, and until a repo may be read again that failed or changed
AWAY = timedelta(days=14)  # how long "Not now" hides one
TOP = 15  # the lines of a file that are looked at
AT_ONCE = 50  # files whose last change is asked for in one go

STATUS = re.compile(r"(?:\*\*)?status(?:\*\*)?:(?:\*\*)?\s*", re.I)
ENDS = re.compile(r"\s*$|#|\||>|[-*+]\s|```|---|(?:\*\*)?[A-Z][\w ]{0,30}:(?:\*\*)?(?:\s|$)")  # a line that doesn't go on with the one before it
DRAFT = re.compile(r"\bdraft\b|\b(?:not|\w+n['\u2019]t)(?: yet)?(?: been)? approved\b", re.I)
# Also "Phases 2 and 3 are not.", after what was said to be built.
UNBUILT = re.compile(r"\b(?:not|\w+n['\u2019]t)(?: yet| fully| completely)?(?: been)? built\b|\bunbuilt\b|\bnothing (?:\w+ ){1,3}built\b|\bphases? [\w, ]{1,40}? (?:(?:is|are) not|(?:is|are)n['\u2019]t)(?: yet)?\s*(?:[.,;:)]|$)", re.I)


# What a file says.

def plain(text):
    """Without the marks of Markdown."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(re.sub(r"\*\*|__|`", "", text).split())


def short(text, most=280):
    return text if len(text) <= most else f"{text[:most].rsplit(' ', 1)[0]}\u2026"


def told(path, text):
    """{title, line, status}: what the first lines of this file say. Without a status line, `status` is None. One that is wrapped
    goes on until its paragraph ends."""
    lines = text.splitlines()[:TOP]
    at = next((i for i, line in enumerate(lines) if re.match(r"#{1,6}\s+\S", line)), None)
    title = plain(lines[at].lstrip("#")) if at is not None else say.upper(stem(path).replace("-", " "))

    def paragraph(first):
        rest = lines[first + 1:]
        return " ".join([lines[first], *rest[:next((i for i, line in enumerate(rest) if ENDS.match(line)), len(rest))]])
    begins = next((i for i, line in enumerate(lines) if STATUS.match(line)), None)
    if begins is not None:
        front = lines[0].strip() == "---"  # a list of fields above the text, where each line is one of its own
        status = plain(STATUS.sub("", lines[begins] if front else paragraph(begins), count=1))
        return {"title": title, "line": short(say.upper(status)), "status": status}
    first = next((i for i, line in enumerate(lines) if i > (-1 if at is None else at) and not ENDS.match(line)), None)
    said = plain(paragraph(first)) if first is not None else ""
    return {"title": title, "line": short(re.split(r"(?<=[.!?])\s", said)[0]), "status": None}


def stem(path):
    """What a file is called without its date and its kind: "2027-01-01-ideas-design.md" is "ideas"."""
    name = re.sub(r"^\d{4}-\d{2}-\d{2}-(?=.)", "", Path(path).stem)
    return re.sub(r"(?<=.)-(?:design|spec|research)$", "", name)


# Reading the repos.

def folders(repo):
    """[(kind, folder)] of this repo, as it is in config.json. There it can be one folder or a list of them."""
    found = []
    for kind, usual in FOLDERS.items():
        named = repo.get(kind if kind == "research" else "specs", usual)
        found += [(kind, os.path.normpath(f).strip("/")) for f in ([named] if isinstance(named, str) else named)]
    return found


def ask(path, asked):
    """What GitHub says to this question about the repo of this checkout, or None."""
    code, out = shell.gh(path, "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
                         "-f", f"query=query($owner:String!,$name:String!){{repository(owner:$owner,name:$name){{{asked}}}}}")
    try:
        return json.loads(out)["data"]["repository"] if code == 0 else None
    except (ValueError, KeyError, TypeError):
        return None


MAIN = 'ref(qualifiedName:"refs/heads/main"){target{%s}}'


def on_github(path, places, dates):
    """(the repo's address, the commit of main, [(kind, file, blob, text, when it was last changed)]), or None if it can't be read."""
    trees = " ".join(f"f{n}:object(expression:{json.dumps(f'main:{folder}')}){{...on Tree{{entries{{name type oid object{{...on Blob{{text}}}}}}}}}}"
                     for n, (_, folder) in enumerate(places))
    said = ask(path, f"url {MAIN % 'oid'} {trees}")
    if not said or not said["ref"]:
        return None
    files = [(kind, f"{folder}/{e['name']}", e["oid"], (e["object"] or {}).get("text") or "") for n, (kind, folder) in enumerate(places)
             for e in (said[f"f{n}"] or {}).get("entries") or [] if e["type"] == "blob" and e["name"].endswith(".md")]
    new = [(file, blob) for _, file, blob, _ in files if (file, blob) not in dates]
    for start in range(0, len(new), AT_ONCE):
        part = new[start:start + AT_ONCE]
        asked = " ".join(f"f{n}:history(first:1,path:{json.dumps(file)}){{nodes{{committedDate}}}}" for n, (file, _) in enumerate(part))
        answer = ask(path, MAIN % f"...on Commit{{{asked}}}")
        if not answer or not answer["ref"]:
            break  # they are shown without an age, and it is asked for again the next time
        for n, key in enumerate(part):
            if nodes := answer["ref"]["target"][f"f{n}"]["nodes"]:
                dates[key] = ms(datetime.fromisoformat(nodes[0]["committedDate"]))
    return said["url"], said["ref"]["target"]["oid"], [(kind, file, blob, text, dates.get((file, blob))) for kind, file, blob, text in files]


def on_this_mac(path, places, dates):
    """The same of a repo without a remote, from its own main."""
    code, commit = shell.git(path, "rev-parse", "--verify", "--quiet", "main")
    if code:
        return None
    files = []
    for kind, folder in places:
        for line in shell.git(path, "ls-tree", "-z", f"main:{folder}")[1].split("\0"):
            about, _, name = line.partition("\t")
            if name.endswith(".md") and about.split()[1] == "blob":
                file, blob = f"{folder}/{name}", about.split()[2]
                if (file, blob) not in dates:
                    dates[file, blob] = int(shell.git(path, "log", "-1", "--format=%ct", "main", "--", file)[1] or 0) * 1000 or None
                files.append((kind, file, blob, shell.git(path, "cat-file", "blob", blob)[1], dates[file, blob]))
    return None, commit, files


def read_repo(path, places, before):
    """A new reading of this repo, or None if it can't be read."""
    began = ms(datetime.now(timezone.utc))
    dates = {(f["file"], f["blob"]): f["at"] for f in (before or {}).get("files", []) if f["at"]}  # of a file that is the same, the date is too
    try:
        remote = not shell.git(path, "remote", "get-url", "origin")[0]
        found = (on_github if remote else on_this_mac)(path, places, dates)
    except (OSError, KeyError, TypeError, ValueError):  # the folder is gone, or GitHub said something else
        return None
    if not found:
        return None
    url, commit, files = found
    return {"at": began, "main": commit, "url": url, "folders": [folder for _, folder in places],
            "files": [{"kind": kind, "file": file, "blob": blob, "at": at, **told(file, text)} for kind, file, blob, text, at in files]}


def ms(moment):
    return int(moment.timestamp() * 1000)


class Reader:
    """Reads the repos in the background, one reading at a time."""

    def __init__(self):
        self.lock, self.busy, self.failed, self.tried = threading.Lock(), False, set(), {}

    def readings(self):
        return store.read_json(READ) or {}

    def begin(self, config, wanted):
        """Reads the repos that were read too long ago, or that are `wanted` again. None is read twice within a minute.
        Returns whether any is being read."""
        now, kept = time.time(), self.readings()

        def old(repo):
            name = repo["name"]
            tried, read = self.tried.get(name, (0, None)), kept.get(name)
            if tried[1] == folders(repo) and now - tried[0] < AGAIN:
                return False
            return name in wanted or not read or now - read["at"] / 1000 >= FRESH or read["folders"] != [f for _, f in folders(repo)]
        with self.lock:
            if not self.busy and (due := [r for r in config["repos"] if old(r)]):
                self.busy = True
                threading.Thread(target=self.read, args=(Path(config["root"]), due), daemon=True).start()
            return self.busy

    def read(self, root, repos):
        try:
            for repo in repos:
                name, places = repo["name"], folders(repo)
                self.tried[name] = time.time(), places
                if found := read_repo(root / name, places, self.readings().get(name)):
                    store.write_whole(READ, json.dumps(self.readings() | {name: found}, indent=1) + "\n")
                    self.failed.discard(name)
                else:
                    self.failed.add(name)
        finally:
            self.busy = False


reader = Reader()


# What state each file is in.

def said_of():
    """{(repo, file): what the owner last said of it: until when it is hidden, or None for good}"""
    return {(e["repo"], e["file"]): e for e in store.events("idea")}


class States:
    """One look at the files of the last reading."""

    def __init__(self, config):
        self.steps, self.said, self.now = onward.Steps(config), said_of(), datetime.now(timezone.utc)
        self.sources, self.offers, self.put_away = {}, {}, {e["session"] for e in store.events("leave")}
        for name, data, _ in self.steps.files:
            for source in {os.path.normpath(s) for s in data.get("sources") or [] if isinstance(s, str)}:
                self.sources.setdefault((data.get("repo"), source), []).append((name, data.get("type", "")))
        for r in sorted(self.steps.last.values(), key=lambda r: r["at"]):  # of two that wrote the same file, the later one
            if r.get("task_type") in onward.NEXT and r["status"] == "done" and (file := self.steps.file(r)):
                self.offers[r["repo"], file, r["task_type"]] = r

    def at_work(self, repo, file, read):
        """The tasks that have this file as a source and aren't over: [{id, type, merged}]. One that was merged after main was read
        counts too, as what it did to the file isn't known yet."""
        found = []
        for name, kind in self.sources.get((repo, file), []):
            result, over = self.steps.last.get(name), (store.FINISHED / f"{name}.toml").exists()
            if not over or (result or {}).get("of", name) in self.steps.sent:
                found.append({"id": name, "type": kind, "merged": False})
            elif result and result["status"] == "done":
                became = github.outcome(self.steps.root, self.steps.refs, result)
                unread = result.get("only_report") and result["session"] not in self.put_away
                merged = became == "merged" and self.merged_since(result, read)
                if became == "open" or unread or merged:
                    found.append({"id": name, "type": kind, "merged": merged})
        return found

    def merged_since(self, result, read):
        """Whether this was merged after that reading of its repo. Without a PR, main has moved since."""
        repo = self.steps.root / result["repo"]
        pr = result.get("pr") or result.get("branch") and github.unnamed_pr(repo, result["branch"])
        if view := pr and github.pr_view(repo, pr):
            return bool(view.get("at")) and ms(datetime.fromisoformat(view["at"])) > read["at"]
        return self.steps.refs.get(result["repo"]) == "main" and shell.git(repo, "rev-parse", "main")[1] != read.get("main")

    def of(self, repo, f, read):
        """What the page shows of this file: with its `state`, one of left, way, build, approve, spec and built."""
        file, kind, status = f["file"], f["kind"], f["status"]
        result = self.offers.get((repo, file, kind))
        step = result and self.steps.step(result)
        offered = bool(step) and step["state"] == "offered"
        said = self.said.get((repo, file))
        until = datetime.fromisoformat(said["until"]) if said and said["until"] else None
        working = self.at_work(repo, file, read)
        if step and step["state"] == "sent":  # its session still changes it
            working.append({"id": result.get("of") or result["task"], "type": kind, "merged": False})
        # The next step of a result is left here and on the task's own screen alike. What was said before that result is not about it.
        left = step["left"] if step and step["state"] != "open" else bool(said) and not said["until"]
        entry = {"id": f"{repo}/{file}", "repo": repo, "file": file, "type": kind, "name": f["title"], "line": f["line"], "at": f["at"], "tasks": working,
                 "step": step["task"] if offered else None, "from": {"id": step["task"], "name": step["name"]} if offered else None, "draft": kind == "spec" and bool(status and DRAFT.search(status))}
        finished = any(t == onward.NEXT[kind] and (store.FINISHED / f"{name}.toml").exists() for name, t in self.sources.get((repo, file), [])) and not offered
        if left:
            state = "left"
        elif working:
            state = "way"
        elif kind == "research":
            state = "built" if finished else "spec"
        elif entry["draft"]:
            state = "approve"
        elif UNBUILT.search(status) if status is not None else not finished:
            state = "build"
        else:
            state = "built"
        if state in ("build", "approve", "spec") and until and until > self.now:
            entry |= {"until": ms(until), "off": ms(datetime.fromisoformat(said["at"]))}
        return entry | {"state": state}


def answer(config):
    """What the page shows: the files of each repo's last reading, and whether a new one is being made."""
    with github.reading(shown=True, part=True):
        busy = reader.busy  # asked first: one that ends meanwhile may not be in this answer yet
        states, kept, found, repos, wanted = States(config), reader.readings(), [], [], set()
        for repo in config["repos"]:
            name, read = repo["name"], kept.get(repo["name"])
            repos.append({"name": name, "folders": [f"{folder}/" for _, folder in folders(repo)], "at": read and read["at"], "url": read and read["url"]})
            for f in (read or {}).get("files", []):
                entry = states.of(name, f, read)
                found.append(entry | {"url": f"{read['url']}/blob/main/{quote(f['file'])}" if read["url"] else None})
                if any(t["merged"] for t in entry["tasks"]):
                    wanted.add(name)
    reading = reader.begin(config, wanted) or busy
    return {"ideas": sorted(found, key=lambda e: (e["at"] or 0, e["id"])), "reading": reading, "approved": approved(),
            "repos": [r | {"failed": r["name"] in reader.failed} for r in repos]}


# What the page's buttons do.

def entry_of(config, repo, file):
    """(this file as it is now, the look that says so), or a refusal."""
    read = reader.readings().get(repo) if any(r["name"] == repo for r in config["repos"]) else None
    f = next((f for f in (read or {}).get("files", []) if f["file"] == file), None)
    if not f:
        raise store.Refused(f"{file} isn't on main any more, as far as was read")
    with github.reading(shown=True, part=True):
        states = States(config)
        return states.of(repo, f, read), states


@store.alone
def build(config, repo, file):
    """Queues the spec of this research, or the build of this spec. Returns the name of the task.
    GitHub is asked first: the task that wrote the file may have been merged there, and nobody here knows yet."""
    with github.reading():
        entry, states = entry_of(config, repo, file)
        there = states.steps.on_main(repo)
    if entry["tasks"]:
        raise store.Refused(f"it is on its way already, in {entry['tasks'][0]['id']}")
    if entry["step"]:  # its phases and what the owner wants changed go along only from there
        raise store.Refused(f"its task \u201c{entry['from']['name']}\u201d was merged, so its phases and your changes are here now. Press it again")
    if entry["state"] not in ("build", "approve", "spec"):
        raise store.Refused("it is built or left by now. Reload the page")
    if there is None:
        raise store.Refused(f"the main of {repo} can't be read now")
    if file not in there:  # `add` takes one that was there once, and it would wait forever
        raise store.Refused(f"{file} isn't on main any more")
    kind = onward.NEXT[entry["type"]]
    text = "Write a spec for the idea in this research." if kind == "spec" else "Build this spec."
    if entry["draft"]:
        text += f" {approved()}"
    name, suffix = tasks.slug(stem(file)) or "idea", f"-{kind}"
    if not name.startswith(f"{tasks.slug(repo)}-"):
        name = f"{repo}-{name}"
    return tasks.add(repo, name[:60 - len(suffix)] + suffix, kind, text, [file])["queued"]


def approved():
    """What a build is told of a draft. The page says the same where the draft is the result of a task."""
    today = datetime.now()
    return f"The owner approved this draft on {today.day} {today:%B %Y}, so update its status line too."


def put_off(config, repo, file, how):
    """Hides this file for a while, for good, or not any more: `how` is later, left or back."""
    entry_of(config, repo, file)
    now = datetime.now(timezone.utc)
    until = {"later": now + AWAY, "left": None, "back": now}[how]
    store.append({"type": "idea", "repo": repo, "file": file, "until": until and until.isoformat(timespec="seconds")})
