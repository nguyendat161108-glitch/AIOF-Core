import json
from task_manager import ROOT, task_path

def summarize(root):
    path = root / "optimization/METRICS.jsonl"
    totals = {}
    if not path.exists():
        return totals
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        task = json.loads(task_path(root, row["task_id"]).read_text(encoding="utf-8"))
        if task["status"] != "Done":
            continue
        entry = totals.setdefault(task["id"], {"records": 0, "known_tokens": 0, "unknown_records": 0})
        entry["records"] += 1
        if row.get("input_tokens") is None or row.get("output_tokens") is None:
            entry["unknown_records"] += 1
        else:
            entry["known_tokens"] += row["input_tokens"] + row["output_tokens"]
    return totals

if __name__ == "__main__":
    print(json.dumps(summarize(ROOT), indent=2))
