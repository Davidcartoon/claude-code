#!/usr/bin/env python3
"""ADHD answer format hook for Claude Code.

One script, two events (per https://code.claude.com/docs/en/hooks):
  UserPromptSubmit: injects the format rule as additionalContext.
  Stop: checks last_assistant_message. If the format is wrong, returns
        decision "block" with a reason, so Claude rewrites the answer.

Format (W3C COGA "Making Content Usable"):
  1. First line: one bold answer, **like this**.
  2. Then only short bullet points ("- ").
  3. No extra explanations, no paragraphs.
"""
import json
import os
import re
import sys
import tempfile

MAX_BULLETS = 7          # COGA: Avoid Too Much Content
MAX_WORDS_PER_LINE = 25  # COGA: Keep Text Succinct
MAX_BLOCKS_PER_TURN = 2  # then let Claude stop (avoid loops)

# Wording follows Anthropic's prompting guide
# (platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices):
# explain why, say what to do (not what not to do), XML tags, 3 examples in <example> tags.
# Density rules and example answers come from the user's ultracave skill.
RULE = (
    "<answer_format>\n"
    "<why>The user has ADHD and does not read long answers. "
    "The user asked for answers that are to the point and dense.</why>\n"
    "<rules>\n"
    "1. First line: the answer, in bold, one line: **answer**\n"
    "2. Then short bullet points only, each line starts with \"- \".\n"
    f"3. At most {MAX_BULLETS} bullets, at most {MAX_WORDS_PER_LINE} words each.\n"
    "4. Write only what the user asked for. Put every line in a bullet.\n"
    "5. Put code only inside ``` fenced blocks after a bullet.\n"
    "6. Write fragments: drop articles, copulas, connectives when order stays clear.\n"
    "7. Use one word when one word is enough.\n"
    "8. Say each fact once. End after the last fact.\n"
    "9. Always keep: code, commands, paths, numbers, not/never/no/only/except, the user's language.\n"
    "</rules>\n"
    "<examples>\n"
    "<example>Q: Will that work?\nA:\n**Yes.**\n- Null check first.</example>\n"
    "<example>Q: Why does the component re-render?\nA:\n**Inline object prop, new ref each render.**\n- Fix: `useMemo`.</example>\n"
    "<example>Q: Why use a DB pool?\nA:\n**Pool reuses open DB connections.**\n- No per-request handshake.</example>\n"
    "</examples>\n"
    "</answer_format>"
)

BOLD_LINE = re.compile(r"^\*\*[^*].*\*\*$")
BULLET = re.compile(r"^\s*- \S")


def check(text):
    """Return a list of problems. Empty list = format OK."""
    problems = []
    lines = text.strip().splitlines()
    if not lines:
        return problems
    first = lines[0].strip()
    if not BOLD_LINE.match(first):
        problems.append("First line is not one bold answer (**...**).")
    elif len(first.split()) > MAX_WORDS_PER_LINE:
        problems.append(f"First line is longer than {MAX_WORDS_PER_LINE} words.")

    bullets = 0
    in_code = False
    for n, raw in enumerate(lines[1:], start=2):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line.strip():
            continue
        if not BULLET.match(line):
            problems.append(f"Line {n} is not a bullet: {line.strip()[:60]!r}")
            continue
        bullets += 1
        if len(line.split()) - 1 > MAX_WORDS_PER_LINE:
            problems.append(f"Line {n} is longer than {MAX_WORDS_PER_LINE} words.")
    if in_code:
        problems.append("Code block is not closed.")
    if bullets > MAX_BULLETS:
        problems.append(f"{bullets} bullets. Maximum is {MAX_BULLETS}.")
    return problems


def counter_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "nosession")
    return os.path.join(tempfile.gettempdir(), f"claude-adhd-format-{safe}.count")


def read_count(path):
    try:
        with open(path) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def write_count(path, value):
    try:
        if value <= 0:
            if os.path.exists(path):
                os.remove(path)
        else:
            with open(path, "w") as f:
                f.write(str(value))
    except OSError:
        pass


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0  # bad input: do not interfere
    event = data.get("hook_event_name")

    if event == "UserPromptSubmit":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": RULE}}))
        return 0

    if event != "Stop":
        return 0

    path = counter_path(data.get("session_id"))
    count = read_count(path) if data.get("stop_hook_active") else 0
    problems = check(data.get("last_assistant_message") or "")

    if not problems or count >= MAX_BLOCKS_PER_TURN:
        write_count(path, 0)
        return 0

    write_count(path, count + 1)
    reason = ("Your answer breaks the required format. Rewrite the WHOLE answer.\n"
              "Problems:\n- " + "\n- ".join(problems) + "\n\n" + RULE)
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
