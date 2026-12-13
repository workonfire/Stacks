from dataclasses import dataclass, field
import time
from typing import Any, Optional
from stackslib.game import Card, Game, Player
from ..settings import normalize_ai_difficulty
from .cards import SPECIAL_CARD_TYPES


@dataclass
class PlayerStanding:
    name: str
    cards_left: int
    is_winner: bool
    is_computer: bool = False
    ai_difficulty: Optional[str] = None


@dataclass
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
        )

    def build_multiplayer_stats(
        self,
        players_data: list[dict[str, Any]],
        winner_name: Optional[str],
        you_name: str,
        table_cards_count: int,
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
        return GameStats(
            winner_name=effective_winner,
            human_won=(bool(effective_winner_key) and effective_winner_key == you_name.lower()),
            is_multiplayer=True,
            duration_seconds=duration,
            total_turns=self.total_turns,
            cards_played_by_human=self.cards_played_by_human,
            cards_drawn_by_human=self.cards_drawn_by_human,
            cards_on_table=table_cards_count,
            stacks_count=self.stacks_count,
            special_cards_played=self.special_cards_played,
            penalty_cards_dealt=self.penalty_cards_dealt,
            standings=standings,
        )
