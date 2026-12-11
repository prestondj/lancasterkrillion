#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse
import datetime as dt
import re

from krillion_data import Category, KrillionDataError, KrillionDataHandler
from krillion_data.security import coerce_date, safe_resolve

QUESTIONS_PER_DAY = 5

_SECTION_RE = re.compile(
    r"/beginsection\{([A-Za-z_ ]+)\}\s*(.*?)\s*/endsection\{\1\}",
    re.DOTALL | re.IGNORECASE,
)


class ParseFormatError(ValueError):
    """Raised when the pasted section block is incomplete or malformed."""


def parse_question_block(raw_blob: str) -> dict[Category, list[tuple[str, ...]]]:
    """Parse one question's `/beginsection{CATEGORY} ... /endsection{CATEGORY}` paste."""
    matches = list(_SECTION_RE.finditer(raw_blob))
    if not matches:
        raise ParseFormatError(
            "No /beginsection{CATEGORY} ... /endsection{CATEGORY} blocks found."
        )

    leftover = _SECTION_RE.sub("", raw_blob).strip()
    if leftover:
        first_line = leftover.splitlines()[0][:80]
        raise ParseFormatError(f"Unexpected text outside sections: {first_line!r}")

    parsed: dict[Category, list[tuple[str, ...]]] = {}

    for match in matches:
        raw_cat = match.group(1).strip()
        try:
            category = Category.coerce(raw_cat)
        except ValueError as exc:
            raise ParseFormatError(f"Unknown section category: {raw_cat!r}") from exc

        if category in parsed:
            raise ParseFormatError(f"Duplicate section for {category.name}")

        entries: list[tuple[str, ...]] = []
        for idx, raw_line in enumerate(match.group(2).splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            aliases = tuple(part.strip() for part in line.split("|") if part.strip())
            if not aliases:
                raise ParseFormatError(
                    f"{category.name} line {idx} contains no valid answers."
                )
            entries.append(aliases)

        if not entries:
            raise ParseFormatError(f"{category.name} section is empty.")

        parsed[category] = entries

    missing = [cat.name for cat in Category if cat not in parsed]
    if missing:
        raise ParseFormatError(f"Missing section(s): {', '.join(missing)}")

    return parsed


def read_section_block() -> str:
    print(
        "Paste the /beginsection{...} answer block below.\n"
        "Type END on its own line (or press Ctrl+D) when finished:\n",
        file=sys.stderr,
    )
    buffer: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip() == "END":
            break
        buffer.append(line)
    return "\n".join(buffer)


def write_question(
    root_dir: Path,
    target_date: dt.date,
    question_num: int,
    prompt: str,
    tiers: dict[Category, list[tuple[str, ...]]],
    *,
    force: bool = False,
) -> Path:
    q_dir = safe_resolve(root_dir, target_date.isoformat(), f"question{question_num}")
    if q_dir.exists() and not force:
        raise FileExistsError(
            f"{q_dir} already exists. Re-run with --force to overwrite."
        )

    q_dir.mkdir(parents=True, exist_ok=True)
    prompt_path = safe_resolve(q_dir, "question.txt")
    prompt_path.write_text(f"{prompt.strip()}\n", encoding="utf-8")

    for category in Category:
        lines = ["|".join(aliases) for aliases in tiers[category]]
        tier_path = safe_resolve(q_dir, category.filename)
        tier_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return q_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build daily Lancaster Krillion question files interactively."
    )
    parser.add_argument(
        "date",
        nargs="?",
        default=dt.date.today().isoformat(),
        help="Challenge date in YYYY-MM-DD format (defaults to today)",
    )
    parser.add_argument(
        "-q", "--question",
        type=int,
        choices=range(1, QUESTIONS_PER_DAY + 1),
        help="Create only a single question number (1-5) instead of all 5",
    )
    parser.add_argument(
        "-r", "--root",
        default=str(PROJECT_ROOT / "krillion_questions"),
        help="Questions root directory (default: <project_root>/krillion_questions)",
    )
    parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="Overwrite existing question folder(s)",
    )
    args = parser.parse_args()

    try:
        target_date = coerce_date(args.date)
        root_path = Path(args.root)
        question_nums = [args.question] if args.question else list(range(1, QUESTIONS_PER_DAY + 1))

        for q_num in question_nums:
            print(f"\n=== Question {q_num} ({target_date.isoformat()}) ===", file=sys.stderr)
            prompt = ""
            while not prompt:
                prompt = input(f"Enter Question {q_num} prompt: ").strip()

            raw_blob = read_section_block()
            parsed_tiers = parse_question_block(raw_blob)
            q_dir = write_question(
                root_path,
                target_date,
                q_num,
                prompt,
                parsed_tiers,
                force=args.force,
            )

            handler = KrillionDataHandler(root_path, use_cache=False)
            q_set = handler.get_question(target_date, q_num)
            counts = ", ".join(
                f"{cat.name}: {len(q_set[cat])}" for cat in Category
            )
            print(f"Saved {q_dir} ({counts})")

    except (ParseFormatError, FileExistsError, KrillionDataError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()