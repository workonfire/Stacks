from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.enums import CardColor, CardType
from stackslib.game import Card, Game, Player
from ...game.feedback import PlayFeedback
from ...game.singleplayer import SingleplayerActionResult, SingleplayerSession
from ...game.stats import GameStats, GameStatsTracker
from ...i18n import _
from ...multiplayer.state import MultiplayerGameState, StateUpdateResult
from ...settings import COMPUTER_SPEED_DELAYS_MS, AppPreferences, normalize_ai_difficulty
from ..widgets.card_flight import CardFlightAnimator
from ..widgets.color_picker_dialog import show_color_picker_dialog
from ..widgets.dialogs import show_error_dialog
from ..widgets.game_bars import GameActionBar, HandView, TableStatusBar
from ..widgets.game_widgets import CardButton, EventBanner, PlayerCard, TableCardView
from ..widgets.history_panel import GameHistorySidebar


class GameView(Gtk.Box):
    def __init__(
        self,
        on_game_finished: Optional[Callable[[GameStats], None]] = None,
        on_history_sidebar_changed: Optional[Callable[[bool], None]] = None,
        preferences: Optional[AppPreferences] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self.on_game_finished = on_game_finished
        self.on_history_sidebar_changed = on_history_sidebar_changed
        self.preferences = preferences or AppPreferences()
        self.parent_window: Optional[Gtk.Window] = None
        self.is_multiplayer = False
        self.player_cards: dict[Any, PlayerCard] = {}
        self._computer_timer_id: Optional[int] = None
        self._players_scroll_anim: Optional[Adw.TimedAnimation] = None
        self._players_scroll_idle_id: Optional[int] = None
        self._last_scrolled_active_card: Optional[PlayerCard] = None
        self._pending_wild_button: Optional[CardButton] = None
        self._active_color_dialog: Optional[Adw.Dialog] = None
        self._last_stack_badge_count = 1
        self._last_stacked_cards: list[Card] = []
        self._animate_table_card = False
        self._animate_direction_reverse = False

        self.stats = GameStatsTracker()
        self.sp_session = SingleplayerSession(self.stats)
        self.mp_state = MultiplayerGameState()

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.content_box.set_valign(Gtk.Align.CENTER)
        self.content_box.set_hexpand(True)
        for setter in (
            self.content_box.set_margin_top,
            self.content_box.set_margin_bottom,
            self.content_box.set_margin_start,
            self.content_box.set_margin_end,
        ):
            setter(12)

        content_clamp = Adw.Clamp()
        content_clamp.set_maximum_size(1160)
        content_clamp.set_tightening_threshold(900)
        content_clamp.set_valign(Gtk.Align.CENTER)
        content_clamp.set_vexpand(True)
        content_clamp.set_hexpand(True)
        content_clamp.set_child(self.content_box)

        self.main_scroll = Gtk.ScrolledWindow()
        self.main_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.main_scroll.set_child(content_clamp)
        self.main_scroll.set_vexpand(True)
        self.main_scroll.set_hexpand(True)

        self.animation_overlay = Gtk.Overlay()
        self.animation_overlay.set_vexpand(True)
        self.animation_overlay.set_hexpand(True)
        self.animation_overlay.set_child(self.main_scroll)

        self.history_sidebar = GameHistorySidebar(
            on_close=lambda: self.set_history_sidebar_open(False),
        )

        self.split_view = Adw.OverlaySplitView()
        self.split_view.set_vexpand(True)
        self.split_view.set_hexpand(True)
        self.split_view.set_collapsed(True)
        self.split_view.set_sidebar_position(Gtk.PackType.END)
        self.split_view.set_pin_sidebar(False)
        self.split_view.set_enable_show_gesture(False)
        self.split_view.set_enable_hide_gesture(True)
        self.split_view.set_min_sidebar_width(330)
        self.split_view.set_max_sidebar_width(390)
        self.split_view.set_sidebar_width_fraction(0.42)
        self.split_view.set_content(self.animation_overlay)
        self.split_view.set_sidebar(self.history_sidebar)
        self.split_view.set_show_sidebar(False)
        self.split_view.connect("notify::show-sidebar", self._on_split_view_show_changed)
        self.append(self.split_view)

        self._build_layout()
        self.flight_animator = CardFlightAnimator(
            overlay=self.animation_overlay,
            get_target_widget=self.table_card_view.get_card_target_widget,
            get_colorblind_mode=lambda: self.preferences.colorblind_mode,
            get_reduce_animations=self._animations_reduced,
        )

    def _animations_reduced(self) -> bool:
        if self.preferences.reduce_animations:
            return True
        gtk_settings = Gtk.Settings.get_default()
        return gtk_settings is not None and not bool(
            gtk_settings.get_property("gtk-enable-animations")
        )

    @property
    def is_multiplayer_active(self) -> bool:
        return self.mp_state.active

    @property
    def hand_box(self) -> Gtk.Box:
        return self.hand_view.hand_box

    def has_active_color_dialog(self) -> bool:
        return self._active_color_dialog is not None

    def play_card_at_index(self, index: int) -> bool:
        if self.flight_animator.is_animating or self._active_color_dialog is not None:
            return False
        buttons = self.hand_view.get_buttons()
        if not (0 <= index < len(buttons)) or not buttons[index].get_sensitive():
            return False
        self._on_card_clicked(buttons[index].card, buttons[index])
        return True

    def _trigger_action_button(
        self,
        button: Optional[Gtk.Button],
        handler: Callable[[], None],
    ) -> bool:
        if (
            self.flight_animator.is_animating
            or self._active_color_dialog is not None
            or button is None
            or not button.get_sensitive()
        ):
            return False
        handler()
        return True

    def trigger_draw(self) -> bool:
        return self._trigger_action_button(self.action_bar.draw_btn, self._on_draw_card)

    def trigger_pass(self) -> bool:
        return self._trigger_action_button(self.action_bar.pass_btn, self._on_pass_turn)

    def _build_layout(self):
        self.status_bar = TableStatusBar(
            on_cards_on_table_clicked=lambda: self.open_history_sidebar("stack"),
        )
        self.content_box.append(self.status_bar)

        self.event_banner = EventBanner(
            on_activate=lambda: self.open_history_sidebar("history"),
        )
        self.content_box.append(self.event_banner)

        self.table_card_view = TableCardView(
            on_activate=lambda: self.open_history_sidebar("stack"),
        )
        self.content_box.append(self.table_card_view)

        self.players_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.players_box.set_halign(Gtk.Align.CENTER)
        self.players_box.set_homogeneous(True)
        self.players_box.add_css_class("players-box")

        self.players_scroll = Gtk.ScrolledWindow()
        self.players_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.players_scroll.set_propagate_natural_height(True)
        self.players_scroll.set_overlay_scrolling(True)
        self.players_scroll.set_kinetic_scrolling(True)
        self.players_scroll.set_hexpand(True)
        self.players_scroll.set_child(self.players_box)

        players_wheel = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.VERTICAL
        )
        players_wheel.connect("scroll", self._on_players_wheel_scroll)
        self.players_scroll.add_controller(players_wheel)
        self.content_box.append(self.players_scroll)

        hand_label = Gtk.Label()
        hand_label.set_markup(_("<b>Your cards:</b>"))
        self.content_box.append(hand_label)

        self.hand_view = HandView(on_card_clicked=self._on_card_clicked)
        self.content_box.append(self.hand_view)

        self.action_bar = GameActionBar(
            on_draw=self._on_draw_card,
            on_pass=self._on_pass_turn,
        )
        self.content_box.append(self.action_bar)

    def _get_parent_window(self) -> Optional[Gtk.Window]:
        root = self.get_root()
        if isinstance(root, Gtk.Window):
            self.parent_window = root
            return root
        return self.parent_window

    def _set_parent_window(self, parent_window: Optional[Gtk.Window]):
        if parent_window is not None:
            self.parent_window = parent_window
            return
        root = self.get_root()
        if isinstance(root, Gtk.Window):
            self.parent_window = root

    def _cancel_players_scroll(self):
        if self._players_scroll_idle_id is not None:
            GLib.source_remove(self._players_scroll_idle_id)
            self._players_scroll_idle_id = None
        if self._players_scroll_anim is not None:
            self._players_scroll_anim.pause()
            self._players_scroll_anim = None

    def _on_players_wheel_scroll(self, _controller, _dx: float, dy: float) -> bool:
        if dy == 0:
            return False
        adj = self.players_scroll.get_hadjustment()
        if adj.get_upper() <= adj.get_page_size():
            return False
        self._cancel_players_scroll()
        step = adj.get_step_increment() or 40.0
        max_value = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        adj.set_value(max(adj.get_lower(), min(adj.get_value() + dy * step, max_value)))
        return True

    def _schedule_scroll_active_player(self, card_widget: PlayerCard):
        self._cancel_players_scroll()
        self._players_scroll_idle_id = GLib.idle_add(
            self._scroll_active_player_into_view,
            card_widget,
        )

    def _scroll_active_player_into_view(self, card_widget: PlayerCard) -> bool:
        self._players_scroll_idle_id = None
        if (
            card_widget.get_parent() is not self.players_box
            or not self.players_scroll.get_mapped()
        ):
            return False

        adj = self.players_scroll.get_hadjustment()
        page_size = adj.get_page_size()
        lower = adj.get_lower()
        upper = adj.get_upper()
        max_scroll = max(lower, upper - page_size)
        if max_scroll <= lower:
            return False

        ok, bounds = card_widget.compute_bounds(self.players_box)
        if not ok or bounds.get_width() <= 0:
            return False

        card_center_x = bounds.get_x() + bounds.get_width() / 2.0
        target_value = max(lower, min(card_center_x - page_size / 2.0, max_scroll))
        current_value = adj.get_value()
        if abs(target_value - current_value) < 1.0:
            return False

        if self._animations_reduced() or (
            not self.mp_state.active and self.preferences.computer_speed == "instant"
        ):
            adj.set_value(target_value)
            return False

        target = Adw.CallbackAnimationTarget.new(adj.set_value)
        anim = Adw.TimedAnimation.new(
            self.players_scroll,
            current_value,
            target_value,
            220,
            target,
        )
        anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        self._players_scroll_anim = anim
        anim.play()
        return False

    def _clear_players_box(self):
        self._cancel_players_scroll()
        self._last_scrolled_active_card = None
        for child in list(self.players_box):
            self.players_box.remove(child)
        self.player_cards.clear()

    @property
    def _active_source(self) -> Any:
        return self.mp_state if self.mp_state.active else self.sp_session

    def _should_auto_stack_card(self, card: Card) -> bool:
        rules = self._active_source.rules
        if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
            return bool(rules.get("draw_card_stacking", False))
        if not card.is_wild:
            return bool(rules.get("card_stacking", True))
        return False

    def set_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        if self._animations_reduced():
            self.flight_animator.cancel()
            self._cancel_players_scroll()
            self.event_banner.stop_animations()
            self.table_card_view.stop_animations()
            self.status_bar.stop_animations()
            for player_card in self.player_cards.values():
                player_card.stop_animations()
        if self.mp_state.active or self.sp_session.active:
            self.update_game(animate_counts=False)

    def _get_computer_delays(self) -> tuple[int, int, int]:
        return COMPUTER_SPEED_DELAYS_MS.get(
            self.preferences.computer_speed,
            COMPUTER_SPEED_DELAYS_MS["normal"],
        )

    def _current_table_stack(self) -> list[Card]:
        if self.mp_state.active:
            return list(self.mp_state.table_stack)
        if self.sp_session.active:
            return self.sp_session.table_stack
        return []

    def _sync_history_sidebar_data(self):
        self.history_sidebar.set_data(
            self.stats.move_history,
            self._current_table_stack(),
            colorblind_mode=self.preferences.colorblind_mode,
        )

    def is_history_sidebar_open(self) -> bool:
        return bool(self.split_view.get_show_sidebar())

    def set_history_sidebar_open(self, show: bool):
        if show:
            self._sync_history_sidebar_data()
            self.history_sidebar.set_open(True)
        self.split_view.set_show_sidebar(show)

    def open_history_sidebar(self, tab_name: str = "history"):
        self._sync_history_sidebar_data()
        self.history_sidebar.set_active_tab(tab_name)
        self.history_sidebar.set_open(True)
        self.split_view.set_show_sidebar(True)

    def toggle_history_sidebar(self):
        self.set_history_sidebar_open(not self.is_history_sidebar_open())

    def _on_split_view_show_changed(self, split_view: Adw.OverlaySplitView, _param):
        is_open = bool(split_view.get_show_sidebar())
        if is_open:
            self._sync_history_sidebar_data()
        self.history_sidebar.set_open(is_open)
        if self.on_history_sidebar_changed is not None:
            self.on_history_sidebar_changed(is_open)

    def _reset_view_state(self, initial_hand: Optional[list[Card]] = None):
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self._animate_table_card = False
        self._animate_direction_reverse = False
        self.stats.reset()
        self.split_view.set_show_sidebar(False)
        self.history_sidebar.set_open(False)
        self.history_sidebar.set_data([], [], colorblind_mode=self.preferences.colorblind_mode)
        self._clear_players_box()
        self.status_bar.hide_pills()
        self.hand_view.reset(initial_hand)
        self.main_scroll.get_vadjustment().set_value(0.0)

    def setup_game(
        self,
        game: Game,
        human_player: Player,
        is_multiplayer: bool = False,
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.stop_game()
        self.is_multiplayer = is_multiplayer
        self._set_parent_window(parent_window)
        self.sp_session.start(game, human_player, is_multiplayer=is_multiplayer)
        self._reset_view_state(initial_hand=human_player.hand)

        for player in game.players:
            card_widget = PlayerCard(player)
            self.player_cards[player] = card_widget
            self.players_box.append(card_widget)

        self.event_banner.set_event(
            _("Game started! Your turn.")
            if game.turn == human_player
            else _("Game started! Turn: {name}").format(name=game.turn.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
            pulse=False,
        )
        self.update_game(animate_counts=False)
        self.hand_view.animate_drawn = True

        if self.sp_session.should_schedule_computer:
            self._schedule_computer_turn(initial=True)

    def setup_multiplayer_game(
        self,
        on_play: Callable[[Card, Optional[CardColor]], None],
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.stop_game()
        self.is_multiplayer = True
        self._set_parent_window(parent_window)
        self.mp_state.start(on_play=on_play, on_draw=on_draw, on_pass=on_pass)
        self._reset_view_state()

    def stop_game(self):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
            self._computer_timer_id = None
        self.event_banner.stop_animations()
        self.table_card_view.stop_animations()
        self.flight_animator.cancel()
        self._cancel_players_scroll()
        self._last_scrolled_active_card = None
        self._pending_wild_button = None
        self.action_bar.clear()
        if self._active_color_dialog is not None:
            dialog = self._active_color_dialog
            self._active_color_dialog = None
            dialog.force_close()
        for player_card in self.player_cards.values():
            player_card.stop_animations()
        self.sp_session.stop()
        self._last_stacked_cards = []
        self._animate_direction_reverse = False
        self.split_view.set_show_sidebar(False)
        self.history_sidebar.set_open(False)
        self.status_bar.hide_pills()
        self.mp_state.stop()

    # --- Multiplayer protocol handlers ---

    def handle_multiplayer_play(self, player_name: str, card_dict: dict[str, Any]):
        self.mp_state.record_play_message(player_name, card_dict)

    def handle_multiplayer_event(self, event_dict: dict[str, Any]):
        self.mp_state.record_event_message(event_dict)

    def handle_multiplayer_info(self, message: str):
        parsed = self.mp_state.record_info_message(message, self.stats)
        if parsed is None:
            return
        if parsed.kind in ("draw", "pass", "skip"):
            self._last_stack_badge_count = 1
            self._last_stacked_cards = []
        if parsed.actor:
            player_card = self.player_cards.get(parsed.actor)
            if player_card is not None:
                if parsed.kind == "draw" and parsed.is_penalty:
                    player_card.flash_effect("penalty", duration_ms=1100)
                elif parsed.kind == "skip":
                    player_card.flash_effect("blocked", duration_ms=1000)
        self.event_banner.set_event(
            parsed.message,
            icon_name=parsed.icon_name,
            style=parsed.style,
            pulse=not self._animations_reduced(),
        )
        self._sync_history_sidebar_data()

    def apply_multiplayer_state(self, state: dict[str, Any]):
        if not self.mp_state.active:
            return

        if self.flight_animator.has_active_flights:
            self.flight_animator.cancel()

        result = self.mp_state.apply_state(
            state=state,
            stats=self.stats,
            has_existing_cards=bool(self.player_cards),
        )

        if result.players_order_changed:
            self._clear_players_box()
            for p_data in result.players_data:
                name = str(p_data.get("name", ""))
                is_computer = bool(p_data.get("is_computer", False))
                ai_difficulty = (
                    normalize_ai_difficulty(p_data.get("ai_difficulty"), default=None)
                    if is_computer
                    else None
                )
                p_obj = Player(
                    name,
                    is_computer=is_computer,
                    ai_difficulty=ai_difficulty,
                )
                initial = result.prev_counts.get(name, int(p_data.get("cards", 0)))
                card_widget = PlayerCard(p_obj, initial_count=initial)
                self.player_cards[name] = card_widget
                self.players_box.append(card_widget)

        is_opponent_play = (
            not result.first_state
            and not result.players_order_changed
            and result.played_actor is not None
            and bool(result.played_cards)
            and (
                not self.mp_state.you_name
                or result.played_actor.lower() != self.mp_state.you_name.lower()
            )
        )
        if is_opponent_play:
            self.flight_animator.fly_opponent_cards(
                self.player_cards.get(result.played_actor),
                result.played_cards,
                lambda r=result: self._commit_multiplayer_state(r),
                duration_ms=205,
            )
            return

        self._commit_multiplayer_state(result)

    def _commit_multiplayer_state(self, result: StateUpdateResult):
        if not self.mp_state.active:
            return

        if result.first_state and self.mp_state.turn_name:
            self.event_banner.set_event(
                _("Game started! Your turn.")
                if self.mp_state.your_turn
                else _("Game started! Turn: {name}").format(name=self.mp_state.turn_name),
                icon_name="dialog-information-symbolic",
                style="neutral",
                pulse=False,
            )

        if result.feedback is not None:
            self._last_stack_badge_count = result.total_played
            self._last_stacked_cards = result.stacked_underlays
            self._animate_table_card = True
            self._show_play_feedback(result.feedback)

        if result.finished:
            if result.winner_name:
                self.update_game(animate_counts=False)
                self.stats.mark_last_move_winning()
                game_stats = self.stats.build_multiplayer_stats(
                    players_data=result.players_data,
                    winner_name=result.winner_name,
                    you_name=self.mp_state.you_name,
                    table_cards_count=self.mp_state.table_cards_count,
                    table_stack=self.mp_state.table_stack,
                )
                self.stop_game()
                if self.on_game_finished is not None:
                    self.on_game_finished(game_stats)
            else:
                self.stop_game()
            return

        if result.first_state:
            self.hand_view.sync_baseline(self.mp_state.hand)
        self.update_game(animate_counts=not result.first_state)
        self.hand_view.animate_drawn = True

    # --- Shared UI rendering ---

    def _render_table_card(self, last_card: Card):
        should_animate = self._animate_table_card and not self._animations_reduced()
        self._animate_table_card = False
        self.table_card_view.render(
            last_card,
            stack_count=self._last_stack_badge_count,
            stacked_underlays=self._last_stacked_cards,
            animate=should_animate,
            colorblind_mode=self.preferences.colorblind_mode,
        )

    def update_game(self, animate_counts: bool = True):
        if self.mp_state.active:
            cards_on_table = self.mp_state.table_cards_count
            direction = self.mp_state.direction
            pending_draw = self.mp_state.pending_draw
            pending_type = self.mp_state.pending_draw_card_type
            pending_skips = self.mp_state.pending_skips
            top_card = self.mp_state.top_card
            hand = self.mp_state.hand
            is_thinking = False
            is_your_turn = self.mp_state.your_turn
            waiting_name = self.mp_state.turn_name
            waiting_is_computer = self.mp_state.players_is_computer.get(
                waiting_name.lower(), False
            )
            player_rows = [
                (
                    widget,
                    name == self.mp_state.turn_name,
                    self.mp_state.skipped_turns.get(name, 0),
                    self.mp_state.counts.get(name, 0),
                )
                for name, widget in self.player_cards.items()
            ]
        elif self.sp_session.active:
            game = self.sp_session.game
            human = self.sp_session.human_player
            assert game is not None and human is not None
            cards_on_table = len(game.stack)
            direction = int(getattr(game, "direction", 1) or 1)
            pending_draw, pending_type = game.pending_draw, game.pending_draw_card_type
            pending_skips = self.sp_session.pending_skips
            top_card = game.last_played_card
            hand = human.hand
            is_thinking = self.sp_session.computer_thinking
            is_your_turn = game.turn == human
            waiting_name = game.turn.name
            waiting_is_computer = bool(getattr(game.turn, "is_computer", False))
            player_rows = [
                (
                    self.player_cards[player],
                    player == game.turn,
                    self.sp_session.get_skipped_turns(player),
                    len(player.hand),
                )
                for player in game.players
                if player in self.player_cards
            ]
        else:
            return

        source = self._active_source
        reduced = self._animations_reduced()
        animate_reverse = self._animate_direction_reverse and not reduced
        self._animate_direction_reverse = False
        self.status_bar.update(
            cards_on_table=cards_on_table,
            pending_draw=pending_draw,
            pending_card_type=pending_type,
            pending_skips=pending_skips,
            rules=source.rules,
            direction=direction,
            animate_reverse=animate_reverse,
            animate=not reduced,
        )
        if top_card is not None:
            self._render_table_card(top_card)

        active_card: Optional[PlayerCard] = None
        for card_widget, is_active, skipped_turns, card_count in player_rows:
            card_widget.set_active(is_active)
            card_widget.set_skipped_turns(skipped_turns)
            card_widget.update_count(
                card_count,
                animate=animate_counts,
                reduce_animations=reduced,
            )
            if is_active:
                active_card = card_widget

        if active_card is not None and active_card is not self._last_scrolled_active_card:
            self._last_scrolled_active_card = active_card
            self._schedule_scroll_active_player(active_card)

        self.flight_animator.clear_hidden_hand_buttons()
        self.hand_view.render(
            cards=hand,
            is_playable=source.is_card_playable,
            can_interact=(not is_thinking and is_your_turn),
            sort_hand=self.preferences.sort_hand,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=reduced,
        )
        self.action_bar.render(
            is_thinking=is_thinking,
            is_your_turn=is_your_turn,
            waiting_name=waiting_name,
            rules=source.rules,
            pending_draw=pending_draw,
            pending_skips=pending_skips,
            has_drawn=source.has_drawn_this_turn,
            has_playable=any(source.is_card_playable(card) for card in hand),
            waiting_is_computer=waiting_is_computer,
            reduce_animations=reduced,
        )
        self._sync_history_sidebar_data()

    def _show_play_feedback(self, feedback: PlayFeedback):
        if feedback.style == "reverse":
            self._animate_direction_reverse = True
        for player_key, effect, duration_ms in feedback.effects:
            player_card = self.player_cards.get(player_key)
            if player_card is not None:
                player_card.flash_effect(effect, duration_ms=duration_ms)
        self.event_banner.set_event(
            feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
            pulse=not self._animations_reduced(),
        )

    # --- Hand play & auto-stack animations ---

    def _find_auto_stack_buttons(self, clicked_btn: CardButton) -> list[CardButton]:
        if not self._should_auto_stack_card(clicked_btn.card):
            return []
        target_type = clicked_btn.card.card_type
        return [
            btn
            for btn in self.hand_view.get_buttons()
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
        if clicked_btn is None or clicked_btn.get_parent() is not self.hand_box:
            self.flight_animator.cancel()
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
        self.flight_animator.fly_cards(
            specs,
            on_complete,
            duration_ms=200 if stacked_btns else 210,
            stagger_ms=stagger_ms,
            from_opponent=False,
            keep_hand_hidden=keep_hand_hidden,
        )

    def _send_multiplayer_play(self, card: Card, color: Optional[CardColor]):
        if self.mp_state.active and self.mp_state.your_turn and self.mp_state.on_play is not None:
            self.mp_state.on_play(card, color)

    # --- Player & AI actions ---

    def _schedule_computer_turn(self, *, initial: bool = False):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
            self._computer_timer_id = None
        initial_ms, between_ms, thinking_ms = self._get_computer_delays()
        delay_ms = initial_ms if initial else between_ms
        if delay_ms <= 0 and thinking_ms <= 0:
            self._computer_timer_id = GLib.idle_add(self._execute_computer_move)
        else:
            self._computer_timer_id = GLib.timeout_add(max(1, delay_ms), self.computer_play_turn)

    def _apply_singleplayer_result(self, result: SingleplayerActionResult):
        if not result.ok:
            if result.error:
                self.show_error(result.error)
            return

        if (
            result.played_by is not None
            and result.played_by != self.sp_session.human_player
            and result.played_cards
            and self.preferences.computer_speed != "instant"
        ):
            duration_ms = 175 if self.preferences.computer_speed == "fast" else 210
            self.flight_animator.fly_opponent_cards(
                self.player_cards.get(result.played_by),
                result.played_cards,
                lambda r=result: self._commit_singleplayer_result(r),
                duration_ms=duration_ms,
            )
            return

        self._commit_singleplayer_result(result)

    def _commit_singleplayer_result(self, result: SingleplayerActionResult):
        if not self.sp_session.active:
            return

        self._last_stack_badge_count = result.stack_count
        self._last_stacked_cards = result.stacked_underlays
        if result.animate_table_card:
            self._animate_table_card = True
        if result.scroll_hand_to_end:
            self.hand_view.scroll_to_end = True

        if result.play_feedback is not None:
            self._show_play_feedback(result.play_feedback)
        for player_key, effect, duration_ms in result.flash_effects:
            player_card = self.player_cards.get(player_key)
            if player_card is not None:
                player_card.flash_effect(effect, duration_ms=duration_ms)
        if result.banner is not None:
            self.event_banner.set_event(
                result.banner.message,
                icon_name=result.banner.icon_name,
                style=result.banner.style,
                pulse=result.banner.pulse and not self._animations_reduced(),
            )

        if result.finished_stats is not None:
            self.update_game(animate_counts=False)
            self.stop_game()
            if self.on_game_finished is not None:
                self.on_game_finished(result.finished_stats)
            return

        self.update_game()
        if result.await_color:
            self.show_color_picker()
        elif result.schedule_computer:
            self._schedule_computer_turn(initial=False)

    def _on_card_clicked(self, card: Card, card_btn: Optional[CardButton] = None):
        if self.flight_animator.is_animating:
            return

        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if card.is_wild:
                self.mp_state.pending_wild_card = card
                self._pending_wild_button = card_btn
                self.show_color_picker()
            elif self.mp_state.on_play is not None:
                self._animate_hand_play(
                    card_btn,
                    lambda c=card: self._send_multiplayer_play(c, None),
                    keep_hand_hidden=True,
                )
            return

        if not self.sp_session.active or self.sp_session.computer_thinking or not self.sp_session.is_human_turn:
            return

        if self.sp_session.is_card_playable(card):
            self._animate_hand_play(
                card_btn,
                lambda c=card: self._apply_singleplayer_result(
                    self.sp_session.play_human_card(c)
                ),
            )
        else:
            self._apply_singleplayer_result(self.sp_session.play_human_card(card))

    def _on_draw_card(self):
        if self.flight_animator.is_animating:
            return
        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            self.hand_view.scroll_to_end = True
            if self.mp_state.on_draw is not None:
                self.mp_state.on_draw()
            return
        self._apply_singleplayer_result(self.sp_session.draw_human_card())

    def _on_pass_turn(self):
        if self.flight_animator.is_animating:
            return
        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if self.mp_state.on_pass is not None:
                self.mp_state.on_pass()
            return
        self._apply_singleplayer_result(self.sp_session.pass_human_turn())

    def computer_play_turn(self) -> bool:
        self._computer_timer_id = None
        if not self.sp_session.active:
            return False
        _initial_ms, _between_ms, thinking_ms = self._get_computer_delays()
        if thinking_ms <= 0:
            self._execute_computer_move()
            return False
        self.sp_session.computer_thinking = True
        self.update_game()
        self._computer_timer_id = GLib.timeout_add(thinking_ms, self._execute_computer_move)
        return False

    def _execute_computer_move(self) -> bool:
        self._computer_timer_id = None
        if not self.sp_session.active:
            return False
        self._apply_singleplayer_result(self.sp_session.execute_computer_move())
        return False

    # --- Dialogs ---

    def show_color_picker(self):
        if self._active_color_dialog is not None:
            self._active_color_dialog.force_close()
            self._active_color_dialog = None

        self._active_color_dialog = show_color_picker_dialog(
            parent=self._get_parent_window(),
            on_color_selected=self._on_color_selected,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=self._animations_reduced(),
        )

    def _on_color_selected(self, color: CardColor):
        self._active_color_dialog = None
        if self.mp_state.active:
            pending_card = self.mp_state.pending_wild_card
            pending_btn = self._pending_wild_button
            self.mp_state.pending_wild_card = None
            self._pending_wild_button = None
            if pending_card is not None and self.mp_state.on_play is not None:
                self._animate_hand_play(
                    pending_btn,
                    lambda c=pending_card, col=color: self._send_multiplayer_play(c, col),
                    card_override=Card(pending_card.card_type, color),
                    keep_hand_hidden=True,
                )
            return

        self._apply_singleplayer_result(self.sp_session.apply_human_color(color))

    def show_error(self, message: str):
        show_error_dialog(self._get_parent_window(), message)
