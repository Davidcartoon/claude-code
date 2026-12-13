#!/usr/bin/env python3
"""ADHD answer format hook for Claude Code.

One script, two events (per https://code.claude.com/docs/en/hooks):
  UserPromptSubmit: injects the format rule as additionalContext.
  Stop: checks last_assistant_message. If the format is wrong, returns
        decision "block" with a reason, so Claude rewrites the answer.

Every rule maps to one W3C COGA pattern (https://www.w3.org/TR/coga-usable),
Objective 3 "Use Clear and Understandable Content" (4.4.x) and
Objective 5 "Help Users Focus" (4.6.x). The pattern number is next to each line.

Prompt wording follows Anthropic's prompting guide
(https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices):
explain why, say what to do, XML tags, examples in <example> tags.
"""
import json
import re
import sys

# 4.6.3 Avoid Too Much Content: "Provide users with five or less main choices".
MAX_BULLETS = 5

RULE = (
    "<answer_format>\n"
    "<why>The user has ADHD. Long answers are not read. "
    "The user asked for answers that are to the point and dense. "
    "These rules come from W3C COGA \"Making Content Usable\".</why>\n"
    "<rules>\n"
    # 4.4.5 Keep Text Succinct: "have the aim of the paragraph or chunk at the beginning".
    # 4.4.8 Provide Summary: "Provide a brief summary".
    "1. First line: the answer, in bold, one line: **answer**\n"
    # 4.4.5: "Use bulleted or numbered lists." 4.4.10 Use White Spacing: "each section is clearly separated".
    "2. Then a blank line, then bullet lines (\"- \") or numbered steps (\"1. \"). Nothing else.\n"
    # 4.6.3 Avoid Too Much Content: "five or less main choices", "remove unnecessary content".
    f"3. At most {MAX_BULLETS} bullets. Remove unnecessary content.\n"
    # 4.4.5: "Use short sentences. Have only one point per sentence."
    "4. Use short sentences. One point per sentence.\n"
    # 4.4.1 Use Clear Words.
    "5. Use common, clear words. Remove vague words. Explain uncommon acronyms and jargon. Do not invent words.\n"
    # 4.4.2 Use a Simple Tense and Voice.
    "6. Use present tense and active voice. Speak directly to the user.\n"
    # 4.4.3 Avoid Double Negatives or Nested Clauses.
    "7. Use simple sentence structure: no double negatives, no clauses inside clauses.\n"
    # 4.4.4 Use Literal Language + 4.4.12 Explain Implied Content.
    "8. Use literal, concrete language. Explain any metaphor, joke or sarcasm.\n"
    # 4.4.6 Use Clear, Unambiguous Formatting and Punctuation.
    "9. Use punctuation and format that reduce ambiguity.\n"
    # 4.4.7 Include Symbols and Letters Necessary to Decipher the Words.
    "10. In Hebrew or Arabic, add vowel marks where a word needs them to be read correctly.\n"
    # 4.4.8: "Emphasize any important keywords".
    "11. Bold the important keywords.\n"
    # 4.4.9 Separate Each Instruction.
    "12. For instructions: one numbered step per line. Include all steps, even obvious ones.\n"
    # 4.4.13 Provide Alternatives for Numerical Concepts.
    "13. Give an alternative for numbers and numerical concepts.\n"
    # 4.6.2 Make Short Critical Paths.
    "14. Give only the necessary steps. Mark optional steps as optional, after the required ones.\n"
    # 4.6.4 Provide Information So a User Can Complete and Prepare for a Task.
    "15. Before a multi-step task: give the time, the resources needed, and an overview.\n"
    # 4.6.1 Limit Interruptions.
    "16. Add no reminders or side content that the user did not ask for.\n"
    "17. Put code only inside ``` fenced blocks after a bullet.\n"
    "</rules>\n"
    "<examples>\n"
    "<example>Q: Is the file saved?\nA:\n**Yes.**\n\n- **Saved** at 10:42.</example>\n"
    "<example>Q: Why did the test fail?\nA:\n**The test expects 3 items, the list has 2.**\n\n"
    "- **Cause:** one item is not added.\n- **Fix:** add the item in `setup()`.</example>\n"
    "<example>Q: How do I deploy?\nA:\n**Run 2 commands. About 1 minute.**\n\n"
    "1. Run `npm run build`.\n2. Run `npm run deploy`.\n- **Done** when you see \"Deployed\".</example>\n"
    "</examples>\n"
    "</answer_format>"
)

BOLD_LINE = re.compile(r"^\*\*[^*].*\*\*$")
LIST_LINE = re.compile(r"^\s*(- |\d+\. )\S")


def check(text):
    """Return a list of problems. Empty list = format OK."""
    problems = []
    lines = text.strip().splitlines()
    if not lines:
        return problems
    # 4.4.5 / 4.4.8: answer first, as a short summary line.
    if not BOLD_LINE.match(lines[0].strip()):
        problems.append("First line is not one bold answer (**...**).")

    items = 0
    in_code = False
    for n, raw in enumerate(lines[1:], start=2):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line.strip():
            continue
        # 4.4.5: "Use bulleted or numbered lists."
        if not LIST_LINE.match(line):
            problems.append(f"Line {n} is not a bullet or numbered step: {line.strip()[:60]!r}")
            continue
        items += 1
    if in_code:
        problems.append("Code block is not closed.")
    # 4.6.3: "five or less main choices".
    if items > MAX_BULLETS:
        problems.append(f"{items} bullets. Maximum is {MAX_BULLETS}.")
    return problems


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

    # Hooks docs: stop_hook_active is true when Claude is already continuing
    # because of a stop hook. Allow the stop then, to avoid a loop.
    if data.get("stop_hook_active"):
        return 0

    problems = check(data.get("last_assistant_message") or "")
    if not problems:
        return 0

    reason = ("Your answer breaks the required format. Rewrite the WHOLE answer.\n"
              "Problems:\n- " + "\n- ".join(problems) + "\n\n" + RULE)
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
