from dataclasses import dataclass, field
from typing import Any, Optional
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from .cards import format_card, format_card_type, format_color
from ..i18n import _, _n


@dataclass(slots=True)
class PlayFeedback:
    message: str
    icon_name: str
    style: str
    effects: list[tuple[Any, str, int]] = field(default_factory=list)


@dataclass(slots=True)
class _PlayContext:
    actor_key: Any
    actor_name: str
    card: Card
    total_played: int
    target_key: Any
    target_name: str
    target_added: int
    chosen_color: Optional[CardColor]
    player_count: int
    prompt_color_when_missing: bool
    pending_draw: int
    pending_skips: int
    draw_card_queuing: bool
    skip_card_queuing: bool
    skip_multiple_turns: bool
    skip_multiple_players: bool
    skipped_targets: Optional[list[Any]]
    actor_is_you: bool
    target_is_you: bool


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
    template = you_actor_msg if actor_is_you else (you_target_msg if target_is_you else other_msg)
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


def _draw_effects(ctx: _PlayContext, *, is_queued: bool) -> list[tuple[Any, str, int]]:
    effects: list[tuple[Any, str, int]] = []
    if ctx.total_played > 1:
        effects.append((ctx.actor_key, "stacked", 1000))
    if not is_queued and ctx.target_key:
        effects.append((ctx.target_key, "penalty", 1100))
    return effects


def _build_plus4_feedback(ctx: _PlayContext) -> PlayFeedback:
    is_queued = ctx.draw_card_queuing and ctx.pending_draw > 0 and ctx.target_added == 0
    is_cancelled = ctx.pending_draw == 0 and ctx.target_added == 0
    color_text = format_color(ctx.chosen_color) if ctx.chosen_color is not None else None
    fmt = dict(
        actor=ctx.actor_name,
        target=ctx.target_name,
        stacks=ctx.total_played,
        color=color_text,
        pending=ctx.pending_draw,
        count=ctx.target_added or ctx.pending_draw or (4 * ctx.total_played),
    )

    if is_cancelled:
        if ctx.total_played > 1:
            you_msg, other_msg = (
                (_("You stacked {stacks} × +4 ({color}) — penalty cancelled!"),
                 _("{actor} stacked {stacks} × +4 ({color}) — penalty cancelled!"))
                if color_text is not None
                else (_("You stacked {stacks} × +4 — penalty cancelled!"),
                      _("{actor} stacked {stacks} × +4 — penalty cancelled!"))
            )
        else:
            you_msg, other_msg = (
                (_("You played +4 ({color}) — penalty cancelled!"),
                 _("{actor} played +4 ({color}) — penalty cancelled!"))
                if color_text is not None
                else (_("You played +4 — penalty cancelled!"),
                      _("{actor} played +4 — penalty cancelled!"))
            )
        msg = _fmt_actor(ctx.actor_is_you, you_msg, other_msg, **fmt)
        effects: list[tuple[Any, str, int]] = (
            [(ctx.actor_key, "stacked", 1000)] if ctx.total_played > 1 else []
        )
        return PlayFeedback(msg, "color-select-symbolic", "wild", effects)

    if is_queued:
        if ctx.total_played > 1:
            you_msg, other_msg = (
                (_("You stacked {stacks} × +4 ({color}) — +{pending} queued!"),
                 _("{actor} stacked {stacks} × +4 ({color}) — +{pending} queued!"))
                if color_text is not None
                else (_("You stacked {stacks} × +4 — +{pending} queued!"),
                      _("{actor} stacked {stacks} × +4 — +{pending} queued!"))
            )
        else:
            you_msg, other_msg = (
                (_("You played +4 ({color}) — +{pending} queued!"),
                 _("{actor} played +4 ({color}) — +{pending} queued!"))
                if color_text is not None
                else (_("You played +4 — +{pending} queued!"),
                      _("{actor} played +4 — +{pending} queued!"))
            )
        msg = _fmt_actor(ctx.actor_is_you, you_msg, other_msg, **fmt)
    else:
        if ctx.total_played > 1:
            templates = (
                (_("You stacked {stacks} × +4 ({color}) — +{count} cards for {target}!"),
                 _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for you!"),
                 _("{actor} stacked {stacks} × +4 ({color}) — +{count} cards for {target}!"))
                if color_text is not None
                else (_("You stacked {stacks} × +4 — +{count} cards for {target}!"),
                      _("{actor} stacked {stacks} × +4 — +{count} cards for you!"),
                      _("{actor} stacked {stacks} × +4 — +{count} cards for {target}!"))
            )
        else:
            templates = (
                (_("You played +4 ({color}) — +{count} cards for {target}!"),
                 _("{actor} played +4 ({color}) — +{count} cards for you!"),
                 _("{actor} played +4 ({color}) — +{count} cards for {target}!"))
                if color_text is not None
                else (_("You played +4 — +{count} cards for {target}!"),
                      _("{actor} played +4 — +{count} cards for you!"),
                      _("{actor} played +4 — +{count} cards for {target}!"))
            )
        msg = _fmt_actor_target(ctx.actor_is_you, ctx.target_is_you, *templates, **fmt)

    return PlayFeedback(msg, "list-add-symbolic", "penalty", _draw_effects(ctx, is_queued=is_queued))


