import re
from dataclasses import dataclass, field
from typing import Any, Optional
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from .cards import format_card, format_card_type, format_color
from ..i18n import _, _n

_DREW_MULTIPLE_RE = re.compile(r"^(.+?)\s+drew\s+(\d+)\s+cards$", re.IGNORECASE)
_SKIPPED_TURNS_RE = re.compile(r"^(.+?)\s+was skipped for (\d+) turns?$", re.IGNORECASE)
_SKIPPED_PLAYERS_RE = re.compile(
    r"^(\d+)\s+turns? were skipped starting with (.+?)$",
    re.IGNORECASE,
)


@dataclass
class PlayFeedback:
    message: str
    icon_name: str
    style: str
    effects: list[tuple[Any, str, int]] = field(default_factory=list)


@dataclass
class MultiplayerInfoFeedback:
    kind: str  # "draw", "pass", "skip", "ended", "left"
    message: str
    icon_name: str
    style: str
    actor: str = ""
    count: int = 1
    is_penalty: bool = False


def format_draw_message(actor_name: str, count: int, is_you: bool = False) -> str:
    if is_you:
        if count == 1:
            return _("You drew a card")
        return _n(
            "You drew {count} card",
            "You drew {count} cards",
            count,
        ).format(count=count)
    if count == 1:
        return _("{actor} drew a card").format(actor=actor_name)
    return _n(
        "{actor} drew {count} card",
        "{actor} drew {count} cards",
        count,
    ).format(actor=actor_name, count=count)


def format_pass_message(actor_name: str, is_you: bool = False) -> str:
    if is_you:
        return _("You passed")
    return _("{actor} passed").format(actor=actor_name)


def format_color_choice_message(
    actor_name: str,
    color: CardColor,
    is_you: bool = False,
) -> str:
    color_text = format_color(color)
    if is_you:
        return _("You chose {color}").format(color=color_text)
    return _("{actor} chose {color}").format(actor=actor_name, color=color_text)


