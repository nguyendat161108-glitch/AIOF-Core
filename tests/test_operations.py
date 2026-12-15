import sys
import tempfile
import unittest
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from task_manager import create, transition
from handoff import report
from metrics import record

class OperationsTests(unittest.TestCase):
    def test_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "TEST-001", "Codex", "Test", "Test only", "Pass")
            with self.assertRaises(ValueError):
                transition(root, "TEST-001", "Approved", "No approval")
            transition(root, "TEST-001", "Approved", "Owner approved", True)
            transition(root, "TEST-001", "In progress", "Started")
            transition(root, "TEST-001", "Review", "Tests passed")
            self.assertTrue(report(root, "TEST-001", "OK", "Test evidence", "None", "Review").exists())
            row = record(root, "TEST-001", "Codex")
            self.assertIsNone(row["input_tokens"])
            with self.assertRaises(ValueError):
                record(root, "TEST-001", "Codex", 10, 2, 11)
            transition(root, "TEST-001", "Done", "Owner accepted", True)
    def test_invalid_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                create(Path(tmp), "../bad", "A", "B", "C", "D")

if __name__ == "__main__":
    unittest.main()
