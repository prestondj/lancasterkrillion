from __future__ import annotations

import datetime as dt
import hmac
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from enum import Enum


def default_normalizer(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", "", text.casefold())
    return " ".join(cleaned.split())


class Category(Enum):
    FRESHER = "fresher"
    SECOND_YEAR = "second_year"
    THIRD_YEAR = "third_year"
    MASTERS = "masters"
    DOCTORATE = "doctorate"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()

    @property
    def floor(self) -> int:
        """0-indexed progression order climbing Bowland Tower."""
        return list(Category).index(self)

    @property
    def candidate_filenames(self) -> tuple[str, ...]:
        """Supports both `second_year.txt` and `second year.txt` on disk."""
        spaced = self.value.replace("_", " ")
        if spaced == self.value:
            return (f"{self.value}.txt",)
        return (f"{self.value}.txt", f"{spaced}.txt")

    @classmethod
    def coerce(cls, value: Category | str) -> Category:
        if isinstance(value, cls):
            return value
        normalized = value.strip().lower().replace(" ", "_")
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"Unknown category: {value!r}")


@dataclass(frozen=True, slots=True)
class TierClue:
    """Answer-free projection safe to pass to templates or client responses."""

    category: Category
    prompt: str

    @property
    def floor(self) -> int:
        return self.category.floor

    @property
    def label(self) -> str:
        return self.category.label


@dataclass(frozen=True, slots=True)
class TierEntry:
    """Full parsed representation of a single tier file."""

    category: Category
    prompt: str
    answers: tuple[str, ...]

    def to_clue(self) -> TierClue:
        return TierClue(category=self.category, prompt=self.prompt)

    def matches(
        self,
        guess: str,
        normalizer: Callable[[str], str] = default_normalizer,
    ) -> bool:
        if not isinstance(guess, str) or len(guess) > 200:
            return False
        norm_guess = normalizer(guess)
        if not norm_guess:
            return False

        guess_bytes = norm_guess.encode("utf-8")
        return any(
            hmac.compare_digest(guess_bytes, normalizer(ans).encode("utf-8"))
            for ans in self.answers
        )


@dataclass(frozen=True, slots=True)
class QuestionSet:
    """All 5 academic tiers for a single question folder (e.g. `question1`)."""

    question_id: str
    number: int
    tiers: Mapping[Category, TierEntry]

    def __getitem__(self, category: Category | str) -> TierEntry:
        return self.tiers[Category.coerce(category)]

    def get_entry(self, category: Category | str) -> TierEntry:
        return self[category]

    def get_clue(self, category: Category | str) -> TierClue:
        return self[category].to_clue()

    def check(self, category: Category | str, guess: str) -> bool:
        return self[category].matches(guess)

    def ordered_entries(self) -> tuple[TierEntry, ...]:
        return tuple(self.tiers[cat] for cat in Category if cat in self.tiers)


@dataclass(frozen=True, slots=True)
class DailyChallenge:
    """All questions belonging to a single date (`YYYY-MM-DD`)."""

    date: dt.date
    questions: tuple[QuestionSet, ...]

    def __getitem__(self, key: int | str) -> QuestionSet:
        if isinstance(key, int):
            for q in self.questions:
                if q.number == key:
                    return q
            raise KeyError(f"Question #{key} not found for {self.date.isoformat()}")
        for q in self.questions:
            if q.question_id == key:
                return q
        raise KeyError(f"Question {key!r} not found for {self.date.isoformat()}")

    def __iter__(self) -> Iterator[QuestionSet]:
        return iter(self.questions)

    def __len__(self) -> int:
        return len(self.questions)

    @property
    def primary(self) -> QuestionSet:
        return self[1]