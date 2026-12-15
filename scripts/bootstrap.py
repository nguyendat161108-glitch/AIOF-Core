"""Create a project skeleton without overwriting existing projects."""
import argparse
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name")
    a = p.parse_args()
    try:
        print(bootstrap(ROOT, a.name))
    except (ValueError, OSError) as exc:
        p.exit(1, str(exc) + "\n")
