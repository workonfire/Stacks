from dataclasses import dataclass, field, replace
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
    played_by: Optional[Player] = None
    played_cards: list[Card] = field(default_factory=list)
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
        self._pending_wild_feedback_kwargs: Optional[dict[str, Any]] = None

    @property
    def table_stack(self) -> list[Card]:
        if self.game is None:
            return []
        return list(self.game.stack)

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
        self._pending_wild_feedback_kwargs = None

    def stop(self):
        self.game = None
        self.human_player = None
        self.computer_thinking = False
        self._pending_wild_feedback_kwargs = None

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
        self.stats.mark_last_move_winning()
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

        feedback_kwargs = dict(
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
        feedback = build_play_feedback(**feedback_kwargs)

        top_card = (
            self.game.last_played_card
            if self.game is not None and self.game.stack
            else card
        )
        played_cards = list(stacked_underlays) + [top_card]
        self.stats.record_move(
            player_name=actor.name,
            action="play",
            message=feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
            is_you=(actor == self.human_player),
            is_computer=bool(getattr(actor, "is_computer", False)),
            cards=played_cards,
            chosen_color=chosen_color,
            was_penalty=(
                target_added > 0
                or (
                    self.game is not None
                    and self.game.pending_draw > 0
                    and card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4)
                )
            ),
        )
        if event.type == GameEventType.AWAIT_COLOR_INPUT and actor == self.human_player:
            self._pending_wild_feedback_kwargs = feedback_kwargs
        else:
            self._pending_wild_feedback_kwargs = None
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
        if (
            hasattr(self.game, "history")
            and self.game.history
            and self.game.history[-1].action == "play"
            and self.game.history[-1].player_name == self.human_player.name
            and self.game.history[-1].chosen_color is None
        ):
            self.game.history[-1] = replace(self.game.history[-1], chosen_color=color)

        updated_move_message: Optional[str] = None
        if self._pending_wild_feedback_kwargs is not None:
            kwargs = dict(self._pending_wild_feedback_kwargs)
            kwargs["chosen_color"] = color
            kwargs["prompt_color_when_missing"] = False
            updated_move_message = build_play_feedback(**kwargs).message
            self._pending_wild_feedback_kwargs = None
        self.stats.update_last_move_color(
            player_name=self.human_player.name,
            color=color,
            message=updated_move_message,
        )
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

    def _execute_draw(
        self,
        actor: Player,
        *,
        is_you: bool,
    ) -> tuple[BannerFeedback, list[tuple[Player, str, int]]]:
        assert self.game is not None
        was_pending = self.game.pending_draw > 0
        drawn_cards = self.game.draw_card(actor)
        count = len(drawn_cards)
        self.stats.record_draw(is_human=is_you, count=count, is_penalty=was_pending)
        flash_effects = [(actor, "penalty", 1100)] if was_pending else []
        banner = BannerFeedback(
            message=format_draw_message(actor.name, count, is_you=is_you),
            icon_name="list-add-symbolic",
            style="penalty" if was_pending else "neutral",
        )
        self.stats.record_move(
            player_name=actor.name,
            action="draw",
            message=banner.message,
            icon_name=banner.icon_name,
            style=banner.style,
            is_you=is_you,
            is_computer=bool(getattr(actor, "is_computer", False)),
            drawn_count=count,
            was_penalty=was_pending,
        )
        return banner, flash_effects

    def _execute_pass(
        self,
        actor: Player,
        *,
        is_you: bool,
    ) -> tuple[BannerFeedback, list[tuple[Player, str, int]]]:
        assert self.game is not None
        pending_skips = self.pending_skips
        skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
        skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
        skipped_targets = (
            self._collect_skipped_players(
                actor,
                pending_skips if skip_multiple_players else 1,
                include_start=True,
            )
            if pending_skips > 0
            else []
        )

        self.game.pass_turn(actor)
        self.stats.record_pass()
        if pending_skips > 0:
            flash_effects = [(player, "blocked", 1000) for player in skipped_targets]
            banner = BannerFeedback(
                message=format_skip_accepted_message(
                    actor.name,
                    pending_skips,
                    skip_multiple_turns=skip_multiple_turns,
                    skip_multiple_players=skip_multiple_players,
                    is_you=is_you,
                ),
                icon_name="cross-symbolic",
                style="skip",
            )
            self.stats.record_move(
                player_name=actor.name,
                action="pass",
                message=banner.message,
                icon_name=banner.icon_name,
                style=banner.style,
                is_you=is_you,
                is_computer=bool(getattr(actor, "is_computer", False)),
                was_skip_accept=True,
            )
            return banner, flash_effects

        banner = BannerFeedback(
            message=format_pass_message(actor.name, is_you=is_you),
            icon_name="dialog-information-symbolic",
            style="neutral",
        )
        self.stats.record_move(
            player_name=actor.name,
            action="pass",
            message=banner.message,
            icon_name=banner.icon_name,
            style=banner.style,
            is_you=is_you,
            is_computer=bool(getattr(actor, "is_computer", False)),
            was_skip_accept=False,
        )
        return banner, []

    def draw_human_card(self) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)
        if self.computer_thinking or self.game.turn != self.human_player:
            return SingleplayerActionResult(ok=False)

        try:
            banner, flash_effects = self._execute_draw(self.human_player, is_you=True)
        except DrawNotAllowedError as error:
            return SingleplayerActionResult(
                ok=False,
                error=translate_server_error(str(error)),
            )

        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            flash_effects=flash_effects,
            scroll_hand_to_end=True,
            finished_stats=finished,
            schedule_computer=finished is None and self.should_schedule_computer,
        )

    def pass_human_turn(self) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)
        if self.computer_thinking or self.game.turn != self.human_player:
            return SingleplayerActionResult(ok=False)

        try:
            banner, flash_effects = self._execute_pass(self.human_player, is_you=True)
        except TurnPassNotAllowedError as error:
            return SingleplayerActionResult(
                ok=False,
                error=translate_server_error(str(error)),
            )

        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            flash_effects=flash_effects,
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
            difficulty_name = (
                actor.ai_difficulty.name.lower()
                if hasattr(actor, "ai_difficulty") and actor.ai_difficulty is not None
                else "medium"
            )
            logging.debug(
                f"[COMPUTER] {actor.name} ({difficulty_name}) has {len(playable_cards)} playable card(s): "
                f"{[repr(c) for c in playable_cards]}"
            )

            decision = turn.choose_decision()
            if decision is not None:
                card_to_play = decision.card
                event = self.game.play(
                    card_to_play,
                    actor,
                    chosen_color=decision.chosen_color,
                )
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
                top_card = self.game.last_played_card if self.game.stack else card_to_play
                result.played_by = actor
                result.played_cards = list(underlays) + [top_card]
                result.animate_table_card = True
            elif self.pending_skips > 0:
                logging.debug(
                    f"[COMPUTER] {actor.name} has no skip card, accepting {self.pending_skips} queued skip(s)"
                )
                result.banner, result.flash_effects = self._execute_pass(actor, is_you=False)
            else:
                logging.debug(
                    f"[COMPUTER] {actor.name} has no playable cards, drawing "
                    f"(pending={self.game.pending_draw})"
                )
                result.banner, result.flash_effects = self._execute_draw(actor, is_you=False)
        except Exception as e:
            logging.error(_("Error during computer move: {error}").format(error=e))

        self.computer_thinking = False
        result.finished_stats = self.check_winner()
        result.schedule_computer = (
            result.finished_stats is None and self.should_schedule_computer
        )
        return result
