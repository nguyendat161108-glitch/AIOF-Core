# Concurrency and Data Integrity (AIOF Core)

## Locking Semantics

- **Per-task locks**: `scripts/task_manager.py` acquires an exclusive OS advisory lock on `communication/tasks/.locks/<TASK_ID>.lock` via `scripts/locks.py` (`fcntl.flock` on POSIX, `msvcrt.locking` byte-0 on Windows) combined with an in-process `threading.Lock`.
- **Per-project locks**: `scripts/bootstrap.py` acquires an exclusive OS advisory lock on `projects/.locks/<PROJECT>.lock`.
- **Lock ordering**: Locks are acquired *before* reading, checking existence, validating state/history, or writing.
- **Persistent lock files**: Lock files are never unlinked, avoiding inode-race bugs where concurrent processes lock different inodes for the same path. When a lock holder exits or crashes (or is killed), the OS kernel automatically releases its advisory lock.
- **Disjoint independence**: Distinct task IDs and project names use separate lock files and run concurrently without blocking each other.
- **Bounded timeout**: Locks default to `DEFAULT_LOCK_TIMEOUT = 10.0` seconds (configurable via `timeout=` in library APIs or `--lock-timeout` on `task_manager.py` `create`/`status` and `bootstrap.py`). Contention past the deadline raises `LockTimeoutError` (subclass of `TimeoutError` and `OSError`) with actionable guidance.

## Atomic Publication & Validation

- **Task create & transition**: `scripts/task_manager.py` validates inputs and the full task object (`id`, required fields, `status`, and the entire `history` chain including `owner_confirmed` on `Approved`/`Done`) via `scripts/task_validation.py`, serializes complete JSON, writes to a unique same-directory temporary file (`tempfile.mkstemp`), flushes and calls `os.fsync`, closes the file, and publishes via `os.replace`. On failure, only the caller's own temporary file is cleaned up and existing task bytes remain untouched.
- **Cooperating readers**: `read_task(root, task_id, timeout=...)` takes the same task lock and returns a validated snapshot. `list`, `validate`, `handoff`, `metrics` and `metrics_analyzer` use it. Each task snapshot is protected; a multi-task listing or summary is not a point-in-time transaction. Direct file access outside this protocol can encounter transient Windows sharing errors, or prevent replacement; callers must not infer success after an error.
- **Project bootstrap**: `scripts/bootstrap.py` creates a unique staging directory (`projects/.staging-<name>-...`), writes the skeleton files there, verifies the final `projects/<name>` path is still absent, and publishes via `os.rename`. On failure, pre-existing or foreign files in `projects/<name>` are never deleted, and the staging directory is retained for manual inspection.

## Path Boundary & Core Isolation

- `scripts/workspace.py` provides `safe_workspace_path(root, relative)`, which resolves `root`, `CORE_ROOT`, and the target path, verifying the target stays inside the resolved workspace root and outside the current public Core checkout (`CORE_ROOT`), even if the workspace root is a private ancestor directory of Core.
- `safe_workspace_path` is enforced for task JSON/lock paths, bootstrap directories/locks/staging, validator required files and task glob, handoff reports, metrics output, and `context_builder.py` markdown reads.
- CLI entrypoints continue to enforce `WORKSPACE_MARKERS` via `resolve_workspace_root`, while library functions continue to accept synthetic temporary directories without markers.
- Equivalent Windows normal/extended (`\\?\`) path forms are normalized before containment checks. Existing junction/symlink escapes are rejected; this does not make path checks a sandbox against live filesystem manipulation.

## Explicit Limits & Non-Guarantees

- **No multi-call transactions**: Task `create`/`transition` and Bootstrap publish complete replacements/directories. Sequences of calls are not transactions. Handoff report creation and metrics append retain their earlier write behavior; this release does not provide atomic publication, crash recovery or concurrent append guarantees for those outputs.
- **No stale-client intent guarantee**: There are no optimistic revision/ETag tokens. A client acting on stale state will fail with `ValueError` if the requested transition is no longer valid, or succeed if the transition remains valid from the current state.
- **Trusted local filesystem boundary**: Guarantees assume a trusted, stable local filesystem. There is no protection against malicious live path swaps (TOCTOU between path resolution and file open), other clones of Core outside `CORE_ROOT`, or non-cooperating writers that bypass Core scripts and locks.
- **Not distributed or power-loss-proof**: Advisory locks apply to local OS kernels only (not guaranteed across network filesystems like NFS/SMB), and `fsync`/`os.replace` does not constitute a power-loss-proof database transaction.

## Failure Recovery

- **Lock timeout (`LockTimeoutError`)**: Confirm whether another worker is actively running. If a previous process hung, wait for it or terminate the stuck process and retry; the OS releases advisory locks on exit. Do not delete lock files while processes may be active.
- **Failed `bootstrap`**: Inspect the retained `projects/.staging-<name>-...` directory, salvage or remove it manually, and ensure `projects/<name>` contains only expected files before retrying.
- **Corrupt task JSON or history**: `transition` refuses to modify corrupt tasks. Inspect and repair the JSON file (or restore from Git) and verify with `python scripts/validate.py --workspace-root <workspace>`.

## Test Commands

- Run the full suite:
  `python -m unittest discover -s tests -v`
- Run concurrency and integrity tests:
  `python -m unittest discover -s tests -p test_concurrency.py -v`
- Run reliability tests:
  `python -m unittest discover -s tests -p test_reliability.py -v`
