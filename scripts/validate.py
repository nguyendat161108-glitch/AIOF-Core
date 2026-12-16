"""Validate required workspace files and structured task JSON state."""
import argparse
from pathlib import Path
import sys
from task_manager import read_task, task_path
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path

REQUIRED = (
    "AGENTS.md", "HANDOFF.md", "LESSONS.md", "README.md",
    "core/SYSTEM.md", "core/AGENT_ROLES.md", "core/WORKFLOW.md",
    "core/RULES.md", "memory/GLOBAL_MEMORY.md", "memory/DECISIONS.md",
    "communication/PROTOCOL.md", "communication/TASK_QUEUE.md",
    "optimization/TOKEN_POLICY.md", "optimization/CONTEXT_POLICY.md",
    "quality/ACCEPTANCE_CRITERIA.md", "quality/REVIEW.md",
    "quality/FAILURE_RECOVERY.md", "templates/TASK.md", "templates/REPORT.md",
)


def validate(root):
    errors = []
    for name in REQUIRED:
        try:
            path = safe_workspace_path(root, name)
            if not path.read_text(encoding="utf-8").strip():
                errors.append(f"Empty: {name}")
        except (OSError, UnicodeError, ValueError) as exc:
            errors.append(f"Unreadable: {name}: {exc}")
    try:
        tasks_dir = safe_workspace_path(root, Path("communication") / "tasks")
    except ValueError as exc:
        errors.append(f"Invalid tasks directory: {exc}")
        return errors
    for path in sorted(tasks_dir.glob("*.json")):
        try:
            resolved_path = safe_workspace_path(root, Path("communication") / "tasks" / path.name)
            task = read_task(root, path.stem)
            if task_path(root, task["id"]) != resolved_path:
                raise ValueError("Invalid ID or status")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"Invalid task {path.name}: {exc}")
    return errors


def build_parser():
    p = argparse.ArgumentParser(description="Validate required files and task JSON state in an external AIOF workspace.")
    add_workspace_argument(p)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    errors = validate(root)
    for error in errors:
        print(error)
    print("FAIL" if errors else f"PASS: {len(REQUIRED)} required files")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
