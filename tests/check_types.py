#!/usr/bin/env python3
"""Checks the types of the page's files, and that page/src/api/server.ts still describes what the server answers:

  python3 tests/check_types.py

It uses the TypeScript of the page's own packages, and builds the page first, which installs them.
The answers are those on the made-up tasks of shots.py. So a field that none of these tasks has isn't compared.
"""
import json
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from base import ROOT
from shots import Adopted, Demo, Merged, Stacked, build

TSC = ROOT / "page/node_modules/.bin/tsc"
ANSWERS = {"/queue": "Queue", "/queue-saved": "Queue", "/nights": "Night[]", "/program": "Program", "/usage": "Usage", "/settings": "Setting[]",
           "/decisions": "Marks", "/ideas": "Ideas", "/bell": "Bell", "/sessions": "Sessions", "/brake": "Brake", "/brake?lines=1": "Brake", "/stats": "Stats"}


def asked_for(nights):
    """What the page asks for one session or PR at a time: {path: its type}."""
    ran = [t for night in nights for t in night["tasks"]]
    return {f"/live?session={t['session']}": "Live" for t in ran} | {f"/session?id={t['session']}": "WholeSession" for t in ran} | {
        f"/used?session={t['session']}": "Used" for t in ran} | {f"/used?session={t['session']}&brief=1": "UsedBrief" for t in ran} | {
        f"/step?id={t['session']}&n=1": "StepHeld" for t in ran if t["task"] == "one-dark"} | {f"/pr?task={quote(t['task'])}": "Pr" for t in ran if t["pr"]}


def answers(demo):
    """[(path, its type, what the server said)] on these made-up tasks."""
    try:
        demo.setUp()
        url = demo.serve().rstrip("/")

        def read(path):
            # Only the page itself may ask for a session.
            with urllib.request.urlopen(urllib.request.Request(f"{url}/api{path}", headers={"Sec-Fetch-Site": "same-origin"}), timeout=60) as r:
                return json.load(r)
        found = {path: (kind, read(path)) for path, kind in ANSWERS.items()}
        while found["/stats"][1]["reading"]:  # a thread reads, and the first answer doesn't wait for it
            time.sleep(.2)
            found["/stats"] = "Stats", read("/stats")
        asked = asked_for(found["/nights"][1]) | {f"/pr?task={quote(t['id'])}&pr={quote(p['pr'])}": "Pr" for t in found["/queue"][1]["adopted"] for p in t["prs"]}
        found |= {path: (kind, read(path)) for path, kind in asked.items()}
        return [(path, kind, said) for path, (kind, said) in found.items()]
    finally:
        demo.doCleanups()


class Braked(Demo):
    """With a session that the brake stopped."""
    brake = "stopped"


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))  # so that it cleans up
    build()
    with ThreadPoolExecutor() as both:
        found = [a for of_one in both.map(answers, (Braked(), Merged(), Stacked(), Adopted())) for a in of_one]
    with tempfile.TemporaryDirectory() as folder:
        # Written out as values: then TypeScript also refuses a field that the type doesn't have.
        names = ", ".join(sorted({kind.removesuffix("[]") for _, kind, _ in found}))
        lines = [f"import type {{{names}}} from {json.dumps(str(ROOT / 'page/src/api/server'))}"]
        lines += [f"// {path}\nexport const answer{n}: {kind} = {json.dumps(said, indent=1)}" for n, (path, kind, said) in enumerate(found)]
        (Path(folder) / "answers.ts").write_text("\n".join(lines) + "\n")
        (Path(folder) / "tsconfig.json").write_text(json.dumps({"extends": str(ROOT / "page/tsconfig.json"), "include": [str(ROOT / "page/src"), "answers.ts"], "compilerOptions": {"types": []}}))
        done = subprocess.run([TSC, "--project", folder, "--pretty", "false"], cwd=ROOT, capture_output=True, text=True)
        said = (done.stdout + done.stderr).strip()
        for line in said.splitlines():
            print(line)
            if "answers.ts(" in line:  # which answer, and the line of it
                at, text = int(line.split("answers.ts(")[1].split(",")[0]), (Path(folder) / "answers.ts").read_text().splitlines()
                print(f"  in {next(x for x in reversed(text[:at]) if x.startswith('// '))[3:]}: {text[at - 1].strip()[:200]}")
    if done.returncode:
        sys.exit(done.returncode)
    print(f"The types are right, also those of {len(found)} answers.")


if __name__ == "__main__":
    main()
