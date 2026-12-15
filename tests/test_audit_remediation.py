import sys
import json
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate import validate, REQUIRED
from task_manager import create, transition, task_path
from context_builder import build

class AuditRemediationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in REQUIRED:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test", encoding="utf-8")
        self.task = create(self.root, "TEST-01", "A", "B", "C", "D")
        self.path = task_path(self.root, "TEST-01")

    def test_valid_history(self):
        transition(self.root, "TEST-01", "Approved", "confirmed", True)
        self.assertEqual(validate(self.root), [])

    def test_invalid_tasks(self):
        cases = [
            dict(id="OTHER-01"),
            dict(status="Unknown"),
            dict(scope=""),
            dict(history={}),
            dict(history=[None]),
            dict(history=[dict(previous="Pending", next="Done", note="bad")]),
            dict(status="Blocked"),
            dict(status="Approved", history=[dict(previous="Pending", next="Approved", note="no confirmation")]),
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.path.write_text(json.dumps(dict(self.task, **changes)), encoding="utf-8")
                self.assertTrue(validate(self.root))
        missing = dict(self.task)
        del missing["criteria"]
        self.path.write_text(json.dumps(missing), encoding="utf-8")
        self.assertTrue(validate(self.root))
        self.path.write_text("{", encoding="utf-8")
        self.assertTrue(validate(self.root))

    def test_lesson_selection(self):
        (self.root / "LESSONS.md").write_text("# Lessons\n## Alpha\nRelevant\n## Beta\nUnrelated\n", encoding="utf-8")
        result = build(self.root, ["LESSONS.md"], lesson_sections=["Alpha"])
        self.assertIn("Relevant", result)
        self.assertNotIn("Unrelated", result)
        with self.assertRaises(ValueError):
            build(self.root, ["LESSONS.md"], lesson_sections=["Missing"])
