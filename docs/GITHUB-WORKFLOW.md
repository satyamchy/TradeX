# GitHub setup aur daily workflow

## Pehli baar

Windows par GitHub CLI install karne ke liye winget install --id GitHub.cli -e use kar sakte ho. Terminal dobara kholo. Repo root mein gh auth login chalao, GitHub.com aur browser sign-in choose karo. gh auth status aur gh repo view se account aur destination privately check karo. Token chat ya file mein paste mat karo.

Maintainer Settings mein Issues aur Actions enable kare. Default branch protect karo, PR review aur passing regression, framework, readiness aur build checks require karo jab pehle runs dikhne lagen. Workflow permissions read-only default rakho. Labels aur optional CI issue ke liye organization policy ko per-workflow issues write allow karna hoga. Actions policy mein checkout, setup-python, setup-node, upload-artifact aur actionlint container verify karo. Extra PAT ki zaroorat nahi hai.

Default branch mein approved changes aane ke baad Actions > TradeX labels > Run workflow ek baar chalao. labels.yml missing type, priority, status aur module labels add karta hai. Existing labels untouched rehte hain.

## Manual issue

Issues > New issue mein bug-report.yml se defect, feature-request.yml se naya feature, feature-upgrade.yml se existing feature change, technical-debt.yml se cleanup ya documentation.yml se docs correction choose karo. config.yml blank form hide karta hai. Short title, actual result, expected result, steps aur measurable criteria likho. Sirf synthetic data do. Submit se pehle duplicates check karo. Type aur backlog automatically lagte hain agar labels available hain. Dropdown answers se priority aur module labels khud apply karo.

## AI aur CLI

Cursor mein /create-bug ke baad problem likho. Agent related files dekhega aur reports/draft.json banayega. CLI khud text generate nahi karti. [Example](../agent-framework/examples/bug.json) ka format use karo. Niche pehli command preview hai. Doosri sirf explicit approval ke baad real issue publish karti hai.

~~~powershell
python agent-framework/github_ops.py issue reports/draft.json --dry-run
python agent-framework/github_ops.py issue reports/draft.json --publish
~~~

Preview bhi GitHub se existing issues padhta hai. Offline option [TESTING](TESTING.md) mein hai. Similar title milne par publishing rukti hai. Matching approximate hai. Related keywords bhi check karo. Success par URL ka last number issue ID hai. Sensitive material aur private security finding ko public draft se bahar rakho.

## Automatic runs

- Existing regression.yml Windows par application checks chalata hai. engineering.yml push, PR aur manual run par framework lint, unit tests, YAML, actionlint, inventory, pip dependency consistency, npm audit aur frontend build check karta hai.
- status.yml daily 09:15 IST aur Monday 09:20 IST par Actions run summary banata hai. GitHub queue se delay ho sakta hai. Open items current snapshot hain. Closed issues aur merged PRs last 24 hours ya 7 days ke hain. Status, blocked list, priority, workload aur label gaps bhi dekho. Manual dispatch daily hai. Local report ke liye python agent-framework/github_ops.py status --days 7 chalao.
- ci-issue.yml default mein off hai. Labels setup ke baad Settings > Secrets and variables > Actions > Variables mein ENABLE_CI_ISSUES ko true karna optional hai. Sirf same-repo default branch push ka completed failed regression eligible hai. Fixed title, serialized job, open duplicate check aur 24-hour cooldown spam rokte hain. Logs publish nahi hote. Recovery ke baad green run verify karke human issue close kare. Failed API request par existing issue check karke rerun karo. Variable remove karne se future creation rukegi.

Status changes manual hain. Ek time par ek status aur priority rakho. Backlog se in-progress, testing, review aur ready-to-merge tak move karo. Dependency atke toh blocked use karo. Merge aur deploy automatic nahi hain.
