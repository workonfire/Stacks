from dataclasses import dataclass, field
import logging
from typing import Any, Optional
from stackslib.enums import CardColor, CardType, GameEventType
from stackslib.exceptions import DrawNotAllowedError, TurnPassNotAllowedError
from stackslib.game import Card, Game, Player, Turn
from ..i18n import _
from ..multiplayer.client import translate_server_error
from .feedback import (
    PlayFeedback,
    build_play_feedback,
    format_color_choice_message,
    format_draw_message,
    format_pass_message,
    format_skip_accepted_message,
)
from .stats import GameStats, GameStatsTracker


@dataclass
class BannerFeedback:
    message: str
    icon_name: str = "dialog-information-symbolic"
    style: str = "neutral"
    pulse: bool = True


@dataclass
class SingleplayerActionResult:
    ok: bool = True
    error: Optional[str] = None
    play_feedback: Optional[PlayFeedback] = None
    banner: Optional[BannerFeedback] = None
    flash_effects: list[tuple[Player, str, int]] = field(default_factory=list)
    stack_count: int = 1
    stacked_underlays: list[Card] = field(default_factory=list)
    animate_table_card: bool = False
    scroll_hand_to_end: bool = False
    await_color: bool = False
    finished_stats: Optional[GameStats] = None
    schedule_computer: bool = False


