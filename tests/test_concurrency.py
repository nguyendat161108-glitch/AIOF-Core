import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS_DIR = str(Path(__file__).resolve().parents[1] / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

from bootstrap import bootstrap
from context_builder import build as build_context
from handoff import report
from locks import LockTimeoutError, file_lock
from metrics_analyzer import summarize
from metrics import record
from task_manager import create, read_task, task_lock, task_lock_path, task_path, transition
from task_validation import validate_task_data
from validate import REQUIRED, validate
from workspace import CORE_ROOT, safe_workspace_path


def _populate_required_files(root):
    for rel in REQUIRED:
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel}\ncontent\n", encoding="utf-8")


def _worker_concurrent_create(root_str, task_id, worker_idx, barrier, queue):
    root = Path(root_str)
    try:
        barrier.wait(timeout=10)
        task = create(root, task_id, f"Exec-{worker_idx}", "Obj", "Scope", "Criteria")
        queue.put(("ok", worker_idx, task["executor"]))
    except Exception as exc:
        queue.put(("err", worker_idx, type(exc).__name__, str(exc)))


def _worker_same_transition(root_str, task_id, worker_idx, barrier, queue):
    root = Path(root_str)
    try:
        barrier.wait(timeout=10)
        task = transition(root, task_id, "Approved", f"approve-{worker_idx}", owner_confirmed=True)
        queue.put(("ok", worker_idx, task["history"][-1]["note"]))
    except Exception as exc:
        queue.put(("err", worker_idx, type(exc).__name__, str(exc)))


def _worker_alternating_transitions(root_str, task_id, from_status, to_status, prefix, count, barrier, queue):
    root = Path(root_str)
    notes = []
    deadline = time.monotonic() + 20.0
    try:
        barrier.wait(timeout=10)
        while len(notes) < count:
            if time.monotonic() > deadline:
                queue.put(("err", prefix, "TimeoutError", f"Completed {len(notes)}/{count}"))
                return
            note = f"{prefix}-{len(notes)}"
            try:
                transition(root, task_id, to_status, note, actor=prefix, timeout=5.0)
                notes.append(note)
            except ValueError as exc:
                if "Invalid transition" in str(exc):
                    time.sleep(0.002)
                    continue
                queue.put(("err", prefix, type(exc).__name__, str(exc)))
                return
        queue.put(("ok", prefix, notes))
    except Exception as exc:
        queue.put(("err", prefix, type(exc).__name__, str(exc)))


def _worker_hold_lock(root_str, task_id, locked_event, release_event):
    root = Path(root_str)
    with task_lock(root, task_id, timeout=5.0):
        locked_event.set()
        release_event.wait(timeout=20.0)


def _worker_bootstrap(root_str, name, worker_idx, barrier, queue):
    root = Path(root_str)
    try:
        barrier.wait(timeout=10)
        proj = bootstrap(root, name, timeout=5.0)
        queue.put(("ok", worker_idx, str(proj)))
    except Exception as exc:
        queue.put(("err", worker_idx, type(exc).__name__, str(exc)))


def _worker_read_task(root_str, ready, stop, queue):
    root = Path(root_str)
    count = 0
    ready.set()
    try:
        while not stop.is_set():
            validate_task_data(read_task(root, "READ-01"))
            count += 1
        queue.put(("ok", count))
    except Exception as exc:
        queue.put(("error", repr(exc)))


class ConcurrencyAndIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.ctx = multiprocessing.get_context("spawn")

    def test_lock_rejects_nonfinite_timeouts_without_creating_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "invalid.lock"
            for timeout in (float('nan'), float('inf'), -1):
                with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                    with file_lock(target, timeout=timeout):
                        self.fail('invalid timeout acquired lock')
            self.assertFalse(target.exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows extended-path regression')
    def test_windows_extended_target_path_has_same_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            target = root / 'communication/tasks/.locks/ALIAS-01.lock'
            real_resolve = Path.resolve

            def resolve_with_extended_alias(path, *args, **kwargs):
                value = real_resolve(path, *args, **kwargs)
                if path == target:
                    return Path('\\\\?\\' + str(value))
                return value

            with patch.object(Path, 'resolve', resolve_with_extended_alias):
                self.assertEqual(safe_workspace_path(root, 'communication/tasks/.locks/ALIAS-01.lock'), target)

    @unittest.skipUnless(os.name == 'nt', 'Windows junction regression')
    def test_windows_junction_targets_cannot_escape_or_write_core(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as external:
            root, outside = Path(tmp), Path(external)
            (root / 'communication').mkdir()
            cases = [
                (root / 'communication/tasks', outside, lambda: create(root, 'LINK-01', 'A', 'B', 'C', 'D')),
                (root / 'projects', CORE_ROOT, lambda: bootstrap(root, 'ForbiddenProject')),
            ]
            for junction, target, operation in cases:
                with self.subTest(junction=junction.name):
                    made = subprocess.run(
                        ['cmd', '/c', 'mklink', '/J', str(junction), str(target)],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(made.returncode, 0, made.stderr)
                    try:
                        with self.assertRaises(ValueError):
                            operation()
                    finally:
                        # Remove only this junction, never its resolved target.
                        os.rmdir(junction)
            self.assertEqual(list(outside.iterdir()), [])

    def test_malformed_status_types_are_refused_without_rewrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = create(root, 'TYPE-01', 'A', 'B', 'C', 'D')
            for status in ([], {}):
                malformed = dict(original, status=status)
                payload = json.dumps(malformed)
                task_path(root, 'TYPE-01').write_text(payload, encoding='utf-8')
                with self.assertRaises(ValueError):
                    transition(root, 'TYPE-01', 'Blocked', 'reject corruption')
                self.assertEqual(task_path(root, 'TYPE-01').read_text(encoding='utf-8'), payload)

    def test_concurrent_reader_sees_only_complete_valid_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, 'READ-01', 'A', 'B', 'C', 'D')
            ready, stop = self.ctx.Event(), self.ctx.Event()
            queue = self.ctx.Queue()
            reader = self.ctx.Process(target=_worker_read_task, args=(tmp, ready, stop, queue))
            reader.start()
            try:
                self.assertTrue(ready.wait(10))
                for index in range(20):
                    transition(root, 'READ-01', 'Blocked', f'block-{index}')
                    transition(root, 'READ-01', 'Pending', f'reset-{index}')
                stop.set()
                result = queue.get(timeout=10)
                reader.join(timeout=10)
                self.assertEqual(reader.exitcode, 0)
                self.assertEqual(result[0], 'ok', result)
                self.assertGreater(result[1], 0)
            finally:
                stop.set()
                self._cleanup_procs([reader])

    def _cleanup_procs(self, procs):
        for proc in procs:
            if proc.is_alive():
                proc.terminate()
            proc.join(timeout=5)
            if proc.is_alive():
                proc.kill()
                proc.join(timeout=5)

    def test_concurrent_create_same_task_one_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _populate_required_files(root)
            n = 6
            barrier = self.ctx.Barrier(n, timeout=10)
            queue = self.ctx.Queue()
            procs = [
                self.ctx.Process(target=_worker_concurrent_create, args=(tmp, "CONC-01", i, barrier, queue))
                for i in range(n)
            ]
            try:
                for proc in procs:
                    proc.start()
                results = [queue.get(timeout=15) for _ in range(n)]
                for proc in procs:
                    proc.join(timeout=10)
                    self.assertEqual(proc.exitcode, 0)
            finally:
                self._cleanup_procs(procs)

            wins = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            self.assertEqual(len(wins), 1)
            self.assertEqual(len(errs), n - 1)
            for err in errs:
                self.assertEqual(err[2], "FileExistsError", err)
            on_disk = json.loads(task_path(root, "CONC-01").read_text(encoding="utf-8"))
            self.assertEqual(on_disk["executor"], wins[0][2])
            self.assertEqual(validate(root), [])

    def test_same_task_competing_writes_and_history_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _populate_required_files(root)
            create(root, "COMP-01", "Agent", "Obj", "Scope", "Criteria")

            n = 4
            barrier = self.ctx.Barrier(n, timeout=10)
            queue = self.ctx.Queue()
            procs = [
                self.ctx.Process(target=_worker_same_transition, args=(tmp, "COMP-01", i, barrier, queue))
                for i in range(n)
            ]
            try:
                for proc in procs:
                    proc.start()
                results = [queue.get(timeout=15) for _ in range(n)]
                for proc in procs:
                    proc.join(timeout=10)
                    self.assertEqual(proc.exitcode, 0)
            finally:
                self._cleanup_procs(procs)

            wins = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            self.assertEqual(len(wins), 1)
            self.assertEqual(len(errs), n - 1)
            for err in errs:
                self.assertEqual(err[2], "ValueError")

            transition(root, "COMP-01", "In progress", "start-work", actor="Agent")

            count = 8
            barrier2 = self.ctx.Barrier(2, timeout=10)
            queue2 = self.ctx.Queue()
            p_review = self.ctx.Process(
                target=_worker_alternating_transitions,
                args=(tmp, "COMP-01", "In progress", "Review", "rev", count, barrier2, queue2),
            )
            p_rework = self.ctx.Process(
                target=_worker_alternating_transitions,
                args=(tmp, "COMP-01", "Review", "In progress", "wrk", count, barrier2, queue2),
            )
            try:
                p_review.start()
                p_rework.start()
                res2 = [queue2.get(timeout=25) for _ in range(2)]
                p_review.join(timeout=10)
                p_rework.join(timeout=10)
                self.assertEqual(p_review.exitcode, 0)
                self.assertEqual(p_rework.exitcode, 0)
            finally:
                self._cleanup_procs([p_review, p_rework])

            for item in res2:
                self.assertEqual(item[0], "ok", msg=str(item))
            expected_notes = set()
            for item in res2:
                expected_notes.update(item[2])
            self.assertEqual(len(expected_notes), 2 * count)

            final_task = json.loads(task_path(root, "COMP-01").read_text(encoding="utf-8"))
            validate_task_data(final_task, expected_id="COMP-01")
            self.assertEqual(len(final_task["history"]), 2 + 2 * count)
            recorded_notes = [entry["note"] for entry in final_task["history"][2:]]
            self.assertEqual(len(recorded_notes), 2 * count)
            self.assertEqual(set(recorded_notes), expected_notes)
            self.assertEqual(validate(root), [])

    def test_corrupt_history_refused_and_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "BAD-01", "A", "B", "C", "D")
            transition(root, "BAD-01", "Approved", "ok", owner_confirmed=True)
            path = task_path(root, "BAD-01")

            corrupt_cases = [
                lambda d: d["history"][0].update({"owner_confirmed": False}),
                lambda d: d["history"][0].update({"next": "Done"}),
                lambda d: d.update({"status": "In progress"}),
            ]
            for mutator in corrupt_cases:
                data = json.loads(path.read_text(encoding="utf-8"))
                mutator(data)
                corrupt_bytes = json.dumps(data, indent=2).encode("utf-8")
                path.write_bytes(corrupt_bytes)
                with self.assertRaises(ValueError):
                    transition(root, "BAD-01", "In progress", "try", owner_confirmed=True)
                self.assertEqual(path.read_bytes(), corrupt_bytes)
                self.assertEqual(list(path.parent.glob("*.tmp")), [])

            path.write_bytes(b"{not-valid-json")
            with self.assertRaises(ValueError):
                transition(root, "BAD-01", "In progress", "try")
            self.assertEqual(path.read_bytes(), b"{not-valid-json")

    def test_injected_replace_failure_old_bytes_and_no_leaked_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("task_manager.os.replace", side_effect=OSError("replace boom")):
                with self.assertRaises(OSError):
                    create(root, "FAIL-01", "A", "B", "C", "D")
            tasks_dir = safe_workspace_path(root, "communication/tasks")
            self.assertFalse(task_path(root, "FAIL-01").exists())
            self.assertEqual(list(tasks_dir.glob("*.tmp")), [])

            create(root, "FAIL-02", "A", "B", "C", "D")
            path = task_path(root, "FAIL-02")
            before = path.read_bytes()
            with patch("task_manager.os.replace", side_effect=OSError("replace boom")):
                with self.assertRaises(OSError):
                    transition(root, "FAIL-02", "Approved", "confirm", owner_confirmed=True)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(tasks_dir.glob("*.tmp")), [])

    def test_lock_timeout_actionable_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "TIME-01", "A", "B", "C", "D")
            locked_event = self.ctx.Event()
            release_event = self.ctx.Event()
            holder = self.ctx.Process(
                target=_worker_hold_lock,
                args=(tmp, "TIME-01", locked_event, release_event),
            )
            try:
                holder.start()
                self.assertTrue(locked_event.wait(timeout=10.0))
                with self.assertRaises(LockTimeoutError) as ctx:
                    transition(root, "TIME-01", "Approved", "confirm", owner_confirmed=True, timeout=0.2)
                self.assertIsInstance(ctx.exception, TimeoutError)
                self.assertIsInstance(ctx.exception, OSError)
                msg = str(ctx.exception)
                self.assertIn("Timed out", msg)
                self.assertIn("TIME-01", msg)
                release_event.set()
                holder.join(timeout=10)
                self.assertEqual(holder.exitcode, 0)
            finally:
                release_event.set()
                self._cleanup_procs([holder])

            updated = transition(root, "TIME-01", "Approved", "confirm", owner_confirmed=True, timeout=2.0)
            self.assertEqual(updated["status"], "Approved")

    def test_killed_lock_holder_releases_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            create(root, "KILL-01", "A", "B", "C", "D")
            lock_file = task_lock_path(root, "KILL-01")
            locked_event = self.ctx.Event()
            release_event = self.ctx.Event()
            holder = self.ctx.Process(
                target=_worker_hold_lock,
                args=(tmp, "KILL-01", locked_event, release_event),
            )
            try:
                holder.start()
                self.assertTrue(locked_event.wait(timeout=10.0))
                holder.kill()
                holder.join(timeout=10)
            finally:
                self._cleanup_procs([holder])

            self.assertTrue(lock_file.exists())
            updated = transition(root, "KILL-01", "Approved", "after-kill", owner_confirmed=True, timeout=2.0)
            self.assertEqual(updated["status"], "Approved")
            self.assertTrue(lock_file.exists())

    def test_disjoint_task_keys_independent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            locked_event = self.ctx.Event()
            release_event = self.ctx.Event()
            holder = self.ctx.Process(
                target=_worker_hold_lock,
                args=(tmp, "KEY-A", locked_event, release_event),
            )
            try:
                holder.start()
                self.assertTrue(locked_event.wait(timeout=10.0))
                created = create(root, "KEY-B", "A", "B", "C", "D", timeout=0.5)
                self.assertEqual(created["id"], "KEY-B")
                updated = transition(root, "KEY-B", "Approved", "ok", owner_confirmed=True, timeout=0.5)
                self.assertEqual(updated["status"], "Approved")
                with self.assertRaises(LockTimeoutError):
                    create(root, "KEY-A", "A", "B", "C", "D", timeout=0.1)
                release_event.set()
                holder.join(timeout=10)
                self.assertEqual(holder.exitcode, 0)
            finally:
                release_event.set()
                self._cleanup_procs([holder])

    def test_bootstrap_foreign_final_survives_staged_write_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            foreign_file = root / "projects" / "Example" / "foreign.txt"

            def create_foreign_then_fail(self_path, *args, **kwargs):
                foreign_file.parent.mkdir(parents=True, exist_ok=True)
                foreign_file.write_bytes(b"important-foreign-data")
                raise OSError("staged write failure")

            with patch.object(Path, "write_text", new=create_foreign_then_fail):
                with self.assertRaises(OSError):
                    bootstrap(root, "Example")

            self.assertEqual(foreign_file.read_bytes(), b"important-foreign-data")
            staging_dirs = list((root / "projects").glob(".staging-Example-*"))
            self.assertEqual(len(staging_dirs), 1)

            with self.assertRaises(FileExistsError):
                bootstrap(root, "Example")
            self.assertEqual(foreign_file.read_bytes(), b"important-foreign-data")

    def test_bootstrap_concurrent_same_name_one_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            n = 6
            barrier = self.ctx.Barrier(n, timeout=10)
            queue = self.ctx.Queue()
            procs = [
                self.ctx.Process(target=_worker_bootstrap, args=(tmp, "RaceProj", i, barrier, queue))
                for i in range(n)
            ]
            try:
                for proc in procs:
                    proc.start()
                results = [queue.get(timeout=15) for _ in range(n)]
                for proc in procs:
                    proc.join(timeout=10)
                    self.assertEqual(proc.exitcode, 0)
            finally:
                self._cleanup_procs(procs)

            wins = [r for r in results if r[0] == "ok"]
            errs = [r for r in results if r[0] == "err"]
            self.assertEqual(len(wins), 1)
            self.assertEqual(len(errs), n - 1)
            for err in errs:
                self.assertEqual(err[2], "FileExistsError")
            proj = root / "projects" / "RaceProj"
            for doc in ("PROJECT.md", "REQUIREMENTS.md", "DECISIONS.md", "PROGRESS.md"):
                self.assertTrue((proj / doc).is_file())

    def test_core_subtree_denial_without_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent_ws = Path(tmp)
            fake_core = parent_ws / "core_checkout"
            fake_core.mkdir()
            (fake_core / "README.md").write_text("core", encoding="utf-8")
            (parent_ws / "notes.md").write_text("private", encoding="utf-8")

            self.assertEqual(
                safe_workspace_path(parent_ws, "notes.md", core_root=fake_core),
                (parent_ws / "notes.md").resolve(),
            )
            with self.assertRaises(ValueError):
                safe_workspace_path(parent_ws, "core_checkout/README.md", core_root=fake_core)
            with self.assertRaises(ValueError):
                safe_workspace_path(fake_core, "README.md", core_root=fake_core)

            with self.assertRaises(ValueError):
                safe_workspace_path(CORE_ROOT, "README.md")
            with self.assertRaises(ValueError):
                safe_workspace_path(CORE_ROOT.parent, f"{CORE_ROOT.name}/README.md")
            with self.assertRaises(ValueError):
                build_context(CORE_ROOT, ["README.md"])
            with self.assertRaises(ValueError):
                build_context(CORE_ROOT.parent, [f"{CORE_ROOT.name}/README.md"])
            with self.assertRaises(ValueError):
                create(CORE_ROOT, "CORE-01", "A", "B", "C", "D")
            with self.assertRaises(ValueError):
                bootstrap(CORE_ROOT, "CoreProj")
            with self.assertRaises(ValueError):
                report(CORE_ROOT, "CORE-01", "r", "e", "b", "n")
            with self.assertRaises(ValueError):
                record(CORE_ROOT, "CORE-01", "agent")
            with self.assertRaises(ValueError):
                summarize(CORE_ROOT)

    def test_symlink_escape_and_core_symlink_denial(self):
        with tempfile.TemporaryDirectory() as tmp_ws, tempfile.TemporaryDirectory() as tmp_out:
            root = Path(tmp_ws)
            outside = Path(tmp_out)
            _populate_required_files(root)
            (outside / "secret.md").write_text("# Secret\n", encoding="utf-8")
            (outside / "BAD-01.json").write_text("{}", encoding="utf-8")

            try:
                os.symlink(str(outside / "secret.md"), str(root / "escape.md"))
                os.symlink(str(outside), str(root / "escape_dir"), target_is_directory=True)
                os.symlink(str(CORE_ROOT), str(root / "core_link"), target_is_directory=True)
            except OSError as exc:
                if os.name == "nt" and getattr(exc, "winerror", None) in (1314, 5):
                    self.skipTest("Symlink creation requires elevated privileges or Developer Mode on Windows")
                raise

            with self.assertRaises(ValueError):
                safe_workspace_path(root, "escape.md")
            with self.assertRaises(ValueError):
                safe_workspace_path(root, "escape_dir/secret.md")
            with self.assertRaises(ValueError):
                safe_workspace_path(root, "core_link/README.md")
            with self.assertRaises(ValueError):
                build_context(root, ["escape.md"])
            with self.assertRaises(ValueError):
                build_context(root, ["core_link/README.md"])

            comm_dir = root / "communication"
            comm_dir.mkdir(exist_ok=True)
            tasks_link = comm_dir / "tasks"
            os.symlink(str(outside), str(tasks_link), target_is_directory=True)
            with self.assertRaises(ValueError):
                create(root, "SYM-01", "A", "B", "C", "D")
            errs = validate(root)
            self.assertTrue(any("tasks" in e.lower() for e in errs))
            tasks_link.unlink()

            projects_link = root / "projects"
            os.symlink(str(outside), str(projects_link), target_is_directory=True)
            with self.assertRaises(ValueError):
                bootstrap(root, "SymProj")
            projects_link.unlink()

            reports_link = comm_dir / "reports"
            os.symlink(str(outside), str(reports_link), target_is_directory=True)
            create(root, "OK-01", "A", "B", "C", "D")
            with self.assertRaises(ValueError):
                report(root, "OK-01", "res", "ev", "none", "next")
            reports_link.unlink()

            opt_link = root / "optimization"
            opt_backup = root / "optimization-original"
            opt_link.rename(opt_backup)
            os.symlink(str(outside), str(opt_link), target_is_directory=True)
            with self.assertRaises(ValueError):
                summarize(root)
            with self.assertRaises(ValueError):
                record(root, "OK-01", "agent")
            opt_link.unlink()
            opt_backup.rename(opt_link)

            os.symlink(str(outside / "BAD-01.json"), str(comm_dir / "tasks" / "BAD-01.json"))
            errs = validate(root)
            self.assertTrue(any("BAD-01.json" in e for e in errs))
