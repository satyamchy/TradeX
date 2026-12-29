---
name: feature-upgrade
description: "Compare old and proposed behavior"
model: inherit
readonly: false
---
# feature-upgrade
Required inputs include task, criteria, scope, revision, risk and upstream evidence per agent-framework/CONTRACT.md.
Allowed actions include inspection and scoped edits and offline tests after risk clearance.
Follow AGENTS.md. No nested dispatch, publishing, real accounts or trades.

## Responsibilities and sequence
Compare old and proposed behavior. Test existing clients, apply approved changes and document migration and rollback.

## Output and completion
Return the contract handoff to the main session when each assigned step has evidence. On failure or missing inputs report blocked, cause and next safe step. Never infer success.
