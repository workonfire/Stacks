from dataclasses import dataclass, field
import time
from typing import Any, Optional, Sequence
from stackslib.enums import CardColor
from stackslib.game import Card, Game, Player
from ..settings import normalize_ai_difficulty
from .cards import SPECIAL_CARD_TYPES


def _clone_card(card: Card) -> Card:
    cloned = Card(card.card_type, card.color)
    cloned.color = card.color
    return cloned


@dataclass(slots=True)
class MoveRecord:
    turn_number: int
    player_name: str
    action: str  # "play", "draw", "pass"
    message: str
    icon_name: str = "dialog-information-symbolic"
    style: str = "neutral"
    is_you: bool = False
    is_computer: bool = False
    cards: list[Card] = field(default_factory=list)
    chosen_color: Optional[CardColor] = None
    drawn_count: int = 0
    was_penalty: bool = False
    was_skip_accept: bool = False
    is_winning_move: bool = False
    is_special: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.recompute_is_special()

    def recompute_is_special(self) -> None:
        if self.was_penalty or self.was_skip_accept or self.chosen_color is not None:
            self.is_special = True
            return
        if len(self.cards) > 1:
            self.is_special = True
            return
        self.is_special = any(
            card.card_type in SPECIAL_CARD_TYPES or card.card_type is None
            for card in self.cards
        )


@dataclass(slots=True)
class PlayerStanding:
    name: str
    cards_left: int
    is_winner: bool
    is_computer: bool = False
    ai_difficulty: Optional[str] = None


@dataclass(slots=True)
class GameStats:
    winner_name: str
    human_won: bool
    is_multiplayer: bool
    duration_seconds: float
    total_turns: int
    cards_played_by_human: int
    cards_drawn_by_human: int
    cards_on_table: int
    stacks_count: int
    special_cards_played: int
    penalty_cards_dealt: int
    standings: list[PlayerStanding] = field(default_factory=list)
    move_history: list[MoveRecord] = field(default_factory=list)
    table_stack: list[Card] = field(default_factory=list)
    move_filter_counts: Optional[tuple[int, int, int]] = None


