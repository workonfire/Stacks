from typing import Any, Callable, Optional, Sequence
import weakref
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card, Game, Player
from ...game.feedback import PlayFeedback
from ...game.singleplayer import SingleplayerSession
from ...game.stats import GameStats, GameStatsTracker
from ...i18n import _
from ...multiplayer.state import MultiplayerGameState
from ...settings import COMPUTER_SPEED_DELAYS_MS, AppPreferences
from ..ai_turn_controller import AITurnController
from ..deal_controller import DealAnimationController, TableSnapshot
from ..game_session_controller import GameSessionController
from ..size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from ..widgets.cards import CardButton, CardFlightAnimator, HandView
from ..widgets.dialogs import show_color_picker_dialog, show_error_dialog
from ..widgets.history import GameHistorySidebar
from ..widgets.table import (
    EventBanner,
    GameActionBar,
    PlayerCard,
    PlayersStrip,
    TableCardView,
    TableHaloBackdrop,
    TableStatusBar,
)


_SKIP_PAUSE_MS: dict[str, tuple[int, int]] = {
    "slow": (1100, 750),
    "normal": (850, 600),
    "fast": (500, 380),
    "instant": (0, 0),
}
# (content_spacing, content_margin, min_sidebar_width, max_sidebar_width)
_GAME_VIEW_METRICS: dict[str, tuple[int, int, int, int]] = {
    SIZE_TIER_NORMAL: (10, 12, 330, 390),
    SIZE_TIER_MEDIUM: (7, 8, 315, 370),
    SIZE_TIER_COMPACT: (5, 6, 295, 345),
}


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
        self._pending_wild_button: Optional[CardButton] = None
        self._active_color_dialog: Optional[Adw.Dialog] = None
        self._last_stack_badge_count = 1
        self._last_stacked_cards: list[Card] = []
        self._animate_table_card = False
        self._animate_direction_reverse = False
        self._skip_pause_timer_id: Optional[int] = None
        self._skip_pause_focus: Optional[PlayerCard] = None
        self._skip_pause_overrides: dict[PlayerCard, int] = {}
        self._skip_pause_targets: dict[PlayerCard, int] = {}
        self._skip_pause_callback: Optional[Callable[[], None]] = None
        self._size_tier = SIZE_TIER_NORMAL

        self.stats = GameStatsTracker()
        self.sp_session = SingleplayerSession(self.stats)
        self.mp_state = MultiplayerGameState()
        self.deal_controller = DealAnimationController(self)
        self.session_controller = GameSessionController(self)
        self.ai_controller = AITurnController(
            session=self.sp_session,
            get_delays=self._get_computer_delays,
            on_thinking_started=self._on_computer_thinking_started,
            on_execute_move=self.session_controller.execute_computer_move,
        )

        self._build_shell()
        self._build_layout()
        self.flight_animator = CardFlightAnimator(
            overlay=self.animation_overlay,
            get_target_widget=self.table_card_view.get_card_target_widget,
            get_colorblind_mode=lambda: self.preferences.colorblind_mode,
            get_reduce_animations=self.animations_reduced,
            get_stack_cover_anchor=lambda: self.table_card_view.table_card_overlay,
            create_stack_cover=self.table_card_view.create_cover_widget,
            get_table_size_tier=lambda: self.table_card_view.size_tier,
        )

    def _build_shell(self):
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

        self.table_halo = TableHaloBackdrop(
            get_anchor_widget=lambda: self.table_card_view.table_card_overlay
            if hasattr(self, "table_card_view")
            else None,
        )
        self.table_halo.set_enabled(self.preferences.tabletop_background)
        self.table_halo.set_colorblind_mode(self.preferences.colorblind_mode)
        self.table_halo.set_reduce_animations(self.preferences.reduce_animations)
        self.main_scroll.get_vadjustment().connect(
            "value-changed", lambda _adj: self.table_halo.sync_position()
        )

        self.table_backdrop_overlay = Gtk.Overlay()
        self.table_backdrop_overlay.set_vexpand(True)
        self.table_backdrop_overlay.set_hexpand(True)
        self.table_backdrop_overlay.set_child(self.table_halo)
        self.table_backdrop_overlay.add_overlay(self.main_scroll)
        self.table_backdrop_overlay.set_measure_overlay(self.main_scroll, True)

        self.animation_overlay = Gtk.Overlay()
        self.animation_overlay.set_vexpand(True)
        self.animation_overlay.set_hexpand(True)
        self.animation_overlay.set_child(self.table_backdrop_overlay)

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

        self.players_strip = PlayersStrip(
            is_instant_scroll=lambda: self.animations_reduced()
            or (not self.mp_state.active and self.preferences.computer_speed == "instant"),
        )
        self.content_box.append(self.players_strip)

        hand_label = Gtk.Label()
        hand_label.set_markup(_("<b>Your cards:</b>"))
        hand_label.add_css_class("table-section-label")
        self.content_box.append(hand_label)

        self.hand_view = HandView(on_card_clicked=self.session_controller.on_card_clicked)
        self.content_box.append(self.hand_view)

        self.action_bar = GameActionBar(
            on_draw=self.session_controller.on_draw_card,
            on_pass=self.session_controller.on_pass_turn,
        )
        self.content_box.append(self.action_bar)

    # --- Properties & state helpers ---

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, margin, min_sidebar_w, max_sidebar_w = _GAME_VIEW_METRICS[normalized]
        self.content_box.set_spacing(spacing)
        for setter in (
            self.content_box.set_margin_top,
            self.content_box.set_margin_bottom,
            self.content_box.set_margin_start,
            self.content_box.set_margin_end,
        ):
            setter(margin)
        self.split_view.set_min_sidebar_width(min_sidebar_w)
        self.split_view.set_max_sidebar_width(max_sidebar_w)
        self.history_sidebar.set_size_tier(normalized)
        self.status_bar.set_size_tier(normalized)
        self.event_banner.set_size_tier(normalized)
        self.table_card_view.set_size_tier(
            normalized,
            animate=self.get_mapped() and not self.deal_controller.is_dealing,
            reduce_animations=self.animations_reduced(),
        )
        self.table_halo.set_size_tier(normalized)
        self.players_strip.set_size_tier(normalized)
        self.hand_view.set_window_size_tier(normalized)
        self.action_bar.set_size_tier(normalized)

    @property
    def is_multiplayer_active(self) -> bool:
        return self.mp_state.active

    @property
    def player_cards(self) -> dict[Any, PlayerCard]:
        return self.players_strip.player_cards

    @property
    def _active_source(self) -> Any:
        return self.mp_state if self.mp_state.active else self.sp_session

    def animations_reduced(self) -> bool:
        if self.preferences.reduce_animations:
            return True
        gtk_settings = Gtk.Settings.get_default()
        return gtk_settings is not None and not bool(
            gtk_settings.get_property("gtk-enable-animations")
        )

    def _get_computer_delays(self) -> tuple[int, int, int]:
        return COMPUTER_SPEED_DELAYS_MS.get(
            self.preferences.computer_speed,
            COMPUTER_SPEED_DELAYS_MS["normal"],
        )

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

    def has_active_color_dialog(self) -> bool:
        return self._active_color_dialog is not None

    @property
    def is_skip_paused(self) -> bool:
        return self._skip_pause_focus is not None

    def _is_input_blocked(self) -> bool:
        return (
            self.deal_controller.is_dealing
            or self.flight_animator.is_animating
            or self.is_skip_paused
            or self._active_color_dialog is not None
        )

    def cancel_skip_pause(self, *, restore_targets: bool = False):
        if self._skip_pause_timer_id is not None:
            GLib.source_remove(self._skip_pause_timer_id)
            self._skip_pause_timer_id = None
        if restore_targets:
            for card_widget, target_turns in self._skip_pause_targets.items():
                card_widget.set_skipped_turns(target_turns, animate=False)
        self._skip_pause_focus = None
        self._skip_pause_overrides.clear()
        self._skip_pause_targets.clear()
        self._skip_pause_callback = None

    def _finish_skip_pause(self) -> bool:
        callback = self._skip_pause_callback
        self.cancel_skip_pause()
        self.update_game(animate_counts=False)
        if callback is not None:
            callback()
        return False

    def try_start_skip_pause(
        self,
        *,
        on_complete: Optional[Callable[[], None]] = None,
        animate_counts: bool = True,
    ) -> bool:
        self.cancel_skip_pause()
        recent_blocked = self.players_strip.consume_recent_blocked()
        if not self.mp_state.active and self.preferences.computer_speed == "instant":
            return False

        snap = self.collect_table_snapshot()
        if snap is None:
            return False

        source = self._active_source
        is_skip_rule = (
            bool(source.rules.get("skip_multiple_turns", False))
            and snap.top_card is not None
            and snap.top_card.card_type == CardType.CARD_SKIP
        )

        overrides: dict[PlayerCard, int] = {}
        targets: dict[PlayerCard, int] = {}
        focus: Optional[PlayerCard] = None
        newly_blocked = False
        for card_widget, _is_active, skipped_turns, _count in snap.player_rows:
            if is_skip_rule and card_widget is recent_blocked and skipped_turns > 0:
                overrides[card_widget] = skipped_turns + 1
                targets[card_widget] = skipped_turns
                focus = card_widget
                newly_blocked = True
            elif card_widget.skipped_turns > skipped_turns:
                overrides[card_widget] = card_widget.skipped_turns
                targets[card_widget] = skipped_turns
                if focus is None:
                    focus = card_widget

        if focus is None:
            return False

        new_ms, existing_ms = (
            (850, 600)
            if self.mp_state.active
            else _SKIP_PAUSE_MS.get(self.preferences.computer_speed, _SKIP_PAUSE_MS["normal"])
        )
        delay_ms = new_ms if newly_blocked else existing_ms
        if delay_ms <= 0:
            return False

        self._skip_pause_focus = focus
        self._skip_pause_overrides = overrides
        self._skip_pause_targets = targets
        self._skip_pause_callback = on_complete
        self.update_game(animate_counts=animate_counts)
        if not newly_blocked:
            focus.flash_effect("blocked", duration_ms=min(900, delay_ms + 120))
        self._skip_pause_timer_id = GLib.timeout_add(delay_ms, self._finish_skip_pause)
        return True

    # --- Keyboard & preference handlers ---

    def play_card_at_index(self, index: int) -> bool:
        if self._is_input_blocked():
            return False
        buttons = self.hand_view.get_buttons()
        if not (0 <= index < len(buttons)) or not buttons[index].get_sensitive():
            return False
        self.session_controller.on_card_clicked(buttons[index].card, buttons[index])
        return True

    def _trigger_action_button(
        self,
        button: Optional[Gtk.Button],
        handler: Callable[[], None],
    ) -> bool:
        if self._is_input_blocked() or button is None or not button.get_sensitive():
            return False
        handler()
        return True

    def trigger_draw(self) -> bool:
        return self._trigger_action_button(
            self.action_bar.draw_btn, self.session_controller.on_draw_card
        )

    def trigger_pass(self) -> bool:
        return self._trigger_action_button(
            self.action_bar.pass_btn, self.session_controller.on_pass_turn
        )

    def set_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        self.table_halo.set_enabled(preferences.tabletop_background)
        self.table_halo.set_colorblind_mode(preferences.colorblind_mode)
        self.table_halo.set_reduce_animations(preferences.reduce_animations)
        post_cb = self.deal_controller.post_deal_callback
        was_dealing = self.deal_controller.cancel(reveal_immediately=True)
        if (
            self.is_skip_paused
            and not self.mp_state.active
            and preferences.computer_speed == "instant"
        ):
            self._finish_skip_pause()
        if self.animations_reduced():
            self.flight_animator.cancel()
            self.event_banner.stop_animations()
            self.table_card_view.stop_animations()
            self.status_bar.stop_animations()
            self.players_strip.stop_animations()
        if self.mp_state.active or self.sp_session.active:
            self.update_game(animate_counts=False)
            if was_dealing:
                if post_cb is not None:
                    post_cb()
                elif self.sp_session.active and self.sp_session.should_schedule_computer:
                    self.ai_controller.schedule(initial=True)

    # --- History sidebar ---

    def _current_table_stack_ref(self) -> Sequence[Card]:
        if self.mp_state.active:
            return self.mp_state.table_stack
        if self.sp_session.active:
            return self.sp_session.table_stack_ref
        return ()

    def sync_history_sidebar_data(self, *, force: bool = False):
        stack = self._current_table_stack_ref()
        if force or self.is_history_sidebar_open():
            self.history_sidebar.set_data(
                self.stats.move_history,
                stack,
                colorblind_mode=self.preferences.colorblind_mode,
                filter_counts=self.stats.move_filter_counts,
                defer=not force,
            )
        else:
            self.history_sidebar.set_counts(len(self.stats.move_history), len(stack))

    def is_history_sidebar_open(self) -> bool:
        return bool(self.split_view.get_show_sidebar())

    def set_history_sidebar_open(self, show: bool):
        if bool(show) == self.is_history_sidebar_open():
            return
        self.split_view.set_show_sidebar(show)

    def open_history_sidebar(self, tab_name: str = "history"):
        self.history_sidebar.set_active_tab(tab_name)
        if not self.is_history_sidebar_open():
            self.split_view.set_show_sidebar(True)
        else:
            self.sync_history_sidebar_data(force=True)

    def toggle_history_sidebar(self):
        self.set_history_sidebar_open(not self.is_history_sidebar_open())

    def _on_split_view_show_changed(self, split_view: Adw.OverlaySplitView, _param):
        is_open = bool(split_view.get_show_sidebar())
        if is_open:
            self.sync_history_sidebar_data(force=True)
        self.history_sidebar.set_open(is_open)
        if self.on_history_sidebar_changed is not None:
            self.on_history_sidebar_changed(is_open)

    # --- Lifecycle & page transitions ---

    def on_page_showing(self):
        self.deal_controller.on_page_showing()

    def on_page_shown(self):
        self.deal_controller.on_page_shown()

    def reset_view_state(self, initial_hand: Optional[list[Card]] = None):
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self._animate_table_card = False
        self._animate_direction_reverse = False
        self.stats.reset()
        self.split_view.set_show_sidebar(False)
        self.history_sidebar.set_open(False)
        self.history_sidebar.clear()
        self.cancel_skip_pause()
        self.players_strip.clear()
        self.table_card_view.clear()
        self.table_halo.clear()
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
        self.session_controller.setup_game(
            game,
            human_player,
            is_multiplayer=is_multiplayer,
            parent_window=parent_window,
        )

    def setup_multiplayer_game(
        self,
        on_play: Callable[[Card, Optional[CardColor]], None],
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.session_controller.setup_multiplayer_game(
            on_play=on_play,
            on_draw=on_draw,
            on_pass=on_pass,
            parent_window=parent_window,
        )

    def stop_game(self):
        self.deal_controller.cancel(reveal_immediately=False)
        self.cancel_skip_pause()
        self.ai_controller.cancel()
        self.event_banner.stop_animations()
        self.table_card_view.clear()
        self.table_halo.clear()
        self.flight_animator.cancel()
        self._pending_wild_button = None
        self.action_bar.clear()
        if self._active_color_dialog is not None:
            dialog = self._active_color_dialog
            self._active_color_dialog = None
            dialog.force_close()
        self.players_strip.clear()
        self.hand_view.reset()
        self.sp_session.stop()
        self._last_stacked_cards = []
        self._animate_direction_reverse = False
        self.split_view.set_show_sidebar(False)
        self.history_sidebar.set_open(False)
        self.history_sidebar.clear()
        self.status_bar.hide_pills()
        self.mp_state.stop()
        self.stats.reset()

    def shutdown(self):
        self.stop_game()
        self.ai_controller.shutdown()

    # --- Multiplayer protocol delegates ---

    def handle_multiplayer_error(self):
        self.session_controller.handle_multiplayer_error()

    def handle_multiplayer_play(self, player_name: str, card_dict: dict[str, Any]):
        self.session_controller.handle_multiplayer_play(player_name, card_dict)

    def handle_multiplayer_event(self, event_dict: dict[str, Any]):
        self.session_controller.handle_multiplayer_event(event_dict)

    def handle_multiplayer_info(self, message: str):
        self.session_controller.handle_multiplayer_info(message)

    def apply_multiplayer_state(self, state: dict[str, Any]):
        self.session_controller.apply_multiplayer_state(state)

    # --- Shared UI rendering ---

    def set_table_stack_visual(
        self,
        stack_count: int,
        underlays: list[Card],
        *,
        animate: bool = False,
    ):
        self._last_stack_badge_count = stack_count
        self._last_stacked_cards = underlays
        if animate:
            self._animate_table_card = True

    def consume_direction_reverse_animation(self) -> bool:
        should_animate = self._animate_direction_reverse
        self._animate_direction_reverse = False
        return should_animate

    def collect_table_snapshot(self) -> Optional[TableSnapshot]:
        if self.mp_state.active:
            mp = self.mp_state
            return TableSnapshot(
                cards_on_table=mp.table_cards_count,
                direction=mp.direction,
                pending_draw=mp.pending_draw,
                pending_type=mp.pending_draw_card_type,
                pending_skips=mp.pending_skips,
                top_card=mp.top_card,
                hand=mp.hand,
                is_thinking=False,
                is_your_turn=mp.your_turn,
                waiting_name=mp.turn_name,
                waiting_is_computer=mp.players_is_computer.get(mp.turn_name.lower(), False),
                player_rows=[
                    (
                        widget,
                        name == mp.turn_name,
                        mp.skipped_turns.get(name, 0),
                        mp.counts.get(name, 0),
                    )
                    for name, widget in self.player_cards.items()
                ],
            )
        if self.sp_session.active:
            game = self.sp_session.game
            human = self.sp_session.human_player
            assert game is not None and human is not None
            return TableSnapshot(
                cards_on_table=len(game.stack),
                direction=int(getattr(game, "direction", 1) or 1),
                pending_draw=game.pending_draw,
                pending_type=game.pending_draw_card_type,
                pending_skips=self.sp_session.pending_skips,
                top_card=game.last_played_card,
                hand=human.hand,
                is_thinking=self.sp_session.computer_thinking,
                is_your_turn=(game.turn == human),
                waiting_name=game.turn.name,
                waiting_is_computer=bool(getattr(game.turn, "is_computer", False)),
                player_rows=[
                    (
                        self.player_cards[player],
                        player == game.turn,
                        self.sp_session.get_skipped_turns(player),
                        len(player.hand),
                    )
                    for player in game.players
                    if player in self.player_cards
                ],
            )
        return None

    def render_table_card(self, last_card: Card):
        should_animate = self._animate_table_card and not self.animations_reduced()
        self._animate_table_card = False
        self.table_card_view.render(
            last_card,
            stack_count=self._last_stack_badge_count,
            stacked_underlays=self._last_stacked_cards,
            animate=should_animate,
            colorblind_mode=self.preferences.colorblind_mode,
        )
        self.table_halo.set_card(last_card)

    def _on_computer_thinking_started(self):
        if not self.sp_session.active or self.sp_session.game is None:
            return
        game = self.sp_session.game
        human = self.sp_session.human_player
        is_your_turn = game.turn == human
        if not is_your_turn or self.sp_session.computer_thinking:
            self.hand_view.disable_interaction()
        if self.is_skip_paused:
            self.action_bar.set_actions_sensitive(False)
            return
        self.action_bar.render(
            is_thinking=self.sp_session.computer_thinking,
            is_your_turn=is_your_turn,
            waiting_name=game.turn.name,
            rules=self.sp_session.rules,
            pending_draw=game.pending_draw,
            pending_skips=self.sp_session.pending_skips,
            has_drawn=self.sp_session.has_drawn_this_turn,
            has_playable=False,
            waiting_is_computer=bool(getattr(game.turn, "is_computer", False)),
            reduce_animations=self.animations_reduced(),
        )

    def finalize_draw_update(self):
        snap = self.collect_table_snapshot()
        if snap is None:
            return
        if len(self.hand_view.get_buttons()) != len(snap.hand):
            self.update_game(animate_counts=False)
            return

        source = self._active_source
        reduced = self.animations_reduced()
        rows = snap.player_rows
        if self.is_skip_paused:
            rows = [
                (
                    card_widget,
                    card_widget is self._skip_pause_focus,
                    self._skip_pause_overrides.get(card_widget, skipped_turns),
                    card_count,
                )
                for card_widget, _is_active, skipped_turns, card_count in rows
            ]
        self.players_strip.update_players(
            rows,
            animate_counts=False,
            reduce_animations=reduced,
        )
        can_interact = not snap.is_thinking and snap.is_your_turn and not self.is_skip_paused
        has_playable = self.hand_view.finalize_draw_interaction(
            is_playable=source.is_card_playable,
            can_interact=can_interact,
        )
        if self.is_skip_paused:
            self.action_bar.set_actions_sensitive(False)
        else:
            self.action_bar.render(
                is_thinking=snap.is_thinking,
                is_your_turn=snap.is_your_turn,
                waiting_name=snap.waiting_name,
                rules=source.rules,
                pending_draw=snap.pending_draw,
                pending_skips=snap.pending_skips,
                has_drawn=source.has_drawn_this_turn,
                has_playable=has_playable,
                waiting_is_computer=snap.waiting_is_computer,
                reduce_animations=reduced,
            )

    def update_game(self, animate_counts: bool = True):
        snap = self.collect_table_snapshot()
        if snap is None:
            return

        source = self._active_source
        reduced = self.animations_reduced()
        animate_reverse = self.consume_direction_reverse_animation() and not reduced

        self.status_bar.update(
            cards_on_table=snap.cards_on_table,
            pending_draw=snap.pending_draw,
            pending_card_type=snap.pending_type,
            pending_skips=snap.pending_skips,
            rules=source.rules,
            direction=snap.direction,
            animate_reverse=animate_reverse,
            animate=not reduced,
        )
        if snap.top_card is not None:
            self.render_table_card(snap.top_card)

        rows = snap.player_rows
        if self.is_skip_paused:
            rows = [
                (
                    card_widget,
                    card_widget is self._skip_pause_focus,
                    self._skip_pause_overrides.get(card_widget, skipped_turns),
                    card_count,
                )
                for card_widget, _is_active, skipped_turns, card_count in rows
            ]
        self.players_strip.update_players(
            rows,
            animate_counts=animate_counts,
            reduce_animations=reduced,
        )

        self.flight_animator.clear_hidden_hand_buttons()
        can_interact = not snap.is_thinking and snap.is_your_turn and not self.is_skip_paused
        self.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=can_interact,
            sort_hand=self.preferences.sort_hand,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=reduced,
        )
        if self.is_skip_paused:
            self.action_bar.set_actions_sensitive(False)
        else:
            self.action_bar.render(
                is_thinking=snap.is_thinking,
                is_your_turn=snap.is_your_turn,
                waiting_name=snap.waiting_name,
                rules=source.rules,
                pending_draw=snap.pending_draw,
                pending_skips=snap.pending_skips,
                has_drawn=source.has_drawn_this_turn,
                has_playable=self.hand_view.has_playable,
                waiting_is_computer=snap.waiting_is_computer,
                reduce_animations=reduced,
            )
        self.sync_history_sidebar_data()

    def show_play_feedback(self, feedback: PlayFeedback):
        if feedback.style == "reverse":
            self._animate_direction_reverse = True
        for player_key, effect, duration_ms in feedback.effects:
            self.players_strip.flash_effect(player_key, effect, duration_ms=duration_ms)
        self.event_banner.set_event(
            feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
            pulse=not self.animations_reduced(),
        )

    # --- Dialogs ---

    def show_color_picker(self):
        if self._active_color_dialog is not None:
            dialog = self._active_color_dialog
            self._active_color_dialog = None
            dialog.force_close()

        dialog_ref: list[Optional[weakref.ref[Adw.Dialog]]] = [None]

        def _on_cancelled(holder=dialog_ref):
            target = holder[0]() if holder[0] is not None else None
            if target is not None:
                self.session_controller.on_color_picker_cancelled(target)

        dialog = show_color_picker_dialog(
            parent=self._get_parent_window(),
            on_color_selected=self.session_controller.on_color_selected,
            on_cancelled=_on_cancelled,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=self.animations_reduced(),
        )
        dialog_ref[0] = weakref.ref(dialog)
        self._active_color_dialog = dialog

    def show_error(self, message: str):
        if self.mp_state.active and not self.deal_controller.is_dealing:
            self.flight_animator.cancel()
        show_error_dialog(self._get_parent_window(), message)
