#!/usr/bin/env python3
"""The autopilot page, on this Mac only: python3 autopilot.py page

It reads the ledger, the queue, GitHub, your Claude usage and what Claude Code
keeps of the workers' sessions. It can add, edit, reorder, run, open, retry and
remove a task, merge its PR, keep what you think of its decisions, send the changes to its session, pause the running one, switch the program that starts them, and change its settings, nothing else.

data.py works out what it shows, and actions.py is what its buttons do. This file only serves them.
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import merging
import restart
import store
from actions import ACTIONS
from data import answers, check

PARTS_OF_PAGE = {".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml"}


def parts():
    """{path: file} of what page.html loads. Nothing else in the folder is served."""
    return {f"/{f.name}": f for f in Path(__file__).parent.iterdir() if f.suffix in PARTS_OF_PAGE}


class Page(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Version", restart.stamp())
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Refuses other websites that try to reach this page through your browser."""
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (not origin or origin.removeprefix("http://") in hosts)

    def answer(self, make):
        if not self.local():
            return self.reply(403, "Not allowed", "text/plain")
        try:
            make()
        except Exception as err:
            self.log_error("%r", err)
            self.reply(500, f"{type(err).__name__}: {err}", "text/plain")

    def do_GET(self):
        def make():
            if self.path == "/":
                self.reply(200, (Path(__file__).parent / "page.html").read_bytes(), "text/html")
            elif file := parts().get(self.path):
                self.reply(200, file.read_bytes(), PARTS_OF_PAGE[file.suffix])
            elif self.path in answers:
                self.reply(200, json.dumps(answers[self.path].get()))
            elif (asked := urlsplit(self.path)).path == "/pr":
                self.reply(200, json.dumps(merging.about(store.load_config(), parse_qs(asked.query).get("task", [""])[0])))
            elif asked.path == "/check":
                self.reply(200, json.dumps(check(parse_qs(asked.query).get("task", [""])[0])))
            else:
                self.reply(404, "Not found", "text/plain")
        self.answer(make)

    def do_POST(self):
        def make():
            if self.path not in ACTIONS or self.headers.get("Content-Type") != "application/json":
                return self.reply(404, "Not found", "text/plain")
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if (self.path in ("/merge", "/decide", "/send", "/take-back") or "changes" in sent) and not self.headers.get("Origin"):  # a browser always sends it, a worker's `curl` doesn't
                return self.reply(403, "Only the page can do this", "text/plain")
            problem = ACTIONS[self.path](sent)
            self.reply(409 if problem else 200, problem or sent.get("answer", "Done"), "text/plain")
        self.answer(make)

    def log_request(self, *args):
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # the page asks for many things at once, and with the usual 5 a busy Mac refuses some


def restart_on_change(changes):
    """Starts this program again, in the same terminal, once its files have changed and settled."""
    while not changes.ready():
        time.sleep(1)
    print("The files changed, so the page is starting again.", flush=True)
    os.execv(sys.executable, [sys.executable, str(store.ROOT / "autopilot.py"), *sys.argv[1:]])


def serve(port):
    changes = restart.Changes()
    server = Server(("127.0.0.1", port), Page)
    print(f"Autopilot is at http://localhost:{port}", flush=True)
    threading.Thread(target=restart_on_change, args=(changes,), daemon=True).start()
    server.serve_forever()
