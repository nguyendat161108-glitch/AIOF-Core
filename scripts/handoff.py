"""Write immutable, task-linked handoff reports."""
import argparse
import json
from datetime import datetime, timezone
from task_manager import ROOT, task_path

def report(root, task_id, result, evidence, blocker, next_step):
    task = json.loads(task_path(root, task_id).read_text(encoding="utf-8"))
    if not all(s.strip() for s in (result, evidence, next_step)):
        raise ValueError("Result, evidence and next step required")
    stamp = datetime.now(timezone.utc)
    folder = root / "communication" / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (task_id + "-" + stamp.strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    with path.open("x", encoding="utf-8") as f:
        json.dump(dict(task_id=task_id, status=task["status"], timestamp=stamp.isoformat(), result=result, evidence=evidence, blocker=blocker, next_step=next_step), f, ensure_ascii=False, indent=2)
    return path

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("id", "result", "evidence", "blocker", "next_step"):
        p.add_argument(name)
    a = p.parse_args()
    try:
        print(report(ROOT, a.id, a.result, a.evidence, a.blocker, a.next_step))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, str(exc) + "\n")
