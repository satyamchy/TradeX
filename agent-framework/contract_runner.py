"""Validate a local completion handoff. Does not execute supplied commands."""

import json
import sys
from pathlib import Path


def validate(task):
    errors = []
    for key in ("issue", "role", "scope", "revision", "reviewer", "next"):
        if not isinstance(task.get(key), str) or not task[key].strip():
            errors.append("missing " + key)
    if task.get("risk") not in ("normal", "high"):
        errors.append("classify risk")
    if task.get("risk") == "high" and (
        not isinstance(task.get("approval"), str) or not task["approval"].strip()
    ):
        errors.append("approval reference required")
    if task.get("review") != "pass" or task.get("blockers") != []:
        errors.append("review or blockers outstanding")
    evidence = task.get("evidence")
    criteria = task.get("criteria")
    if (
        not isinstance(evidence, dict)
        or not evidence
        or not isinstance(criteria, dict)
        or not criteria
    ):
        return errors + ["supply criteria and evidence"]
    phases = set()
    for key, row in evidence.items():
        if not isinstance(row, dict) or not all(
            isinstance(row.get(k), str) and row[k].strip()
            for k in ("command", "result", "phase")
        ):
            errors.append("incomplete evidence " + key)
            continue
        phases.add(row["phase"])
        if (
            type(row.get("exit")) is not int
            or row["phase"] not in ("baseline", "final")
            or (row["phase"] == "final" and row["exit"] != 0)
        ):
            errors.append("invalid or failed check " + key)
    if phases != {"baseline", "final"}:
        errors.append("baseline and final required")
    for key, ac in criteria.items():
        if (
            not isinstance(ac, dict)
            or not isinstance(ac.get("description"), str)
            or not ac["description"].strip()
            or ac.get("status") != "pass"
            or not isinstance(ac.get("evidence"), str)
            or not isinstance(row := evidence.get(ac["evidence"]), dict)
            or row.get("phase") != "final"
        ):
            errors.append("unverified " + key)
    return errors


def read():
    return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    problems = validate(read())
    print("\n".join(problems) or "Completion fields valid")
    raise SystemExit(bool(problems))