def _build_plus2_feedback(ctx: _PlayContext) -> PlayFeedback:
    is_queued = ctx.draw_card_queuing and ctx.pending_draw > 0 and ctx.target_added == 0
    is_cancelled = ctx.pending_draw == 0 and ctx.target_added == 0
    fmt = dict(
        actor=ctx.actor_name,
        target=ctx.target_name,
        stacks=ctx.total_played,
        pending=ctx.pending_draw,
        count=ctx.target_added or ctx.pending_draw or (2 * ctx.total_played),
    )

    if is_cancelled:
        you_msg, other_msg = (
            (_("You stacked {stacks} × +2 — penalty cancelled!"),
             _("{actor} stacked {stacks} × +2 — penalty cancelled!"))
            if ctx.total_played > 1
            else (_("You played +2 — penalty cancelled!"),
                  _("{actor} played +2 — penalty cancelled!"))
        )
        msg = _fmt_actor(ctx.actor_is_you, you_msg, other_msg, **fmt)
        effects: list[tuple[Any, str, int]] = (
            [(ctx.actor_key, "stacked", 1000)] if ctx.total_played > 1 else []
        )
        return PlayFeedback(msg, "dialog-information-symbolic", "neutral", effects)

    if is_queued:
        you_msg, other_msg = (
            (_("You stacked {stacks} × +2 — +{pending} queued!"),
             _("{actor} stacked {stacks} × +2 — +{pending} queued!"))
            if ctx.total_played > 1
            else (_("You played +2 — +{pending} queued!"),
                  _("{actor} played +2 — +{pending} queued!"))
        )
        msg = _fmt_actor(ctx.actor_is_you, you_msg, other_msg, **fmt)
    else:
        templates = (
            (_("You stacked {stacks} × +2 — +{count} cards for {target}!"),
             _("{actor} stacked {stacks} × +2 — +{count} cards for you!"),
             _("{actor} stacked {stacks} × +2 — +{count} cards for {target}!"))
            if ctx.total_played > 1
            else (_("You played +2 — +{count} cards for {target}!"),
                  _("{actor} played +2 — +{count} cards for you!"),
                  _("{actor} played +2 — +{count} cards for {target}!"))
        )
        msg = _fmt_actor_target(ctx.actor_is_you, ctx.target_is_you, *templates, **fmt)

    return PlayFeedback(msg, "list-add-symbolic", "penalty", _draw_effects(ctx, is_queued=is_queued))


