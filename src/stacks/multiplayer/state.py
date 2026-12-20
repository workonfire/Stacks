from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Optional
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from stackslib.protocol import card_from_dict
from ..game.feedback import (
    PlayFeedback,
    build_play_feedback,
    format_draw_message,
    format_pass_message,
)
from ..game.stats import GameStatsTracker
from .info_parser import MultiplayerInfoFeedback, parse_multiplayer_info


@dataclass(slots=True)
class StateUpdateResult:
    first_state: bool
    players_data: list[dict[str, Any]]
    prev_counts: dict[str, int]
    players_order_changed: bool
    feedback: Optional[PlayFeedback] = None
    total_played: int = 0
    stacked_underlays: list[Card] = field(default_factory=list)
    played_actor: Optional[str] = None
    played_cards: list[Card] = field(default_factory=list)
    finished: bool = False
    winner_name: Optional[str] = None


def _clone_card(card: Card) -> Card:
    cloned = Card(card.card_type, card.color)
    cloned.color = card.color
    return cloned


def _parse_pending_draw_type(raw: Any) -> Optional[CardType]:
    if not raw:
        return None
    try:
        return CardType[str(raw)]
    except KeyError:
        return None


def _extract_event_details(
    events: list[dict[str, Any]],
) -> tuple[list[Any], list[Card], Optional[CardColor]]:
    stacked_raw: list[Any] = []
    chosen_color: Optional[CardColor] = None

    for event_dict in events:
        event_type = event_dict.get("type")
        payload = event_dict.get("payload") or {}
        if event_type == "STACKING_ACTIVE":
            stacked_raw.extend(payload.get("stacked_cards") or [])
        elif event_type == "COLOR_CHANGED":
            if payload.get("stacked_cards"):
                stacked_raw.extend(payload.get("stacked_cards") or [])
            if payload.get("new_color"):
                try:
                    chosen_color = CardColor[payload["new_color"]]
                except KeyError:
                    chosen_color = None

    stacked_cards: list[Card] = []
    for item in stacked_raw:
        if isinstance(item, dict):
            try:
                stacked_cards.append(card_from_dict(item))
            except Exception:
                continue
    return stacked_raw, stacked_cards, chosen_color


