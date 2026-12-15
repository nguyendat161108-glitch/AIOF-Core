from pathlib import Path
import argparse
import re

ROOT = Path(__file__).resolve().parents[1]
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
                matches = [section for section in sections if section.startswith("## ") and query.casefold() in section.splitlines()[0].casefold()]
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

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--limit", type=int, default=12000)
    parser.add_argument("--lesson-section", action="append", default=[])
    args = parser.parse_args()
    if args.limit <= 0:
        parser.error("limit must be positive")
    try:
        print(build(ROOT, (*DEFAULT, *args.paths), args.limit, args.lesson_section))
    except (ValueError, OSError, UnicodeError) as exc:
        parser.exit(1, f"{exc}\n")