class SingleplayerSession:
    """Manages local singleplayer match state, turn execution, and AI moves."""

    def __init__(self, stats: GameStatsTracker):
        self.stats = stats
        self.game: Optional[Game] = None
        self.human_player: Optional[Player] = None
        self.is_multiplayer = False
        self.computer_thinking = False

    @property
    def active(self) -> bool:
        return self.game is not None and self.human_player is not None

    @property
    def rules(self) -> dict[str, Any]:
        return self.game.rules if self.game is not None else {}

    @property
    def pending_draw(self) -> tuple[int, Optional[CardType]]:
        if self.game is None:
            return 0, None
        return self.game.pending_draw, self.game.pending_draw_card_type

    @property
    def pending_skips(self) -> int:
        if self.game is None:
            return 0
        return int(getattr(self.game, "pending_skips", 0) or 0)

    def get_skipped_turns(self, player: Player) -> int:
        if self.game is None:
            return 0
        if hasattr(self.game, "get_skipped_turns"):
            return int(self.game.get_skipped_turns(player))
        return 0

    def _collect_skipped_players(
        self,
        start_player: Player,
        count: int,
        *,
        include_start: bool,
    ) -> list[Player]:
        if self.game is None or not self.game.players or count <= 0:
            return []
        try:
            idx = self.game.players.index(start_player)
        except ValueError:
            return [start_player] if include_start else []
        direction = int(getattr(self.game, "direction", 1) or 1)
        total_players = len(self.game.players)
        offset_start = 0 if include_start else 1
        targets: list[Player] = []
        for step in range(offset_start, offset_start + count):
            player = self.game.players[(idx + direction * step) % total_players]
            if player not in targets:
                targets.append(player)
        return targets

    @property
    def has_drawn_this_turn(self) -> bool:
        return self.game.has_drawn_this_turn if self.game is not None else False

    @property
    def is_human_turn(self) -> bool:
        return (
            self.game is not None
            and self.human_player is not None
            and self.game.turn == self.human_player
        )

    @property
    def should_schedule_computer(self) -> bool:
        return (
            self.game is not None
            and self.human_player is not None
            and self.game.turn != self.human_player
            and self.game.turn.is_computer
        )

    def start(self, game: Game, human_player: Player, is_multiplayer: bool = False):
        self.game = game
        self.human_player = human_player
        self.is_multiplayer = is_multiplayer
        self.computer_thinking = False

    def stop(self):
        self.game = None
        self.human_player = None
        self.computer_thinking = False

    def is_card_playable(self, card: Card) -> bool:
        return self.game is not None and self.game.is_card_playable(card)

    def set_top_card_color(self, color: CardColor):
        if self.game is None or not self.game.stack:
            return
        top_card = self.game.last_played_card
        updated_card = Card(top_card.card_type, color)
        updated_card.color = color
        self.game.stack[0] = updated_card

    def check_winner(self) -> Optional[GameStats]:
        if self.game is None or self.human_player is None:
            return None
        winner = self.game.get_winner()
        if not winner:
            return None
        logging.debug(f"[WIN] {winner.name} won the game!")
        self.game.win(winner)
        return self.stats.build_singleplayer_stats(
            self.game,
            self.human_player,
            winner,
            self.is_multiplayer,
        )

    def _build_play_result(
        self,
        actor: Player,
        card: Card,
        event: Any,
        target_player: Player,
        prev_counts: dict[Player, int],
    ) -> tuple[PlayFeedback, int, list[Card]]:
        stacked_cards = list(event.payload.get("stacked_cards") or [])
        total_played = 1 + len(stacked_cards)
        target_added = len(target_player.hand) - prev_counts.get(target_player, 0)
        stacked_underlays = ([card] + stacked_cards)[:-1] if stacked_cards else []

        self.stats.record_play(
            actor_is_human=(actor == self.human_player),
            target_is_human=(target_player == self.human_player),
            card=card,
            total_played=total_played,
            target_added=target_added,
        )

        chosen_color: Optional[CardColor] = None
        if event.type == GameEventType.COLOR_CHANGED:
            chosen_color = event.payload.get("new_color")
            if chosen_color is not None:
                self.set_top_card_color(chosen_color)

        skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
        skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
        pending_skips = self.pending_skips
        skipped_targets: Optional[list[Player]] = None
        if (
            card.card_type == CardType.CARD_SKIP
            and pending_skips == 0
            and skip_multiple_players
            and total_played > 1
        ):
            skipped_targets = self._collect_skipped_players(
                actor,
                total_played,
                include_start=False,
            )

        feedback = build_play_feedback(
            actor_key=actor,
            actor_name=actor.name,
            card=card,
            total_played=total_played,
            target_key=target_player,
            target_name=target_player.name,
            target_added=target_added,
            chosen_color=chosen_color,
            player_count=len(self.game.players) if self.game is not None else 2,
            prompt_color_when_missing=True,
            pending_draw=self.game.pending_draw if self.game is not None else 0,
            pending_skips=pending_skips,
            skip_multiple_turns=skip_multiple_turns,
            skip_multiple_players=skip_multiple_players,
            skipped_targets=skipped_targets,
            actor_is_you=(actor == self.human_player),
            target_is_you=(target_player == self.human_player),
        )
        return feedback, total_played, stacked_underlays

    def play_human_card(self, card: Card) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)

        prev_counts = {p: len(p.hand) for p in self.game.players}
        target_player = self.game.next_turn

        try:
            event = self.game.play(card, self.human_player)
        except Exception as e:
            logging.error(_("Error while playing card: {error}").format(error=e))
            return SingleplayerActionResult(
                ok=False,
                error=translate_server_error(str(e)),
            )

        feedback, total_played, underlays = self._build_play_result(
            self.human_player,
            card,
            event,
            target_player,
            prev_counts,
        )
        finished = self.check_winner()
        if finished is not None:
            return SingleplayerActionResult(
                ok=True,
                play_feedback=feedback,
                stack_count=total_played,
                stacked_underlays=underlays,
                animate_table_card=True,
                finished_stats=finished,
            )

        if event.type == GameEventType.AWAIT_COLOR_INPUT:
            return SingleplayerActionResult(
                ok=True,
                play_feedback=feedback,
                stack_count=total_played,
                stacked_underlays=underlays,
                animate_table_card=True,
                await_color=True,
            )

        return SingleplayerActionResult(
            ok=True,
            play_feedback=feedback,
            stack_count=total_played,
            stacked_underlays=underlays,
            animate_table_card=True,
            schedule_computer=self.should_schedule_computer,
        )

    def apply_human_color(self, color: CardColor) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)

        logging.debug(f"[COLOR] Player chose color: {color.name}")
        self.set_top_card_color(color)
        banner = BannerFeedback(
            message=format_color_choice_message(
                self.human_player.name,
                color,
                is_you=True,
            ),
            icon_name="color-select-symbolic",
            style="wild",
        )
        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            finished_stats=finished,
            schedule_computer=finished is None and self.should_schedule_computer,
        )

    def draw_human_card(self) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)
        if self.computer_thinking or self.game.turn != self.human_player:
            return SingleplayerActionResult(ok=False)

        was_pending = self.game.pending_draw > 0
        try:
            drawn_cards = self.game.draw_card(self.human_player)
        except DrawNotAllowedError as error:
            return SingleplayerActionResult(
                ok=False,
                error=translate_server_error(str(error)),
            )

        count = len(drawn_cards)
        self.stats.record_draw(is_human=True, count=count, is_penalty=was_pending)
        flash_effects = [(self.human_player, "penalty", 1100)] if was_pending else []
        banner = self._build_draw_banner(
            self.human_player.name,
            count,
            was_pending,
            is_you=True,
        )
        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            flash_effects=flash_effects,
            stack_count=1,
            stacked_underlays=[],
            scroll_hand_to_end=True,
            finished_stats=finished,
            schedule_computer=finished is None and self.should_schedule_computer,
        )

    def pass_human_turn(self) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)
        if self.computer_thinking or self.game.turn != self.human_player:
            return SingleplayerActionResult(ok=False)

        pending_skips = self.pending_skips
        skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
        skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
        skipped_targets = (
            self._collect_skipped_players(
                self.human_player,
                pending_skips if skip_multiple_players else 1,
                include_start=True,
            )
            if pending_skips > 0
            else []
        )

        try:
            self.game.pass_turn(self.human_player)
        except TurnPassNotAllowedError as error:
            return SingleplayerActionResult(
                ok=False,
                error=translate_server_error(str(error)),
            )

        self.stats.record_pass()
        flash_effects: list[tuple[Player, str, int]] = []
        if pending_skips > 0:
            flash_effects = [(player, "blocked", 1000) for player in skipped_targets]
            banner = BannerFeedback(
                message=format_skip_accepted_message(
                    self.human_player.name,
                    pending_skips,
                    skip_multiple_turns=skip_multiple_turns,
                    skip_multiple_players=skip_multiple_players,
                    is_you=True,
                ),
                icon_name="cross-symbolic",
                style="skip",
            )
        else:
            banner = BannerFeedback(
                message=format_pass_message(self.human_player.name, is_you=True),
                icon_name="dialog-information-symbolic",
                style="neutral",
            )
        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            flash_effects=flash_effects,
            stack_count=1,
            stacked_underlays=[],
            finished_stats=finished,
            schedule_computer=finished is None and self.should_schedule_computer,
        )

    def execute_computer_move(self) -> SingleplayerActionResult:
        if self.game is None:
            return SingleplayerActionResult(ok=False)

        result = SingleplayerActionResult(ok=True)
        try:
            actor = self.game.turn
            prev_counts = {p: len(p.hand) for p in self.game.players}
            target_player = self.game.next_turn

            turn = Turn(self.game)
            playable_cards = turn.playable_cards
            logging.debug(
                f"[COMPUTER] {actor.name} has {len(playable_cards)} playable card(s): "
                f"{[repr(c) for c in playable_cards]}"
            )

            if playable_cards:
                card_to_play = playable_cards[0]
                event = self.game.play(card_to_play, actor)
                feedback, total_played, underlays = self._build_play_result(
                    actor,
                    card_to_play,
                    event,
                    target_player,
                    prev_counts,
                )
                result.play_feedback = feedback
                result.stack_count = total_played
                result.stacked_underlays = underlays
                result.animate_table_card = True
            elif self.pending_skips > 0:
                pending_skips = self.pending_skips
                skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
                skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
                skipped_targets = self._collect_skipped_players(
                    actor,
                    pending_skips if skip_multiple_players else 1,
                    include_start=True,
                )
                logging.debug(
                    f"[COMPUTER] {actor.name} has no skip card, accepting {pending_skips} queued skip(s)"
                )
                self.game.pass_turn(actor)
                self.stats.record_pass()
                result.flash_effects = [(player, "blocked", 1000) for player in skipped_targets]
                result.banner = BannerFeedback(
                    message=format_skip_accepted_message(
                        actor.name,
                        pending_skips,
                        skip_multiple_turns=skip_multiple_turns,
                        skip_multiple_players=skip_multiple_players,
                        is_you=False,
                    ),
                    icon_name="cross-symbolic",
                    style="skip",
                )
            else:
                was_pending = self.game.pending_draw > 0
                logging.debug(
                    f"[COMPUTER] {actor.name} has no playable cards, drawing "
                    f"(pending={self.game.pending_draw})"
                )
                drawn_cards = self.game.draw_card(actor)
                count = len(drawn_cards)
                self.stats.record_draw(is_human=False, count=count, is_penalty=was_pending)
                if was_pending:
                    result.flash_effects = [(actor, "penalty", 1100)]
                result.banner = self._build_draw_banner(
                    actor.name,
                    count,
                    was_pending,
                    is_you=False,
                )
        except Exception as e:
            logging.error(_("Error during computer move: {error}").format(error=e))

        self.computer_thinking = False
        result.finished_stats = self.check_winner()
        result.schedule_computer = (
            result.finished_stats is None and self.should_schedule_computer
        )
        return result

    @staticmethod
    def _build_draw_banner(
        actor_name: str,
        count: int,
        was_pending: bool,
        is_you: bool = False,
    ) -> BannerFeedback:
        return BannerFeedback(
            message=format_draw_message(actor_name, count, is_you=is_you),
            icon_name="list-add-symbolic",
            style="penalty" if was_pending else "neutral",
        )
