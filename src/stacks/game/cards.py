from typing import Callable, Optional
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ..i18n import _


CARD_LABELS = {
    CardType.CARD_PLUS_2: "+2",
    CardType.CARD_PLUS_4: "+4",
}

SPECIAL_CARD_TYPES = {
    CardType.CARD_PLUS_2,
    CardType.CARD_PLUS_4,
    CardType.CARD_SKIP,
    CardType.CARD_REVERSE,
    CardType.CARD_WILDCARD,
}

COLOR_NAMES = {
    CardColor.BLUE: lambda: _("Blue"),
    CardColor.RED: lambda: _("Red"),
    CardColor.GREEN: lambda: _("Green"),
    CardColor.YELLOW: lambda: _("Yellow"),
}

COLOR_SYMBOLS = {
    CardColor.BLUE: "●",
    CardColor.RED: "▲",
    CardColor.GREEN: "■",
    CardColor.YELLOW: "◆",
}

_COLOR_SORT_ORDER = {
    CardColor.BLUE: 0,
    CardColor.RED: 1,
    CardColor.GREEN: 2,
    CardColor.YELLOW: 3,
}

_TYPE_SORT_ORDER = {
    CardType.CARD_0: 0,
    CardType.CARD_1: 1,
    CardType.CARD_2: 2,
    CardType.CARD_3: 3,
    CardType.CARD_4: 4,
    CardType.CARD_5: 5,
    CardType.CARD_6: 6,
    CardType.CARD_7: 7,
    CardType.CARD_8: 8,
    CardType.CARD_9: 9,
    CardType.CARD_SKIP: 10,
    CardType.CARD_REVERSE: 11,
    CardType.CARD_PLUS_2: 12,
    CardType.CARD_WILDCARD: 13,
    CardType.CARD_PLUS_4: 14,
}


def format_card_type(card_type: Optional[CardType]) -> str:
    if card_type is None or card_type == CardType.CARD_WILDCARD:
        return _("Wildcard")
    if card_type in CARD_LABELS:
        return CARD_LABELS[card_type]
    if card_type == CardType.CARD_REVERSE:
        return _("Reverse")
    if card_type == CardType.CARD_SKIP:
        return _("Skip")
    return card_type.name.replace("CARD_", "")


def format_color(color: Optional[CardColor]) -> str:
    if color is None:
        return _("Wildcard")
    formatter = COLOR_NAMES.get(color)
    return formatter() if formatter is not None else color.name


def format_color_symbol(color: Optional[CardColor]) -> str:
    if color is None:
        return ""
    return COLOR_SYMBOLS.get(color, "")


def format_color_badge(color: Optional[CardColor], *, colorblind: bool = False) -> str:
    if color is None:
        return ""
    name = format_color(color).upper()
    if colorblind:
        symbol = format_color_symbol(color)
        if symbol:
            return f"{symbol} {name}"
    return name


def sort_hand_cards(
    cards: list[Card],
    is_playable: Optional[Callable[[Card], bool]] = None,
) -> list[Card]:
    return sorted(
        cards,
        key=lambda card: (
            0 if (is_playable is None or is_playable(card)) else 1,
            4 if (card.is_wild or card.color is None) else _COLOR_SORT_ORDER.get(card.color, 4),
            _TYPE_SORT_ORDER.get(card.card_type, 99) if card.card_type is not None else 13,
        ),
    )


def format_card(card: Card) -> str:
    name = format_card_type(card.card_type)
    if card.color is not None and not card.is_wild:
        return f"{format_color(card.color)} {name}"
    return name
