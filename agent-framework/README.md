# TradeX engineering tools

Use Python 3.11 from the repository root. Only validate.py needs PyYAML. Online commands use authenticated GitHub CLI. See [setup](TRADEX-ROLLOUT.md), [handoffs](CONTRACT.md), [operator guide](../docs/AI-AGENT-GUIDE.md) and [audit limits](application-readiness/README.md).

- contract_runner.py checks completion JSON and report.py renders a local review summary.
- github_ops.py handles previews, publishing, listing, additive labels, CI failure handling and rolling status. labels.json is the allowed vocabulary.
- validate.py checks structure and links. tests/test_tools.py uses fixtures and mocked writes.
- examples/bug.json and issues.json simulate a duplicate. task.json and sample-report.md illustrate invented test data only.

Keep working drafts in ignored reports/ at repository root. Never save confidential input there.
