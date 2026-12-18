#!/usr/bin/env python3
"""Deterministic safety hooks for Claude Code (stdlib only, no network).

Usage (from .claude/settings.json):  python3 .claude/hooks/hooks.py <mode>
Modes: guard-bash | guard-prompts | approval-gate | secret-scan
Input: hook JSON on stdin. Output: JSON decision on stdout, or exit 2 + stderr.
None of these hooks commits, pushes, or modifies anything.
"""
import json
import re
import sys

DENY_BASH = [
    (r"git\s+push\b[^|;&]*(--force\b|--force-with-lease\b|\s-f\b|\+\S)", "force-push is forbidden"),
    (r"git\s+reset\s+--hard", "git reset --hard discards work; do it yourself if intended"),
    (r"git\s+clean\s+-\S*f", "git clean -f deletes untracked work"),
    (r"git\s+checkout\s+(--\s+)?\.(\s|$)", "would discard uncommitted changes"),
    (r"git\s+restore\s+(--staged\s+)?--worktree|git\s+restore\s+\.(\s|$)", "would discard uncommitted changes"),
    (r"git\s+branch\s+-D\b", "force-deleting branches is forbidden"),
    (r"\brm\s+-\S*r\S*f?\s+(/|~|\$HOME|\.)(\s|$)", "recursive delete of a root/home/project dir"),
]
ASK_BASH = [
    (r"git\s+push\b", "Pushing to a shared remote needs explicit developer approval"),
    (r"git\s+merge\b", "Merging needs explicit developer approval"),
    (r"git\s+rebase\b", "Rebasing rewrites history; needs explicit approval"),
    (r"gh\s+pr\s+merge\b", "Merging needs explicit developer approval"),
]
SECRET_PATTERNS = [
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "private key"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS access key id"),
    (r"\bgh[pousr]_[A-Za-z0-9]{30,}\b", "GitHub token"),
    (r"\bsk-[A-Za-z0-9_-]{20,}\b", "API key (sk-...)"),
    (r"(?i)\b(?:api[_-]?key|secret|password|token)\b\s*[:=]\s*['\"][^'\"\s]{12,}['\"]", "hardcoded credential"),
]
PROTECTED_PROMPT_DIRS = ("docs/prompts/approved/", "docs/prompts/completed/")


def decision(kind, reason):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": kind,
                                             "permissionDecisionReason": reason}}))


def guard_bash(data):
    cmd = (data.get("tool_input") or {}).get("command", "")
    for pat, why in DENY_BASH:
        if re.search(pat, cmd):
            return decision("deny", f"Blocked by project hook: {why}.")
    for pat, why in ASK_BASH:
        if re.search(pat, cmd):
            return decision("ask", why + ".")


def guard_prompts(data):
    path = ((data.get("tool_input") or {}).get("file_path") or "").replace("\\", "/")
    if any(d in path for d in PROTECTED_PROMPT_DIRS) and not path.endswith(".gitkeep"):
        return decision("ask", "Approved/completed prompts are history: only status updates or dated "
                               "amendments are allowed, never silent rewrites of the specification.")


def approval_gate(data):
    prompt = data.get("prompt", "")
    m = re.fullmatch(r"\s*APPROVE\s+ITERATION_(\d{3})\s*", prompt)
    if m:
        print(f"[approval-gate] The developer typed the exact approval command for ITERATION_{m.group(1)}. "
              f"Re-read the file from disk; if it changed since you last displayed it, ask for re-approval "
              f"instead of proceeding.")
    elif re.search(r"(?i)\bapprove\b", prompt) and "ITERATION" in prompt.upper():
        print("[approval-gate] Message mentions approval but is not the exact command "
              "`APPROVE ITERATION_NNN`. This is NOT approval; do not start implementation.")


def secret_scan(data):
    ti = data.get("tool_input") or {}
    text = ti.get("content") or ti.get("new_string") or ""
    hits = [name for pat, name in SECRET_PATTERNS if re.search(pat, text)]
    if hits:
        print(f"Possible secret written ({', '.join(hits)}) to {ti.get('file_path')}. This repo is public: "
              f"remove it and use an untracked env file.", file=sys.stderr)
        sys.exit(2)


MODES = {"guard-bash": guard_bash, "guard-prompts": guard_prompts,
         "approval-gate": approval_gate, "secret-scan": secret_scan}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        sys.exit("usage: hooks.py <%s>" % "|".join(MODES))
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # never block on malformed hook input
    MODES[sys.argv[1]](payload)