class MultiplayerGameState:
    """Holds multiplayer match state and computes play/turn diffs from server updates."""

    def __init__(self):
        self.on_play: Optional[Callable[[Card, Optional[CardColor]], None]] = None
        self.on_draw: Optional[Callable[[], None]] = None
        self.on_pass: Optional[Callable[[], None]] = None
        self._reset_fields()

    def _reset_fields(self):
        self.active = False
        self.you_name = ""
        self.hand: list[Card] = []
        self.top_card: Optional[Card] = None
        self.turn_name = ""
        self.your_turn = False
        self.direction = 1
        self.pending_draw = 0
        self.pending_draw_card_type: Optional[CardType] = None
        self.pending_skips = 0
        self.skipped_turns: dict[str, int] = {}
        self.has_drawn_this_turn = False
        self.rules: dict[str, Any] = {}
        self.players_order: list[str] = []
        self.players_is_computer: dict[str, bool] = {}
        self.counts: dict[str, int] = {}
        self.table_cards_count = 1
        self.table_stack: deque[Card] = deque()
        self.pending_wild_card: Optional[Card] = None
        self.last_play: Optional[tuple[str, Card]] = None
        self.pending_events: list[dict[str, Any]] = []
        self.info_counted_move = False

    def start(
        self,
        on_play: Callable[[Card, Optional[CardColor]], None],
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
    ):
        self._reset_fields()
        self.active = True
        self.on_play = on_play
        self.on_draw = on_draw
        self.on_pass = on_pass

    def stop(self):
        self._reset_fields()
        self.on_play = None
        self.on_draw = None
        self.on_pass = None

    def is_card_playable(self, card: Card) -> bool:
        if self.pending_draw > 0:
            return (
                bool(self.rules.get("draw_card_queuing", False))
                and self.pending_draw_card_type is not None
                and card.card_type == self.pending_draw_card_type
            )
        if self.pending_skips > 0:
            return card.card_type == CardType.CARD_SKIP
        return self.top_card is not None and card.playable(self.top_card)

    def _is_you(self, name: str) -> bool:
        return bool(self.you_name and name and name.lower() == self.you_name.lower())

    def record_play_message(self, player_name: str, card_dict: dict[str, Any]):
        if not self.active:
            return
        try:
            card = card_from_dict(card_dict)
        except Exception:
            return
        self.last_play = (player_name, card)

    def record_event_message(self, event_dict: dict[str, Any]):
        if self.active:
            self.pending_events.append(event_dict)

    def record_info_message(
        self,
        message: str,
        stats: GameStatsTracker,
    ) -> Optional[MultiplayerInfoFeedback]:
        if not self.active:
            return None
        parsed = parse_multiplayer_info(message, you_name=self.you_name)
        if parsed is None:
            return None

        is_you = self._is_you(parsed.actor)
        is_computer = self.players_is_computer.get(parsed.actor.lower(), False)
        if parsed.kind == "draw":
            is_penalty = self.pending_draw > 0 and parsed.count == self.pending_draw
            parsed.is_penalty = is_penalty
            if is_penalty:
                parsed.style = "penalty"
            stats.record_draw(is_human=is_you, count=parsed.count, is_penalty=is_penalty)
            if parsed.actor:
                stats.record_move(
                    player_name=parsed.actor,
                    action="draw",
                    message=parsed.message,
                    icon_name=parsed.icon_name,
                    style=parsed.style,
                    is_you=is_you,
                    is_computer=is_computer,
                    drawn_count=parsed.count,
                    was_penalty=is_penalty,
                )
            self.info_counted_move = True
        elif parsed.kind in ("pass", "skip"):
            stats.record_pass()
            if parsed.actor:
                stats.record_move(
                    player_name=parsed.actor,
                    action="pass",
                    message=parsed.message,
                    icon_name=parsed.icon_name,
                    style=parsed.style,
                    is_you=is_you,
                    is_computer=is_computer,
                    was_skip_accept=(parsed.kind == "skip"),
                )
            self.info_counted_move = True
        return parsed

    def _ingest_state_fields(
        self,
        state: dict[str, Any],
        *,
        first_state: bool,
    ) -> tuple[list[dict[str, Any]], bool]:
        you_info = state.get("you") or {}
        self.you_name = str(you_info.get("name", ""))
        self.hand = [card_from_dict(c) for c in (you_info.get("hand") or [])]
        top_card_data = state.get("top_card")
        self.top_card = card_from_dict(top_card_data) if top_card_data else None
        self.turn_name = str(state.get("turn", ""))
        self.your_turn = bool(state.get("your_turn", False))
        self.direction = int(state.get("direction", 1))
        self.pending_draw = int(state.get("pending_draw", 0) or 0)
        self.pending_draw_card_type = _parse_pending_draw_type(state.get("pending_draw_card_type"))
        self.pending_skips = int(state.get("pending_skips", 0) or 0)

        raw_skipped = state.get("skipped_turns")
        self.skipped_turns = (
            {str(name): int(turns) for name, turns in raw_skipped.items() if int(turns or 0) > 0}
            if isinstance(raw_skipped, dict)
            else {}
        )
        self.has_drawn_this_turn = bool(state.get("has_drawn_this_turn", False))
        if isinstance(state.get("rules"), dict):
            self.rules = dict(state["rules"])

        players_data = state.get("players") or []
        new_order = [str(p.get("name", "")) for p in players_data]
        players_order_changed = first_state or (new_order != self.players_order)
        self.players_order = new_order
        self.counts = {str(p.get("name", "")): int(p.get("cards", 0)) for p in players_data}
        self.players_is_computer = {
            str(p.get("name", "")).lower(): bool(p.get("is_computer", False))
            for p in players_data
        }
        return players_data, players_order_changed

    def _record_fallback_draw_or_pass(
        self,
        *,
        prev_turn: str,
        prev_counts: dict[str, int],
        prev_pending_draw: int,
        stats: GameStatsTracker,
    ):
        drawn_delta = self.counts[prev_turn] - prev_counts[prev_turn]
        is_you = self._is_you(prev_turn)
        is_computer = self.players_is_computer.get(prev_turn.lower(), False)
        if drawn_delta > 0:
            was_penalty = prev_pending_draw > 0 and self.pending_draw == 0
            stats.record_draw(is_human=is_you, count=drawn_delta, is_penalty=was_penalty)
            stats.record_move(
                player_name=prev_turn,
                action="draw",
                message=format_draw_message(prev_turn, drawn_delta, is_you=is_you),
                icon_name="list-add-symbolic",
                style="penalty" if was_penalty else "neutral",
                is_you=is_you,
                is_computer=is_computer,
                drawn_count=drawn_delta,
                was_penalty=was_penalty,
            )
        elif self.turn_name and self.turn_name != prev_turn:
            stats.record_pass()
            stats.record_move(
                player_name=prev_turn,
                action="pass",
                message=format_pass_message(prev_turn, is_you=is_you),
                icon_name="dialog-information-symbolic",
                style="neutral",
                is_you=is_you,
                is_computer=is_computer,
                was_skip_accept=False,
            )

    def apply_state(
        self,
        state: dict[str, Any],
        stats: GameStatsTracker,
        has_existing_cards: bool,
    ) -> StateUpdateResult:
        first_state = not has_existing_cards
        prev_counts = dict(self.counts)
        prev_players_order = list(self.players_order)
        prev_turn = self.turn_name
        prev_direction = self.direction
        prev_pending_draw = self.pending_draw

        players_data, players_order_changed = self._ingest_state_fields(
            state, first_state=first_state
        )

        feedback: Optional[PlayFeedback] = None
        total_played = 0
        stacked_underlays: list[Card] = []
        played_actor: Optional[str] = None
        played_cards: list[Card] = []

        if first_state:
            self.table_cards_count = 1
            self.table_stack = deque([_clone_card(self.top_card)]) if self.top_card else deque()
            self.pending_events.clear()
        elif self.last_play is not None:
            actor_name, played_card = self.last_play
            events = list(self.pending_events)
            self.last_play = None
            self.pending_events.clear()
            feedback, total_played, stacked_underlays = self._compute_play_feedback(
                actor_name=actor_name,
                card=played_card,
                events=events,
                prev_counts=prev_counts,
                prev_players_order=prev_players_order,
                prev_direction=prev_direction,
                stats=stats,
            )
            played_actor = actor_name
            top_card = self.top_card if self.top_card is not None else played_card
            played_cards = list(stacked_underlays) + [top_card]
        else:
            events = list(self.pending_events)
            self.pending_events.clear()
            if prev_turn and prev_turn in prev_counts and prev_turn in self.counts:
                played_delta = prev_counts[prev_turn] - self.counts[prev_turn]
                if played_delta > 0 and self.top_card is not None:
                    feedback, total_played, stacked_underlays = self._compute_play_feedback(
                        actor_name=prev_turn,
                        card=self.top_card,
                        events=events,
                        prev_counts=prev_counts,
                        prev_players_order=prev_players_order,
                        prev_direction=prev_direction,
                        stats=stats,
                    )
                    played_actor = prev_turn
                    played_cards = list(stacked_underlays) + [self.top_card]
                elif not self.info_counted_move:
                    self._record_fallback_draw_or_pass(
                        prev_turn=prev_turn,
                        prev_counts=prev_counts,
                        prev_pending_draw=prev_pending_draw,
                        stats=stats,
                    )

        self.info_counted_move = False
        winner_name = state.get("winner")
        return StateUpdateResult(
            first_state=first_state,
            players_data=players_data,
            prev_counts=prev_counts,
            players_order_changed=players_order_changed,
            feedback=feedback,
            total_played=total_played,
            stacked_underlays=stacked_underlays,
            played_actor=played_actor,
            played_cards=played_cards,
            finished=(winner_name is not None or not bool(state.get("active", True))),
            winner_name=winner_name,
        )

    def _compute_play_feedback(
        self,
        *,
        actor_name: str,
        card: Card,
        events: list[dict[str, Any]],
        prev_counts: dict[str, int],
        prev_players_order: list[str],
        prev_direction: int,
        stats: GameStatsTracker,
    ) -> tuple[PlayFeedback, int, list[Card]]:
        stacked_raw, stacked_cards, chosen_color = _extract_event_details(events)
        lost_by_actor = max(0, prev_counts.get(actor_name, 0) - self.counts.get(actor_name, 0))
        total_played = max(1 + len(stacked_raw), lost_by_actor)
        self.table_cards_count += total_played

        stacked_underlays: list[Card] = []
        if total_played > 1:
            all_played = [card] + stacked_cards
            stacked_underlays = (
                all_played[:-1] if len(all_played) > 1 else [card] * min(2, total_played - 1)
            )

        target_name = ""
        target_added = 0
        if actor_name in prev_players_order and len(prev_players_order) > 1:
            idx = prev_players_order.index(actor_name)
            total_players = len(prev_players_order)
            if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
                for step in range(1, total_players):
                    candidate = prev_players_order[(idx + prev_direction * step) % total_players]
                    added = self.counts.get(candidate, 0) - prev_counts.get(candidate, 0)
                    if added > 0:
                        target_name = candidate
                        target_added = added
                        break
                if (
                    not target_name
                    and self.pending_draw > 0
                    and self.turn_name
                    and self.turn_name != actor_name
                ):
                    target_name = self.turn_name
            else:
                target_name = prev_players_order[(idx + prev_direction) % total_players]
                target_added = max(
                    0, self.counts.get(target_name, 0) - prev_counts.get(target_name, 0)
                )

        actor_is_you = self._is_you(actor_name)
        target_is_you = self._is_you(target_name)
        stats.record_play(
            actor_is_human=actor_is_you,
            target_is_human=target_is_you,
            card=card,
            total_played=total_played,
            target_added=target_added,
        )

        if chosen_color is None and card.is_wild and self.top_card is not None:
            chosen_color = self.top_card.color

        skip_card_queuing = bool(self.rules.get("skip_card_queuing", False))
        skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
        skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
        skipped_targets: Optional[list[str]] = None
        if (
            card.card_type == CardType.CARD_SKIP
            and not skip_card_queuing
            and self.pending_skips == 0
            and skip_multiple_players
            and total_played > 1
            and actor_name in prev_players_order
            and len(prev_players_order) > 1
        ):
            idx = prev_players_order.index(actor_name)
            total_players = len(prev_players_order)
            skipped_targets = [
                prev_players_order[(idx + prev_direction * step) % total_players]
                for step in range(1, total_played + 1)
            ]

        feedback = build_play_feedback(
            actor_key=actor_name,
            actor_name=actor_name,
            card=card,
            total_played=total_played,
            target_key=target_name,
            target_name=target_name,
            target_added=target_added,
            chosen_color=chosen_color,
            player_count=len(self.players_order),
            pending_draw=self.pending_draw,
            pending_skips=self.pending_skips,
            draw_card_queuing=bool(self.rules.get("draw_card_queuing", False)),
            skip_card_queuing=skip_card_queuing,
            skip_multiple_turns=skip_multiple_turns,
            skip_multiple_players=skip_multiple_players,
            skipped_targets=skipped_targets,
            actor_is_you=actor_is_you,
            target_is_you=target_is_you,
        )

        top_card = self.top_card if self.top_card is not None else card
        recorded_cards = list(stacked_underlays) + [top_card]
        for played in recorded_cards:
            self.table_stack.appendleft(_clone_card(played))

        stats.record_move(
            player_name=actor_name,
            action="play",
            message=feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
            is_you=actor_is_you,
            is_computer=self.players_is_computer.get(actor_name.lower(), False),
            cards=recorded_cards,
            chosen_color=chosen_color,
            was_penalty=(
                target_added > 0
                or (
                    self.pending_draw > 0
                    and card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4)
                )
            ),
        )
        return feedback, total_played, stacked_underlays
