"""Manage structured tasks locally; Git synchronization is explicit."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from locks import DEFAULT_LOCK_TIMEOUT, LockTimeoutError, file_lock
from task_validation import TRANSITIONS, validate_task_data, validate_task_id
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path

ROOT = Path(__file__).resolve().parents[1]


def task_path(root, task_id):
    validate_task_id(task_id)
    return safe_workspace_path(root, Path("communication") / "tasks" / (task_id + ".json"))


def task_lock_path(root, task_id):
    validate_task_id(task_id)
    return safe_workspace_path(root, Path("communication") / "tasks" / ".locks" / (task_id + ".lock"))


def task_lock(root, task_id, timeout=None):
    """Acquire the persistent per-task OS advisory lock."""
    return file_lock(task_lock_path(root, task_id), timeout=timeout, resource_label=f"task {task_id}")


def read_task(root, task_id, *, timeout=None):
    """Read and validate a task snapshot while holding its per-task lock."""
    path = task_path(root, task_id)
    with task_lock(root, task_id, timeout=timeout):
        task = json.loads(path.read_text(encoding="utf-8"))
        validate_task_data(task, expected_id=task_id)
    return task


def _atomic_write_text(target, content, *, prefix):
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        try:
            f = os.fdopen(fd, "w", encoding="utf-8")
        except BaseException:
            os.close(fd)
            raise
        with f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def create(root, task_id, executor, objective, scope, criteria, reviewer=None, *, timeout=None):
    if not all(isinstance(s, str) and s.strip() for s in (executor, objective, scope, criteria)):
        raise ValueError("Required fields cannot be empty")
    path = task_path(root, task_id)
    task = dict(
        id=task_id,
        executor=executor,
        objective=objective,
        scope=scope,
        criteria=criteria,
        status="Pending",
        reviewer=reviewer,
        history=[],
    )
    validate_task_data(task, expected_id=task_id)
    payload = json.dumps(task, ensure_ascii=False, indent=2)
    with task_lock(root, task_id, timeout=timeout):
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"Task already exists: {task_id}")
        _atomic_write_text(path, payload, prefix=f".{task_id}.")
    return task


def transition(root, task_id, status, note, owner_confirmed=False, actor=None, *, timeout=None):
    path = task_path(root, task_id)
    with task_lock(root, task_id, timeout=timeout):
        task = json.loads(path.read_text(encoding="utf-8"))
        validate_task_data(task, expected_id=task_id)
        if status not in TRANSITIONS[task["status"]] or not isinstance(note, str) or not note.strip():
            raise ValueError("Invalid transition or missing evidence/note")
        if status in {"Approved", "Done"} and owner_confirmed is not True:
            raise ValueError("Explicit owner confirmation required")
        if actor is not None and (not isinstance(actor, str) or not actor.strip()):
            raise ValueError("Invalid actor")
        task["history"].append(
            dict(
                previous=task["status"],
                next=status,
                note=note,
                actor=actor,
                timestamp=datetime.now(timezone.utc).isoformat(),
                owner_confirmed=owner_confirmed,
            )
        )
        task["status"] = status
        validate_task_data(task, expected_id=task_id)
        payload = json.dumps(task, ensure_ascii=False, indent=2)
        _atomic_write_text(path, payload, prefix=f".{task_id}.")
    return task


def build_parser():
    p = argparse.ArgumentParser(description="Manage structured tasks in an external AIOF workspace.")
    add_workspace_argument(p)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    add_workspace_argument(c, suppress_default=True)
    for name in ("id", "executor", "objective", "scope", "criteria"):
        c.add_argument(name)
    c.add_argument("--reviewer")
    c.add_argument("--lock-timeout", type=float, default=None)
    s = sub.add_parser("status")
    add_workspace_argument(s, suppress_default=True)
    s.add_argument("id")
    s.add_argument("status", choices=TRANSITIONS)
    s.add_argument("note")
    s.add_argument("--owner-confirmed", action="store_true")
    s.add_argument("--actor")
    s.add_argument("--lock-timeout", type=float, default=None)
    ls = sub.add_parser("list")
    add_workspace_argument(ls, suppress_default=True)
    ls.add_argument("--lock-timeout", type=float, default=None)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        if a.cmd == "create":
            result = create(
                root, a.id, a.executor, a.objective, a.scope, a.criteria, a.reviewer,
                timeout=a.lock_timeout,
            )
        elif a.cmd == "status":
            result = transition(
                root, a.id, a.status, a.note, a.owner_confirmed, a.actor,
                timeout=a.lock_timeout,
            )
        else:
            tasks_dir = safe_workspace_path(root, Path("communication") / "tasks")
            result = []
            for f in sorted(tasks_dir.glob("*.json")):
                safe_workspace_path(root, Path("communication") / "tasks" / f.name)
                result.append(read_task(root, f.stem, timeout=a.lock_timeout))
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
