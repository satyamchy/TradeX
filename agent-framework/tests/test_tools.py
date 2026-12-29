import importlib
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base), str(base / "application-readiness")]
audit = importlib.import_module("audit")
ops = importlib.import_module("github_ops")
validate = importlib.import_module("contract_runner").validate
render = importlib.import_module("report").render


def fixture(name):
    return json.loads((base / "examples" / (name + ".json")).read_text())


class Framework(unittest.TestCase):
    def test_contract(self):
        task = fixture("task")
        self.assertEqual(validate(task), [])
        task["risk"] = "high"
        self.assertTrue(validate(task))
        task["approval"] = "approved example"
        task["evidence"]["after"]["exit"] = 1
        with redirect_stdout(io.StringIO()):
            self.assertTrue(render(task))

    def test_baseline_is_not_proof(self):
        task = fixture("task")
        task["criteria"]["AC-1"]["evidence"] = "before"
        self.assertTrue(validate(task))

    @patch.object(ops, "gh")
    def test_preview_and_duplicate(self, gh):
        with redirect_stdout(io.StringIO()):
            ops.draft(fixture("bug"), [])
            with self.assertRaises(SystemExit):
                ops.draft(fixture("bug"), fixture("issues"), True)
            gh.assert_not_called()
            ops.draft(fixture("bug"), [], True)
            gh.assert_called_once()

    def test_redaction(self):
        with self.assertRaises(SystemExit):
            ops.draft(dict(fixture("bug"), steps="Bearer example"), [])

    @patch.object(ops, "gh")
    def test_recovery(self, gh):
        now = datetime.now(UTC)
        ops.failure([], now)
        title = gh.call_args.args[3]
        row = {"title": title, "state": "open", "created_at": "2020-01-01T00:00:00Z"}
        ops.failure([row], now)
        ops.failure([dict(row, state="closed", created_at=now.isoformat())], now)
        gh.assert_called_once()
        ops.failure([dict(row, state="closed")], now)
        self.assertEqual(gh.call_count, 2)

    @patch.object(ops, "gh")
    @patch.object(ops, "pages")
    def test_existing_labels(self, pages, gh):
        pages.return_value = [{"name": "type:bug"}, {"name": "custom"}]
        ops.setup()
        self.assertEqual(gh.call_count, sum(map(len, ops.GROUPS.values())) - 1)
        self.assertNotIn("name=type:bug", str(gh.call_args_list))

    def test_status(self):
        row = {
            "number": 2,
            "state": "open",
            "closed_at": None,
            "assignees": [],
            "labels": [{"name": "status:blocked"}, {"name": "status:review"}],
        }
        result = ops.status([row], [], "2026")
        for value in ["blocked (1) #2", "missing (1) #2", "conflicting (1) #2"]:
            self.assertIn(value, result)

    def test_audit(self):
        self.assertIn(("warning", "backend/main.py"), list(audit.audit(base)))
