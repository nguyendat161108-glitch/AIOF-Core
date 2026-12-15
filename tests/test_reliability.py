import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from task_manager import create, transition
from bootstrap import bootstrap
from metrics_analyzer import summarize
from metrics import record

class ReliabilityTests(unittest.TestCase):
    def test_history_and_invalid_transition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "TEST-01", "A", "B", "C", "D", "Reviewer")
            with self.assertRaises(ValueError):
                transition(root, "TEST-01", "Done", "Invalid", True)
            task = transition(root, "TEST-01", "Approved", "Confirmed", True, "Owner")
            self.assertEqual(task["history"][0]["actor"], "Owner")
            self.assertTrue(task["history"][0]["timestamp"])
    def test_bootstrap_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(Path, "write_text", side_effect=OSError("test")):
                with self.assertRaises(OSError):
                    bootstrap(root, "Example")
            self.assertFalse((root / "projects/Example").exists())
    def test_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "TEST-01", "A", "B", "C", "D")
            record(root, "TEST-01", "A", 10, 5)
            self.assertEqual(summarize(root), {})
            for status in ("Approved", "In progress", "Review", "Done"):
                transition(root, "TEST-01", status, "test", True)
            record(root, "TEST-01", "A")
            self.assertEqual(summarize(root)["TEST-01"]["known_tokens"], 15)
            self.assertEqual(summarize(root)["TEST-01"]["unknown_records"], 1)
