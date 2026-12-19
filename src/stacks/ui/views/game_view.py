from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card, Game, Player
from ...game.feedback import PlayFeedback
from ...game.singleplayer import SingleplayerActionResult, SingleplayerSession, _UNSET
from ...game.stats import GameStats, GameStatsTracker
from ...i18n import _
from ...multiplayer.state import MultiplayerGameState, StateUpdateResult
from ...settings import COMPUTER_SPEED_DELAYS_MS, AppPreferences, normalize_ai_difficulty
from ..ai_turn_controller import AITurnController
from ..widgets.cards import CardButton, CardFlightAnimator, DealFlightStep, HandView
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


@dataclass(slots=True)
class _TableSnapshot:
    cards_on_table: int
    direction: int
    pending_draw: int
    pending_type: Optional[CardType]
    pending_skips: int
    top_card: Optional[Card]
    hand: list[Card]
    is_thinking: bool
    is_your_turn: bool
    waiting_name: str
    waiting_is_computer: bool
    player_rows: list[tuple[PlayerCard, bool, int, int]]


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
        self._is_dealing = False
        self._pending_deal_start = False
        self._page_transitioning = False
        self._deal_start_idle_id: Optional[int] = None
        self._deal_retry_timer_id: Optional[int] = None
        self._deal_fallback_timer_id: Optional[int] = None
        self._deal_reveal_timer_id: Optional[int] = None
        self._deal_retry_count = 0
        self._deal_session_token = 0
        self._post_deal_callback: Optional[Callable[[], None]] = None

        self.stats = GameStatsTracker()
        self.sp_session = SingleplayerSession(self.stats)
        self.mp_state = MultiplayerGameState()

        self.ai_controller = AITurnController(
            session=self.sp_session,
            get_delays=self._get_computer_delays,
            on_thinking_started=self.update_game,
            on_execute_move=self._execute_computer_move,
        )

        self._build_shell()
        self._build_layout()
        self.flight_animator = CardFlightAnimator(
            overlay=self.animation_overlay,
            get_target_widget=self.table_card_view.get_card_target_widget,
            get_colorblind_mode=lambda: self.preferences.colorblind_mode,
            get_reduce_animations=self._animations_reduced,
            get_stack_cover_anchor=lambda: self.table_card_view.table_card_overlay,
            create_stack_cover=self.table_card_view.create_cover_widget,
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
            is_instant_scroll=lambda: self._animations_reduced()
            or (not self.mp_state.active and self.preferences.computer_speed == "instant"),
        )
        self.content_box.append(self.players_strip)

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
    def hand_box(self) -> Gtk.Widget:
        return self.hand_view.hand_box

    @property
    def player_cards(self) -> dict[Any, PlayerCard]:
        return self.players_strip.player_cards

    @property
    def players_box(self) -> Gtk.Box:
        return self.players_strip.players_box

    @property
    def players_scroll(self) -> PlayersStrip:
        return self.players_strip

    @property
    def _active_source(self) -> Any:
        return self.mp_state if self.mp_state.active else self.sp_session

    def has_active_color_dialog(self) -> bool:
        return self._active_color_dialog is not None

    def play_card_at_index(self, index: int) -> bool:
        if (
            self._is_dealing
            or self.flight_animator.is_animating
            or self._active_color_dialog is not None
        ):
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
            self._is_dealing
            or self.flight_animator.is_animating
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

    def _should_auto_stack_card(self, card: Card) -> bool:
        rules = self._active_source.rules
        if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
            return bool(rules.get("draw_card_stacking", False))
        if card.card_type is not None:
            return bool(rules.get("card_stacking", True))
        return False

    def set_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        self.table_halo.set_enabled(preferences.tabletop_background)
        post_cb = self._post_deal_callback
        was_dealing = self._is_dealing
        if was_dealing:
            self._cancel_initial_deal(reveal_immediately=True)
        if self._animations_reduced():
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

    def _get_computer_delays(self) -> tuple[int, int, int]:
        return COMPUTER_SPEED_DELAYS_MS.get(
            self.preferences.computer_speed,
            COMPUTER_SPEED_DELAYS_MS["normal"],
        )

    def _current_table_stack_ref(self) -> Sequence[Card]:
        if self.mp_state.active:
            return self.mp_state.table_stack
        if self.sp_session.active:
            return self.sp_session.table_stack_ref
        return ()

    def _sync_history_sidebar_data(self, *, force: bool = False):
        stack = self._current_table_stack_ref()
        if force or self.is_history_sidebar_open():
            self.history_sidebar.set_data(
                self.stats.move_history,
                stack,
                colorblind_mode=self.preferences.colorblind_mode,
            )
        else:
            self.history_sidebar.set_counts(len(self.stats.move_history), len(stack))

    def is_history_sidebar_open(self) -> bool:
        return bool(self.split_view.get_show_sidebar())

    def set_history_sidebar_open(self, show: bool):
        if show:
            self._sync_history_sidebar_data(force=True)
            self.history_sidebar.set_open(True)
        self.split_view.set_show_sidebar(show)

    def open_history_sidebar(self, tab_name: str = "history"):
        self._sync_history_sidebar_data(force=True)
        self.history_sidebar.set_active_tab(tab_name)
        self.history_sidebar.set_open(True)
        self.split_view.set_show_sidebar(True)

    def toggle_history_sidebar(self):
        self.set_history_sidebar_open(not self.is_history_sidebar_open())

    def _on_split_view_show_changed(self, split_view: Adw.OverlaySplitView, _param):
        is_open = bool(split_view.get_show_sidebar())
        if is_open:
            self._sync_history_sidebar_data(force=True)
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
        self.history_sidebar.clear()
        self.players_strip.clear()
        self.table_card_view.clear()
        self.table_halo.clear()
        self.status_bar.hide_pills()
        self.hand_view.reset(initial_hand)
        self.main_scroll.get_vadjustment().set_value(0.0)

    def on_page_showing(self):
        self._page_transitioning = True
        if self._deal_start_idle_id is not None:
            GLib.source_remove(self._deal_start_idle_id)
            self._deal_start_idle_id = None
        if self._deal_retry_timer_id is not None:
            GLib.source_remove(self._deal_retry_timer_id)
            self._deal_retry_timer_id = None

    def on_page_shown(self):
        self._page_transitioning = False
        if self._pending_deal_start and self._is_dealing:
            self._schedule_deal_start()

    def _cancel_deal_timers(self):
        if self._deal_start_idle_id is not None:
            GLib.source_remove(self._deal_start_idle_id)
            self._deal_start_idle_id = None
        if self._deal_retry_timer_id is not None:
            GLib.source_remove(self._deal_retry_timer_id)
            self._deal_retry_timer_id = None
        if self._deal_fallback_timer_id is not None:
            GLib.source_remove(self._deal_fallback_timer_id)
            self._deal_fallback_timer_id = None
        if self._deal_reveal_timer_id is not None:
            GLib.source_remove(self._deal_reveal_timer_id)
            self._deal_reveal_timer_id = None

    def _cancel_initial_deal(self, *, reveal_immediately: bool = False):
        self._cancel_deal_timers()
        self._deal_session_token += 1
        was_dealing = self._is_dealing
        self._is_dealing = False
        self._pending_deal_start = False
        self._deal_retry_count = 0
        self._post_deal_callback = None
        if not was_dealing:
            return

        self.flight_animator.cancel()
        self.hand_view.cancel_deal_reveal(reveal_face_up=reveal_immediately)
        if reveal_immediately:
            self.table_card_view.reveal_card(animate=False)
            snap = self._collect_table_snapshot()
            if snap is not None:
                if snap.top_card is not None:
                    self.table_halo.set_card(snap.top_card)
                self.players_strip.update_players(
                    snap.player_rows,
                    animate_counts=False,
                    reduce_animations=True,
                )
            self.hand_view.animate_drawn = True

    def _begin_initial_deal(self):
        snap = self._collect_table_snapshot()
        if snap is None:
            return

        if self._animations_reduced():
            self.update_game(animate_counts=False)
            self.hand_view.animate_drawn = True
            if self.sp_session.active and self.sp_session.should_schedule_computer:
                self.ai_controller.schedule(initial=True)
            return

        self._cancel_deal_timers()
        self._deal_session_token += 1
        token = self._deal_session_token
        self._is_dealing = True
        self._pending_deal_start = True
        self._deal_retry_count = 0

        source = self._active_source
        self.status_bar.update(
            cards_on_table=snap.cards_on_table,
            pending_draw=snap.pending_draw,
            pending_card_type=snap.pending_type,
            pending_skips=snap.pending_skips,
            rules=source.rules,
            direction=snap.direction,
            animate_reverse=False,
            animate=False,
        )
        if snap.top_card is not None:
            self.table_card_view.render(
                snap.top_card,
                stack_count=1,
                stacked_underlays=None,
                animate=False,
                colorblind_mode=self.preferences.colorblind_mode,
                face_down=True,
            )
        self.table_halo.clear()

        for card_widget, _is_active, skipped_turns, _card_count in snap.player_rows:
            card_widget.set_active(False)
            card_widget.set_skipped_turns(skipped_turns)
            card_widget.set_dealing_count(0, bump=False)

        self.flight_animator.clear_hidden_hand_buttons()
        self.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=False,
            sort_hand=self.preferences.sort_hand,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=False,
            dealing=True,
            sort_as_playable=snap.is_your_turn,
        )
        self.action_bar.clear()
        self._sync_history_sidebar_data()

        if not self._page_transitioning and self.get_mapped():
            self._schedule_deal_start()
        self._deal_fallback_timer_id = GLib.timeout_add(
            450,
            self._on_deal_fallback_timeout,
            token,
        )

    def _schedule_deal_start(self):
        if self._deal_start_idle_id is not None:
            return
        token = self._deal_session_token
        self._deal_start_idle_id = GLib.idle_add(self._try_start_pending_deal, token)

    def _on_deal_fallback_timeout(self, token: int) -> bool:
        self._deal_fallback_timer_id = None
        if token != self._deal_session_token or not self._is_dealing or not self._pending_deal_start:
            return False
        self._page_transitioning = False
        self._schedule_deal_start()
        return False

    def _on_deal_retry_timeout(self, token: int) -> bool:
        self._deal_retry_timer_id = None
        if token != self._deal_session_token or not self._is_dealing or not self._pending_deal_start:
            return False
        self._try_start_pending_deal(token)
        return False

    def _resolve_human_player_card(self) -> Optional[PlayerCard]:
        if self.sp_session.active and self.sp_session.human_player is not None:
            return self.players_strip.get(self.sp_session.human_player)
        if self.mp_state.active and self.mp_state.you_name:
            direct = self.players_strip.get(self.mp_state.you_name)
            if direct is not None:
                return direct
            target_lower = self.mp_state.you_name.lower()
            for name, widget in self.player_cards.items():
                if isinstance(name, str) and name.lower() == target_lower:
                    return widget
        return None

    def _try_start_pending_deal(self, token: int) -> bool:
        self._deal_start_idle_id = None
        if token != self._deal_session_token or not self._is_dealing or not self._pending_deal_start:
            return False

        snap = self._collect_table_snapshot()
        if snap is None:
            self._cancel_initial_deal(reveal_immediately=False)
            return False

        table_target = self.table_card_view.get_card_target_widget()
        hand_buttons = self.hand_view.get_buttons()
        bounds_ready = False
        if self.animation_overlay.get_mapped() and table_target.get_mapped():
            ok_tbl, tbl_bounds = table_target.compute_bounds(self.animation_overlay)
            if ok_tbl and tbl_bounds.get_width() > 0 and tbl_bounds.get_height() > 0:
                sample_target: Optional[Gtk.Widget] = (
                    hand_buttons[0]
                    if hand_buttons
                    else (snap.player_rows[0][0] if snap.player_rows else None)
                )
                if sample_target is not None and sample_target.get_mapped():
                    ok_dst, dst_bounds = sample_target.compute_bounds(self.animation_overlay)
                    bounds_ready = ok_dst and dst_bounds.get_width() > 0 and dst_bounds.get_height() > 0
                elif sample_target is None:
                    bounds_ready = True

        if not bounds_ready:
            if self._deal_retry_count < 20:
                self._deal_retry_count += 1
                self._deal_retry_timer_id = GLib.timeout_add(
                    30,
                    self._on_deal_retry_timeout,
                    token,
                )
                return False
            self._complete_initial_deal(token)
            return False

        self._pending_deal_start = False
        if self._deal_fallback_timer_id is not None:
            GLib.source_remove(self._deal_fallback_timer_id)
            self._deal_fallback_timer_id = None

        human_card = self._resolve_human_player_card()
        max_opponent_flights = 8

        # Build per-seat flight queues so cards deal round-robin like a real table.
        seat_queues: list[list[DealFlightStep]] = []
        for card_widget, _is_active, _skipped, card_count in snap.player_rows:
            is_human = card_widget is human_card
            queue: list[DealFlightStep] = []
            if is_human:
                total_human = len(hand_buttons)
                for idx, btn in enumerate(hand_buttons):
                    landed_count = idx + 1

                    def _on_human_landed(
                        _btn=btn,
                        _cw=card_widget,
                        _cnt=landed_count,
                        _tok=token,
                    ):
                        if _tok != self._deal_session_token or not self._is_dealing:
                            return
                        self.hand_view.reveal_dealt_card_back(_btn)
                        _cw.set_dealing_count(_cnt, bump=True)

                    queue.append(
                        DealFlightStep(
                            target_widget=btn,
                            is_human=True,
                            hand_button=btn,
                            on_landed=_on_human_landed,
                        )
                    )
                if total_human == 0 and card_count > 0:
                    card_widget.set_dealing_count(card_count, bump=False)
            else:
                flights = min(card_count, max_opponent_flights)
                for idx in range(flights):
                    landed_count = (
                        card_count
                        if idx == flights - 1
                        else max(idx + 1, int(round((idx + 1) * card_count / flights)))
                    )

                    def _on_opp_landed(
                        _cw=card_widget,
                        _cnt=landed_count,
                        _tok=token,
                    ):
                        if _tok != self._deal_session_token or not self._is_dealing:
                            return
                        _cw.set_dealing_count(_cnt, bump=True)

                    queue.append(
                        DealFlightStep(
                            target_widget=card_widget,
                            is_human=False,
                            hand_button=None,
                            on_landed=_on_opp_landed,
                        )
                    )
            if queue:
                seat_queues.append(queue)

        if human_card is None and hand_buttons:
            fallback_queue: list[DealFlightStep] = []
            for btn in hand_buttons:
                def _on_fallback_landed(_btn=btn, _tok=token):
                    if _tok != self._deal_session_token or not self._is_dealing:
                        return
                    self.hand_view.reveal_dealt_card_back(_btn)

                fallback_queue.append(
                    DealFlightStep(
                        target_widget=btn,
                        is_human=True,
                        hand_button=btn,
                        on_landed=_on_fallback_landed,
                    )
                )
            seat_queues.insert(0, fallback_queue)

        steps: list[DealFlightStep] = []
        max_rounds = max((len(q) for q in seat_queues), default=0)
        for r in range(max_rounds):
            for queue in seat_queues:
                if r < len(queue):
                    steps.append(queue[r])

        if not steps:
            self._on_all_dealt_landed(token)
            return False

        total_steps = len(steps)
        stagger_ms = max(26, min(62, 840 // max(1, total_steps - 1))) if total_steps > 1 else 0
        duration_ms = 225 if total_steps <= 16 else 195
        self.flight_animator.deal_cards(
            steps,
            on_complete=lambda t=token: self._on_all_dealt_landed(t),
            duration_ms=duration_ms,
            stagger_ms=stagger_ms,
        )
        return False

    def _on_all_dealt_landed(self, token: int):
        if token != self._deal_session_token or not self._is_dealing:
            return

        snap = self._collect_table_snapshot()
        if snap is not None and snap.top_card is not None:
            self.table_halo.set_card(snap.top_card)
        self.table_card_view.reveal_card(animate=not self._animations_reduced(), duration_ms=230)

        # Brief beat after all cards have been dealt before flipping the player's hand face-up.
        self._deal_reveal_timer_id = GLib.timeout_add(
            260,
            self._on_reveal_hand_timeout,
            token,
        )

    def _make_will_be_playable_check(self) -> Callable[[Card], bool]:
        snap = self._collect_table_snapshot()
        if snap is None or snap.is_thinking or not snap.is_your_turn:
            return lambda _card: False
        source = self._active_source
        return source.is_card_playable

    def _on_reveal_hand_timeout(self, token: int) -> bool:
        self._deal_reveal_timer_id = None
        if token != self._deal_session_token or not self._is_dealing:
            return False
        self.hand_view.animate_flip_all_face_up(
            stagger_ms=45,
            duration_ms=260,
            will_be_playable=self._make_will_be_playable_check(),
            on_complete=lambda t=token: self._complete_initial_deal(t),
        )
        return False

    def _complete_initial_deal(self, token: int):
        if token != self._deal_session_token or not self._is_dealing:
            return
        self._cancel_deal_timers()
        self._is_dealing = False
        self._pending_deal_start = False
        post_cb = self._post_deal_callback
        self._post_deal_callback = None
        self.hand_view.cancel_deal_reveal(reveal_face_up=True)
        self.table_card_view.reveal_card(animate=False)
        self.update_game(animate_counts=False)
        self.hand_view.animate_drawn = True

        if post_cb is not None:
            post_cb()
        elif self.sp_session.active and self.sp_session.should_schedule_computer:
            self.ai_controller.schedule(initial=True)

    def _detect_drawn_seats(
        self,
        snap: _TableSnapshot,
        *,
        allow_opponent_flight: bool,
    ) -> list[tuple[PlayerCard, int, int, bool]]:
        human_card = self._resolve_human_player_card()
        drawn: list[tuple[PlayerCard, int, int, bool]] = []
        for card_widget, _is_active, _skipped, new_count in snap.player_rows:
            prev_count = card_widget.displayed_count
            if new_count > prev_count:
                is_human = card_widget is human_card
                if is_human or allow_opponent_flight:
                    drawn.append((card_widget, prev_count, new_count, is_human))
        return drawn

    def _try_animate_draw_update(
        self,
        *,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> bool:
        if self._animations_reduced():
            return False
        snap = self._collect_table_snapshot()
        if snap is None:
            return False

        allow_opponent_flight = (
            self.mp_state.active or self.preferences.computer_speed != "instant"
        )
        drawn_seats = self._detect_drawn_seats(
            snap,
            allow_opponent_flight=allow_opponent_flight,
        )
        if not drawn_seats:
            return False

        source = self._active_source
        animate_reverse = self._animate_direction_reverse
        self._animate_direction_reverse = False

        self.status_bar.update(
            cards_on_table=snap.cards_on_table,
            pending_draw=snap.pending_draw,
            pending_card_type=snap.pending_type,
            pending_skips=snap.pending_skips,
            rules=source.rules,
            direction=snap.direction,
            animate_reverse=animate_reverse,
            animate=True,
        )
        if snap.top_card is not None:
            self._render_table_card(snap.top_card)

        drawn_prev_map = {cw: prev_cnt for cw, prev_cnt, _new_cnt, _is_h in drawn_seats}
        non_drawing_rows = []
        for card_widget, is_active, skipped_turns, new_count in snap.player_rows:
            if card_widget in drawn_prev_map:
                card_widget.set_active(is_active)
                card_widget.set_skipped_turns(skipped_turns)
                card_widget.set_dealing_count(drawn_prev_map[card_widget], bump=False)
            else:
                non_drawing_rows.append((card_widget, is_active, skipped_turns, new_count))
        if non_drawing_rows:
            self.players_strip.update_players(
                non_drawing_rows,
                animate_counts=True,
                reduce_animations=False,
            )

        self.flight_animator.clear_hidden_hand_buttons()
        can_interact_now = not snap.is_thinking and snap.is_your_turn
        drawn_buttons = self.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=can_interact_now,
            sort_hand=self.preferences.sort_hand,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=False,
            hide_drawn_for_flight=True,
            sort_as_playable=snap.is_your_turn,
        )
        self._sync_history_sidebar_data()

        self._cancel_deal_timers()
        self._deal_session_token += 1
        token = self._deal_session_token
        self._is_dealing = True
        self._pending_deal_start = False
        self._deal_retry_count = 0
        self._post_deal_callback = on_complete if on_complete is not None else (lambda: None)

        self._deal_start_idle_id = GLib.idle_add(
            self._launch_draw_flights_when_ready,
            token,
            drawn_seats,
            drawn_buttons,
        )
        return True

    def _launch_draw_flights_when_ready(
        self,
        token: int,
        drawn_seats: list[tuple[PlayerCard, int, int, bool]],
        drawn_buttons: list[CardButton],
    ) -> bool:
        self._deal_start_idle_id = None
        if token != self._deal_session_token or not self._is_dealing:
            return False

        table_target = self.table_card_view.get_card_target_widget()
        sample_target: Optional[Gtk.Widget] = (
            drawn_buttons[0] if drawn_buttons else drawn_seats[0][0]
        )
        bounds_ready = False
        if (
            self.animation_overlay.get_mapped()
            and table_target.get_mapped()
            and sample_target is not None
            and sample_target.get_mapped()
        ):
            ok_tbl, tbl_b = table_target.compute_bounds(self.animation_overlay)
            ok_dst, dst_b = sample_target.compute_bounds(self.animation_overlay)
            bounds_ready = (
                ok_tbl
                and tbl_b.get_width() > 0
                and tbl_b.get_height() > 0
                and ok_dst
                and dst_b.get_width() > 0
                and dst_b.get_height() > 0
            )

        if not bounds_ready:
            if self._deal_retry_count < 10:
                self._deal_retry_count += 1
                self._deal_retry_timer_id = GLib.timeout_add(
                    20,
                    self._on_draw_retry_timeout,
                    token,
                    drawn_seats,
                    drawn_buttons,
                )
                return False
            self._complete_initial_deal(token)
            return False

        max_opponent_flights = 8
        steps: list[DealFlightStep] = []
        for card_widget, prev_count, new_count, is_human in drawn_seats:
            delta = max(0, new_count - prev_count)
            if delta == 0:
                continue
            if is_human and drawn_buttons:
                total_btns = len(drawn_buttons)
                for idx, btn in enumerate(drawn_buttons):
                    landed_count = (
                        new_count
                        if idx == total_btns - 1
                        else min(new_count, prev_count + idx + 1)
                    )

                    def _on_human_drawn_landed(
                        _btn=btn,
                        _cw=card_widget,
                        _cnt=landed_count,
                        _tok=token,
                    ):
                        if _tok != self._deal_session_token or not self._is_dealing:
                            return
                        self.hand_view.reveal_dealt_card_back(_btn)
                        _cw.set_dealing_count(_cnt, bump=True)

                    steps.append(
                        DealFlightStep(
                            target_widget=btn,
                            is_human=True,
                            hand_button=btn,
                            on_landed=_on_human_drawn_landed,
                        )
                    )
            else:
                flights = min(delta, max_opponent_flights)
                for idx in range(flights):
                    landed_count = (
                        new_count
                        if idx == flights - 1
                        else prev_count + max(idx + 1, int(round((idx + 1) * delta / flights)))
                    )

                    def _on_opp_drawn_landed(
                        _cw=card_widget,
                        _cnt=landed_count,
                        _tok=token,
                    ):
                        if _tok != self._deal_session_token or not self._is_dealing:
                            return
                        _cw.set_dealing_count(_cnt, bump=True)

                    steps.append(
                        DealFlightStep(
                            target_widget=card_widget,
                            is_human=False,
                            hand_button=None,
                            on_landed=_on_opp_drawn_landed,
                        )
                    )

        if not steps:
            self._on_drawn_cards_landed(token, drawn_buttons)
            return False

        total_steps = len(steps)
        only_opponent = all(not s.is_human for s in steps)
        if total_steps == 1:
            stagger_ms = 0
            duration_ms = 360 if only_opponent else 310
        else:
            stagger_ms = max(50, min(82, 420 // max(1, total_steps - 1)))
            duration_ms = 300 if only_opponent else 275
        self.flight_animator.deal_cards(
            steps,
            on_complete=lambda t=token, btns=drawn_buttons: self._on_drawn_cards_landed(t, btns),
            duration_ms=duration_ms,
            stagger_ms=stagger_ms,
            easing=Adw.Easing.EASE_IN_OUT_CUBIC,
            from_under_stack=True,
        )
        return False

    def _on_draw_retry_timeout(
        self,
        token: int,
        drawn_seats: list[tuple[PlayerCard, int, int, bool]],
        drawn_buttons: list[CardButton],
    ) -> bool:
        self._deal_retry_timer_id = None
        if token != self._deal_session_token or not self._is_dealing:
            return False
        self._launch_draw_flights_when_ready(token, drawn_seats, drawn_buttons)
        return False

    def _on_drawn_cards_landed(self, token: int, drawn_buttons: list[CardButton]):
        if token != self._deal_session_token or not self._is_dealing:
            return
        if not drawn_buttons:
            self._complete_initial_deal(token)
            return
        self._deal_reveal_timer_id = GLib.timeout_add(
            150,
            self._on_reveal_drawn_buttons_timeout,
            token,
            drawn_buttons,
        )

    def _on_reveal_drawn_buttons_timeout(
        self,
        token: int,
        drawn_buttons: list[CardButton],
    ) -> bool:
        self._deal_reveal_timer_id = None
        if token != self._deal_session_token or not self._is_dealing:
            return False
        self.hand_view.animate_flip_buttons_face_up(
            drawn_buttons,
            stagger_ms=45,
            duration_ms=230,
            will_be_playable=self._make_will_be_playable_check(),
            on_complete=lambda t=token: self._complete_initial_deal(t),
        )
        return False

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
            self.players_strip.add_player(player, player)

        self.event_banner.set_event(
            _("Game started! Your turn.")
            if game.turn == human_player
            else _("Game started! Turn: {name}").format(name=game.turn.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
            pulse=False,
        )
        self._begin_initial_deal()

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
        self._cancel_initial_deal(reveal_immediately=False)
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

    # --- Multiplayer protocol handlers ---

    def handle_multiplayer_error(self):
        if self.mp_state.active and not self._is_dealing:
            self.flight_animator.cancel()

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
            if parsed.kind == "draw" and parsed.is_penalty:
                self.players_strip.flash_effect(parsed.actor, "penalty", duration_ms=1100)
            elif parsed.kind == "skip":
                self.players_strip.flash_effect(parsed.actor, "blocked", duration_ms=1000)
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
        if self._is_dealing:
            self._cancel_initial_deal(reveal_immediately=True)
        if self.flight_animator.has_active_flights:
            self.flight_animator.cancel()

        result = self.mp_state.apply_state(
            state=state,
            stats=self.stats,
            has_existing_cards=bool(self.player_cards),
        )

        if result.players_order_changed:
            self.players_strip.clear()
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
                self.players_strip.add_player(name, p_obj, initial_count=initial)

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
                self.players_strip.get(result.played_actor),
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
            self._begin_initial_deal()
            return
        if self._try_animate_draw_update():
            return
        self.update_game(animate_counts=True)
        self.hand_view.animate_drawn = True

    # --- Shared UI rendering ---

    def _collect_table_snapshot(self) -> Optional[_TableSnapshot]:
        if self.mp_state.active:
            mp = self.mp_state
            return _TableSnapshot(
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
            return _TableSnapshot(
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
        self.table_halo.set_card(last_card)

    def update_game(self, animate_counts: bool = True):
        snap = self._collect_table_snapshot()
        if snap is None:
            return

        source = self._active_source
        reduced = self._animations_reduced()
        animate_reverse = self._animate_direction_reverse and not reduced
        self._animate_direction_reverse = False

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
            self._render_table_card(snap.top_card)

        self.players_strip.update_players(
            snap.player_rows,
            animate_counts=animate_counts,
            reduce_animations=reduced,
        )

        self.flight_animator.clear_hidden_hand_buttons()
        can_interact = not snap.is_thinking and snap.is_your_turn
        self.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=can_interact,
            sort_hand=self.preferences.sort_hand,
            colorblind_mode=self.preferences.colorblind_mode,
            reduce_animations=reduced,
        )
        self.action_bar.render(
            is_thinking=snap.is_thinking,
            is_your_turn=snap.is_your_turn,
            waiting_name=snap.waiting_name,
            rules=source.rules,
            pending_draw=snap.pending_draw,
            pending_skips=snap.pending_skips,
            has_drawn=source.has_drawn_this_turn,
            has_playable=(
                can_interact and any(source.is_card_playable(card) for card in snap.hand)
            ),
            waiting_is_computer=snap.waiting_is_computer,
            reduce_animations=reduced,
        )
        self._sync_history_sidebar_data()

    def _show_play_feedback(self, feedback: PlayFeedback):
        if feedback.style == "reverse":
            self._animate_direction_reverse = True
        for player_key, effect, duration_ms in feedback.effects:
            self.players_strip.flash_effect(player_key, effect, duration_ms=duration_ms)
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
        if not self.hand_view.contains_button(clicked_btn):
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
                self.players_strip.get(result.played_by),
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
            self.players_strip.flash_effect(player_key, effect, duration_ms=duration_ms)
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

        def _after_commit():
            if not self.sp_session.active:
                return
            if result.await_color:
                self.show_color_picker()
            elif result.schedule_computer:
                self.ai_controller.schedule(initial=False)

        if self._try_animate_draw_update(on_complete=_after_commit):
            return

        self.update_game()
        _after_commit()

    def _on_card_clicked(self, card: Card, card_btn: Optional[CardButton] = None):
        if self._is_dealing or self.flight_animator.is_animating:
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
        if self._is_dealing or self.flight_animator.is_animating:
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
        if self._is_dealing or self.flight_animator.is_animating:
            return
        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if self.mp_state.on_pass is not None:
                self.mp_state.on_pass()
            return
        self._apply_singleplayer_result(self.sp_session.pass_human_turn())

    def computer_play_turn(self) -> bool:
        return self.ai_controller.play_turn()

    def _execute_computer_move(self, precomputed_decision: Any = _UNSET):
        if not self.sp_session.active:
            return
        self._apply_singleplayer_result(
            self.sp_session.execute_computer_move(
                precomputed_decision=precomputed_decision,
            )
        )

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
        if self.mp_state.active and not self._is_dealing:
            self.flight_animator.cancel()
        show_error_dialog(self._get_parent_window(), message)
