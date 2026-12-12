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


def _fmt_actor(actor_is_you: bool, you_msg: str, other_msg: str, **kwargs: Any) -> str:
    return (you_msg if actor_is_you else other_msg).format(**kwargs)


def _fmt_actor_target(
    actor_is_you: bool,
    target_is_you: bool,
    you_actor_msg: str,
    you_target_msg: str,
    other_msg: str,
    **kwargs: Any,
) -> str:
    if actor_is_you:
        template = you_actor_msg
    elif target_is_you:
        template = you_target_msg
    else:
        template = other_msg
    return template.format(**kwargs)


def format_draw_message(actor_name: str, count: int, is_you: bool = False) -> str:
    if count == 1:
        return _fmt_actor(is_you, _("You drew a card"), _("{actor} drew a card"), actor=actor_name)
    return _fmt_actor(
        is_you,
        _n("You drew {count} card", "You drew {count} cards", count),
        _n("{actor} drew {count} card", "{actor} drew {count} cards", count),
        actor=actor_name,
        count=count,
    )


def format_pass_message(actor_name: str, is_you: bool = False) -> str:
    return _fmt_actor(is_you, _("You passed"), _("{actor} passed"), actor=actor_name)


def format_color_choice_message(
    actor_name: str,
    color: CardColor,
    is_you: bool = False,
) -> str:
    return _fmt_actor(
        is_you,
        _("You chose {color}"),
        _("{actor} chose {color}"),
        actor=actor_name,
        color=format_color(color),
    )


def format_skip_accepted_message(
    actor_name: str,
    skipped_count: int,
    *,
    skip_multiple_turns: bool = False,
    skip_multiple_players: bool = False,
    is_you: bool = False,
) -> str:
    if skip_multiple_turns and skipped_count > 1:
        return _fmt_actor(
            is_you,
            _n("You were skipped for {count} turn", "You were skipped for {count} turns", skipped_count),
            _n("{actor} was skipped for {count} turn", "{actor} was skipped for {count} turns", skipped_count),
            actor=actor_name,
            count=skipped_count,
        )
    if skip_multiple_players and skipped_count > 1:
        return _fmt_actor(
            is_you,
            _n("{count} turn was skipped starting with you", "{count} turns were skipped starting with you", skipped_count),
            _n("{count} turn was skipped starting with {actor}", "{count} turns were skipped starting with {actor}", skipped_count),
            actor=actor_name,
            count=skipped_count,
        )
    return _fmt_actor(is_you, _("You were skipped"), _("{actor} was skipped"), actor=actor_name)


def _build_plus4_feedback(
    *,
    actor_key: Any,
    actor_name: str,
    total_played: int,
    target_key: Any,
    target_name: str,
    target_added: int,
    chosen_color: Optional[CardColor],
    pending_draw: int,
    actor_is_you: bool,
    target_is_you: bool,
) -> PlayFeedback:
    is_queued = pending_draw > 0 and target_added == 0
    effects: list[tuple[Any, str, int]] = []
    if total_played > 1:
        effects.append((actor_key, "stacked", 1000))
    if not is_queued and target_key:
        effects.append((target_key, "penalty", 1100))

    color_text = format_color(chosen_color) if chosen_color is not None else None
    count = target_added or (4 * total_played)
    fmt = dict(
        actor=actor_name,
        target=target_name,
        stacks=total_played,
        color=color_text,
        pending=pending_draw,
        count=count,
    )

    if is_queued:
        if total_played > 1:
            msg = (
                _fmt_actor(
                    actor_is_you,
                    _("You stacked {stacks} × +4 ({color}) — +{pending} queued!"),
                    _("{actor} stacked {stacks} × +4 ({color}) — +{pending} queued!"),
                    **fmt,
                )
                if color_text is not None
                else _fmt_actor(
                    actor_is_you,
                    _("You stacked {stacks} × +4 — +{pending} queued!"),
                    _("{actor} stacked {stacks} × +4 — +{pending} queued!"),
                    **fmt,
                )
            )
        else:
            msg = (
                _fmt_actor(
                    actor_is_you,
                    _("You played +4 ({color}) — +{pending} queued!"),
                    _("{actor} played +4 ({color}) — +{pending} queued!"),
                    **fmt,
                )
                if color_text is not None
                else _fmt_actor(
                    actor_is_you,
                    _("You played +4 — +{pending} queued!"),
                    _("{actor} played +4 — +{pending} queued!"),
                    **fmt,
                )
            )
    elif total_played > 1:
        msg = (
            _fmt_actor_target(
                actor_is_you,
                target_is_you,
                _("You stacked {stacks} × +4 ({color}) — +{count} cards for {target}!"),
                _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for you!"),
                _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for {target}!"),
                **fmt,
            )
            if color_text is not None
            else _fmt_actor_target(
                actor_is_you,
                target_is_you,
                _("You stacked {stacks} × +4 — +{count} cards for {target}!"),
                _("{actor} stacked {stacks} × +4 — +{count} cards for you!"),
                _("{actor} stacked {stacks} × +4 — +{count} cards for {target}!"),
                **fmt,
            )
        )
    else:
        msg = (
            _fmt_actor_target(
                actor_is_you,
                target_is_you,
                _("You played +4 ({color}) — +{count} cards for {target}!"),
                _("{actor} played +4 ({color}) — +{count} cards for you!"),
                _("{actor} played +4 ({color}) — +{count} cards for {target}!"),
                **fmt,
            )
            if color_text is not None
            else _fmt_actor_target(
                actor_is_you,
                target_is_you,
                _("You played +4 — +{count} cards for {target}!"),
                _("{actor} played +4 — +{count} cards for you!"),
                _("{actor} played +4 — +{count} cards for {target}!"),
                **fmt,
            )
        )
    return PlayFeedback(msg, "list-add-symbolic", "penalty", effects)


