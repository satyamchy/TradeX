# TradeX AI guide

## Folder aur file guide

- [REPO_MAP](../REPO_MAP.md) se app samjho. backend mein API, database aur M1-M6 hain. frontend mein dashboard hai. tests mein regression hai. .codex mein architecture, modules, API, database, trading flow aur Dhan reference hain. [AGENTS](../AGENTS.md) shared instructions deta hai.
- .github mein forms, workflows aur pull_request_template.md hain. PR template issue, implementation, AC proof, security, compatibility aur rollback cover karta hai. [GitHub guide](GITHUB-WORKFLOW.md) mein har workflow, form aur CLI setup ka detail hai.
- agent-framework mein [README](../agent-framework/README.md) scripts aur examples explain karta hai. [CONTRACT](../agent-framework/CONTRACT.md) handoff aur approval batata hai. [Rollout](../agent-framework/TRADEX-ROLLOUT.md) setup sequence hai. application-readiness/audit.py files check karta hai. Uska README result categories batata hai. .gitignore Python caches exclude karta hai.
- docs mein [ARCHITECTURE](ARCHITECTURE.md) request flow, [DECISIONS](DECISIONS.md) verified choices, [DEVELOPMENT](DEVELOPMENT.md) install, [TESTING](TESTING.md) commands, [SECURITY](SECURITY.md) data safety aur [TROUBLESHOOTING](TROUBLESHOOTING.md) common problems cover karte hain.

## Cursor ka daily use

Repo root kholo. .cursor/commands mein har slash command ka same-name Markdown file hai. /agent-readiness se prerequisites aur /application-audit se offline inventory check karo. /list-issues se backlog dekho. /create-issue general request, /create-bug defect, /create-feature new functionality, /create-upgrade existing behavior aur /issue-from-audit verified safe finding ke liye hai.

.cursor/agents mein har role ki .md file hai. Main session roles dispatch karta hai agar client support kare. orchestrator plan aur risk dekhta hai. bug-fix defect reproduce karta hai. new-feature approved behavior add karta hai. feature-upgrade compatibility check karta hai. testing baseline aur final tests chalata hai. code-review independently diff dekhta hai. reporting evidence se summary banata hai. application-readiness missing files aur runtime unknowns alag dikhata hai. Agar separate reviewer available nahi hai toh human review pending rakho.

## Example journey, sirf illustration

1. /create-bug Paper sale ke baad wallet purana amount dikhata hai. Agent Paper.tsx aur related hooks inspect kare. Preview mein mocked refresh, revised balance aur account isolation check karo. Duplicate ho toh existing issue use karo. Warna exact draft approve karo. Maan lo GitHub ne #42 diya.
2. /agent-task #42 ya /fix-issue #42 chalao. Agent issue fetch karke scope aur AC likhe. AC-1 mein mocked wallet amount 100 se 120 hone par ek refresh mein 120 dikhe. AC-2 mein second user ka cache unchanged rahe. Money logic touch karne se pehle human approval lo.
3. Synthetic fixture se baseline lo. Agar stale query prove ho tab scoped refresh fix karo. /run-tests se frontend suite aur build verify karo. Backend change par backend regression bhi chalao. /review-code ke findings resolve karke retest aur independent re-review lo.
4. reports/task.json mein actual evidence rakho. /generate-report reports/task.json se summary aur /update-docs se relevant notes taiyar karo. /create-pr local body banata hai. Closes #42 aur rollback steps verify karo. Push aur draft PR publication alag se approve karo.
5. Maintainer CI aur review pass hone par PR ready kare, required approvals le aur GitHub se manually merge kare. Default branch mein issue closure verify karo. Deployment alag decision hai.

## Customize

.cursor/rules mein architecture.mdc ownership, authentication.mdc access, trading.mdc money safety aur governance.mdc Git aur agent boundaries hamesha apply karne ke liye hain. frontend.mdc, backend.mdc, api.mdc, database.mdc aur testing.mdc file globs se attach hote hain. Rule badalte waqt sample matching path check karo.

Naya module add karne par labels.json, form dropdowns, map aur tests saath update karo. Labels workflow dobara chalao. Naye role ko existing agent format, minimum permissions aur explicit failure handoff do. Naya command commands folder mein Markdown se add karo. Framework checks aur Cursor discovery verify karo.

## Installation file list

Updated [AGENTS.md](../AGENTS.md). Added the following 68 files.

