"""Shared workspace root validation and safe path resolution for AIOF Core CLIs."""
import argparse
import os
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_MARKERS = ("AGENTS.md", "memory/DECISIONS.md")


def canonical_path(value):
    """Resolve links and normalize equivalent Windows extended-path spellings."""
    resolved = Path(value).expanduser().resolve()
    text = str(resolved)
    if os.name == "nt":
        if text.startswith("\\\\?\\UNC\\"):
            return Path("\\\\" + text[8:])
        if text.startswith("\\\\?\\") and len(text) > 6 and text[5:7] == ":\\":
            return Path(text[4:])
    return resolved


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
        root = canonical_path(raw_root)
        core = canonical_path(core_root)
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


def safe_workspace_path(root, relative, *, core_root=CORE_ROOT):
    """Resolve relative inside root and ensure it stays inside root and outside core_root."""
    if relative is None:
        raise ValueError("Relative path cannot be None")
    rel_text = str(relative)
    if not rel_text.strip():
        raise ValueError("Relative path cannot be empty")
    rel_path = Path(relative)
    if rel_path.is_absolute() or rel_path.drive or rel_path.root:
        raise ValueError(f"Path must be relative to workspace root: {relative}")
    try:
        resolved_root = canonical_path(root)
        resolved_core = canonical_path(core_root)
        resolved_target = canonical_path(resolved_root / rel_path)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ValueError(f"Invalid workspace path {relative!r}: {exc}") from exc
    if resolved_root == resolved_core or resolved_root.is_relative_to(resolved_core):
        raise ValueError(f"Workspace root cannot be inside the public Core checkout: {resolved_root}")
    if resolved_target != resolved_root and not resolved_target.is_relative_to(resolved_root):
        raise ValueError(f"Path escapes workspace root: {relative} ({resolved_target} outside {resolved_root})")
    if resolved_target == resolved_core or resolved_target.is_relative_to(resolved_core):
        raise ValueError(f"Path cannot be inside the public Core checkout: {relative}")
    return resolved_target
