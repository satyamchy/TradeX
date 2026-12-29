# Troubleshooting

- Missing gh or access denied — install GitHub CLI, reopen the terminal, check gh auth status and gh repo view privately. Verify Issues and repository permissions.
- Missing labels — run TradeX labels on the default branch. Existing labels retain their metadata.
- Duplicate preview — inspect the suggested issues, including closed ones. Reuse an open issue or have a maintainer assess a recurrence. After an uncertain write, list issues before retrying.
- Missing Cursor roles — open the repository root, check installed client support and use the manual fallback in [the contract](../agent-framework/CONTRACT.md).
- Missing yaml — install PyYAML into the interpreter running validate.py. Check tests/reports for regression failures.
- Missing summary — inspect Actions permissions, default branch and scheduled runs. Manual status dispatch uses one day.
