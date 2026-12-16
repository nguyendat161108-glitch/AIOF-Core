"""Validate required workspace files and structured task JSON state."""
import argparse
import json
import sys
from task_manager import TRANSITIONS, task_path
from workspace import add_workspace_argument, resolve_workspace_root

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
            if not (root / name).read_text(encoding="utf-8").strip():
                errors.append(f"Empty: {name}")
        except (OSError, UnicodeError) as exc:
            errors.append(f"Unreadable: {name}: {exc}")
    for path in (root / "communication/tasks").glob("*.json"):
        try:
            task = json.loads(path.read_text(encoding="utf-8"))
            if task_path(root, task["id"]) != path or task["status"] not in TRANSITIONS:
                raise ValueError("Invalid ID or status")
            for key in ("executor", "objective", "scope", "criteria"):
                if not isinstance(task[key], str) or not task[key].strip():
                    raise ValueError("Invalid field: " + key)
            if not isinstance(task["history"], list):
                raise ValueError("Invalid history")
            state = "Pending"
            for entry in task["history"]:
                if not isinstance(entry, dict):
                    raise ValueError("Invalid history entry")
                if entry.get("previous") != state or entry.get("next") not in TRANSITIONS[state]:
                    raise ValueError("Invalid history transition")
                if not isinstance(entry.get("note"), str) or not entry["note"].strip():
                    raise ValueError("Missing history note")
                if entry["next"] in {"Approved", "Done"} and entry.get("owner_confirmed") is not True:
                    raise ValueError("Missing owner confirmation")
                for key in ("actor", "timestamp"):
                    if entry.get(key) is not None and (not isinstance(entry[key], str) or not entry[key].strip()):
                        raise ValueError("Invalid history " + key)
                state = entry["next"]
            if state != task["status"]:
                raise ValueError("History/status mismatch")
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
