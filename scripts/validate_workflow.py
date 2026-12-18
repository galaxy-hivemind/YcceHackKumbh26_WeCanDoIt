#!/usr/bin/env python3
"""Validate the development-workflow files (stdlib only). Exit 1 on any failure.

Checks: agent/skill front matter, read-only auditor, settings.json shape, required docs,
prompt-file front matter and state machine, and hook behaviour (via subprocess).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / ".claude/hooks/hooks.py"
STATES = ["DRAFT", "REVIEW", "REVISED", "APPROVED", "IMPLEMENTING", "VERIFYING", "COMPLETED"]
failures = []


def check(ok, msg):
    print(("PASS  " if ok else "FAIL  ") + msg)
    if not ok:
        failures.append(msg)


def front_matter(path):
    m = re.match(r"---\n(.*?)\n---\n", path.read_text(), re.S)
    if not m:
        return None
    return dict(l.split(":", 1) for l in m.group(1).splitlines() if ":" in l and not l.startswith(" "))


def hook(mode, payload):
    r = subprocess.run([sys.executable, str(HOOK), mode], input=json.dumps(payload), capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


for name in ["architect", "prompt-engineer", "qa-engineer", "security-auditor", "implementation-agent"]:
    p = ROOT / f".claude/agents/{name}.md"
    fm = front_matter(p) if p.exists() else None
    check(
        bool(fm) and fm.get("name", "").strip() == name and "description" in fm, f"agent {name} has valid front matter"
    )

aud = front_matter(ROOT / ".claude/agents/security-auditor.md") or {}
tools = {t.strip() for t in aud.get("tools", "").split(",")}
check(tools and tools <= {"Read", "Grep", "Glob"}, f"security-auditor is read-only (tools={sorted(tools)})")
pe = front_matter(ROOT / ".claude/agents/prompt-engineer.md") or {}
check(
    {t.strip() for t in pe.get("tools", "").split(",")} <= {"Read", "Grep", "Glob"}, "prompt-engineer cannot edit files"
)

for name in ["feature", "verify-feature", "audit-project", "fix-findings", "update-status", "handoff", "explain-code"]:
    p = ROOT / f".claude/skills/{name}/SKILL.md"
    fm = front_matter(p) if p.exists() else None
    check(
        bool(fm) and fm.get("name", "").strip() == name and "description" in fm, f"skill {name} has valid front matter"
    )

try:
    s = json.loads((ROOT / ".claude/settings.json").read_text())
    check(
        set(s["hooks"]) <= {"UserPromptSubmit", "PreToolUse", "PostToolUse"}, "settings.json parses; hook events known"
    )
except Exception as e:  # noqa: BLE001
    check(False, f"settings.json invalid: {e}")

for doc in [
    "CLAUDE.md",
    "docs/architecture/ARCHITECTURE.md",
    "docs/architecture/TECH_STACK_DECISIONS.md",
    "docs/development/Project_Status.md",
    "docs/development/ROADMAP.md",
    "docs/development/FEATURE_BACKLOG.md",
    "docs/development/DECISIONS.md",
    "docs/development/INITIAL_REPOSITORY_AUDIT.md",
    "docs/learning/CODEBASE_GUIDE.md",
    "docs/quality/TEST_STRATEGY.md",
    "docs/quality/TEST_REPORT.md",
    "docs/quality/SECURITY_AUDIT.md",
    "docs/quality/THREAT_MODEL.md",
    "docs/quality/BUG_TRACKER.md",
    "docs/quality/ENGINEERING_VALIDATION.md",
    "docs/collaboration/TEAM_WORKFLOW.md",
    "docs/collaboration/HANDOFF.md",
    "docs/collaboration/OWNERSHIP.md",
    "docs/collaboration/GIT_WORKFLOW.md",
]:
    check((ROOT / doc).is_file(), f"exists: {doc}")

# Prompt files: front matter, status valid, and located in the directory matching the status.
expected_dir = {
    "DRAFT": "drafts",
    "REVIEW": "drafts",
    "REVISED": "drafts",
    "APPROVED": "approved",
    "IMPLEMENTING": "approved",
    "VERIFYING": "approved",
    "COMPLETED": "completed",
}
for p in sorted((ROOT / "docs/prompts").glob("*/ITERATION_*.md")):
    fm = front_matter(p) or {}
    st = fm.get("status", "").strip()
    check(
        st in STATES and expected_dir.get(st) == p.parent.name, f"{p.name}: status {st!r} matches dir {p.parent.name}"
    )

# Hook behaviour
rc, out, _ = hook("guard-bash", {"tool_input": {"command": "git push --force origin main"}})
check('"deny"' in out, "hook denies force-push")
rc, out, _ = hook("guard-bash", {"tool_input": {"command": "git push origin feat/x"}})
check('"ask"' in out, "hook asks before normal push")
rc, out, _ = hook("guard-bash", {"tool_input": {"command": "git reset --hard HEAD~1"}})
check('"deny"' in out, "hook denies reset --hard")
rc, out, _ = hook("guard-bash", {"tool_input": {"command": "git status && ls"}})
check(out == "", "hook allows harmless commands silently")
rc, out, _ = hook("guard-prompts", {"tool_input": {"file_path": "/x/docs/prompts/approved/ITERATION_001_a.md"}})
check('"ask"' in out, "hook asks before editing approved prompts")
rc, out, _ = hook("guard-prompts", {"tool_input": {"file_path": "/x/docs/prompts/drafts/ITERATION_001_a.md"}})
check(out == "", "hook allows editing drafts")
rc, out, _ = hook("approval-gate", {"prompt": "APPROVE ITERATION_001"})
check("typed the exact approval" in out, "exact approval command recognised")
rc, out, _ = hook("approval-gate", {"prompt": "looks good, I approve iteration 1"})
check("typed the exact approval" not in out, "casual approval is never treated as approval")
rc, out, _ = hook("approval-gate", {"prompt": "please draft a plan for the localization feature"})
check(out == "", "unrelated prompt produces no approval output")
rc, out, _ = hook("approval-gate", {"prompt": "I approve ITERATION_001 please go"})
check("NOT approval" in out, "near-miss approval is flagged as not approval")
fake = 'api_key = "' + "A1b2C3d4E5f6G7h8" + '"'
rc, out, err = hook("secret-scan", {"tool_input": {"file_path": "a.py", "content": fake}})
check(rc == 2 and "secret" in err, "secret-scan blocks hardcoded credential")
rc, out, err = hook("secret-scan", {"tool_input": {"file_path": "a.py", "content": "x = 1"}})
check(rc == 0, "secret-scan passes clean content")

print(f"\n{len(failures)} failure(s)")
sys.exit(1 if failures else 0)
