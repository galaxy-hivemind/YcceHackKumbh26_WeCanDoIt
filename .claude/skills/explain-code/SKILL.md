---
name: explain-code
description: Explain code or an algorithm in student-friendly language for judge preparation, and update docs/learning/CODEBASE_GUIDE.md. Verifies every claim against the real source.
argument-hint: <file, function, module or feature>
allowed-tools: Read, Grep, Glob, Edit, Write
---

# /explain-code

Target: `$ARGUMENTS`. Read the actual source and its tests first; if the code does not exist, say so and stop (never document planned code as implemented).

Explain for a Computer Engineering student: purpose and why it exists; inputs/outputs; key functions and classes with `path:line`; dependencies and interactions; how data flows; for algorithms the concept, why chosen, maths, assumptions, limitations, complexity; a small worked example; a diagram (mermaid) where it helps; and **Judge preparation**: problem solved, approach, alternatives, limitations, tests that prove it, likely questions with accurate answers.

When asked for a feature's guide entry, write it into `docs/learning/CODEBASE_GUIDE.md` (central index; split to a separate file only when a module is complex). Do not paste whole source files. Check every statement against the code; flag anything you could not verify.
