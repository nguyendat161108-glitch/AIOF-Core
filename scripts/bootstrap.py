"""Create a project skeleton without overwriting existing projects."""
import argparse
import os
from pathlib import Path
import re
import tempfile
from locks import DEFAULT_LOCK_TIMEOUT, LockTimeoutError, file_lock
from workspace import add_workspace_argument, resolve_workspace_root, safe_workspace_path

PROJECT_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def project_lock_path(root, name):
    if not isinstance(name, str) or not PROJECT_NAME_RE.fullmatch(name):
        raise ValueError("Invalid project name")
    return safe_workspace_path(root, Path("projects") / ".locks" / f"{name}.lock")


def project_lock(root, name, timeout=None):
    """Acquire the persistent per-project OS advisory lock."""
    return file_lock(project_lock_path(root, name), timeout=timeout, resource_label=f"project {name}")


def bootstrap(root, name, *, timeout=None):
    if not isinstance(name, str) or not PROJECT_NAME_RE.fullmatch(name):
        raise ValueError("Invalid project name")
    parent = safe_workspace_path(root, "projects")
    project = safe_workspace_path(root, Path("projects") / name)
    lock_path = project_lock_path(root, name)
    parent.mkdir(parents=True, exist_ok=True)
    with file_lock(lock_path, timeout=timeout, resource_label=f"project {name}"):
        if project.exists() or project.is_symlink():
            raise FileExistsError(f"Project already exists: {project}")
        staging = Path(tempfile.mkdtemp(prefix=f".staging-{name}-", dir=str(parent)))
        safe_workspace_path(root, Path("projects") / staging.name)
        for filename, content in {
            "PROJECT.md": f"# {name}\n\nObjective: pending confirmation.\n",
            "REQUIREMENTS.md": "# Requirements\n\nPending owner approval.\n",
            "DECISIONS.md": "# Decisions\n",
            "PROGRESS.md": "# Progress\n\nPending.\n",
        }.items():
            (staging / filename).write_text(content, encoding="utf-8")
        if project.exists() or project.is_symlink():
            raise FileExistsError(f"Project already exists: {project}")
        os.rename(staging, project)
    return project


def build_parser():
    p = argparse.ArgumentParser(description="Create a project skeleton inside an external AIOF workspace.")
    add_workspace_argument(p)
    p.add_argument("name")
    p.add_argument("--lock-timeout", type=float, default=None)
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        print(bootstrap(root, a.name, timeout=a.lock_timeout))
    except (ValueError, OSError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
