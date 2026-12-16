"""Assemble bounded markdown context from an AIOF workspace."""
import argparse
import re
from workspace import add_workspace_argument, resolve_workspace_root

DEFAULT = ("AGENTS.md", "HANDOFF.md", "LESSONS.md")


def build(root, paths, limit=12000, lesson_sections=()):
    chunks = []
    size = 0
    for name in dict.fromkeys(paths):
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix != ".md":
            raise ValueError(f"Invalid document: {name}")
        with path.open(encoding="utf-8") as f:
            content = f.read() if name == "LESSONS.md" and lesson_sections else f.read(limit + 1)
        if name == "LESSONS.md" and lesson_sections:
            sections = re.split(r"(?m)(?=^## )", content)
            selected = []
            for query in lesson_sections:
                matches = [
                    section
                    for section in sections
                    if section.startswith("## ") and query.casefold() in section.splitlines()[0].casefold()
                ]
                if not matches:
                    raise ValueError("No lesson section matches: " + query)
                selected.extend(matches)
            content = "\n".join(dict.fromkeys(selected))
        chunk = f"\n--- {name} ---\n{content}\n"
        size += len(chunk)
        if size > limit:
            raise ValueError("Context character budget exceeded; select fewer documents")
        chunks.append(chunk)
    return "".join(chunks)


def build_parser():
    parser = argparse.ArgumentParser(description="Build bounded markdown context from an external AIOF workspace.")
    add_workspace_argument(parser)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--limit", type=int, default=12000)
    parser.add_argument("--lesson-section", action="append", default=[])
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.limit <= 0:
        parser.error("limit must be positive")
    root = resolve_workspace_root(parser, args.workspace_root)
    try:
        print(build(root, (*DEFAULT, *args.paths), args.limit, args.lesson_section))
    except (ValueError, OSError, UnicodeError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
