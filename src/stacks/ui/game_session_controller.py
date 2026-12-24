from typing import TYPE_CHECKING, Any, Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card, Game, Player
from ..game.singleplayer import SingleplayerActionResult, _UNSET
from ..i18n import _
from ..multiplayer.state import StateUpdateResult
from ..settings import normalize_ai_difficulty
from .widgets.cards import CardButton

if TYPE_CHECKING:
    from .views.game_view import GameView


class GameSessionController:
    """Coordinates singleplayer turns, multiplayer protocol updates, and card play actions."""

    def __init__(self, view: "GameView"):
        self.view = view

    # --- Match setup ---

    def setup_game(
        self,
        game: Game,
        human_player: Player,
        is_multiplayer: bool = False,
        parent_window: Optional[Gtk.Window] = None,
    ):
        v = self.view
        v.stop_game()
        v.is_multiplayer = is_multiplayer
        v._set_parent_window(parent_window)
        v.sp_session.start(game, human_player, is_multiplayer=is_multiplayer)
        v.reset_view_state(initial_hand=human_player.hand)

        for player in game.players:
            v.players_strip.add_player(player, player)

        v.event_banner.set_event(
            _("Game started! Your turn.")
            if game.turn == human_player
            else _("Game started! Turn: {name}").format(name=game.turn.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
            pulse=False,
        )
        v.deal_controller.begin_initial_deal()

    def setup_multiplayer_game(
        self,
        on_play: Callable[[Card, Optional[CardColor]], None],
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
        parent_window: Optional[Gtk.Window] = None,
    ):
        v = self.view
        v.stop_game()
        v.is_multiplayer = True
        v._set_parent_window(parent_window)
        v.mp_state.start(on_play=on_play, on_draw=on_draw, on_pass=on_pass)
        v.reset_view_state()

    # --- Multiplayer protocol handlers ---

    def handle_multiplayer_error(self):
        v = self.view
        if v.mp_state.active and not v.deal_controller.is_dealing:
            v.flight_animator.cancel()

    def handle_multiplayer_play(self, player_name: str, card_dict: dict[str, Any]):
        self.view.mp_state.record_play_message(player_name, card_dict)

    def handle_multiplayer_event(self, event_dict: dict[str, Any]):
        self.view.mp_state.record_event_message(event_dict)

    def handle_multiplayer_info(self, message: str):
        v = self.view
        parsed = v.mp_state.record_info_message(message, v.stats)
        if parsed is None:
            return
        if parsed.kind in ("draw", "pass", "skip"):
            v.set_table_stack_visual(1, [])
        if parsed.actor:
            if parsed.kind == "draw" and parsed.is_penalty:
                v.players_strip.flash_effect(parsed.actor, "penalty", duration_ms=1100)
            elif parsed.kind == "skip":
                v.players_strip.flash_effect(parsed.actor, "blocked", duration_ms=1000)
        v.event_banner.set_event(
            parsed.message,
            icon_name=parsed.icon_name,
            style=parsed.style,
            pulse=not v.animations_reduced(),
        )
        v.sync_history_sidebar_data()

    def apply_multiplayer_state(self, state: dict[str, Any]):
        v = self.view
        if not v.mp_state.active:
            return
        if v.deal_controller.is_dealing:
            v.deal_controller.cancel(reveal_immediately=True)
        if v.is_skip_paused:
            v.cancel_skip_pause(restore_targets=True)
        if v.flight_animator.has_active_flights:
            v.flight_animator.cancel()

        result = v.mp_state.apply_state(
            state=state,
            stats=v.stats,
            has_existing_cards=bool(v.player_cards),
        )

        if result.players_order_changed:
            v.players_strip.clear()
            for p_data in result.players_data:
                name = str(p_data.get("name", ""))
                is_computer = bool(p_data.get("is_computer", False))
                ai_difficulty = (
                    normalize_ai_difficulty(p_data.get("ai_difficulty"), default=None)
                    if is_computer
                    else None
                )
                p_obj = Player(name, is_computer=is_computer, ai_difficulty=ai_difficulty)
                initial = result.prev_counts.get(name, int(p_data.get("cards", 0)))
                v.players_strip.add_player(name, p_obj, initial_count=initial)

        is_opponent_play = (
            not result.first_state
            and not result.players_order_changed
            and result.played_actor is not None
            and bool(result.played_cards)
            and (
                not v.mp_state.you_name
                or result.played_actor.lower() != v.mp_state.you_name.lower()
            )
        )
        if is_opponent_play:
            v.flight_animator.fly_opponent_cards(
                v.players_strip.get(result.played_actor),
                result.played_cards,
                lambda r=result: self._commit_multiplayer_state(r),
                duration_ms=205,
            )
            return

        self._commit_multiplayer_state(result)

    def _commit_multiplayer_state(self, result: StateUpdateResult):
        v = self.view
        if not v.mp_state.active:
            return

        if result.first_state and v.mp_state.turn_name:
            v.event_banner.set_event(
                _("Game started! Your turn.")
                if v.mp_state.your_turn
                else _("Game started! Turn: {name}").format(name=v.mp_state.turn_name),
                icon_name="dialog-information-symbolic",
                style="neutral",
                pulse=False,
            )

        if result.feedback is not None:
            v.set_table_stack_visual(result.total_played, result.stacked_underlays, animate=True)
            v.show_play_feedback(result.feedback)

        if result.finished:
            if result.winner_name:
                v.update_game(animate_counts=False)
                v.stats.mark_last_move_winning()
                game_stats = v.stats.build_multiplayer_stats(
                    players_data=result.players_data,
                    winner_name=result.winner_name,
                    you_name=v.mp_state.you_name,
                    table_cards_count=v.mp_state.table_cards_count,
                    table_stack=v.mp_state.table_stack,
                )
                v.stop_game()
                if v.on_game_finished is not None:
                    v.on_game_finished(game_stats)
            else:
                v.stop_game()
            return

        if result.first_state:
            v.hand_view.sync_baseline(v.mp_state.hand)
            v.deal_controller.begin_initial_deal()
            return
        if v.deal_controller.try_animate_draw_update():
            return
        if v.try_start_skip_pause(
            on_complete=lambda: setattr(v.hand_view, "animate_drawn", True),
            animate_counts=True,
        ):
            return
        v.update_game(animate_counts=True)
        v.hand_view.animate_drawn = True

    # --- Hand play & auto-stack animations ---

    def _should_auto_stack_card(self, card: Card) -> bool:
        rules = self.view._active_source.rules
        if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
            return bool(rules.get("draw_card_stacking", False))
        if card.card_type is not None:
            return bool(rules.get("card_stacking", False))
        return False

    def _find_auto_stack_buttons(self, clicked_btn: CardButton) -> list[CardButton]:
        if not self._should_auto_stack_card(clicked_btn.card):
            return []
        target_type = clicked_btn.card.card_type
        return [
            btn
            for btn in self.view.hand_view.get_buttons()
            if btn is not clicked_btn and btn.card.card_type == target_type
        ]

    def _animate_hand_play(
        self,
        clicked_btn: Optional[CardButton],
        on_complete: Callable[[], None],
        *,
        card_override: Optional[Card] = None,
        keep_hand_hidden: bool = False,
    ):
        v = self.view
        if not v.hand_view.contains_button(clicked_btn):
            v.flight_animator.cancel()
            on_complete()
            return

        stacked_btns = self._find_auto_stack_buttons(clicked_btn)
        ordered_btns = [clicked_btn] + stacked_btns
        specs: list[tuple[Card, Gtk.Widget, Optional[CardButton]]] = [
            (
                card_override if (card_override is not None and idx == len(ordered_btns) - 1) else btn.card,
                btn,
                btn,
            )
            for idx, btn in enumerate(ordered_btns)
        ]

        stagger_ms = max(20, min(45, 110 // len(stacked_btns))) if stacked_btns else 0
        v.flight_animator.fly_cards(
            specs,
            on_complete,
            duration_ms=200 if stacked_btns else 210,
            stagger_ms=stagger_ms,
            from_opponent=False,
            keep_hand_hidden=keep_hand_hidden,
        )

    def _send_multiplayer_play(self, card: Card, color: Optional[CardColor]):
        mp = self.view.mp_state
        if mp.active and mp.your_turn and mp.on_play is not None:
            mp.on_play(card, color)

    # --- Player & AI actions ---

    def _apply_singleplayer_result(self, result: SingleplayerActionResult):
        v = self.view
        if not result.ok:
            if result.error:
                v.show_error(result.error)
            return

        if (
            result.played_by is not None
            and result.played_by != v.sp_session.human_player
            and result.played_cards
            and v.preferences.computer_speed != "instant"
        ):
            duration_ms = 175 if v.preferences.computer_speed == "fast" else 210
            v.flight_animator.fly_opponent_cards(
                v.players_strip.get(result.played_by),
                result.played_cards,
                lambda r=result: self._commit_singleplayer_result(r),
                duration_ms=duration_ms,
            )
            return

        self._commit_singleplayer_result(result)

    def _commit_singleplayer_result(self, result: SingleplayerActionResult):
        v = self.view
        if not v.sp_session.active:
            return

        v.set_table_stack_visual(
            result.stack_count,
            result.stacked_underlays,
            animate=result.animate_table_card,
        )
        if result.scroll_hand_to_end:
            v.hand_view.scroll_to_end = True

        if result.play_feedback is not None:
            v.show_play_feedback(result.play_feedback)
        for player_key, effect, duration_ms in result.flash_effects:
            v.players_strip.flash_effect(player_key, effect, duration_ms=duration_ms)
        if result.banner is not None:
            v.event_banner.set_event(
                result.banner.message,
                icon_name=result.banner.icon_name,
                style=result.banner.style,
                pulse=result.banner.pulse and not v.animations_reduced(),
            )

        if result.finished_stats is not None:
            v.update_game(animate_counts=False)
            v.stop_game()
            if v.on_game_finished is not None:
                v.on_game_finished(result.finished_stats)
            return

        def _after_commit():
            if not v.sp_session.active:
                return
            if result.schedule_computer:
                v.ai_controller.schedule(initial=False)

        if v.deal_controller.try_animate_draw_update(on_complete=_after_commit):
            return
        if v.try_start_skip_pause(on_complete=_after_commit):
            return

        v.update_game()
        _after_commit()

    def on_card_clicked(self, card: Card, card_btn: Optional[CardButton] = None):
        v = self.view
        if v.deal_controller.is_dealing or v.flight_animator.is_animating or v.is_skip_paused:
            return

        if v.mp_state.active:
            if not v.mp_state.your_turn:
                return
            if card.is_wild:
                v.mp_state.pending_wild_card = card
                v._pending_wild_button = card_btn
                v.show_color_picker()
            elif v.mp_state.on_play is not None:
                self._animate_hand_play(
                    card_btn,
                    lambda c=card: self._send_multiplayer_play(c, None),
                    keep_hand_hidden=True,
                )
            return

        if (
            not v.sp_session.active
            or v.sp_session.computer_thinking
            or not v.sp_session.is_human_turn
        ):
            return

        if v.sp_session.is_card_playable(card):
            if card.is_wild and not v.sp_session.will_play_empty_hand(card):
                v.sp_session.pending_wild_card = card
                v._pending_wild_button = card_btn
                v.show_color_picker()
                return
            self._animate_hand_play(
                card_btn,
                lambda c=card: self._apply_singleplayer_result(
                    v.sp_session.play_human_card(c)
                ),
            )
        else:
            self._apply_singleplayer_result(v.sp_session.play_human_card(card))

    def on_draw_card(self):
        v = self.view
        if v.deal_controller.is_dealing or v.flight_animator.is_animating or v.is_skip_paused:
            return
        if v.mp_state.active:
            if not v.mp_state.your_turn:
                return
            v.hand_view.scroll_to_end = True
            if v.mp_state.on_draw is not None:
                v.mp_state.on_draw()
            return
        self._apply_singleplayer_result(v.sp_session.draw_human_card())

    def on_pass_turn(self):
        v = self.view
        if v.deal_controller.is_dealing or v.flight_animator.is_animating or v.is_skip_paused:
            return
        if v.mp_state.active:
            if not v.mp_state.your_turn:
                return
            if v.mp_state.on_pass is not None:
                v.mp_state.on_pass()
            return
        self._apply_singleplayer_result(v.sp_session.pass_human_turn())

    def execute_computer_move(self, precomputed_decision: Any = _UNSET):
        v = self.view
        if not v.sp_session.active:
            return
        self._apply_singleplayer_result(
            v.sp_session.execute_computer_move(
                precomputed_decision=precomputed_decision,
            )
        )

    def on_color_picker_cancelled(self, dialog: Optional[Adw.Dialog] = None):
        v = self.view
        if dialog is not None and v._active_color_dialog is not dialog:
            return
        v._active_color_dialog = None
        v._pending_wild_button = None
        v.mp_state.pending_wild_card = None
        v.sp_session.pending_wild_card = None

    def on_color_selected(self, color: CardColor):
        v = self.view
        v._active_color_dialog = None
        if v.mp_state.active:
            pending_card = v.mp_state.pending_wild_card
            pending_btn = v._pending_wild_button
            v.mp_state.pending_wild_card = None
            v._pending_wild_button = None
            if pending_card is not None and v.mp_state.on_play is not None:
                self._animate_hand_play(
                    pending_btn,
                    lambda c=pending_card, col=color: self._send_multiplayer_play(c, col),
                    card_override=Card(pending_card.card_type, color),
                    keep_hand_hidden=True,
                )
            return

        pending_card = v.sp_session.pending_wild_card
        pending_btn = v._pending_wild_button
        v.sp_session.pending_wild_card = None
        v._pending_wild_button = None
        if pending_card is not None:
            self._animate_hand_play(
                pending_btn,
                lambda c=pending_card, col=color: self._apply_singleplayer_result(
                    v.sp_session.play_human_card(c, chosen_color=col)
                ),
                card_override=Card(pending_card.card_type, color),
            )
