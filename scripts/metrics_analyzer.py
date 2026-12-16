"""Summarize observed metrics for Done tasks."""
import argparse
import json
from task_manager import read_task
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path


def summarize(root):
    path = safe_workspace_path(root, "optimization/METRICS.jsonl")
    totals = {}
    if not path.exists():
        return totals
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        task = read_task(root, row["task_id"])
        if task["status"] != "Done":
            continue
        entry = totals.setdefault(task["id"], {"records": 0, "known_tokens": 0, "unknown_records": 0})
        entry["records"] += 1
        if row.get("input_tokens") is None or row.get("output_tokens") is None:
            entry["unknown_records"] += 1
        else:
            entry["known_tokens"] += row["input_tokens"] + row["output_tokens"]
    return totals


def build_parser():
    p = argparse.ArgumentParser(description="Summarize observed metrics for Done tasks in an external AIOF workspace.")
    add_workspace_argument(p)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        print(json.dumps(summarize(root), indent=2))
    except (ValueError, OSError, KeyError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