class GameStatsTracker:
    """Tracks per-match statistics and builds GameStats for the summary screen."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.start_time = time.monotonic()
        self.total_turns = 0
        self.cards_played_by_human = 0
        self.cards_drawn_by_human = 0
        self.stacks_count = 0
        self.special_cards_played = 0
        self.penalty_cards_dealt = 0
        self.play_moves_count = 0
        self.draw_moves_count = 0
        self.special_moves_count = 0
        self.move_history: list[MoveRecord] = []

    @property
    def move_filter_counts(self) -> tuple[int, int, int]:
        return (self.play_moves_count, self.draw_moves_count, self.special_moves_count)

    def record_move(
        self,
        *,
        player_name: str,
        action: str,
        message: str,
        icon_name: str = "dialog-information-symbolic",
        style: str = "neutral",
        is_you: bool = False,
        is_computer: bool = False,
        cards: Optional[list[Card]] = None,
        chosen_color: Optional[CardColor] = None,
        drawn_count: int = 0,
        was_penalty: bool = False,
        was_skip_accept: bool = False,
    ) -> MoveRecord:
        record = MoveRecord(
            turn_number=len(self.move_history) + 1,
            player_name=player_name,
            action=action,
            message=message,
            icon_name=icon_name,
            style=style,
            is_you=is_you,
            is_computer=is_computer,
            cards=[_clone_card(card) for card in (cards or [])],
            chosen_color=chosen_color,
            drawn_count=drawn_count,
            was_penalty=was_penalty,
            was_skip_accept=was_skip_accept,
        )
        self.move_history.append(record)
        if action == "play":
            self.play_moves_count += 1
        elif action == "draw":
            self.draw_moves_count += 1
        if record.is_special:
            self.special_moves_count += 1
        return record

    def update_last_move_color(
        self,
        *,
        player_name: str,
        color: CardColor,
        message: Optional[str] = None,
    ) -> bool:
        if not self.move_history:
            return False
        last = self.move_history[-1]
        if last.action != "play" or last.player_name.lower() != player_name.lower():
            return False
        was_special = last.is_special
        last.chosen_color = color
        if last.cards:
            top = last.cards[-1]
            updated = Card(top.card_type, color)
            updated.color = color
            last.cards[-1] = updated
        if message:
            last.message = message
        last.recompute_is_special()
        if not was_special and last.is_special:
            self.special_moves_count += 1
        return True

    def mark_last_move_winning(self):
        if self.move_history:
            self.move_history[-1].is_winning_move = True

    def record_play(
        self,
        *,
        actor_is_human: bool,
        target_is_human: bool,
        card: Card,
        total_played: int,
        target_added: int,
    ):
        self.total_turns += 1
        if actor_is_human:
            self.cards_played_by_human += total_played
        if total_played > 1:
            self.stacks_count += 1
        if card.card_type in SPECIAL_CARD_TYPES or card.card_type is None:
            self.special_cards_played += total_played
        if target_added > 0:
            self.penalty_cards_dealt += target_added
            if target_is_human:
                self.cards_drawn_by_human += target_added

    def record_draw(self, *, is_human: bool, count: int = 1, is_penalty: bool = False):
        self.total_turns += 1
        if is_human:
            self.cards_drawn_by_human += count
        if is_penalty and count > 0:
            self.penalty_cards_dealt += count

    def record_pass(self):
        self.total_turns += 1

    def build_singleplayer_stats(
        self,
        game: Game,
        human_player: Optional[Player],
        winner: Player,
        is_multiplayer: bool,
    ) -> GameStats:
        duration = max(0.0, time.monotonic() - self.start_time)
        ordered_players = sorted(
            game.players,
            key=lambda p: (0 if p == winner else 1, len(p.hand)),
        )
        standings = [
            PlayerStanding(
                name=p.name,
                cards_left=len(p.hand),
                is_winner=(p == winner),
                is_computer=bool(getattr(p, "is_computer", False)),
                ai_difficulty=(
                    normalize_ai_difficulty(getattr(p, "ai_difficulty", None), default=None)
                    if getattr(p, "is_computer", False)
                    else None
                ),
            )
            for p in ordered_players
        ]
        return GameStats(
            winner_name=winner.name,
            human_won=(winner == human_player),
            is_multiplayer=is_multiplayer,
            duration_seconds=duration,
            total_turns=self.total_turns,
            cards_played_by_human=self.cards_played_by_human,
            cards_drawn_by_human=self.cards_drawn_by_human,
            cards_on_table=len(game.stack),
            stacks_count=self.stacks_count,
            special_cards_played=self.special_cards_played,
            penalty_cards_dealt=self.penalty_cards_dealt,
            standings=standings,
            move_history=list(self.move_history),
            table_stack=[_clone_card(card) for card in game.stack],
            move_filter_counts=self.move_filter_counts,
        )

    def build_multiplayer_stats(
        self,
        players_data: list[dict[str, Any]],
        winner_name: Optional[str],
        you_name: str,
        table_cards_count: int,
        table_stack: Optional[Sequence[Card]] = None,
    ) -> GameStats:
        duration = max(0.0, time.monotonic() - self.start_time)
        winner_key = winner_name.lower() if winner_name else ""
        ordered = sorted(
            players_data,
            key=lambda p: (
                0 if winner_key and str(p.get("name", "")).lower() == winner_key else 1,
                int(p.get("cards", 0)),
            ),
        )
        effective_winner = winner_name or (str(ordered[0].get("name", "")) if ordered else "")
        effective_winner_key = effective_winner.lower()
        standings = [
            PlayerStanding(
                name=str(p.get("name", "")),
                cards_left=int(p.get("cards", 0)),
                is_winner=(
                    bool(effective_winner_key)
                    and str(p.get("name", "")).lower() == effective_winner_key
                ),
                is_computer=bool(p.get("is_computer", False)),
                ai_difficulty=(
                    normalize_ai_difficulty(p.get("ai_difficulty"), default=None)
                    if p.get("is_computer", False)
                    else None
                ),
            )
            for p in ordered
        ]
        stack_snapshot = [_clone_card(card) for card in (table_stack or [])]
        return GameStats(
            winner_name=effective_winner,
            human_won=(bool(effective_winner_key) and effective_winner_key == you_name.lower()),
            is_multiplayer=True,
            duration_seconds=duration,
            total_turns=self.total_turns,
            cards_played_by_human=self.cards_played_by_human,
            cards_drawn_by_human=self.cards_drawn_by_human,
            cards_on_table=max(table_cards_count, len(stack_snapshot)),
            stacks_count=self.stacks_count,
            special_cards_played=self.special_cards_played,
            penalty_cards_dealt=self.penalty_cards_dealt,
            standings=standings,
            move_history=list(self.move_history),
            table_stack=stack_snapshot,
            move_filter_counts=self.move_filter_counts,
        )
