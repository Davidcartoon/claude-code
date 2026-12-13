#!/usr/bin/env python3
"""ADHD answer format hook for Claude Code (Stop event only).

Request, verbatim:
  "Claude Code hook. Every Claude reply must start with a bold first line,
   then short "- " bullets only. No extra content the user did not ask for."

Check: line 1 is **...**, every other non-empty line starts with "- ".
If not, returns decision "block" so Claude rewrites the reply.
stop_hook_active (hooks docs) stops a second block, to avoid a loop.
Hooks docs: https://code.claude.com/docs/en/hooks
"""
import json
import re
import sys

BOLD_LINE = re.compile(r"^\*\*[^*].*\*\*$")
BULLET = re.compile(r"^- \S")


def check(text):
    """Return a list of failed checks. Empty list = format OK."""
    lines = text.strip().splitlines()
    if not lines:
        return []
    problems = []
    if not BOLD_LINE.match(lines[0].strip()):
        problems.append("Line 1 must be one bold line: **...**")
    for n, raw in enumerate(lines[1:], start=2):
        line = raw.strip()
        if line and not BULLET.match(line):
            problems.append(f"Line {n} must start with \"- \".")
    return problems


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("hook_event_name") != "Stop":
        return 0
    # Hooks docs: stop_hook_active is true when Claude is already continuing
    # because of a stop hook. Allow the stop then, to avoid a loop.
    if data.get("stop_hook_active"):
        return 0
    problems = check(data.get("last_assistant_message") or "")
    if problems:
        print(json.dumps({"decision": "block",
                          "reason": "Rewrite the whole answer. Failed:\n- " + "\n- ".join(problems)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
