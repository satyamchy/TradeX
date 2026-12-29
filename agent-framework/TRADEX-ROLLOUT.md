# Rollout

1. Run [offline checks](../docs/TESTING.md) and review workflow permissions and the default branch.
2. After approved integration, enable Issues and Actions, run labels once and inspect the form chooser. Verify Cursor loads project commands, rules and agents in your installed version.
3. Pilot one synthetic preview without publishing. Review a real low-risk issue with a human and confirm required checks before enforcing branch protection.
4. Inspect Actions summaries after the scheduled runs. Leave ENABLE_CI_ISSUES unset until owners agree on triage. To roll back disable the added workflows, remove that variable and revert framework changes via reviewed PR. Keep labels and regression history.
