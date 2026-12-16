"""Manage structured tasks locally; Git synchronization is explicit."""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from workspace import add_workspace_argument, resolve_workspace_root

ROOT = Path(__file__).resolve().parents[1]
TRANSITIONS = {
    "Pending": {"Approved", "Blocked"},
    "Approved": {"In progress", "Blocked"},
    "In progress": {"Review", "Blocked"},
    "Review": {"Done", "In progress", "Blocked"},
    "Blocked": {"Pending"},
    "Done": set(),
}


def task_path(root, task_id):
    if not re.fullmatch(r"[A-Z][A-Z0-9-]{1,63}", task_id):
        raise ValueError("Invalid task ID")
    return root / "communication" / "tasks" / (task_id + ".json")


def create(root, task_id, executor, objective, scope, criteria, reviewer=None):
    if not all(s.strip() for s in (executor, objective, scope, criteria)):
        raise ValueError("Required fields cannot be empty")
    path = task_path(root, task_id)
    path.parent.mkdir(parents=True, exist_ok=True)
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
    with path.open("x", encoding="utf-8") as f:
        json.dump(task, f, ensure_ascii=False, indent=2)
    return task


def transition(root, task_id, status, note, owner_confirmed=False, actor=None):
    path = task_path(root, task_id)
    task = json.loads(path.read_text(encoding="utf-8"))
    if status not in TRANSITIONS[task["status"]] or not note.strip():
        raise ValueError("Invalid transition or missing evidence/note")
    if status in {"Approved", "Done"} and not owner_confirmed:
        raise ValueError("Explicit owner confirmation required")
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
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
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
    s = sub.add_parser("status")
    add_workspace_argument(s, suppress_default=True)
    s.add_argument("id")
    s.add_argument("status", choices=TRANSITIONS)
    s.add_argument("note")
    s.add_argument("--owner-confirmed", action="store_true")
    s.add_argument("--actor")
    ls = sub.add_parser("list")
    add_workspace_argument(ls, suppress_default=True)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        if a.cmd == "create":
            result = create(root, a.id, a.executor, a.objective, a.scope, a.criteria, a.reviewer)
        elif a.cmd == "status":
            result = transition(root, a.id, a.status, a.note, a.owner_confirmed, a.actor)
        else:
            result = [
                json.loads(f.read_text(encoding="utf-8"))
                for f in sorted((root / "communication/tasks").glob("*.json"))
            ]
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
