"""Subprocess CLI integration tests for AIOF Core workspace boundaries."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = CORE_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
from validate import REQUIRED  # noqa: E402

ALL_SCRIPTS = (
    "task_manager.py",
    "context_builder.py",
    "bootstrap.py",
    "handoff.py",
    "metrics.py",
    "metrics_analyzer.py",
    "validate.py",
)


def create_synthetic_workspace(root):
    for name in REQUIRED:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name == "LESSONS.md":
            path.write_text("# Lessons\n## Alpha\nSynthetic lesson.\n", encoding="utf-8")
        else:
            path.write_text(f"synthetic {name}\n", encoding="utf-8")


def run_cli(script, args, cwd):
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


class CliIntegrationTests(unittest.TestCase):
    def test_all_scripts_help_without_workspace_root(self):
        with tempfile.TemporaryDirectory() as unrelated:
            cwd = Path(unrelated)
            help_invocations = [
                ("task_manager.py", ["--help"]),
                ("task_manager.py", ["create", "--help"]),
                ("task_manager.py", ["status", "--help"]),
                ("task_manager.py", ["list", "--help"]),
                ("context_builder.py", ["--help"]),
                ("bootstrap.py", ["--help"]),
                ("handoff.py", ["--help"]),
                ("metrics.py", ["--help"]),
                ("metrics_analyzer.py", ["--help"]),
                ("validate.py", ["--help"]),
            ]
            for script, args in help_invocations:
                with self.subTest(script=script, args=args):
                    proc = run_cli(script, args, cwd=cwd)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
                    self.assertIn("--workspace-root", proc.stdout)

    def test_missing_workspace_root_rejected_by_argparse(self):
        with tempfile.TemporaryDirectory() as unrelated:
            cwd = Path(unrelated)
            cases = [
                ("task_manager.py", ["list"]),
                ("context_builder.py", []),
                ("bootstrap.py", ["Demo"]),
                ("handoff.py", ["TEST-001", "ok", "ev", "none", "next"]),
                ("metrics.py", ["TEST-001", "Codex"]),
                ("metrics_analyzer.py", []),
                ("validate.py", []),
            ]
            for script, args in cases:
                with self.subTest(script=script):
                    proc = run_cli(script, args, cwd=cwd)
                    self.assertEqual(proc.returncode, 2)
                    self.assertIn("--workspace-root", proc.stderr)

    def test_nonexistent_and_file_workspace_root_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            missing_ws = tmp_dir / "does-not-exist"
            file_ws = tmp_dir / "not-a-dir.txt"
            file_ws.write_text("x", encoding="utf-8")
            for candidate in (missing_ws, file_ws):
                for script, args in (
                    ("validate.py", ["--workspace-root", str(candidate)]),
                    ("task_manager.py", ["list", "--workspace-root", str(candidate)]),
                    ("bootstrap.py", ["Demo", "--workspace-root", str(candidate)]),
                ):
                    with self.subTest(candidate=candidate.name, script=script):
                        proc = run_cli(script, args, cwd=tmp_dir)
                        self.assertEqual(proc.returncode, 2)
                        self.assertIn("--workspace-root", proc.stderr)

    def test_invalid_marker_roots_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            empty_dir = base / "empty"
            empty_dir.mkdir()
            agents_only = base / "agents-only"
            agents_only.mkdir()
            (agents_only / "AGENTS.md").write_text("agents", encoding="utf-8")
            decisions_only = base / "decisions-only"
            (decisions_only / "memory").mkdir(parents=True)
            (decisions_only / "memory/DECISIONS.md").write_text("decisions", encoding="utf-8")

            for bad_root in (empty_dir, agents_only, decisions_only):
                for script, args in (
                    ("validate.py", ["--workspace-root", str(bad_root)]),
                    ("context_builder.py", ["--workspace-root", str(bad_root)]),
                    ("task_manager.py", ["--workspace-root", str(bad_root), "list"]),
                    ("bootstrap.py", ["Demo", "--workspace-root", str(bad_root)]),
                ):
                    with self.subTest(bad_root=bad_root.name, script=script):
                        proc = run_cli(script, args, cwd=base)
                        self.assertEqual(proc.returncode, 2)
                        self.assertIn("marker", proc.stderr.lower())

    def test_public_core_root_rejected_for_reads_and_writes(self):
        targets = [CORE_ROOT, CORE_ROOT / "scripts", CORE_ROOT / "nonexistent-sub"]
        for target in targets:
            cases = [
                ("validate.py", ["--workspace-root", str(target)]),
                ("context_builder.py", ["--workspace-root", str(target)]),
                ("metrics_analyzer.py", ["--workspace-root", str(target)]),
                ("task_manager.py", ["--workspace-root", str(target), "list"]),
                ("task_manager.py", ["create", "TEST-001", "A", "B", "C", "D", "--workspace-root", str(target)]),
                ("bootstrap.py", ["Demo", "--workspace-root", str(target)]),
                ("handoff.py", ["TEST-001", "ok", "ev", "none", "next", "--workspace-root", str(target)]),
                ("metrics.py", ["TEST-001", "A", "--workspace-root", str(target)]),
            ]
            for script, args in cases:
                with self.subTest(target=str(target), script=script, args=args):
                    proc = run_cli(script, args, cwd=CORE_ROOT)
                    self.assertEqual(proc.returncode, 2)
                    self.assertIn("public Core", proc.stderr)

        dot_proc = run_cli("validate.py", ["--workspace-root", "."], cwd=CORE_ROOT)
        self.assertEqual(dot_proc.returncode, 2)
        self.assertIn("public Core", dot_proc.stderr)

    def test_valid_external_workspace_from_unrelated_cwd(self):
        with tempfile.TemporaryDirectory() as ws_tmp, tempfile.TemporaryDirectory() as cwd_tmp:
            ws = Path(ws_tmp)
            unrelated = Path(cwd_tmp)
            create_synthetic_workspace(ws)

            core_had_comm = (CORE_ROOT / "communication").exists()
            core_had_proj = (CORE_ROOT / "projects").exists()
            core_had_opt = (CORE_ROOT / "optimization").exists()

            val_proc = run_cli("validate.py", ["--workspace-root", str(ws)], cwd=unrelated)
            self.assertEqual(val_proc.returncode, 0, val_proc.stderr)
            self.assertIn("PASS:", val_proc.stdout)

            create_proc = run_cli(
                "task_manager.py",
                ["--workspace-root", str(ws), "create", "TEST-001", "Codex", "Obj", "Scope", "Pass"],
                cwd=unrelated,
            )
            self.assertEqual(create_proc.returncode, 0, create_proc.stderr)
            self.assertTrue((ws / "communication/tasks/TEST-001.json").is_file())

            list_proc = run_cli("task_manager.py", ["list", "--workspace-root", str(ws)], cwd=unrelated)
            self.assertEqual(list_proc.returncode, 0, list_proc.stderr)
            self.assertEqual(json.loads(list_proc.stdout)[0]["id"], "TEST-001")

            boot_proc = run_cli("bootstrap.py", ["DemoProj", "--workspace-root", str(ws)], cwd=unrelated)
            self.assertEqual(boot_proc.returncode, 0, boot_proc.stderr)
            self.assertTrue((ws / "projects/DemoProj/REQUIREMENTS.md").is_file())

            handoff_proc = run_cli(
                "handoff.py",
                ["TEST-001", "Done", "Unit test", "None", "Review", "--workspace-root", str(ws)],
                cwd=unrelated,
            )
            self.assertEqual(handoff_proc.returncode, 0, handoff_proc.stderr)
            self.assertEqual(len(list((ws / "communication/reports").glob("TEST-001-*.json"))), 1)

            metrics_proc = run_cli(
                "metrics.py",
                ["TEST-001", "Codex", "--input-tokens", "12", "--output-tokens", "8", "--workspace-root", str(ws)],
                cwd=unrelated,
            )
            self.assertEqual(metrics_proc.returncode, 0, metrics_proc.stderr)
            self.assertTrue((ws / "optimization/METRICS.jsonl").is_file())

            ctx_proc = run_cli(
                "context_builder.py",
                ["--workspace-root", str(ws), "--lesson-section", "Alpha"],
                cwd=unrelated,
            )
            self.assertEqual(ctx_proc.returncode, 0, ctx_proc.stderr)
            self.assertIn("Synthetic lesson.", ctx_proc.stdout)

            for status in ("Approved", "In progress", "Review", "Done"):
                st_proc = run_cli(
                    "task_manager.py",
                    ["status", "TEST-001", status, f"move to {status}", "--owner-confirmed", "--workspace-root", str(ws)],
                    cwd=unrelated,
                )
                self.assertEqual(st_proc.returncode, 0, st_proc.stderr)

            summary_proc = run_cli("metrics_analyzer.py", ["--workspace-root", str(ws)], cwd=unrelated)
            self.assertEqual(summary_proc.returncode, 0, summary_proc.stderr)
            self.assertEqual(json.loads(summary_proc.stdout)["TEST-001"]["known_tokens"], 20)

            self.assertFalse((unrelated / "communication").exists())
            self.assertFalse((unrelated / "projects").exists())
            self.assertFalse((unrelated / "optimization").exists())
            self.assertEqual((CORE_ROOT / "communication").exists(), core_had_comm)
            self.assertEqual((CORE_ROOT / "projects").exists(), core_had_proj)
            self.assertEqual((CORE_ROOT / "optimization").exists(), core_had_opt)


if __name__ == "__main__":
    unittest.main()
