import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bootstrap import bootstrap
from context_builder import build
from validate import validate, REQUIRED

class FoundationTests(unittest.TestCase):
    def test_bootstrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = bootstrap(root, "Example")
            self.assertTrue((project / "REQUIREMENTS.md").is_file())
            with self.assertRaises(FileExistsError):
                bootstrap(root, "Example")
            with self.assertRaises(ValueError):
                bootstrap(root, "../bad")

    def test_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.md").write_text("hello", encoding="utf-8")
            self.assertEqual(build(root, ["a.md", "a.md"]).count("hello"), 1)
            with self.assertRaises(ValueError):
                build(root, ["a.md"], 2)
            with self.assertRaises(ValueError):
                build(root, ["../outside.md"])

    def test_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(len(validate(root)), len(REQUIRED))
            for name in REQUIRED:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test", encoding="utf-8")
            self.assertEqual(validate(root), [])