- [.cursor/agents/application-readiness.md](../.cursor/agents/application-readiness.md)
- [.cursor/agents/bug-fix.md](../.cursor/agents/bug-fix.md)
- [.cursor/agents/code-review.md](../.cursor/agents/code-review.md)
- [.cursor/agents/feature-upgrade.md](../.cursor/agents/feature-upgrade.md)
- [.cursor/agents/new-feature.md](../.cursor/agents/new-feature.md)
- [.cursor/agents/orchestrator.md](../.cursor/agents/orchestrator.md)
- [.cursor/agents/reporting.md](../.cursor/agents/reporting.md)
- [.cursor/agents/testing.md](../.cursor/agents/testing.md)
- [.cursor/commands/agent-readiness.md](../.cursor/commands/agent-readiness.md)
- [.cursor/commands/agent-task.md](../.cursor/commands/agent-task.md)
- [.cursor/commands/application-audit.md](../.cursor/commands/application-audit.md)
- [.cursor/commands/create-bug.md](../.cursor/commands/create-bug.md)
- [.cursor/commands/create-feature.md](../.cursor/commands/create-feature.md)
- [.cursor/commands/create-issue.md](../.cursor/commands/create-issue.md)
- [.cursor/commands/create-pr.md](../.cursor/commands/create-pr.md)
- [.cursor/commands/create-upgrade.md](../.cursor/commands/create-upgrade.md)
- [.cursor/commands/fix-issue.md](../.cursor/commands/fix-issue.md)
- [.cursor/commands/generate-report.md](../.cursor/commands/generate-report.md)
- [.cursor/commands/issue-from-audit.md](../.cursor/commands/issue-from-audit.md)
- [.cursor/commands/list-issues.md](../.cursor/commands/list-issues.md)
- [.cursor/commands/review-code.md](../.cursor/commands/review-code.md)
- [.cursor/commands/run-tests.md](../.cursor/commands/run-tests.md)
- [.cursor/commands/update-docs.md](../.cursor/commands/update-docs.md)
- [.cursor/rules/api.mdc](../.cursor/rules/api.mdc)
- [.cursor/rules/architecture.mdc](../.cursor/rules/architecture.mdc)
- [.cursor/rules/authentication.mdc](../.cursor/rules/authentication.mdc)
- [.cursor/rules/backend.mdc](../.cursor/rules/backend.mdc)
- [.cursor/rules/database.mdc](../.cursor/rules/database.mdc)
- [.cursor/rules/frontend.mdc](../.cursor/rules/frontend.mdc)
- [.cursor/rules/governance.mdc](../.cursor/rules/governance.mdc)
- [.cursor/rules/testing.mdc](../.cursor/rules/testing.mdc)
- [.cursor/rules/trading.mdc](../.cursor/rules/trading.mdc)
- [.github/ISSUE_TEMPLATE/bug-report.yml](../.github/ISSUE_TEMPLATE/bug-report.yml)
- [.github/ISSUE_TEMPLATE/config.yml](../.github/ISSUE_TEMPLATE/config.yml)
- [.github/ISSUE_TEMPLATE/documentation.yml](../.github/ISSUE_TEMPLATE/documentation.yml)
- [.github/ISSUE_TEMPLATE/feature-request.yml](../.github/ISSUE_TEMPLATE/feature-request.yml)
- [.github/ISSUE_TEMPLATE/feature-upgrade.yml](../.github/ISSUE_TEMPLATE/feature-upgrade.yml)
- [.github/ISSUE_TEMPLATE/technical-debt.yml](../.github/ISSUE_TEMPLATE/technical-debt.yml)
- [.github/pull_request_template.md](../.github/pull_request_template.md)
- [.github/workflows/ci-issue.yml](../.github/workflows/ci-issue.yml)
- [.github/workflows/engineering.yml](../.github/workflows/engineering.yml)
- [.github/workflows/labels.yml](../.github/workflows/labels.yml)
- [.github/workflows/status.yml](../.github/workflows/status.yml)
- [REPO_MAP.md](../REPO_MAP.md)
- [agent-framework/.gitignore](../agent-framework/.gitignore)
- [agent-framework/CONTRACT.md](../agent-framework/CONTRACT.md)
- [agent-framework/README.md](../agent-framework/README.md)
- [agent-framework/TRADEX-ROLLOUT.md](../agent-framework/TRADEX-ROLLOUT.md)
- [agent-framework/application-readiness/README.md](../agent-framework/application-readiness/README.md)
- [agent-framework/application-readiness/audit.py](../agent-framework/application-readiness/audit.py)
- [agent-framework/contract_runner.py](../agent-framework/contract_runner.py)
- [agent-framework/examples/bug.json](../agent-framework/examples/bug.json)
- [agent-framework/examples/issues.json](../agent-framework/examples/issues.json)
- [agent-framework/examples/sample-report.md](../agent-framework/examples/sample-report.md)
- [agent-framework/examples/task.json](../agent-framework/examples/task.json)
- [agent-framework/github_ops.py](../agent-framework/github_ops.py)
- [agent-framework/labels.json](../agent-framework/labels.json)
- [agent-framework/report.py](../agent-framework/report.py)
- [agent-framework/tests/test_tools.py](../agent-framework/tests/test_tools.py)
- [agent-framework/validate.py](../agent-framework/validate.py)
- [docs/AI-AGENT-GUIDE.md](../docs/AI-AGENT-GUIDE.md)
- [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md)
- [docs/DECISIONS.md](../docs/DECISIONS.md)
- [docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md)
- [docs/GITHUB-WORKFLOW.md](../docs/GITHUB-WORKFLOW.md)
- [docs/SECURITY.md](../docs/SECURITY.md)
- [docs/TESTING.md](../docs/TESTING.md)
- [docs/TROUBLESHOOTING.md](../docs/TROUBLESHOOTING.md)
