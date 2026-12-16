"""Record observed metrics; unknown values remain null."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from task_manager import read_task
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path


def record(root, task_id, agent, input_tokens=None, output_tokens=None, cached_tokens=None, seconds=None, attempts=None):
    read_task(root, task_id)
    for value in (input_tokens, output_tokens, cached_tokens, attempts):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("Counts must be nonnegative integers")
    if seconds is not None and (not math.isfinite(seconds) or seconds < 0):
        raise ValueError("Invalid duration")
    if cached_tokens is not None and input_tokens is not None and cached_tokens > input_tokens:
        raise ValueError("Cached tokens cannot exceed input tokens")
    if not agent.strip():
        raise ValueError("Agent required")
    row = dict(
        task_id=task_id,
        agent=agent,
        timestamp=datetime.now(timezone.utc).isoformat(),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        seconds=seconds,
        attempts=attempts,
    )
    path = safe_workspace_path(root, Path("optimization") / "METRICS.jsonl")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def build_parser():
    p = argparse.ArgumentParser(description="Record observed metrics for a task in an external AIOF workspace.")
    add_workspace_argument(p)
    p.add_argument("id")
    p.add_argument("agent")
    for name in ("input-tokens", "output-tokens", "cached-tokens", "attempts"):
        p.add_argument("--" + name, type=int)
    p.add_argument("--seconds", type=float)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        print(
            json.dumps(
                record(
                    root,
                    a.id,
                    a.agent,
                    a.input_tokens,
                    a.output_tokens,
                    a.cached_tokens,
                    a.seconds,
                    a.attempts,
                ),
                ensure_ascii=False,
            )
        )
    except (ValueError, OSError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
