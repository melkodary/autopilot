#!/usr/bin/env python3
"""The autopilot page, on this Mac only: python3 autopilot.py page

It reads the ledger, the queue, GitHub, your Claude usage and what Claude Code
keeps of the workers' sessions: how fast each uses tokens, what one does now and everything it wrote and ran, while you look at that. Of your own sessions it shows which are open. It can add, edit, reorder, run, open, retry and
remove a task, group tasks, merge its PR or a stack of them, keep what you think of its decisions, ask its session about them, send the changes to its session, queue what comes after research or a spec, list those on main that nobody built and queue or hide one, put away a report you read or that next step, adopt one of your own sessions as a task and put that away, pause one that runs,
switch the program that starts them, keep how far you looked at the bell, and change its settings, nothing else.

data.py works out what it shows, with common.py, nights.py, cards.py and queued.py, mockups.py reads the mockups in a PR, session.py and inside.py what a worker does and did, used.py what it used, climbs.py how close each session is to the brake,
peaks.py how close they came in the last 30 days, worked.py keeps where each session's time went, bell.py what happened since you last looked, and actions.py is what its buttons do. This file only serves them.
"""
import html
import json
import os
import signal
import socket
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import adopted
import auto_merge
import bell
import building
import climbs
import merging
import mockups
import peaks
import peer
import restart
import say
import session
import store
import used
import worked
from actions import ACTIONS
from data import answers, check, marks
from queued import would_be

KINDS = {".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}  # of the files that the page is built into

# While there is no page yet. It needs nothing else, and asks again by itself.
NO_PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="2">
<title>Building the page</title>
<style>:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:40rem;margin:15vh auto;padding:0 1.5rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.85em}</style>
%s
</html>
"""


def no_page(failed):
    if not failed:
        return NO_PAGE % "<p>Building the page. This takes some seconds.</p>"
    if failed == building.NEEDS:
        return NO_PAGE % f"<p>{html.escape(failed)}</p>"
    return NO_PAGE % f"<p>The page couldn\u2019t be built. It is tried again after a minute, and at once when its files change.</p>\n<pre>{html.escape(failed)}</pre>"


def counted(text, otherwise=0):
    return int(text) if text.isascii() and text.isdigit() and len(text) < 16 else otherwise


def adopted_pr(task, link):
    """What merging.about() says of this PR of an adopted session."""
    config = store.load_config()
    try:
        return merging.about(config, task, adopted.as_result(config, task, link))
    except store.Refused as err:
        return merging.no(f"{say.upper(str(err))}.")


class Page(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json", **headers):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        # No other website may show the page inside its own, where a click could land on a button that nobody sees.
        sent = {"X-Version": self.server.changes.version(), "X-Frame-Options": "DENY", "Content-Security-Policy": "frame-ancestors 'none'", "X-Content-Type-Options": "nosniff",
                "Cross-Origin-Resource-Policy": "same-origin"}
        for name, value in (sent | {name.replace("_", "-"): value for name, value in headers.items()}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Refuses other websites that try to reach this page through your browser, and other users of this Mac."""
        port, host, origin = self.server.server_port, self.headers.get("Host"), self.headers.get("Origin")
        if host not in (f"localhost:{port}", f"127.0.0.1:{port}") or origin not in (None, f"http://{host}"):
            return False
        # A link to the page is fine. Anything else that another site asks for would only make this Mac work for it, and
        # a mockup that sends its own frame to one of the page's addresses counts as another site.
        if self.path.startswith("/api/") and self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return False
        try:
            address, theirs = self.client_address
            return address == "127.0.0.1" and peer.is_mine(theirs, port)
        except (OSError, AttributeError) as err:
            self.log_error("can't tell who is asking: %r", err)
            return False

    def answer(self, make):
        if not self.local():
            return self.reply(403, "Not allowed", "text/plain")
        with self.server.answering():
            try:
                make()
            except Exception as err:
                self.log_error("%r", err)
                self.reply(500, f"{type(err).__name__}: {err}", "text/plain")

    def do_GET(self):
        def make():
            if not self.path.startswith("/api/"):
                return self.page()
            path = self.path.removeprefix("/api")
            if path == "/program":
                self.reply(200, json.dumps(answers[path].get() | {"page": {"building": self.server.builder.building, "failed": self.server.builder.failed}}))
            elif path in answers:
                self.reply(200, json.dumps(answers[path].get()))
            elif (asked := urlsplit(path)).path == "/pr":
                task, link = (parse_qs(asked.query).get(k, [""])[0] for k in ("task", "pr"))  # with a link it is that one of an adopted session
                self.reply(200, json.dumps(adopted_pr(task, link) if link else auto_merge.about(store.load_config(), task)))
            elif asked.path == "/decisions":  # of one session, while a question is open
                self.reply(200, json.dumps(marks(parse_qs(asked.query).get("session", [""])[0])))
            elif asked.path == "/would-be":  # a group of these
                self.reply(200, json.dumps(would_be(parse_qs(asked.query).get("task", []))))
            elif asked.path == "/brake":  # with the lines of the last hour only where they are drawn
                self.reply(200, json.dumps(climbs.answer(parse_qs(asked.query).get("lines") == ["1"])))
            elif asked.path == "/stats":
                self.reply(200, json.dumps(peaks.answer()))
            elif asked.path == "/check":
                self.reply(200, json.dumps(check(parse_qs(asked.query).get("task", [""])[0])))
            elif asked.path == "/live":
                self.reply(*self.of_session(lambda: session.live(parse_qs(asked.query).get("session", [""])[0])))
            elif asked.path == "/used":  # with `brief` only what the live panel shows
                id, brief = (parse_qs(asked.query).get(k, [""])[0] for k in ("session", "brief"))
                self.reply(*self.of_session(lambda: used.used(id, brief == "1")))
            elif asked.path in ("/session", "/step"):
                id, agent, after, n, whole = (parse_qs(asked.query).get(k, [""])[0] for k in ("id", "agent", "after", "n", "all"))
                # The words of these differ from "Not found", which the server from before an update says.
                self.reply(*self.of_session(lambda: session.whole(id, agent, counted(after)) if asked.path == "/session" else session.step(id, agent, counted(n, -1), whole == "1"),
                                            "No worker has this session or subagent"))
            elif asked.path in ("/mockups", "/mockup"):
                task, number, blob = (parse_qs(asked.query).get(k, [""])[0] for k in ("task", "pr", "blob"))
                if asked.path == "/mockups":
                    return self.reply(200, json.dumps(mockups.of(store.load_config(), task, number)))
                text = mockups.read(store.load_config(), task, number, blob)
                if text is None:
                    self.reply(404, "This mockup can\u2019t be read now. Go back to the task and open it again.", "text/plain")
                else:
                    # The page shows it in a frame, which the headers of every other reply forbid.
                    self.reply(200, text, "text/html", Content_Security_Policy=f"{mockups.SANDBOX}; frame-ancestors 'self'",
                               X_Frame_Options="SAMEORIGIN")
            else:
                self.reply(404, "Not found", "text/plain")
        self.answer(make)

    def page(self):
        """The page itself, which finds out what its address asks for, and the files it loads."""
        path = urlsplit(self.path).path
        if path.startswith("/assets/") or path == "/icon.svg":
            file = building.served("icon.svg") if path == "/icon.svg" else building.asset(path.removeprefix("/assets/"))
            if file and file.suffix in KINDS:
                return self.reply(200, file.read_bytes(), KINDS[file.suffix])
            return self.reply(404, "Not found", "text/plain")
        version = self.server.changes.version()  # before it is read: a build may end in between, and this is not that one yet
        file = building.served("index.html")
        self.reply(200, file.read_bytes() if file else no_page(self.server.builder.failed), "text/html", X_Version=version)

    def of_session(self, find, none="Not found"):
        """What a worker does or did, for the page alone. An error says nothing more: it could hold a part of what was read."""
        if self.headers.get("Sec-Fetch-Site") != "same-origin":  # another program's page on localhost counts as another website
            return 403, "Not allowed", "text/plain"
        try:
            found = find()
        except Exception as err:
            self.log_error("can't read a session: %s", type(err).__name__)
            return 500, "This session can\u2019t be read now", "text/plain"
        return (200, json.dumps(found)) if found else (404, none, "text/plain")

    def do_POST(self):
        def make():
            path = self.path.removeprefix("/api")
            if path == self.path or path not in ACTIONS or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, "Not found", "text/plain")
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not self.headers.get("Origin"):  # a browser always sends it, a worker's `curl` doesn't
                return self.reply(403, "Only the page can do this", "text/plain")
            problem = ACTIONS[path](sent)
            self.reply(409 if problem else 200, problem or sent.get("answer", "Done"), "text/plain")
        self.answer(make)

    def log_request(self, *args):
        pass


