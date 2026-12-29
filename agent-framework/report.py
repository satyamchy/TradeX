from contract_runner import read, validate


def render(task):
    problems = validate(task)
    print(
        "#", task.get("issue"), "INCOMPLETE" if problems else "READY FOR HUMAN REVIEW"
    )
    for k in (
        "role",
        "scope",
        "revision",
        "risk",
        "approval",
        "reviewer",
        "review",
        "blockers",
        "next",
    ):
        print("-", k, task.get(k, "unknown"))
    for section in ("criteria", "evidence"):
        print("##", section)
        rows = task.get(section)
        if isinstance(rows, dict):
            for key, row in rows.items():
                print("-", key, row)
    for problem in problems:
        print("- Outstanding", problem)
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(render(read()))
