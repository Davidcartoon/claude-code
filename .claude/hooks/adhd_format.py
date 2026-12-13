#!/usr/bin/env python3
"""ADHD answer format hook for Claude Code (Stop event only).

Checks the reply (last_assistant_message). If it breaks the structure,
returns decision "block" with the failed checks, so Claude rewrites it.
Hooks docs: https://code.claude.com/docs/en/hooks

Structure (W3C COGA, https://www.w3.org/TR/coga-usable):
  1. Line 1: bold answer **...**   (4.4.5 aim at the beginning, 4.4.8 summary)
  2. Line 2: blank                 (4.4.10 white spacing)
  3. Then only "- " or "N. " lines (4.4.5 bulleted or numbered lists)
  4. At most 5 such lines          (4.6.3 "five or less main choices")
Fenced code blocks (```) are skipped by the check.
"""
import json
import re
import sys

MAX_ITEMS = 5
BOLD_LINE = re.compile(r"^\*\*[^*].*\*\*$")
LIST_LINE = re.compile(r"^(- |\d+\. )\S")


def check(text):
    """Return a list of failed checks. Empty list = structure OK."""
    lines = text.strip().splitlines()
    if not lines:
        return []
    problems = []
    if not BOLD_LINE.match(lines[0].strip()):
        problems.append("Line 1 must be one bold answer: **...**")
    if len(lines) > 1 and lines[1].strip():
        problems.append("Line 2 must be blank.")
    items = 0
    in_code = False
    for n, raw in enumerate(lines[2:], start=3):
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line:
            continue
        if not LIST_LINE.match(line):
            problems.append(f"Line {n} must start with \"- \" or \"N. \".")
            continue
        items += 1
    if items > MAX_ITEMS:
        problems.append(f"{items} list lines. Maximum is {MAX_ITEMS}.")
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
