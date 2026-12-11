from __future__ import annotations

from typing import Protocol

from .exceptions import MalformedQuestionError
from .models import Category, TierEntry


class TierParser(Protocol):
    def parse(self, raw_text: str, category: Category, source: str = "") -> TierEntry:
        ...


class KeyValueTierParser:
    """Parses `Q: <prompt>` and `A: <ans1>|<ans2>` tier files."""

    def parse(self, raw_text: str, category: Category, source: str = "") -> TierEntry:
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if len(lines) < 2 or not lines[0].startswith("Q:") or not lines[1].startswith("A:"):
            raise MalformedQuestionError(
                f"Expected 'Q:' and 'A:' lines in {source or category.value}"
            )

        prompt = lines[0][2:].strip()
        answers = tuple(
            ans.strip() for ans in lines[1][2:].split("|") if ans.strip()
        )
        if not prompt or not answers:
            raise MalformedQuestionError(
                f"Empty prompt or answer list in {source or category.value}"
            )

        return TierEntry(category=category, prompt=prompt, answers=answers)