def _build_skip_feedback(ctx: _PlayContext) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = []
    fmt = dict(
        actor=ctx.actor_name,
        target=ctx.target_name,
        stacks=ctx.total_played,
        turns=ctx.total_played,
        pending=ctx.pending_skips,
    )

    if ctx.pending_skips > 0:
        if ctx.total_played > 1:
            effects.append((ctx.actor_key, "stacked", 1000))
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You stacked {stacks} × Skip — {pending} queued!"),
                _("{actor} stacked {stacks} × Skip — {pending} queued!"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You played Skip — {pending} queued!"),
                _("{actor} played Skip — {pending} queued!"),
                **fmt,
            )
        return PlayFeedback(msg, "forbidden-symbolic", "skip", effects)

    if ctx.skip_card_queuing:
        if ctx.total_played > 1:
            effects.append((ctx.actor_key, "stacked", 1000))
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You stacked {stacks} × Skip — skip cancelled!"),
                _("{actor} stacked {stacks} × Skip — skip cancelled!"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You played Skip — skip cancelled!"),
                _("{actor} played Skip — skip cancelled!"),
                **fmt,
            )
        return PlayFeedback(msg, "dialog-information-symbolic", "neutral", effects)

    if ctx.total_played > 1 and ctx.skip_multiple_turns:
        if ctx.target_key:
            effects.append((ctx.target_key, "blocked", 1000))
        effects.append((ctx.actor_key, "stacked", 1000))
        msg = _fmt_actor_target(
            ctx.actor_is_you,
            ctx.target_is_you,
            _n("You stacked {stacks} × Skip — {target} blocked for {turns} turn!",
               "You stacked {stacks} × Skip — {target} blocked for {turns} turns!",
               ctx.total_played),
            _n("{actor} stacked {stacks} × Skip — you are blocked for {turns} turn!",
               "{actor} stacked {stacks} × Skip — you are blocked for {turns} turns!",
               ctx.total_played),
            _n("{actor} stacked {stacks} × Skip — {target} blocked for {turns} turn!",
               "{actor} stacked {stacks} × Skip — {target} blocked for {turns} turns!",
               ctx.total_played),
            **fmt,
        )
        return PlayFeedback(msg, "forbidden-symbolic", "skip", effects)

    if ctx.total_played > 1 and ctx.skip_multiple_players:
        effects.append((ctx.actor_key, "stacked", 1000))
        blocked = ctx.skipped_targets if ctx.skipped_targets else ([ctx.target_key] if ctx.target_key else [])
        for key in dict.fromkeys(blocked):
            effects.append((key, "blocked", 1000))
        msg = _fmt_actor(
            ctx.actor_is_you,
            _n("You stacked {stacks} × Skip — {turns} turn skipped!",
               "You stacked {stacks} × Skip — {turns} turns skipped!",
               ctx.total_played),
            _n("{actor} stacked {stacks} × Skip — {turns} turn skipped!",
               "{actor} stacked {stacks} × Skip — {turns} turns skipped!",
               ctx.total_played),
            **fmt,
        )
        return PlayFeedback(msg, "forbidden-symbolic", "skip", effects)

    if ctx.target_key:
        effects.append((ctx.target_key, "blocked", 1000))
    if ctx.total_played > 1:
        effects.append((ctx.actor_key, "stacked", 1000))
        templates = (
            _("You stacked {stacks} × Skip — {target} blocked!"),
            _("{actor} stacked {stacks} × Skip — you are blocked!"),
            _("{actor} stacked {stacks} × Skip — {target} blocked!"),
        )
    else:
        templates = (
            _("You played Skip — {target} blocked!"),
            _("{actor} played Skip — you are blocked!"),
            _("{actor} played Skip — {target} blocked!"),
        )
    msg = _fmt_actor_target(ctx.actor_is_you, ctx.target_is_you, *templates, **fmt)
    return PlayFeedback(msg, "forbidden-symbolic", "skip", effects)


