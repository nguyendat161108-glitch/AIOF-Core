# AIOF Core

## Concurrency and data integrity

Task writers and readers now share per-task OS locks with bounded timeouts; JSON updates are validated and atomically replaced. Bootstrap publishes a staged skeleton without deleting foreign final-directory data on failure. See [Concurrency semantics and recovery](docs/CONCURRENCY.md) for path boundaries, Windows behavior, retained staging recovery, and limits. Handoff/metrics output writes are not transactional in this release.

Experimental Python tools for multi-agent task workflows, context selection, handoff reports and observed metrics. No external Python dependencies. Python 3.11+ recommended.

## Tests

Run `python -m unittest discover -s tests -v` from the repository root. Tests use synthetic temporary workspaces.

## CLI Workspace Rules

This public source repository is not an operational workspace. All seven CLI scripts require an explicit `--workspace-root` argument:

- `scripts/task_manager.py`
- `scripts/context_builder.py`
- `scripts/bootstrap.py`
- `scripts/handoff.py`
- `scripts/metrics.py`
- `scripts/metrics_analyzer.py`
- `scripts/validate.py`

CLI behavior:

- Core CLIs never infer a workspace root from the current working directory.
- `--workspace-root` must point to an existing external directory containing both `AGENTS.md` and `memory/DECISIONS.md` as workspace markers.
- Any `--workspace-root` equal to or inside the public Core checkout is rejected with an `argparse` error for both reads and writes.
- `--help` works on every command without `--workspace-root`.

Examples (run from any directory against an external workspace `/path/to/workspace`):

```bash
python scripts/validate.py --workspace-root /path/to/workspace
python scripts/task_manager.py list --workspace-root /path/to/workspace
python scripts/task_manager.py --workspace-root /path/to/workspace create TASK-001 Executor "Objective" "Scope" "Criteria"
python scripts/context_builder.py --workspace-root /path/to/workspace --limit 8000
python scripts/bootstrap.py DemoProject --workspace-root /path/to/workspace
python scripts/handoff.py TASK-001 "Result" "Evidence" "None" "Next step" --workspace-root /path/to/workspace
python scripts/metrics.py TASK-001 Executor --input-tokens 100 --output-tokens 50 --workspace-root /path/to/workspace
python scripts/metrics_analyzer.py --workspace-root /path/to/workspace
```

## Library API

Library functions (`create`, `transition`, `build`, `bootstrap`, `report`, `record`, `summarize`, `validate`) still accept a `Path` root directly and work on synthetic temporary directories without workspace marker requirements.

Owner confirmation is a manual convention, not authentication. No autonomous agent coordination or measured token savings are claimed. Public source preview; license decision pending.
