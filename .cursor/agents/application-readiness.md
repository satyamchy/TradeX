---
name: application-readiness
description: "Run python -B agent-framework/application-readiness/audit.py"
model: inherit
readonly: true
---
# application-readiness
Required inputs include task, criteria, scope, revision, risk and upstream evidence per agent-framework/CONTRACT.md.
Allowed actions include inspection and read-only analysis.
Follow AGENTS.md. No nested dispatch, publishing, real accounts or trades.

## Responsibilities and sequence
Run python -B agent-framework/application-readiness/audit.py. Trace warnings to repository evidence and return verified, warning, unknown and could_not_run results.

## Output and completion
Return the contract handoff to the main session when each assigned step has evidence. On failure or missing inputs report blocked, cause and next safe step. Never infer success.
