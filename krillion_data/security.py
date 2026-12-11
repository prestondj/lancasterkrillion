from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .exceptions import PathSecurityError

_QUESTION_ID_RE = re.compile(r"^question([1-9]\d*)$")


def coerce_date(value: dt.date | str) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError as exc:
            raise PathSecurityError(
                f"Invalid date {value!r}; expected YYYY-MM-DD."
            ) from exc
    raise PathSecurityError(f"Unsupported date type: {type(value).__name__}")


def coerce_question_id(value: int | str) -> tuple[str, int]:
    if isinstance(value, int) and not isinstance(value, bool):
        if value < 1:
            raise PathSecurityError("Question number must be >= 1.")
        return f"question{value}", value

    if isinstance(value, str):
        match = _QUESTION_ID_RE.fullmatch(value.strip())
        if match:
            return value.strip(), int(match.group(1))

    raise PathSecurityError(f"Invalid question identifier: {value!r}")


def safe_resolve(root: Path, *parts: str) -> Path:
    resolved_root = root.resolve()
    target = resolved_root.joinpath(*parts).resolve()
    if not target.is_relative_to(resolved_root):
        raise PathSecurityError(f"Resolved path escapes storage root: {target}")
    return target