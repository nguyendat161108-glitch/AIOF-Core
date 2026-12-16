"""Shared workspace root validation for AIOF Core CLIs."""
import argparse
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_MARKERS = ("AGENTS.md", "memory/DECISIONS.md")


def add_workspace_argument(parser, *, suppress_default=False):
    """Register --workspace-root on a parser or subparser."""
    kwargs = {
        "dest": "workspace_root",
        "help": "Path to an external AIOF workspace containing AGENTS.md and memory/DECISIONS.md.",
    }
    if suppress_default:
        kwargs["default"] = argparse.SUPPRESS
    else:
        kwargs["default"] = None
    parser.add_argument("--workspace-root", **kwargs)


def resolve_workspace_root(parser, raw_root, *, core_root=CORE_ROOT):
    """Validate an explicit external workspace root or exit via parser.error."""
    if raw_root is None or not str(raw_root).strip():
        parser.error("--workspace-root is required; Core CLIs do not infer a workspace from cwd")
    try:
        root = Path(raw_root).expanduser().resolve()
        core = Path(core_root).expanduser().resolve()
    except (OSError, ValueError) as exc:
        parser.error(f"Invalid --workspace-root {raw_root!r}: {exc}")
    if root == core or root.is_relative_to(core):
        parser.error(f"--workspace-root cannot be inside the public Core checkout: {root}")
    if not root.exists():
        parser.error(f"--workspace-root does not exist: {root}")
    if not root.is_dir():
        parser.error(f"--workspace-root is not a directory: {root}")
    missing = [marker for marker in WORKSPACE_MARKERS if not (root / marker).is_file()]
    if missing:
        parser.error(
            f"--workspace-root is missing required workspace marker(s) ({', '.join(missing)}): {root}"
        )
    return root
