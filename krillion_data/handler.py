from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .exceptions import ChallengeNotFoundError, MalformedQuestionError, PathSecurityError
from .models import Category, DailyChallenge, GuessResult, QuestionClue, QuestionSet, TierEntry
from .parsers import PipeDelimitedTierParser, TierParser
from .security import coerce_date, coerce_question_id, safe_resolve

_QUESTION_DIR_RE = re.compile(r"^question([1-9]\d*)$")


class KrillionDataHandler:
    """Instantiable, modular data handler for daily Lancaster Krillion files."""

    def __init__(
        self,
        root_dir: str | Path = "krillion_questions",
        *,
        parser: TierParser | None = None,
        required_categories: tuple[Category, ...] = tuple(Category),
        use_cache: bool = True,
    ) -> None:
        self._root = Path(root_dir).resolve()
        self._parser: TierParser = parser or PipeDelimitedTierParser()
        self._required_categories = required_categories
        self._use_cache = use_cache
        self._cache: dict[dt.date, DailyChallenge] = {}

    @property
    def root_dir(self) -> Path:
        return self._root

    def __getitem__(self, day: dt.date | str) -> DailyChallenge:
        return self.get_day(day)

    def __contains__(self, day: dt.date | str) -> bool:
        return self.has_day(day)

    def clear_cache(self) -> None:
        self._cache.clear()

    def available_dates(self) -> list[dt.date]:
        if not self._root.is_dir():
            return []
        dates: list[dt.date] = []
        for entry in self._root.iterdir():
            if not entry.is_dir():
                continue
            try:
                dates.append(coerce_date(entry.name))
            except PathSecurityError:
                continue
        return sorted(dates)

    def has_day(self, day: dt.date | str) -> bool:
        try:
            target_date = coerce_date(day)
            day_dir = safe_resolve(self._root, target_date.isoformat())
        except PathSecurityError:
            return False
        return day_dir.is_dir()

    def today(self) -> DailyChallenge:
        return self.get_day(dt.date.today())

    def get_day(self, day: dt.date | str) -> DailyChallenge:
        target_date = coerce_date(day)
        if self._use_cache and target_date in self._cache:
            return self._cache[target_date]

        day_dir = safe_resolve(self._root, target_date.isoformat())
        if not day_dir.is_dir():
            raise ChallengeNotFoundError(
                f"No challenge directory found for {target_date.isoformat()}"
            )

        question_dirs: list[tuple[int, str, Path]] = []
        for entry in day_dir.iterdir():
            if not entry.is_dir():
                continue
            match = _QUESTION_DIR_RE.fullmatch(entry.name)
            if match:
                q_path = safe_resolve(day_dir, entry.name)
                question_dirs.append((int(match.group(1)), entry.name, q_path))

        if not question_dirs:
            raise ChallengeNotFoundError(
                f"No question folders found for {target_date.isoformat()}"
            )

        question_dirs.sort(key=lambda item: item[0])
        questions = tuple(
            self._load_question(q_id, q_num, q_path)
            for q_num, q_id, q_path in question_dirs
        )

        challenge = DailyChallenge(date=target_date, questions=questions)
        if self._use_cache:
            self._cache[target_date] = challenge
        return challenge

    def get_question(
        self, day: dt.date | str, question: int | str = 1
    ) -> QuestionSet:
        qid, _ = coerce_question_id(question)
        challenge = self.get_day(day)
        try:
            return challenge[qid]
        except KeyError as exc:
            raise ChallengeNotFoundError(str(exc)) from exc

    def get_clue(
        self, day: dt.date | str, question: int | str = 1
    ) -> QuestionClue:
        return self.get_question(day, question).to_clue()

    def check_guess(
        self, day: dt.date | str, guess: str, question: int | str = 1
    ) -> GuessResult:
        return self.get_question(day, question).evaluate_guess(guess)

    def _load_question(
        self, question_id: str, number: int, question_dir: Path
    ) -> QuestionSet:
        prompt = self._load_prompt(question_dir)
        tiers: dict[Category, TierEntry] = {}
        for category in self._required_categories:
            tiers[category] = self._load_tier(question_dir, category)
        return QuestionSet(
            question_id=question_id,
            number=number,
            prompt=prompt,
            tiers=tiers,
        )

    def _load_prompt(self, question_dir: Path) -> str:
        prompt_path = safe_resolve(question_dir, "question.txt")
        if not prompt_path.is_file():
            raise ChallengeNotFoundError(f"Missing question.txt in {question_dir.name}")
        prompt = prompt_path.read_text(encoding="utf-8").strip()
        if prompt.startswith("Q:"):
            prompt = prompt[2:].strip()
        if not prompt:
            raise MalformedQuestionError(f"Empty prompt in {prompt_path}")
        return prompt

    def _load_tier(self, question_dir: Path, category: Category) -> TierEntry:
        for filename in category.candidate_filenames:
            candidate = safe_resolve(question_dir, filename)
            if candidate.is_file():
                raw = candidate.read_text(encoding="utf-8")
                return self._parser.parse(raw, category, source=str(candidate))

        raise ChallengeNotFoundError(
            f"Missing {category.filename} in {question_dir.name}"
        )