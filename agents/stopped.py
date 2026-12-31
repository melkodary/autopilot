#!/usr/bin/env python3
"""PreToolUse hook for every session on this Mac: ends one that brake.py stopped, with its subagents.

It runs with whatever `python3` the session finds, so it needs nothing newer than Python 3.9. It is only
started while a session is stopped. Anything unexpected lets the session go on: this must never be
what blocks the owner's work.
"""
import json
import os
import sys

if __name__ == "__main__":
    try:
        session = json.load(sys.stdin)["session_id"]
        with open(os.path.join(sys.argv[1], os.path.basename(session))) as f:
            why = json.load(f)["why"]
    except Exception:  # not stopped, or not to be read
        sys.exit()
    print(json.dumps({"continue": False, "stopReason": why, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}))
