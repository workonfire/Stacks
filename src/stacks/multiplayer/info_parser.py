from dataclasses import dataclass
import re
from typing import Optional
from ..game.feedback import (
    format_draw_message,
    format_pass_message,
    format_skip_accepted_message,
)
from ..i18n import _

_DREW_MULTIPLE_RE = re.compile(r"^(.+?)\s+drew\s+(\d+)\s+cards$", re.IGNORECASE)
_SKIPPED_TURNS_RE = re.compile(r"^(.+?)\s+was skipped for (\d+) turns?$", re.IGNORECASE)
_SKIPPED_PLAYERS_RE = re.compile(
    r"^(\d+)\s+turns? were skipped starting with (.+?)$",
    re.IGNORECASE,
)


@dataclass(slots=True)
class MultiplayerInfoFeedback:
    kind: str  # "draw", "pass", "skip", "ended", "left"
    message: str
    icon_name: str
    style: str
    actor: str = ""
    count: int = 1
    is_penalty: bool = False


def parse_multiplayer_info(
    message: str,
    you_name: str = "",
) -> Optional[MultiplayerInfoFeedback]:
    stripped = message.strip().rstrip(".")
    lower = stripped.lower()
    you_key = you_name.lower()

    def _is_you(actor: str) -> bool:
        return bool(you_key and actor and actor.lower() == you_key)

    if lower.endswith(" drew a card"):
        actor = stripped[: -len(" drew a card")].strip()
        banner = format_draw_message(actor, 1, is_you=_is_you(actor)) if actor else message
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=1)

    if (drew_multi := _DREW_MULTIPLE_RE.match(stripped)) is not None:
        actor = drew_multi.group(1).strip()
        count = int(drew_multi.group(2))
        banner = format_draw_message(actor, count, is_you=_is_you(actor))
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=count)

    if lower.endswith(" passed"):
        actor = stripped[: -len(" passed")].strip()
        banner = format_pass_message(actor, is_you=_is_you(actor)) if actor else message
        return MultiplayerInfoFeedback("pass", banner, "dialog-information-symbolic", "neutral", actor)

    if (skipped_turns_match := _SKIPPED_TURNS_RE.match(stripped)) is not None:
        actor = skipped_turns_match.group(1).strip()
        count = int(skipped_turns_match.group(2))
        banner = format_skip_accepted_message(
            actor, count, skip_multiple_turns=True, is_you=_is_you(actor)
        )
        return MultiplayerInfoFeedback("skip", banner, "forbidden-symbolic", "skip", actor, count=count)

    if (skipped_players_match := _SKIPPED_PLAYERS_RE.match(stripped)) is not None:
        count = int(skipped_players_match.group(1))
        actor = skipped_players_match.group(2).strip()
        banner = format_skip_accepted_message(
            actor, count, skip_multiple_players=True, is_you=_is_you(actor)
        )
        return MultiplayerInfoFeedback("skip", banner, "forbidden-symbolic", "skip", actor, count=count)

    if lower.endswith(" was skipped"):
        actor = stripped[: -len(" was skipped")].strip()
        banner = format_skip_accepted_message(actor, 1, is_you=_is_you(actor)) if actor else message
        return MultiplayerInfoFeedback("skip", banner, "forbidden-symbolic", "skip", actor, count=1)

    if stripped == "Game ended because fewer than two players remain":
        return MultiplayerInfoFeedback(
            "ended",
            _("Game ended because fewer than two players remain."),
            "dialog-information-symbolic",
            "skip",
        )

    if stripped == "Game ended because no human players remain":
        return MultiplayerInfoFeedback(
            "ended",
            _("Game ended because no human players remain."),
            "dialog-information-symbolic",
            "skip",
        )

    if " left " in lower:
        actor, _sep, room = stripped.partition(" left ")
        banner = (
            _("{name} left {room}.").format(name=actor.strip(), room=room.strip())
            if actor.strip() and room.strip()
            else message
        )
        return MultiplayerInfoFeedback("left", banner, "dialog-information-symbolic", "skip", actor.strip())

    return None
