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
        """1-indexed tower level (1 = Fresher, 5 = Doctorate)."""
        return list(Category).index(self) + 1

    @property
    def filename(self) -> str:
        return f"{self.value}.txt"

    @property
    def candidate_filenames(self) -> tuple[str, ...]:
        spaced = self.value.replace("_", " ")
        if spaced == self.value:
            return (self.filename,)
        return (self.filename, f"{spaced}.txt")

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
class AnswerOption:
    """One accepted answer entry (primary display name + accepted aliases)."""

    canonical: str
    aliases: tuple[str, ...]

    def matches(
        self,
        norm_guess_bytes: bytes,
        normalizer: Callable[[str], str] = default_normalizer,
    ) -> bool:
        return any(
            hmac.compare_digest(norm_guess_bytes, normalizer(alias).encode("utf-8"))
            for alias in self.aliases
        )


@dataclass(frozen=True, slots=True)
class TierEntry:
    """All accepted answers belonging to one rarity tier of a question."""

    category: Category
    answers: tuple[AnswerOption, ...]

    def __len__(self) -> int:
        return len(self.answers)

    def match(
        self,
        guess: str,
        normalizer: Callable[[str], str] = default_normalizer,
    ) -> AnswerOption | None:
        if not isinstance(guess, str) or len(guess) > 200:
            return None
        norm_guess = normalizer(guess)
        if not norm_guess:
            return None

        guess_bytes = norm_guess.encode("utf-8")
        for option in self.answers:
            if option.matches(guess_bytes, normalizer):
                return option
        return None


@dataclass(frozen=True, slots=True)
class QuestionClue:
    """Answer-free projection safe to pass to templates or frontend."""

    question_id: str
    number: int
    prompt: str
    tier_counts: Mapping[Category, int]


@dataclass(frozen=True, slots=True)
class GuessResult:
    """Server-side evaluation result for a single player guess."""

    matched: bool
    category: Category | None = None
    canonical_answer: str | None = None

    @property
    def floor(self) -> int:
        return self.category.floor if self.category else 0


@dataclass(frozen=True, slots=True)
class QuestionSet:
    """One daily question with its prompt and all 5 rarity tiers of answers."""

    question_id: str
    number: int
    prompt: str
    tiers: Mapping[Category, TierEntry]

    def __getitem__(self, category: Category | str) -> TierEntry:
        return self.tiers[Category.coerce(category)]

    def to_clue(self) -> QuestionClue:
        return QuestionClue(
            question_id=self.question_id,
            number=self.number,
            prompt=self.prompt,
            tier_counts={cat: len(entry) for cat, entry in self.tiers.items()},
        )

    def evaluate_guess(
        self,
        guess: str,
        normalizer: Callable[[str], str] = default_normalizer,
    ) -> GuessResult:
        """Check guess against all tiers (rarest first) and return the match."""
        for category in reversed(tuple(Category)):
            entry = self.tiers.get(category)
            if entry is None:
                continue
            matched_option = entry.match(guess, normalizer)
            if matched_option is not None:
                return GuessResult(
                    matched=True,
                    category=category,
                    canonical_answer=matched_option.canonical,
                )
        return GuessResult(matched=False)


@dataclass(frozen=True, slots=True)
class DailyChallenge:
    """All 5 questions for a single date (`YYYY-MM-DD`)."""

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