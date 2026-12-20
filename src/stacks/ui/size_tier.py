from typing import Optional

SIZE_TIER_NORMAL = "normal"
SIZE_TIER_MEDIUM = "medium"
SIZE_TIER_COMPACT = "compact"

SIZE_TIERS = (SIZE_TIER_NORMAL, SIZE_TIER_MEDIUM, SIZE_TIER_COMPACT)

SIZE_TIER_RANK: dict[str, int] = {
    SIZE_TIER_NORMAL: 0,
    SIZE_TIER_MEDIUM: 1,
    SIZE_TIER_COMPACT: 2,
}

WINDOW_TIER_CSS_CLASSES: tuple[str, ...] = (
    "window-medium",
    "window-compact",
)

SCALE_ANIM_CLASSES: tuple[str, ...] = (
    "card-scale-down",
    "card-scale-down-large",
    "card-scale-up",
    "card-scale-up-large",
)

SCALE_ANIM_DURATION_MS = 280


def normalize_size_tier(tier: Optional[str]) -> str:
    if tier in SIZE_TIER_RANK:
        return tier
    return SIZE_TIER_NORMAL


def tighter_size_tier(first: str, second: str) -> str:
    a = normalize_size_tier(first)
    b = normalize_size_tier(second)
    return a if SIZE_TIER_RANK[a] >= SIZE_TIER_RANK[b] else b


def window_tier_css_class(size_tier: str) -> Optional[str]:
    normalized = normalize_size_tier(size_tier)
    if normalized == SIZE_TIER_MEDIUM:
        return "window-medium"
    if normalized == SIZE_TIER_COMPACT:
        return "window-compact"
    return None


def scale_anim_class_for_transition(prev_tier: str, new_tier: str) -> Optional[str]:
    delta = SIZE_TIER_RANK[normalize_size_tier(new_tier)] - SIZE_TIER_RANK[normalize_size_tier(prev_tier)]
    if delta == 1:
        return "card-scale-down"
    if delta >= 2:
        return "card-scale-down-large"
    if delta == -1:
        return "card-scale-up"
    if delta <= -2:
        return "card-scale-up-large"
    return None
