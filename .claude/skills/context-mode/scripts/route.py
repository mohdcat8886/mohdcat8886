#!/usr/bin/env python3
"""PreToolUse hook for context-mode.

Stops tool calls that would dump large output into the context window and
tells Claude which ctx.py call to make instead. It never blocks on its own
errors: any exception results in "allow" (exit 0, no output).

Routed:
  - Read of a whole file (no offset/limit) larger than OUTPUT_CAP
  - Bash `cat`/`less`/`more` of one file larger than OUTPUT_CAP,
    or `tail`/`head` asking for more than BIG_LINES lines
  - Bash commands known for very long output (test runners, builds,
    `git log` with no limit, `find /`, container logs), unless they are already
    piped into head/tail/grep/wc or run through ctx.py

Skip the hook for one Bash call by adding the comment `# ctx:skip`, or for
the whole session by setting CTX_ROUTE=off.
"""
import json
import os
import re
import shlex
import sys

OUTPUT_CAP = 16384
BIG_LINES = 400
CTX = "python3 .claude/skills/context-mode/scripts/ctx.py"

NOISY = [
    r"\b(npm|pnpm|yarn|bun)\s+(run\s+)?(test|build|lint)\b",
    r"\bnpx\s+(jest|vitest|playwright|eslint|tsc)\b",
    r"\b(pytest|tox|nox)\b", r"\bpython3?\s+-m\s+(pytest|unittest)\b",
    r"\bcargo\s+(build|test|clippy)\b", r"\bgo\s+(test|build|vet)\b",
    r"\b(mvn|gradle|\./gradlew)\b", r"\bmake\b(?!\s+-n)",
    r"\bgit\s+log\b(?!.*(-n\s*\d|-\d+|--max-count|--oneline\s+-\d))",
    r"\bfind\s+/(\s|$)", r"\b(docker|kubectl)\s+logs\b",
    r"\bjournalctl\b(?!.*-n\s*\d)",
]
LIMITERS = re.compile(r"\|\s*(head|tail|grep|rg|wc|less|jq\s+-r?\s*['\"]?\.\w)|>\s*\S")


def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "[context-mode] " + reason +
        " (To run it unchanged anyway, add `# ctx:skip` to a Bash call, or"
        " use Read with offset/limit.)"}}))
    sys.exit(0)


def size(path, cwd):
    p = path if os.path.isabs(path) else os.path.join(cwd, path)
    try:
        return os.path.getsize(p) if os.path.isfile(p) else 0
    except OSError:
        return 0


def check_read(inp, cwd):
    path = inp.get("file_path", "")
    if inp.get("offset") or inp.get("limit") or inp.get("pages"):
        return
    if re.search(r"\.(png|jpe?g|gif|webp|pdf|ipynb)$", path, re.I):
        return
    n = size(path, cwd)
    if n > OUTPUT_CAP:
        deny(f"{path} is {n:,} B, over {OUTPUT_CAP:,} B. Run "
             f"`{CTX} index {shlex.quote(path)} -q \"<what you need>\"` "
             "to search it, or Read only a line range with offset/limit.")


def check_bash(cmd, cwd):
    if "ctx.py" in cmd or "ctx:skip" in cmd:
        return
    # single-file dumps
    m = re.fullmatch(r"\s*(cat|less|more)\s+([^\s|;&<>]+)\s*", cmd)
    if m and size(m.group(2), cwd) > OUTPUT_CAP:
        f = m.group(2)
        deny(f"`{m.group(1)} {f}` would print {size(f, cwd):,} B. Run "
             f"`{CTX} index {shlex.quote(f)} -q \"<what you need>\"` instead.")
    m = re.fullmatch(r"\s*(tail|head)\s+(?:-n\s*)?-?(\d+)\s+([^\s|;&<>]+)\s*", cmd)
    if m and int(m.group(2)) > BIG_LINES:
        deny(f"`{cmd.strip()}` asks for {m.group(2)} lines. Run "
             f"`{CTX} exec {shlex.quote(cmd.strip())} -q \"<what you need>\"` instead.")
    if LIMITERS.search(cmd):
        return
    for pat in NOISY:
        if re.search(pat, cmd):
            deny("this command usually prints a lot. Run "
                 f"`{CTX} exec {shlex.quote(cmd.strip())} -q \"FAIL\" -q \"error\"` "
                 "(change the -q terms to what you need). You still get the "
                 "exit code and the first and last lines.")


def main():
    if os.environ.get("CTX_ROUTE", "").lower() in ("off", "0", "false"):
        return
    data = json.load(sys.stdin)
    tool = data.get("tool_name")
    inp = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    if tool == "Read":
        check_read(inp, cwd)
    elif tool == "Bash":
        check_bash(inp.get("command", ""), cwd)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        pass
    sys.exit(0)
