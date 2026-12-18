---
name: handoff
description: End-of-session handoff. Appends a dated entry to HANDOFF.md so the other developer's Claude can continue.
argument-hint: [Developer A | Developer B]
disable-model-invocation: true
allowed-tools: Read, Grep, Glob, Edit, Bash(git status:*), Bash(git branch:*), Bash(git log:*), Bash(git diff:*)
---

# /handoff

Gather from git and the repo (not memory): branch, `git status`, commits since last handoff, changed files, iteration statuses, tests actually run this session and their results.

Prepend an entry to `docs/collaboration/HANDOFF.md` (newest first) with: developer identifier (`$ARGUMENTS`, else ask; never invent names), date, branch, completed work, current implementation state, changed files, tests performed, pending issues, known risks, next recommended action. No credentials or personal data.

Remind the developer to commit the handoff on their branch and open/update a pull request. Do not commit or push yourself.
