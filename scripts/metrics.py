"""Record observed metrics; unknown values remain null."""
import argparse
import json
import math
from datetime import datetime, timezone
from task_manager import ROOT, task_path

def record(root, task_id, agent, input_tokens=None, output_tokens=None, cached_tokens=None, seconds=None, attempts=None):
    task_path(root, task_id).read_text(encoding="utf-8")
    for value in (input_tokens, output_tokens, cached_tokens, attempts):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Counts must be nonnegative integers")
    if seconds is not None and (not math.isfinite(seconds) or seconds < 0):
        raise ValueError("Invalid duration")
    if cached_tokens is not None and input_tokens is not None and cached_tokens > input_tokens:
        raise ValueError("Cached tokens cannot exceed input tokens")
    if not agent.strip():
        raise ValueError("Agent required")
    row = dict(task_id=task_id, agent=agent, timestamp=datetime.now(timezone.utc).isoformat(), input_tokens=input_tokens, output_tokens=output_tokens, cached_tokens=cached_tokens, seconds=seconds, attempts=attempts)
    path = root / "optimization" / "METRICS.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("id")
    p.add_argument("agent")
    for name in ("input-tokens", "output-tokens", "cached-tokens", "attempts"):
        p.add_argument("--" + name, type=int)
    p.add_argument("--seconds", type=float)
    a = p.parse_args()
    try:
        print(json.dumps(record(ROOT, a.id, a.agent, a.input_tokens, a.output_tokens, a.cached_tokens, a.seconds, a.attempts), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        p.exit(1, str(exc) + "\n")
