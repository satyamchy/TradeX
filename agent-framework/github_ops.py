"""Run from the repository root. Never interpolate issue data into a shell."""

import argparse
import json
import os
import re
import subprocess
from collections import Counter
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

GROUPS = json.loads(Path(__file__).with_name("labels.json").read_text())
API = "repos/{owner}/{repo}/"


def gh(*args, data=None):
    result = subprocess.run(
        ["gh", *args],
        input=data,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf8",
    )
    if result.returncode:
        raise SystemExit(
            "GitHub request failed. Check auth, remote and permissions before retry."
        )
    return result.stdout.strip()


def pages(endpoint):
    return [
        row
        for page in json.loads(gh("api", "--paginate", "--slurp", API + endpoint))
        for row in page
    ]


def setup():
    existing = {x["name"].lower() for x in pages("labels?per_page=100")}
    for group, color in zip(
        GROUPS, ["2563eb", "15803d", "dc2626", "7c3aed"], strict=True
    ):
        for value in GROUPS[group]:
            name = f"{group}:{value}"
            if name not in existing:
                gh("api", API + "labels", "-f", "name=" + name, "-f", "color=" + color)


def duplicates(title, issues):
    def words(s):
        return re.findall(r"\w+", s.casefold())

    a = words(title)
    for row in issues:
        b = words(row["title"])
        if SequenceMatcher(None, a, b).ratio() >= 0.72 or len(
            set(a) & set(b)
        ) >= 0.7 * max(len(set(a)), len(set(b))):
            yield row["number"]


def draft(d, issues, publish=False):
    fields = [
        "title",
        "description",
        "current",
        "expected",
        "steps",
        "environment",
        "acceptance",
        "dependencies",
        "risks",
    ]
    for k in fields + ["type", "priority", "module"]:
        v = d.get(k)
        if (
            not isinstance(v, str)
            or not v.strip()
            or (k in GROUPS and v not in GROUPS[k])
        ):
            raise SystemExit("Invalid field " + k)
        if re.search(
            r"(?i)password|secret|token|bearer|api.?key|private key|gh[pousr]_|github_pat_|@|://|[A-Za-z0-9_-]{36,}|\d{9}|[\x00-\x09\x0b-\x1f]",
            v,
        ):
            raise SystemExit("Redact field " + k)
    title = d["title"]
    if "\n" in title or title.startswith("-") or not re.search(r"\w", title):
        raise SystemExit("Invalid title")
    labels = ["status:backlog"] + [
        k + ":" + d[k] for k in ["type", "priority", "module"]
    ]
    body = "\n\n".join("## " + k.capitalize() + "\n" + d[k] for k in fields[1:])
    matches = list(duplicates(title, issues))
    print(title, labels, body, "Potential duplicates", matches, sep="\n")
    if publish:
        if matches:
            raise SystemExit("Review existing issues first")
        print(
            gh(
                "issue",
                "create",
                "--title",
                title,
                "--body-file",
                "-",
                "--label",
                ",".join(labels),
                data=body,
            )
        )


def status(issues, prs, since):
    opened = [x for x in issues if x["state"] == "open"]

    def ids(rows):
        return ", ".join("#" + str(x["number"]) for x in rows) or "none"

    lines = [
        f"## TradeX since {since} (UTC)",
        "Open now " + ids(opened),
        "Closed in period " + ids(x for x in issues if (x["closed_at"] or "") >= since),
        "Open PRs " + ids(x for x in prs if x["state"] == "open"),
        "Merged in period " + ids(x for x in prs if (x["merged_at"] or "") >= since),
    ]
    for group in GROUPS:
        buckets = {v: [] for v in GROUPS[group]}
        missing, conflict = [], []
        for x in opened:
            values = [
                v
                for v in buckets
                if any(t["name"] == group + ":" + v for t in x["labels"])
            ]
            if not values:
                missing.append(x)
            if len(values) > 1 and group != "module":
                conflict.append(x)
            for v in values:
                buckets[v].append(x)
        lines.append("### " + group)
        for v, rows in dict(buckets, missing=missing, conflicting=conflict).items():
            lines.append(f"- {v} ({len(rows)}) {ids(rows)}")
    counts = Counter(a["login"] for x in opened for a in x["assignees"])
    lines.append("### Open assignments")
    lines.extend(f"- {name} {n}" for name, n in sorted(counts.items()))
    lines.append("- Unassigned " + ids(x for x in opened if not x["assignees"]))
    return "\n".join(lines)


def failure(issues, now):
    title = "[CI] TradeX regression failed on default branch"
    for x in issues:
        if x["title"] == title and (
            x["state"] == "open"
            or datetime.fromisoformat(x["created_at"]) > now - timedelta(days=1)
        ):
            return
    gh(
        "issue",
        "create",
        "--title",
        title,
        "--label",
        "type:bug,status:backlog,module:ci,priority:high",
        "--body",
        "Inspect the latest failed default branch push in Actions privately. "
        "Reproduce offline and restore a passing regression run. Close after verified recovery.",
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["labels", "issue", "list", "status", "failure"])
    p.add_argument("file", nargs="?")
    p.add_argument("--fixture")
    p.add_argument("--days", type=int, choices=[1, 7], default=1)
    flags = p.add_mutually_exclusive_group()
    flags.add_argument("--dry-run", action="store_true")
    flags.add_argument("--publish", action="store_true")
    args = p.parse_args()
    if args.mode == "failure" and os.environ.get("GITHUB_EVENT_NAME") != "workflow_run":
        p.error("failure mode is reserved for the opt-in workflow")
    if args.mode != "issue" and (
        args.fixture or args.publish or args.dry_run or args.file
    ):
        p.error("draft flags require issue")
    if args.mode == "labels":
        return setup()
    if args.fixture and args.publish:
        p.error("fixtures are offline only")
    issues = (
        json.loads(Path(args.fixture).read_text())
        if args.fixture
        else [
            x for x in pages("issues?state=all&per_page=100") if "pull_request" not in x
        ]
    )
    now = datetime.now(UTC)
    if args.mode == "issue":
        if not args.file:
            p.error("provide draft JSON")
        draft(
            json.loads(Path(args.file).read_text(encoding="utf-8-sig")),
            issues,
            args.publish,
        )
    elif args.mode == "list":
        for x in issues:
            if x["state"] == "open":
                print(x["number"], json.dumps(x["title"]))
    elif args.mode == "failure":
        failure(issues, now)
    else:
        since = (now - timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        result = status(issues, pages("pulls?state=all&per_page=100"), since)
        if "GITHUB_STEP_SUMMARY" in os.environ:
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as out:
                print(result, file=out)
        else:
            print(result)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as exc:
        raise SystemExit("Install GitHub CLI (gh) or check the input path.") from exc