PORT_OPEN = "AUTOPILOT_PAGE_SOCKET"  # the open port, for the program that takes over from this one
PATIENCE = 60  # seconds that requests get to finish before the page starts again


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # the page asks for many things at once, and those that arrive while it starts again wait here

    def __init__(self, port):
        self.changes, self.builder, self.busy, self.idle = restart.Changes(), building.Builder(), 0, threading.Condition()
        handed = os.environ.pop(PORT_OPEN, None)
        super().__init__(("127.0.0.1", port), Page, bind_and_activate=not handed)
        if handed:
            self.socket.close()
            self.socket = socket.socket(fileno=int(handed))
            self.socket.set_inheritable(False)
            self.server_port = port

    @contextmanager
    def answering(self):
        with self.idle:
            self.busy += 1
        try:
            yield
        finally:
            with self.idle:
                self.busy -= 1
                self.idle.notify_all()

    def finish(self):
        """Waits for the requests that are being answered, such as a merge. One that hangs is given up."""
        time.sleep(0.2)  # one that was accepted just now may not have begun
        with self.idle:
            if not self.idle.wait_for(lambda: not self.busy, PATIENCE):
                print(f"Gave up on {self.busy} unfinished after {PATIENCE} seconds.", flush=True)

    def stop_on_change(self):
        """Stops taking requests once the program's files have changed and settled."""
        while not self.changes.ready():
            time.sleep(1)
        self.shutdown()


def serve(port):
    server = Server(port)
    print(f"Autopilot is at http://localhost:{port}", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit())  # as `off` ends it, so that what is below still runs
    server.builder.start()
    threading.Thread(target=worked.keep, daemon=True).start()
    try:
        bell.begin()
    except Exception as err:  # such as a ledger that can't be read. The page still has to start, and the bell tries it again
        print(f"can't tell what was seen at the bell: {err!r}", file=sys.stderr, flush=True)
    try:
        while True:
            threading.Thread(target=server.stop_on_change, daemon=True).start()
            server.serve_forever()
            server.finish()
            if server.changes.ready():  # else they were changed again meanwhile, and may be half-finished
                break
    finally:
        server.builder.stop()  # npm and vite would go on, and the program that starts next builds too
    print("The files changed, so the page is starting again.", flush=True)
    # In the same terminal, and with the port still open, so that nobody is turned away meanwhile.
    server.socket.set_inheritable(True)
    os.environ[PORT_OPEN] = str(server.fileno())
    os.execv(sys.executable, [sys.executable, str(store.ROOT / "autopilot.py"), *sys.argv[1:]])