def format_skip_accepted_message(
    actor_name: str,
    skipped_count: int,
    *,
    skip_multiple_turns: bool = False,
    skip_multiple_players: bool = False,
    is_you: bool = False,
) -> str:
    if skip_multiple_turns and skipped_count > 1:
        if is_you:
            return _n(
                "You were skipped for {count} turn",
                "You were skipped for {count} turns",
                skipped_count,
            ).format(count=skipped_count)
        return _n(
            "{actor} was skipped for {count} turn",
            "{actor} was skipped for {count} turns",
            skipped_count,
        ).format(actor=actor_name, count=skipped_count)
    if skip_multiple_players and skipped_count > 1:
        if is_you:
            return _n(
                "{count} turn was skipped starting with you",
                "{count} turns were skipped starting with you",
                skipped_count,
            ).format(count=skipped_count)
        return _n(
            "{count} turn was skipped starting with {actor}",
            "{count} turns were skipped starting with {actor}",
            skipped_count,
        ).format(actor=actor_name, count=skipped_count)
    if is_you:
        return _("You were skipped")
    return _("{actor} was skipped").format(actor=actor_name)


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
    pending_skips: int = 0,
    skip_multiple_turns: bool = False,
    skip_multiple_players: bool = False,
    skipped_targets: Optional[list[Any]] = None,
    actor_is_you: bool = False,
    target_is_you: bool = False,
) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = []

    if card.card_type == CardType.CARD_PLUS_4:
        is_queued = pending_draw > 0 and target_added == 0
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
        if not is_queued and target_key:
            effects.append((target_key, "penalty", 1100))

        color_text = format_color(chosen_color) if chosen_color is not None else None
        if is_queued:
            if total_played > 1:
                if color_text is not None:
                    msg = (
                        _("You stacked {stacks} × +4 ({color}) — +{pending} queued!").format(
                            stacks=total_played,
                            color=color_text,
                            pending=pending_draw,
                        )
                        if actor_is_you
                        else _("{actor} stacked {stacks} × +4 ({color}) — +{pending} queued!").format(
                            actor=actor_name,
                            stacks=total_played,
                            color=color_text,
                            pending=pending_draw,
                        )
                    )
                else:
                    msg = (
                        _("You stacked {stacks} × +4 — +{pending} queued!").format(
                            stacks=total_played,
                            pending=pending_draw,
                        )
                        if actor_is_you
                        else _("{actor} stacked {stacks} × +4 — +{pending} queued!").format(
                            actor=actor_name,
                            stacks=total_played,
                            pending=pending_draw,
                        )
                    )
            else:
                if color_text is not None:
                    msg = (
                        _("You played +4 ({color}) — +{pending} queued!").format(
                            color=color_text,
                            pending=pending_draw,
                        )
                        if actor_is_you
                        else _("{actor} played +4 ({color}) — +{pending} queued!").format(
                            actor=actor_name,
                            color=color_text,
                            pending=pending_draw,
                        )
                    )
                else:
                    msg = (
                        _("You played +4 — +{pending} queued!").format(
                            pending=pending_draw,
                        )
                        if actor_is_you
                        else _("{actor} played +4 — +{pending} queued!").format(
                            actor=actor_name,
                            pending=pending_draw,
                        )
                    )
        elif total_played > 1:
            count = target_added or (4 * total_played)
            if color_text is not None:
                if actor_is_you:
                    msg = _("You stacked {stacks} × +4 ({color}) — +{count} cards for {target}!").format(
                        stacks=total_played,
                        color=color_text,
                        target=target_name,
                        count=count,
                    )
                elif target_is_you:
                    msg = _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for you!").format(
                        actor=actor_name,
                        stacks=total_played,
                        color=color_text,
                        count=count,
                    )
                else:
                    msg = _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for {target}!").format(
                        actor=actor_name,
                        stacks=total_played,
                        color=color_text,
                        target=target_name,
                        count=count,
                    )
            else:
                if actor_is_you:
                    msg = _("You stacked {stacks} × +4 — +{count} cards for {target}!").format(
                        stacks=total_played,
                        target=target_name,
                        count=count,
                    )
                elif target_is_you:
                    msg = _("{actor} stacked {stacks} × +4 — +{count} cards for you!").format(
                        actor=actor_name,
                        stacks=total_played,
                        count=count,
                    )
                else:
                    msg = _("{actor} stacked {stacks} × +4 — +{count} cards for {target}!").format(
                        actor=actor_name,
                        stacks=total_played,
                        target=target_name,
                        count=count,
                    )
        else:
            count = target_added or 4
            if color_text is not None:
                if actor_is_you:
                    msg = _("You played +4 ({color}) — +{count} cards for {target}!").format(
                        color=color_text,
                        target=target_name,
                        count=count,
                    )
                elif target_is_you:
                    msg = _("{actor} played +4 ({color}) — +{count} cards for you!").format(
                        actor=actor_name,
                        color=color_text,
                        count=count,
                    )
                else:
                    msg = _("{actor} played +4 ({color}) — +{count} cards for {target}!").format(
                        actor=actor_name,
                        color=color_text,
                        target=target_name,
                        count=count,
                    )
            else:
                if actor_is_you:
                    msg = _("You played +4 — +{count} cards for {target}!").format(
                        target=target_name,
                        count=count,
                    )
                elif target_is_you:
                    msg = _("{actor} played +4 — +{count} cards for you!").format(
                        actor=actor_name,
                        count=count,
                    )
                else:
                    msg = _("{actor} played +4 — +{count} cards for {target}!").format(
                        actor=actor_name,
                        target=target_name,
                        count=count,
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
                msg = (
                    _("You stacked {stacks} × +2 — +{pending} queued!").format(
                        stacks=total_played,
                        pending=pending_draw,
                    )
                    if actor_is_you
                    else _("{actor} stacked {stacks} × +2 — +{pending} queued!").format(
                        actor=actor_name,
                        stacks=total_played,
                        pending=pending_draw,
                    )
                )
            else:
                msg = (
                    _("You played +2 — +{pending} queued!").format(
                        pending=pending_draw,
                    )
                    if actor_is_you
                    else _("{actor} played +2 — +{pending} queued!").format(
                        actor=actor_name,
                        pending=pending_draw,
                    )
                )
        elif total_played > 1:
            count = target_added or (2 * total_played)
            if actor_is_you:
                msg = _("You stacked {stacks} × +2 — +{count} cards for {target}!").format(
                    stacks=total_played,
                    target=target_name,
                    count=count,
                )
            elif target_is_you:
                msg = _("{actor} stacked {stacks} × +2 — +{count} cards for you!").format(
                    actor=actor_name,
                    stacks=total_played,
                    count=count,
                )
            else:
                msg = _("{actor} stacked {stacks} × +2 — +{count} cards for {target}!").format(
                    actor=actor_name,
                    stacks=total_played,
                    target=target_name,
                    count=count,
                )
        else:
            count = target_added or 2
            if actor_is_you:
                msg = _("You played +2 — +{count} cards for {target}!").format(
                    target=target_name,
                    count=count,
                )
            elif target_is_you:
                msg = _("{actor} played +2 — +{count} cards for you!").format(
                    actor=actor_name,
                    count=count,
                )
            else:
                msg = _("{actor} played +2 — +{count} cards for {target}!").format(
                    actor=actor_name,
                    target=target_name,
                    count=count,
                )
        return PlayFeedback(msg, "list-add-symbolic", "penalty", effects)

    if card.card_type == CardType.CARD_SKIP:
        if pending_skips > 0:
            if total_played > 1:
                effects.append((actor_key, "stacked", 1000))
                msg = (
                    _("You stacked {stacks} × Skip — {pending} queued!").format(
                        stacks=total_played,
                        pending=pending_skips,
                    )
                    if actor_is_you
                    else _("{actor} stacked {stacks} × Skip — {pending} queued!").format(
                        actor=actor_name,
                        stacks=total_played,
                        pending=pending_skips,
                    )
                )
            else:
                msg = (
                    _("You played Skip — {pending} queued!").format(
                        pending=pending_skips,
                    )
                    if actor_is_you
                    else _("{actor} played Skip — {pending} queued!").format(
                        actor=actor_name,
                        pending=pending_skips,
                    )
                )
            return PlayFeedback(msg, "cross-symbolic", "skip", effects)

        if total_played > 1 and skip_multiple_turns:
            if target_key:
                effects.append((target_key, "blocked", 1000))
            effects.append((actor_key, "stacked", 1000))
            if actor_is_you:
                msg = _n(
                    "You stacked {stacks} × Skip — {target} blocked for {turns} turn!",
                    "You stacked {stacks} × Skip — {target} blocked for {turns} turns!",
                    total_played,
                ).format(
                    stacks=total_played,
                    target=target_name,
                    turns=total_played,
                )
            elif target_is_you:
                msg = _n(
                    "{actor} stacked {stacks} × Skip — you are blocked for {turns} turn!",
                    "{actor} stacked {stacks} × Skip — you are blocked for {turns} turns!",
                    total_played,
                ).format(
                    actor=actor_name,
                    stacks=total_played,
                    turns=total_played,
                )
            else:
                msg = _n(
                    "{actor} stacked {stacks} × Skip — {target} blocked for {turns} turn!",
                    "{actor} stacked {stacks} × Skip — {target} blocked for {turns} turns!",
                    total_played,
                ).format(
                    actor=actor_name,
                    stacks=total_played,
                    target=target_name,
                    turns=total_played,
                )
            return PlayFeedback(msg, "cross-symbolic", "skip", effects)

        if total_played > 1 and skip_multiple_players:
            effects.append((actor_key, "stacked", 1000))
            blocked_keys = skipped_targets if skipped_targets else ([target_key] if target_key else [])
            seen_blocked: list[Any] = []
            for key in blocked_keys:
                if key not in seen_blocked:
                    seen_blocked.append(key)
                    effects.append((key, "blocked", 1000))
            if actor_is_you:
                msg = _n(
                    "You stacked {stacks} × Skip — {turns} turn skipped!",
                    "You stacked {stacks} × Skip — {turns} turns skipped!",
                    total_played,
                ).format(
                    stacks=total_played,
                    turns=total_played,
                )
            else:
                msg = _n(
                    "{actor} stacked {stacks} × Skip — {turns} turn skipped!",
                    "{actor} stacked {stacks} × Skip — {turns} turns skipped!",
                    total_played,
                ).format(
                    actor=actor_name,
                    stacks=total_played,
                    turns=total_played,
                )
            return PlayFeedback(msg, "cross-symbolic", "skip", effects)

        if target_key:
            effects.append((target_key, "blocked", 1000))
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
            if actor_is_you:
                msg = _("You stacked {stacks} × Skip — {target} blocked!").format(
                    stacks=total_played,
                    target=target_name,
                )
            elif target_is_you:
                msg = _("{actor} stacked {stacks} × Skip — you are blocked!").format(
                    actor=actor_name,
                    stacks=total_played,
                )
            else:
                msg = _("{actor} stacked {stacks} × Skip — {target} blocked!").format(
                    actor=actor_name,
                    stacks=total_played,
                    target=target_name,
                )
        else:
            if actor_is_you:
                msg = _("You played Skip — {target} blocked!").format(
                    target=target_name,
                )
            elif target_is_you:
                msg = _("{actor} played Skip — you are blocked!").format(
                    actor=actor_name,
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
                if actor_is_you:
                    msg = _("You stacked {stacks} × Reverse — {target} blocked!").format(
                        stacks=total_played,
                        target=target_name,
                    )
                elif target_is_you:
                    msg = _("{actor} stacked {stacks} × Reverse — you are blocked!").format(
                        actor=actor_name,
                        stacks=total_played,
                    )
                else:
                    msg = _("{actor} stacked {stacks} × Reverse — {target} blocked!").format(
                        actor=actor_name,
                        stacks=total_played,
                        target=target_name,
                    )
            else:
                msg = (
                    _("You reversed the turn — extra turn for you!")
                    if actor_is_you
                    else _("{actor} reversed the turn — extra turn for {actor}!").format(
                        actor=actor_name,
                    )
                )
        else:
            if total_played > 1:
                msg = (
                    _("You stacked {stacks} × Reverse — turn order reversed!").format(
                        stacks=total_played,
                    )
                    if actor_is_you
                    else _("{actor} stacked {stacks} × Reverse — turn order reversed!").format(
                        actor=actor_name,
                        stacks=total_played,
                    )
                )
            else:
                msg = (
                    _("You reversed the turn order!")
                    if actor_is_you
                    else _("{actor} reversed the turn order!").format(actor=actor_name)
                )
        return PlayFeedback(msg, "arrows-bidirectional-symbolic", "reverse", effects)

    if total_played > 1:
        effects.append((actor_key, "stacked", 1000))
        card_text = format_card_type(card.card_type)
        if actor_is_you:
            msg = _n(
                "You stacked {stacks} card ({card} ×{stacks})!",
                "You stacked {stacks} cards ({card} ×{stacks})!",
                total_played,
            ).format(
                stacks=total_played,
                card=card_text,
            )
        else:
            msg = _n(
                "{actor} stacked {stacks} card ({card} ×{stacks})!",
                "{actor} stacked {stacks} cards ({card} ×{stacks})!",
                total_played,
            ).format(
                actor=actor_name,
                stacks=total_played,
                card=card_text,
            )
        return PlayFeedback(msg, "edit-copy-symbolic", "stack", effects)

    if card.card_type == CardType.CARD_WILDCARD or card.card_type is None:
        if chosen_color is not None:
            color_text = format_color(chosen_color)
            msg = (
                _("You played Wildcard and chose {color}").format(color=color_text)
                if actor_is_you
                else _("{actor} played Wildcard and chose {color}").format(
                    actor=actor_name,
                    color=color_text,
                )
            )
        elif prompt_color_when_missing:
            msg = (
                _("You played Wildcard — choose a color")
                if actor_is_you
                else _("{actor} played Wildcard — choose a color").format(actor=actor_name)
            )
        else:
            msg = (
                _("You played Wildcard")
                if actor_is_you
                else _("{actor} played Wildcard").format(actor=actor_name)
            )
        return PlayFeedback(msg, "color-select-symbolic", "wild", effects)

    card_text = format_card(card)
    msg = (
        _("You played {card}").format(card=card_text)
        if actor_is_you
        else _("{actor} played {card}").format(actor=actor_name, card=card_text)
    )
    return PlayFeedback(
        msg,
        "dialog-information-symbolic",
        "neutral",
        effects,
    )


def parse_multiplayer_info(
    message: str,
    you_name: str = "",
) -> Optional[MultiplayerInfoFeedback]:
    stripped = message.strip().rstrip(".")
    lower = stripped.lower()
    you_key = you_name.lower()

    if lower.endswith(" drew a card"):
        actor = stripped[: -len(" drew a card")].strip()
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_draw_message(actor, 1, is_you=is_you) if actor else message
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=1)

    drew_multi = _DREW_MULTIPLE_RE.match(stripped)
    if drew_multi is not None:
        actor = drew_multi.group(1).strip()
        count = int(drew_multi.group(2))
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_draw_message(actor, count, is_you=is_you)
        return MultiplayerInfoFeedback("draw", banner, "list-add-symbolic", "neutral", actor, count=count)

    if lower.endswith(" passed"):
        actor = stripped[: -len(" passed")].strip()
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_pass_message(actor, is_you=is_you) if actor else message
        return MultiplayerInfoFeedback("pass", banner, "dialog-information-symbolic", "neutral", actor)

    skipped_turns_match = _SKIPPED_TURNS_RE.match(stripped)
    if skipped_turns_match is not None:
        actor = skipped_turns_match.group(1).strip()
        count = int(skipped_turns_match.group(2))
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_skip_accepted_message(
            actor,
            count,
            skip_multiple_turns=True,
            is_you=is_you,
        )
        return MultiplayerInfoFeedback("skip", banner, "cross-symbolic", "skip", actor, count=count)

    skipped_players_match = _SKIPPED_PLAYERS_RE.match(stripped)
    if skipped_players_match is not None:
        count = int(skipped_players_match.group(1))
        actor = skipped_players_match.group(2).strip()
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_skip_accepted_message(
            actor,
            count,
            skip_multiple_players=True,
            is_you=is_you,
        )
        return MultiplayerInfoFeedback("skip", banner, "cross-symbolic", "skip", actor, count=count)

    if lower.endswith(" was skipped"):
        actor = stripped[: -len(" was skipped")].strip()
        is_you = bool(you_key and actor and actor.lower() == you_key)
        banner = format_skip_accepted_message(actor, 1, is_you=is_you) if actor else message
        return MultiplayerInfoFeedback("skip", banner, "cross-symbolic", "skip", actor, count=1)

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
