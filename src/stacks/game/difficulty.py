from typing import Any, Optional

from ..i18n import _
from ..settings import AI_DIFFICULTY_OPTIONS, normalize_ai_difficulty


def ai_difficulty_labels() -> list[str]:
    return [
        _("Easy"),
        _("Medium"),
        _("Hard"),
    ]


def format_ai_difficulty(value: Any) -> Optional[str]:
    normalized = normalize_ai_difficulty(value, default=None)
    if normalized == "easy":
        return _("Easy")
    if normalized == "medium":
        return _("Medium")
    if normalized == "hard":
        return _("Hard")
    return None


def ai_difficulty_css_class(value: Any) -> Optional[str]:
    normalized = normalize_ai_difficulty(value, default=None)
    if normalized in AI_DIFFICULTY_OPTIONS:
        return f"difficulty-{normalized}"
    return None
