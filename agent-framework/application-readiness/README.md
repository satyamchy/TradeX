# Static audit

Run python -B agent-framework/application-readiness/audit.py from root. audit.py checks presence of nonempty critical files and Python module directories. Verified means the inventory check passed. Warning means missing or empty. Unknown means runtime evidence is unavailable. could_not_run identifies errors or intentionally excluded probes. Inventory failures exit 1. Excluded probes do not block CI. A green check cannot certify trading readiness.