def _build_plus2_feedback(
    *,
    actor_key: Any,
    actor_name: str,
    total_played: int,
    target_key: Any,
    target_name: str,
    target_added: int,
    pending_draw: int,
    actor_is_you: bool,
    target_is_you: bool,
) -> PlayFeedback:
    is_queued = pending_draw > 0 and target_added == 0
    effects: list[tuple[Any, str, int]] = []
    if total_played > 1:
        effects.append((actor_key, "stacked", 1000))
    if not is_queued and target_key:
        effects.append((target_key, "penalty", 1100))

    fmt = dict(
        actor=actor_name,
        target=target_name,
        stacks=total_played,
        pending=pending_draw,
        count=target_added or (2 * total_played),
    )

    if is_queued:
        msg = (
            _fmt_actor(
                actor_is_you,
                _("You stacked {stacks} × +2 — +{pending} queued!"),
                _("{actor} stacked {stacks} × +2 — +{pending} queued!"),
                **fmt,
            )
            if total_played > 1
            else _fmt_actor(
                actor_is_you,
                _("You played +2 — +{pending} queued!"),
                _("{actor} played +2 — +{pending} queued!"),
                **fmt,
            )
        )
    elif total_played > 1:
        msg = _fmt_actor_target(
            actor_is_you,
            target_is_you,
            _("You stacked {stacks} × +2 — +{count} cards for {target}!"),
            _("{actor} stacked {stacks} × +2 — +{count} cards for you!"),
            _("{actor} stacked {stacks} × +2 — +{count} cards for {target}!"),
            **fmt,
        )
    else:
        msg = _fmt_actor_target(
            actor_is_you,
            target_is_you,
            _("You played +2 — +{count} cards for {target}!"),
            _("{actor} played +2 — +{count} cards for you!"),
            _("{actor} played +2 — +{count} cards for {target}!"),
            **fmt,
        )
    return PlayFeedback(msg, "list-add-symbolic", "penalty", effects)


