import re
from dataclasses import dataclass, field
from typing import Any, Optional
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from .cards import format_card, format_card_type, format_color
from ..i18n import _, _n

_DREW_MULTIPLE_RE = re.compile(r"^(.+?)\s+drew\s+(\d+)\s+cards$", re.IGNORECASE)


@dataclass
class PlayFeedback:
    message: str
    icon_name: str
    style: str
    effects: list[tuple[Any, str, int]] = field(default_factory=list)


@dataclass
class MultiplayerInfoFeedback:
    kind: str  # "draw", "pass", "ended", "left"
    message: str
    icon_name: str
    style: str
    actor: str = ""
    count: int = 1
    is_penalty: bool = False


def build_play_feedback(
    *,
    actor_key: Any,
    actor_name: str,
    card: Card,
    total_played: int,
    target_key: Any,
    target_name: str,
    target_added: int,
    chosen_color: Optional[CardColor],
    player_count: int,
    prompt_color_when_missing: bool = False,
    pending_draw: int = 0,
) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = []

    if card.card_type == CardType.CARD_PLUS_4:
        is_queued = pending_draw > 0 and target_added == 0
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
        if not is_queued and target_key:
            effects.append((target_key, "penalty", 1100))

        if is_queued:
            if total_played > 1:
                if chosen_color is not None:
                    msg = _("{actor} stacked {stacks} × +4 ({color}) — +{pending} queued!").format(
                        actor=actor_name,
                        stacks=total_played,
                        color=format_color(chosen_color),
                        pending=pending_draw,
                    )
                else:
                    msg = _("{actor} stacked {stacks} × +4 — +{pending} queued!").format(
                        actor=actor_name,
                        stacks=total_played,
                        pending=pending_draw,
                    )
            else:
                if chosen_color is not None:
                    msg = _("{actor} played +4 ({color}) — +{pending} queued!").format(
                        actor=actor_name,
                        color=format_color(chosen_color),
                        pending=pending_draw,
                    )
                else:
                    msg = _("{actor} played +4 — +{pending} queued!").format(
                        actor=actor_name,
                        pending=pending_draw,
                    )
        elif total_played > 1:
            if chosen_color is not None:
                msg = _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for {target}!").format(
                    actor=actor_name,
                    stacks=total_played,
                    color=format_color(chosen_color),
                    target=target_name,
                    count=target_added or (4 * total_played),
                )
            else:
                msg = _("{actor} stacked {stacks} × +4 — +{count} cards for {target}!").format(
                    actor=actor_name,
                    stacks=total_played,
                    target=target_name,
                    count=target_added or (4 * total_played),
                )
        else:
            if chosen_color is not None:
                msg = _("{actor} played +4 ({color}) — +{count} cards for {target}!").format(
                    actor=actor_name,
                    color=format_color(chosen_color),
                    target=target_name,
                    count=target_added or 4,
                )
            else:
                msg = _("{actor} played +4 — +{count} cards for {target}!").format(
                    actor=actor_name,
                    target=target_name,
                    count=target_added or 4,
                )
        return PlayFeedback(msg, "list-add-symbolic", "penalty", effects)

    if card.card_type == CardType.CARD_PLUS_2:
        is_queued = pending_draw > 0 and target_added == 0
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
        if not is_queued and target_key:
            effects.append((target_key, "penalty", 1100))

        if is_queued:
            if total_played > 1:
                msg = _("{actor} stacked {stacks} × +2 — +{pending} queued!").format(
                    actor=actor_name,
                    stacks=total_played,
                    pending=pending_draw,
                )
            else:
                msg = _("{actor} played +2 — +{pending} queued!").format(
                    actor=actor_name,
                    pending=pending_draw,
                )
        elif total_played > 1:
            msg = _("{actor} stacked {stacks} × +2 — +{count} cards for {target}!").format(
                actor=actor_name,
                stacks=total_played,
                target=target_name,
                count=target_added or (2 * total_played),
            )
        else:
            msg = _("{actor} played +2 — +{count} cards for {target}!").format(
                actor=actor_name,
                target=target_name,
                count=target_added or 2,
            )
        return PlayFeedback(msg, "list-add-symbolic", "penalty", effects)

    if card.card_type == CardType.CARD_SKIP:
        if target_key:
            effects.append((target_key, "blocked", 1000))
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
            msg = _("{actor} stacked {stacks} × Skip — {target} blocked!").format(
                actor=actor_name,
                stacks=total_played,
                target=target_name,
            )
        else:
            msg = _("{actor} played Skip — {target} blocked!").format(
                actor=actor_name,
                target=target_name,
            )
        return PlayFeedback(msg, "cross-symbolic", "skip", effects)

    if card.card_type == CardType.CARD_REVERSE:
        effects.append((actor_key, "reversed", 1000))
        if player_count == 2 and target_key:
            effects.append((target_key, "blocked", 1000))
            if total_played > 1:
                msg = _("{actor} stacked {stacks} × Reverse — {target} blocked!").format(
                    actor=actor_name,
                    stacks=total_played,
                    target=target_name,
                )
            else:
                msg = _("{actor} reversed the turn — extra turn for {actor}!").format(
                    actor=actor_name,
                )
        else:
            if total_played > 1:
                msg = _("{actor} stacked {stacks} × Reverse — turn order reversed!").format(
                    actor=actor_name,
                    stacks=total_played,
                )
            else:
                msg = _("{actor} reversed the turn order!").format(actor=actor_name)
        return PlayFeedback(msg, "arrows-bidirectional-symbolic", "reverse", effects)

    if total_played > 1:
        effects.append((actor_key, "stacked", 1000))
        msg = _n(
            "{actor} stacked {stacks} card ({card} ×{stacks})!",
            "{actor} stacked {stacks} cards ({card} ×{stacks})!",
            total_played,
        ).format(
            actor=actor_name,
            stacks=total_played,
            card=format_card_type(card.card_type),
        )
        return PlayFeedback(msg, "edit-copy-symbolic", "stack", effects)

    if card.card_type == CardType.CARD_WILDCARD or card.card_type is None:
        if chosen_color is not None:
            msg = _("{actor} played Wildcard and chose {color}").format(
                actor=actor_name,
                color=format_color(chosen_color),
            )
        elif prompt_color_when_missing:
            msg = _("{actor} played Wildcard — choose a color").format(actor=actor_name)
        else:
            msg = _("{actor} played Wildcard").format(actor=actor_name)
        return PlayFeedback(msg, "color-select-symbolic", "wild", effects)

    return PlayFeedback(
        _("{actor} played {card}").format(actor=actor_name, card=format_card(card)),
        "dialog-information-symbolic",
        "neutral",
        effects,
    )


def parse_multiplayer_info(message: str) -> Optional[MultiplayerInfoFeedback]:
    stripped = message.strip().rstrip(".")
    lower = stripped.lower()

    if lower.endswith(" drew a card"):
        actor = stripped[: -len(" drew a card")].strip()
        banner = _("{actor} drew a card").format(actor=actor) if actor else message
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=1)

    drew_multi = _DREW_MULTIPLE_RE.match(stripped)
    if drew_multi is not None:
        actor = drew_multi.group(1).strip()
        count = int(drew_multi.group(2))
        banner = _n(
            "{actor} drew {count} card",
            "{actor} drew {count} cards",
            count,
        ).format(actor=actor, count=count)
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=count)

    if lower.endswith(" passed"):
        actor = stripped[: -len(" passed")].strip()
        banner = _("{actor} passed").format(actor=actor) if actor else message
        return MultiplayerInfoFeedback("pass", banner, "dialog-information-symbolic", "neutral", actor)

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
