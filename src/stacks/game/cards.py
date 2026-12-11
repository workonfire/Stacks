from typing import Optional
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


def format_card(card: Card) -> str:
    name = format_card_type(card.card_type)
    if card.color is not None and not card.is_wild:
        return f"{format_color(card.color)} {name}"
    return name
