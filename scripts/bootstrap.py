"""Create a project skeleton without overwriting existing projects."""
import argparse
import re
import shutil
from workspace import add_workspace_argument, resolve_workspace_root


def bootstrap(root, name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("Invalid project name")
    parent = root / "projects"
    parent.mkdir(exist_ok=True)
    project = parent / name
    project.mkdir(exist_ok=False)
    try:
        for filename, content in {
            "PROJECT.md": f"# {name}\n\nObjective: pending confirmation.\n",
            "REQUIREMENTS.md": "# Requirements\n\nPending owner approval.\n",
            "DECISIONS.md": "# Decisions\n",
            "PROGRESS.md": "# Progress\n\nPending.\n",
        }.items():
            (project / filename).write_text(content, encoding="utf-8")
    except OSError:
        shutil.rmtree(project)
        raise
    return project


def build_parser():
    p = argparse.ArgumentParser(description="Create a project skeleton inside an external AIOF workspace.")
    add_workspace_argument(p)
    p.add_argument("name")
    return p


def main(argv=None):
    p = build_parser()
    a = p.parse_args(argv)
    root = resolve_workspace_root(p, a.workspace_root)
    try:
        print(bootstrap(root, a.name))
    except (ValueError, OSError) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
