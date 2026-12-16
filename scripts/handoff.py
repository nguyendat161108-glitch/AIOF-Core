"""Write immutable, task-linked handoff reports."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from task_manager import read_task
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path


def report(root, task_id, result, evidence, blocker, next_step):
    task = read_task(root, task_id)
    if not all(s.strip() for s in (result, evidence, next_step)):
        raise ValueError("Result, evidence and next step required")
    stamp = datetime.now(timezone.utc)
    folder = safe_workspace_path(root, Path("communication") / "reports")
    folder.mkdir(parents=True, exist_ok=True)
    filename = task_id + "-" + stamp.strftime("%Y%m%dT%H%M%S%fZ") + ".json"
    path = safe_workspace_path(root, Path("communication") / "reports" / filename)
    with path.open("x", encoding="utf-8") as f:
        json.dump(
            dict(
                task_id=task_id,
                status=task["status"],
                timestamp=stamp.isoformat(),
                result=result,
                evidence=evidence,
                blocker=blocker,
                next_step=next_step,
            ),
            f,
            ensure_ascii=False,
            indent=2,
        )
    return path


def build_parser():
    p = argparse.ArgumentParser(description="Write a task-linked handoff report inside an external AIOF workspace.")
    add_workspace_argument(p)
    for name in ("id", "result", "evidence", "blocker", "next_step"):
        p.add_argument(name)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        print(report(root, a.id, a.result, a.evidence, a.blocker, a.next_step))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