def _build_skip_feedback(
    *,
    actor_key: Any,
    actor_name: str,
    total_played: int,
    target_key: Any,
    target_name: str,
    pending_skips: int,
    skip_multiple_turns: bool,
    skip_multiple_players: bool,
    skipped_targets: Optional[list[Any]],
    actor_is_you: bool,
    target_is_you: bool,
) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = []
    fmt = dict(
        actor=actor_name,
        target=target_name,
        stacks=total_played,
        turns=total_played,
        pending=pending_skips,
    )

    if pending_skips > 0:
        if total_played > 1:
            effects.append((actor_key, "stacked", 1000))
            msg = _fmt_actor(
                actor_is_you,
                _("You stacked {stacks} × Skip — {pending} queued!"),
                _("{actor} stacked {stacks} × Skip — {pending} queued!"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                actor_is_you,
                _("You played Skip — {pending} queued!"),
                _("{actor} played Skip — {pending} queued!"),
                **fmt,
            )
        return PlayFeedback(msg, "cross-symbolic", "skip", effects)

    if total_played > 1 and skip_multiple_turns:
        if target_key:
            effects.append((target_key, "blocked", 1000))
        effects.append((actor_key, "stacked", 1000))
        msg = _fmt_actor_target(
            actor_is_you,
            target_is_you,
            _n(
                "You stacked {stacks} × Skip — {target} blocked for {turns} turn!",
                "You stacked {stacks} × Skip — {target} blocked for {turns} turns!",
                total_played,
            ),
            _n(
                "{actor} stacked {stacks} × Skip — you are blocked for {turns} turn!",
                "{actor} stacked {stacks} × Skip — you are blocked for {turns} turns!",
                total_played,
            ),
            _n(
                "{actor} stacked {stacks} × Skip — {target} blocked for {turns} turn!",
                "{actor} stacked {stacks} × Skip — {target} blocked for {turns} turns!",
                total_played,
            ),
            **fmt,
        )
        return PlayFeedback(msg, "cross-symbolic", "skip", effects)

    if total_played > 1 and skip_multiple_players:
        effects.append((actor_key, "stacked", 1000))
        blocked_keys = skipped_targets if skipped_targets else ([target_key] if target_key else [])
        for key in dict.fromkeys(blocked_keys):
            effects.append((key, "blocked", 1000))
        msg = _fmt_actor(
            actor_is_you,
            _n(
                "You stacked {stacks} × Skip — {turns} turn skipped!",
                "You stacked {stacks} × Skip — {turns} turns skipped!",
                total_played,
            ),
            _n(
                "{actor} stacked {stacks} × Skip — {turns} turn skipped!",
                "{actor} stacked {stacks} × Skip — {turns} turns skipped!",
                total_played,
            ),
            **fmt,
        )
        return PlayFeedback(msg, "cross-symbolic", "skip", effects)

    if target_key:
        effects.append((target_key, "blocked", 1000))
    if total_played > 1:
        effects.append((actor_key, "stacked", 1000))
        msg = _fmt_actor_target(
            actor_is_you,
            target_is_you,
            _("You stacked {stacks} × Skip — {target} blocked!"),
            _("{actor} stacked {stacks} × Skip — you are blocked!"),
            _("{actor} stacked {stacks} × Skip — {target} blocked!"),
            **fmt,
        )
    else:
        msg = _fmt_actor_target(
            actor_is_you,
            target_is_you,
            _("You played Skip — {target} blocked!"),
            _("{actor} played Skip — you are blocked!"),
            _("{actor} played Skip — {target} blocked!"),
            **fmt,
        )
    return PlayFeedback(msg, "cross-symbolic", "skip", effects)


def _build_reverse_feedback(
    *,
    actor_key: Any,
    actor_name: str,
    total_played: int,
    target_key: Any,
    target_name: str,
    player_count: int,
    actor_is_you: bool,
    target_is_you: bool,
) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = [(actor_key, "reversed", 1000)]
    fmt = dict(actor=actor_name, target=target_name, stacks=total_played)

    if player_count == 2 and target_key:
        effects.append((target_key, "blocked", 1000))
        if total_played > 1:
            msg = _fmt_actor_target(
                actor_is_you,
                target_is_you,
                _("You stacked {stacks} × Reverse — {target} blocked!"),
                _("{actor} stacked {stacks} × Reverse — you are blocked!"),
                _("{actor} stacked {stacks} × Reverse — {target} blocked!"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                actor_is_you,
                _("You reversed the turn — extra turn for you!"),
                _("{actor} reversed the turn — extra turn for {actor}!"),
                **fmt,
            )
    elif total_played > 1:
        msg = _fmt_actor(
            actor_is_you,
            _("You stacked {stacks} × Reverse — turn order reversed!"),
            _("{actor} stacked {stacks} × Reverse — turn order reversed!"),
            **fmt,
        )
    else:
        msg = _fmt_actor(
            actor_is_you,
            _("You reversed the turn order!"),
            _("{actor} reversed the turn order!"),
            **fmt,
        )
    return PlayFeedback(msg, "arrows-bidirectional-symbolic", "reverse", effects)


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
    if card.card_type == CardType.CARD_PLUS_4:
        return _build_plus4_feedback(
            actor_key=actor_key,
            actor_name=actor_name,
            total_played=total_played,
            target_key=target_key,
            target_name=target_name,
            target_added=target_added,
            chosen_color=chosen_color,
            pending_draw=pending_draw,
            actor_is_you=actor_is_you,
            target_is_you=target_is_you,
        )

    if card.card_type == CardType.CARD_PLUS_2:
        return _build_plus2_feedback(
            actor_key=actor_key,
            actor_name=actor_name,
            total_played=total_played,
            target_key=target_key,
            target_name=target_name,
            target_added=target_added,
            pending_draw=pending_draw,
            actor_is_you=actor_is_you,
            target_is_you=target_is_you,
        )

    if card.card_type == CardType.CARD_SKIP:
        return _build_skip_feedback(
            actor_key=actor_key,
            actor_name=actor_name,
            total_played=total_played,
            target_key=target_key,
            target_name=target_name,
            pending_skips=pending_skips,
            skip_multiple_turns=skip_multiple_turns,
            skip_multiple_players=skip_multiple_players,
            skipped_targets=skipped_targets,
            actor_is_you=actor_is_you,
            target_is_you=target_is_you,
        )

    if card.card_type == CardType.CARD_REVERSE:
        return _build_reverse_feedback(
            actor_key=actor_key,
            actor_name=actor_name,
            total_played=total_played,
            target_key=target_key,
            target_name=target_name,
            player_count=player_count,
            actor_is_you=actor_is_you,
            target_is_you=target_is_you,
        )

    if total_played > 1:
        msg = _fmt_actor(
            actor_is_you,
            _n(
                "You stacked {stacks} card ({card} ×{stacks})!",
                "You stacked {stacks} cards ({card} ×{stacks})!",
                total_played,
            ),
            _n(
                "{actor} stacked {stacks} card ({card} ×{stacks})!",
                "{actor} stacked {stacks} cards ({card} ×{stacks})!",
                total_played,
            ),
            actor=actor_name,
            stacks=total_played,
            card=format_card_type(card.card_type),
        )
        return PlayFeedback(msg, "edit-copy-symbolic", "stack", [(actor_key, "stacked", 1000)])

    if card.card_type == CardType.CARD_WILDCARD or card.card_type is None:
        if chosen_color is not None:
            msg = _fmt_actor(
                actor_is_you,
                _("You played Wildcard and chose {color}"),
                _("{actor} played Wildcard and chose {color}"),
                actor=actor_name,
                color=format_color(chosen_color),
            )
        elif prompt_color_when_missing:
            msg = _fmt_actor(
                actor_is_you,
                _("You played Wildcard — choose a color"),
                _("{actor} played Wildcard — choose a color"),
                actor=actor_name,
            )
        else:
            msg = _fmt_actor(
                actor_is_you,
                _("You played Wildcard"),
                _("{actor} played Wildcard"),
                actor=actor_name,
            )
        return PlayFeedback(msg, "color-select-symbolic", "wild", [])

    msg = _fmt_actor(
        actor_is_you,
        _("You played {card}"),
        _("{actor} played {card}"),
        actor=actor_name,
        card=format_card(card),
    )
    return PlayFeedback(msg, "dialog-information-symbolic", "neutral", [])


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
        return MultiplayerInfoFeedback("skip", banner, "cross-symbolic", "skip", actor, count=count)

    if (skipped_players_match := _SKIPPED_PLAYERS_RE.match(stripped)) is not None:
        count = int(skipped_players_match.group(1))
        actor = skipped_players_match.group(2).strip()
        banner = format_skip_accepted_message(
            actor, count, skip_multiple_players=True, is_you=_is_you(actor)
        )
        return MultiplayerInfoFeedback("skip", banner, "cross-symbolic", "skip", actor, count=count)

    if lower.endswith(" was skipped"):
        actor = stripped[: -len(" was skipped")].strip()
        banner = format_skip_accepted_message(actor, 1, is_you=_is_you(actor)) if actor else message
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
