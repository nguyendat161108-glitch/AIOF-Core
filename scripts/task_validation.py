"""Shared structured task schema and history-chain validation rules."""
import re

TASK_ID_RE = re.compile(r"[A-Z][A-Z0-9-]{1,63}")

TRANSITIONS = {
    "Pending": {"Approved", "Blocked"},
    "Approved": {"In progress", "Blocked"},
    "In progress": {"Review", "Blocked"},
    "Review": {"Done", "In progress", "Blocked"},
    "Blocked": {"Pending"},
    "Done": set(),
}


def validate_task_id(task_id):
    """Validate task identifier format and return it."""
    if not isinstance(task_id, str) or not TASK_ID_RE.fullmatch(task_id):
        raise ValueError("Invalid task ID")
    return task_id


def validate_task_data(task, expected_id=None):
    """Validate task object fields, status, and full history chain including owner confirmation."""
    if not isinstance(task, dict):
        raise ValueError("Invalid task object")
    task_id = task.get("id")
    if not isinstance(task_id, str) or not TASK_ID_RE.fullmatch(task_id):
        raise ValueError("Invalid ID or status")
    if expected_id is not None and task_id != expected_id:
        raise ValueError("Invalid ID or status")
    if not isinstance(task.get("status"), str) or task["status"] not in TRANSITIONS:
        raise ValueError("Invalid ID or status")
    for key in ("executor", "objective", "scope", "criteria"):
        val = task.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError("Invalid field: " + key)
    history = task.get("history")
    if not isinstance(history, list):
        raise ValueError("Invalid history")
    state = "Pending"
    for entry in history:
        if not isinstance(entry, dict):
            raise ValueError("Invalid history entry")
        if entry.get("previous") != state or not isinstance(entry.get("next"), str) or entry["next"] not in TRANSITIONS[state]:
            raise ValueError("Invalid history transition")
        note = entry.get("note")
        if not isinstance(note, str) or not note.strip():
            raise ValueError("Missing history note")
        if entry["next"] in {"Approved", "Done"} and entry.get("owner_confirmed") is not True:
            raise ValueError("Missing owner confirmation")
        for key in ("actor", "timestamp"):
            val = entry.get(key)
            if val is not None and (not isinstance(val, str) or not val.strip()):
                raise ValueError("Invalid history " + key)
        state = entry["next"]
    if state != task["status"]:
        raise ValueError("History/status mismatch")
    return task
