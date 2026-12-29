"""Offline project-specific YAML, form, Cursor and link checks."""

import re
from pathlib import Path

import yaml
from github_ops import GROUPS

root = Path(__file__).resolve().parents[1]
forms = set()
for path in (root / ".github").rglob("*.y*ml"):
    doc = yaml.safe_load(path.read_text(encoding="utf8"))
    if path.parent.name == "workflows":
        # PyYAML uses YAML 1.1 where unquoted on parses as True.
        assert doc.get("on", doc.get(True)) and doc["jobs"] and doc["permissions"], path
    elif path.name == "config.yml":
        assert doc == {"blank_issues_enabled": False}
    else:
        assert doc["name"] and doc["description"] and doc["title"], path
        kind, backlog = doc["labels"]
        assert backlog == "status:backlog" and kind.startswith("type:")
        forms.add(kind[5:])
        ids = set()
        for item in doc["body"]:
            attrs = item["attributes"]
            if item["type"] == "markdown":
                assert attrs["value"]
                continue
            assert item["type"] in {"dropdown", "textarea"}
            key = item["id"]
            assert re.fullmatch("[a-z-]+", key) and key not in ids and attrs["label"], (
                path
            )
            ids.add(key)
            assert isinstance(item["validations"]["required"], bool)
            if item["type"] == "dropdown":
                assert (
                    attrs["options"]
                    == GROUPS[{"affected": "module", "priority": "priority"}[key]]
                )
        assert {"description", "acceptance", "priority", "affected", "risks"} <= ids
assert forms == set(GROUPS["type"])

for path in (root / ".cursor").glob("*/*.md*"):
    text = path.read_text(encoding="utf8")
    if path.parent.name == "commands":
        assert text.strip()
        continue
    meta = yaml.safe_load(text.split("---", 2)[1])
    assert meta["description"]
    if path.suffix == ".mdc":
        assert meta["alwaysApply"] or meta["globs"]
    else:
        assert meta["name"] == path.stem and isinstance(meta["readonly"], bool)

docs = "ARCHITECTURE DECISIONS DEVELOPMENT GITHUB-WORKFLOW AI-AGENT-GUIDE SECURITY TESTING TROUBLESHOOTING"
for path in [
    root / "AGENTS.md",
    root / "REPO_MAP.md",
    *(root / "docs" / (name + ".md") for name in docs.split()),
    *(root / "agent-framework").rglob("*.md"),
]:
    for link in re.findall(r"\]\(([^)#]+)", path.read_text(encoding="utf8")):
        if "://" not in link:
            assert (path.parent / link).exists(), (path, link)
print("YAML, issue forms, Cursor metadata and local documentation links passed")
