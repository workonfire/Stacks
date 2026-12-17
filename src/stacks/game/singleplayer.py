from dataclasses import dataclass, field, replace
import logging
from typing import Any, Callable, Optional, Sequence
from stackslib.ai import AIDecision, AIStrategy, PublicGameView, build_public_view
from stackslib.enums import AIDifficulty, CardColor, CardType, GameEventType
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


@dataclass(slots=True)
class BannerFeedback:
    message: str
    icon_name: str = "dialog-information-symbolic"
    style: str = "neutral"
    pulse: bool = True


@dataclass(slots=True)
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


_UNSET: Any = object()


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
        return list(self.game.stack) if self.game is not None else []

    @property
    def table_stack_ref(self) -> Sequence[Card]:
        return self.game.stack if self.game is not None else ()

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
        return int(getattr(self.game, "pending_skips", 0) or 0) if self.game is not None else 0

    def get_skipped_turns(self, player: Player) -> int:
        if self.game is not None and hasattr(self.game, "get_skipped_turns"):
            return int(self.game.get_skipped_turns(player))
        return 0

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
        updated_card = Card(self.game.last_played_card.card_type, color)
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
            self.game, self.human_player, winner, self.is_multiplayer
        )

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
        total = len(self.game.players)
        offset = 0 if include_start else 1
        targets: list[Player] = []
        for step in range(offset, offset + count):
            player = self.game.players[(idx + direction * step) % total]
            if player not in targets:
                targets.append(player)
        return targets

    def _record_actor_move(
        self,
        actor: Player,
        action: str,
        *,
        message: str,
        icon_name: str,
        style: str,
        is_you: bool,
        **extra: Any,
    ):
        self.stats.record_move(
            player_name=actor.name,
            action=action,
            message=message,
            icon_name=icon_name,
            style=style,
            is_you=is_you,
            is_computer=bool(getattr(actor, "is_computer", False)),
            **extra,
        )

    def _find_draw_target(
        self,
        actor: Player,
        default_target: Player,
        prev_counts: dict[Player, int],
    ) -> tuple[Optional[Player], int]:
        if self.game is None or not self.game.players:
            return None, 0
        try:
            idx = self.game.players.index(actor)
        except ValueError:
            added = max(0, len(default_target.hand) - prev_counts.get(default_target, 0))
            return (default_target, added) if added > 0 else (None, 0)
        direction = int(getattr(self.game, "direction", 1) or 1)
        total = len(self.game.players)
        for step in range(1, total):
            candidate = self.game.players[(idx + direction * step) % total]
            added = len(candidate.hand) - prev_counts.get(candidate, 0)
            if added > 0:
                return candidate, added
        return None, 0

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
        if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
            effective_target, target_added = self._find_draw_target(
                actor, target_player, prev_counts
            )
        else:
            effective_target = target_player
            target_added = max(0, len(target_player.hand) - prev_counts.get(target_player, 0))
        stacked_underlays = ([card] + stacked_cards)[:-1] if stacked_cards else []
        actor_is_you = actor == self.human_player

        self.stats.record_play(
            actor_is_human=actor_is_you,
            target_is_human=(effective_target == self.human_player),
            card=card,
            total_played=total_played,
            target_added=target_added,
        )

        chosen_color: Optional[CardColor] = None
        if event.type == GameEventType.COLOR_CHANGED:
            chosen_color = event.payload.get("new_color")
            if chosen_color is not None:
                self.set_top_card_color(chosen_color)

        skip_card_queuing = bool(self.rules.get("skip_card_queuing", False))
        skip_multiple_turns = bool(self.rules.get("skip_multiple_turns", False))
        skip_multiple_players = bool(self.rules.get("skip_multiple_players", False))
        pending_skips = self.pending_skips
        skipped_targets = (
            self._collect_skipped_players(actor, total_played, include_start=False)
            if (
                card.card_type == CardType.CARD_SKIP
                and not skip_card_queuing
                and pending_skips == 0
                and skip_multiple_players
                and total_played > 1
            )
            else None
        )

        feedback_kwargs = dict(
            actor_key=actor,
            actor_name=actor.name,
            card=card,
            total_played=total_played,
            target_key=effective_target,
            target_name=effective_target.name if effective_target is not None else "",
            target_added=target_added,
            chosen_color=chosen_color,
            player_count=len(self.game.players) if self.game is not None else 2,
            prompt_color_when_missing=True,
            pending_draw=self.game.pending_draw if self.game is not None else 0,
            pending_skips=pending_skips,
            skip_card_queuing=skip_card_queuing,
            skip_multiple_turns=skip_multiple_turns,
            skip_multiple_players=skip_multiple_players,
            skipped_targets=skipped_targets,
            actor_is_you=actor_is_you,
            target_is_you=(effective_target == self.human_player),
        )
        feedback = build_play_feedback(**feedback_kwargs)

        top_card = self.game.last_played_card if (self.game is not None and self.game.stack) else card
        is_draw_penalty = target_added > 0 or (
            self.game is not None
            and self.game.pending_draw > 0
            and card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4)
        )
        self._record_actor_move(
            actor,
            "play",
            message=feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
            is_you=actor_is_you,
            cards=list(stacked_underlays) + [top_card],
            chosen_color=chosen_color,
            was_penalty=is_draw_penalty,
        )
        self._pending_wild_feedback_kwargs = (
            feedback_kwargs
            if event.type == GameEventType.AWAIT_COLOR_INPUT and actor_is_you
            else None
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
            return SingleplayerActionResult(ok=False, error=translate_server_error(str(e)))

        feedback, total_played, underlays = self._build_play_result(
            self.human_player, card, event, target_player, prev_counts
        )
        finished = self.check_winner()
        await_color = finished is None and event.type == GameEventType.AWAIT_COLOR_INPUT
        return SingleplayerActionResult(
            ok=True,
            play_feedback=feedback,
            stack_count=total_played,
            stacked_underlays=underlays,
            animate_table_card=True,
            finished_stats=finished,
            await_color=await_color,
            schedule_computer=(finished is None and not await_color and self.should_schedule_computer),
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
            message=format_color_choice_message(self.human_player.name, color, is_you=True),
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
        count = len(self.game.draw_card(actor))
        self.stats.record_draw(is_human=is_you, count=count, is_penalty=was_pending)
        flash_effects = [(actor, "penalty", 1100)] if was_pending else []
        banner = BannerFeedback(
            message=format_draw_message(actor.name, count, is_you=is_you),
            icon_name="list-add-symbolic",
            style="penalty" if was_pending else "neutral",
        )
        self._record_actor_move(
            actor,
            "draw",
            message=banner.message,
            icon_name=banner.icon_name,
            style=banner.style,
            is_you=is_you,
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
            was_skip_accept = True
        else:
            flash_effects = []
            banner = BannerFeedback(
                message=format_pass_message(actor.name, is_you=is_you),
                icon_name="dialog-information-symbolic",
                style="neutral",
            )
            was_skip_accept = False

        self._record_actor_move(
            actor,
            "pass",
            message=banner.message,
            icon_name=banner.icon_name,
            style=banner.style,
            is_you=is_you,
            was_skip_accept=was_skip_accept,
        )
        return banner, flash_effects

    def _run_human_turn_action(
        self,
        executor: Callable[[Player], tuple[BannerFeedback, list[tuple[Player, str, int]]]],
        error_type: type[Exception],
        *,
        scroll_hand_to_end: bool = False,
    ) -> SingleplayerActionResult:
        if self.game is None or self.human_player is None:
            return SingleplayerActionResult(ok=False)
        if self.computer_thinking or self.game.turn != self.human_player:
            return SingleplayerActionResult(ok=False)

        try:
            banner, flash_effects = executor(self.human_player)
        except error_type as error:
            return SingleplayerActionResult(ok=False, error=translate_server_error(str(error)))

        finished = self.check_winner()
        return SingleplayerActionResult(
            ok=True,
            banner=banner,
            flash_effects=flash_effects,
            scroll_hand_to_end=scroll_hand_to_end,
            finished_stats=finished,
            schedule_computer=finished is None and self.should_schedule_computer,
        )

    def draw_human_card(self) -> SingleplayerActionResult:
        return self._run_human_turn_action(
            lambda player: self._execute_draw(player, is_you=True),
            DrawNotAllowedError,
            scroll_hand_to_end=True,
        )

    def pass_human_turn(self) -> SingleplayerActionResult:
        return self._run_human_turn_action(
            lambda player: self._execute_pass(player, is_you=True),
            TurnPassNotAllowedError,
        )

    def is_heavy_ai_turn(self) -> bool:
        if self.game is None:
            return False
        actor = self.game.turn
        return (
            bool(getattr(actor, "is_computer", False))
            and getattr(actor, "ai_difficulty", None) == AIDifficulty.HARD
        )

    def prepare_computer_decision(self) -> Optional[tuple[Player, AIStrategy, PublicGameView]]:
        """Builds an immutable PublicGameView snapshot for off-thread AI evaluation."""
        if self.game is None:
            return None
        actor = self.game.turn
        if not any(self.game.is_card_playable(card) for card in actor.hand):
            return None
        return actor, actor.ai_strategy, build_public_view(self.game, actor)

    def _resolve_computer_decision(
        self,
        actor: Player,
        turn: Turn,
        precomputed_decision: Any,
    ) -> Optional[AIDecision]:
        assert self.game is not None
        if precomputed_decision is _UNSET:
            return turn.choose_decision()
        if precomputed_decision is None:
            return None
        if (
            isinstance(precomputed_decision, AIDecision)
            and precomputed_decision.card in actor.hand
            and self.game.is_card_playable(precomputed_decision.card)
        ):
            return precomputed_decision
        return turn.choose_decision()

    def execute_computer_move(
        self,
        *,
        precomputed_decision: Any = _UNSET,
    ) -> SingleplayerActionResult:
        if self.game is None:
            return SingleplayerActionResult(ok=False)

        result = SingleplayerActionResult(ok=True)
        try:
            actor = self.game.turn
            prev_counts = {p: len(p.hand) for p in self.game.players}
            target_player = self.game.next_turn
            turn = Turn(self.game)

            if logging.getLogger().isEnabledFor(logging.DEBUG):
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

            decision = self._resolve_computer_decision(actor, turn, precomputed_decision)
            if decision is not None:
                event = self.game.play(decision.card, actor, chosen_color=decision.chosen_color)
                feedback, total_played, underlays = self._build_play_result(
                    actor, decision.card, event, target_player, prev_counts
                )
                top_card = self.game.last_played_card if self.game.stack else decision.card
                result.play_feedback = feedback
                result.stack_count = total_played
                result.stacked_underlays = underlays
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
