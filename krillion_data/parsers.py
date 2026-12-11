from __future__ import annotations

from typing import Protocol

from .exceptions import MalformedQuestionError
from .models import AnswerOption, Category, TierEntry


class TierParser(Protocol):
    def parse(self, raw_text: str, category: Category, source: str = "") -> TierEntry:
        ...


class PipeDelimitedTierParser:
    """Parses multi-line `<Primary>|<Alias1>|<Alias2>|` tier answer files."""

    def parse(self, raw_text: str, category: Category, source: str = "") -> TierEntry:
        options: list[AnswerOption] = []

        for line_no, raw_line in enumerate(raw_text.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#") or line.startswith("Q:"):
                continue
            if line.startswith("A:"):
                line = line[2:].strip()

            aliases = tuple(part.strip() for part in line.split("|") if part.strip())
            if not aliases:
                raise MalformedQuestionError(
                    f"Empty answer entry on line {line_no} of {source or category.filename}"
                )
            options.append(AnswerOption(canonical=aliases[0], aliases=aliases))

        if not options:
            raise MalformedQuestionError(
                f"No answers found in {source or category.filename}"
            )

        return TierEntry(category=category, answers=tuple(options))