def _build_reverse_feedback(ctx: _PlayContext) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = [(ctx.actor_key, "reversed", 1000)]
    fmt = dict(actor=ctx.actor_name, target=ctx.target_name, stacks=ctx.total_played)

    if ctx.player_count == 2 and ctx.target_key:
        effects.append((ctx.target_key, "blocked", 1000))
        if ctx.total_played > 1:
            msg = _fmt_actor_target(
                ctx.actor_is_you,
                ctx.target_is_you,
                _("You stacked {stacks} × Reverse — {target} blocked!"),
                _("{actor} stacked {stacks} × Reverse — you are blocked!"),
                _("{actor} stacked {stacks} × Reverse — {target} blocked!"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You reversed the turn — extra turn for you!"),
                _("{actor} reversed the turn — extra turn for {actor}!"),
                **fmt,
            )
    elif ctx.total_played > 1:
        msg = _fmt_actor(
            ctx.actor_is_you,
            _("You stacked {stacks} × Reverse — turn order reversed!"),
            _("{actor} stacked {stacks} × Reverse — turn order reversed!"),
            **fmt,
        )
    else:
        msg = _fmt_actor(
            ctx.actor_is_you,
            _("You reversed the turn order!"),
            _("{actor} reversed the turn order!"),
            **fmt,
        )
    return PlayFeedback(msg, "arrows-bidirectional-symbolic", "reverse", effects)


def _build_wildcard_feedback(ctx: _PlayContext) -> PlayFeedback:
    effects: list[tuple[Any, str, int]] = (
        [(ctx.actor_key, "stacked", 1000)] if ctx.total_played > 1 else []
    )
    fmt = dict(
        actor=ctx.actor_name,
        stacks=ctx.total_played,
        color=format_color(ctx.chosen_color) if ctx.chosen_color is not None else "",
    )

    if ctx.total_played > 1:
        if ctx.chosen_color is not None:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You stacked {stacks} × Wildcard and chose {color}"),
                _("{actor} stacked {stacks} × Wildcard and chose {color}"),
                **fmt,
            )
        elif ctx.prompt_color_when_missing:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You stacked {stacks} × Wildcard — choose a color"),
                _("{actor} stacked {stacks} × Wildcard — choose a color"),
                **fmt,
            )
        else:
            msg = _fmt_actor(
                ctx.actor_is_you,
                _("You stacked {stacks} × Wildcard!"),
                _("{actor} stacked {stacks} × Wildcard!"),
                **fmt,
            )
    elif ctx.chosen_color is not None:
        msg = _fmt_actor(
            ctx.actor_is_you,
            _("You played Wildcard and chose {color}"),
            _("{actor} played Wildcard and chose {color}"),
            **fmt,
        )
    elif ctx.prompt_color_when_missing:
        msg = _fmt_actor(
            ctx.actor_is_you,
            _("You played Wildcard — choose a color"),
            _("{actor} played Wildcard — choose a color"),
            **fmt,
        )
    else:
        msg = _fmt_actor(
            ctx.actor_is_you,
            _("You played Wildcard"),
            _("{actor} played Wildcard"),
            **fmt,
        )
    return PlayFeedback(msg, "color-select-symbolic", "wild", effects)


_SPECIAL_FEEDBACK_BUILDERS = {
    CardType.CARD_PLUS_4: _build_plus4_feedback,
    CardType.CARD_PLUS_2: _build_plus2_feedback,
    CardType.CARD_SKIP: _build_skip_feedback,
    CardType.CARD_REVERSE: _build_reverse_feedback,
    CardType.CARD_WILDCARD: _build_wildcard_feedback,
}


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
    draw_card_queuing: bool = False,
    skip_card_queuing: bool = False,
    skip_multiple_turns: bool = False,
    skip_multiple_players: bool = False,
    skipped_targets: Optional[list[Any]] = None,
    actor_is_you: bool = False,
    target_is_you: bool = False,
) -> PlayFeedback:
    builder = (
        _build_wildcard_feedback
        if card.card_type is None
        else _SPECIAL_FEEDBACK_BUILDERS.get(card.card_type)
    )
    if builder is not None:
        return builder(
            _PlayContext(
                actor_key=actor_key,
                actor_name=actor_name,
                card=card,
                total_played=total_played,
                target_key=target_key,
                target_name=target_name,
                target_added=target_added,
                chosen_color=chosen_color,
                player_count=player_count,
                prompt_color_when_missing=prompt_color_when_missing,
                pending_draw=pending_draw,
                pending_skips=pending_skips,
                draw_card_queuing=draw_card_queuing,
                skip_card_queuing=skip_card_queuing,
                skip_multiple_turns=skip_multiple_turns,
                skip_multiple_players=skip_multiple_players,
                skipped_targets=skipped_targets,
                actor_is_you=actor_is_you,
                target_is_you=target_is_you,
            )
        )

    if total_played > 1:
        msg = _fmt_actor(
            actor_is_you,
            _n("You stacked {stacks} card ({card} ×{stacks})!",
               "You stacked {stacks} cards ({card} ×{stacks})!",
               total_played),
            _n("{actor} stacked {stacks} card ({card} ×{stacks})!",
               "{actor} stacked {stacks} cards ({card} ×{stacks})!",
               total_played),
            actor=actor_name,
            stacks=total_played,
            card=format_card_type(card.card_type),
        )
        return PlayFeedback(msg, "edit-copy-symbolic", "stack", [(actor_key, "stacked", 1000)])

    msg = _fmt_actor(
        actor_is_you,
        _("You played {card}"),
        _("{actor} played {card}"),
        actor=actor_name,
        card=format_card(card),
    )
    return PlayFeedback(msg, "dialog-information-symbolic", "neutral", [])
