from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk
from stackslib.enums import CardType
from stackslib.game import Card
from .widgets.cards import CardButton, DealFlightStep
from .widgets.table import PlayerCard

if TYPE_CHECKING:
    from .views.game_view import GameView


@dataclass(slots=True)
class TableSnapshot:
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


class DealAnimationController:
    """Orchestrates initial round-robin dealing and mid-game card-draw flight animations."""

    _MAX_OPPONENT_FLIGHTS = 8

    def __init__(self, view: "GameView"):
        self.view = view
        self._is_dealing = False
        self._is_draw_update = False
        self._pending_deal_start = False
        self._page_transitioning = False
        self._start_idle_id: Optional[int] = None
        self._retry_timer_id: Optional[int] = None
        self._fallback_timer_id: Optional[int] = None
        self._reveal_timer_id: Optional[int] = None
        self._retry_count = 0
        self._session_token = 0
        self._post_deal_callback: Optional[Callable[[], None]] = None

    @property
    def is_dealing(self) -> bool:
        return self._is_dealing

    @property
    def post_deal_callback(self) -> Optional[Callable[[], None]]:
        return self._post_deal_callback

    def on_page_showing(self):
        self._page_transitioning = True
        self._clear_source("_start_idle_id")
        self._clear_source("_retry_timer_id")

    def on_page_shown(self):
        self._page_transitioning = False
        if self._pending_deal_start and self._is_dealing:
            self._schedule_deal_start()

    def _clear_source(self, attr: str):
        source_id = getattr(self, attr)
        if source_id is not None:
            GLib.source_remove(source_id)
            setattr(self, attr, None)

    def _cancel_timers(self):
        for attr in ("_start_idle_id", "_retry_timer_id", "_fallback_timer_id", "_reveal_timer_id"):
            self._clear_source(attr)

    def cancel(self, *, reveal_immediately: bool = False) -> bool:
        self._cancel_timers()
        self._session_token += 1
        was_dealing = self._is_dealing
        self._is_dealing = False
        self._is_draw_update = False
        self._pending_deal_start = False
        self._retry_count = 0
        self._post_deal_callback = None
        if not was_dealing:
            return False

        v = self.view
        v.flight_animator.cancel()
        v.hand_view.cancel_deal_reveal(reveal_face_up=reveal_immediately)
        if reveal_immediately:
            v.table_card_view.reveal_card(animate=False)
            snap = v.collect_table_snapshot()
            if snap is not None:
                if snap.top_card is not None:
                    v.table_halo.set_card(snap.top_card)
                v.players_strip.update_players(
                    snap.player_rows,
                    animate_counts=False,
                    reduce_animations=True,
                )
            v.hand_view.animate_drawn = True
        return True

    def _bounds_ready(
        self,
        table_target: Gtk.Widget,
        sample_target: Optional[Gtk.Widget],
    ) -> bool:
        overlay = self.view.animation_overlay
        if not overlay.get_mapped() or not table_target.get_mapped():
            return False
        ok_tbl, tbl_b = table_target.compute_bounds(overlay)
        if not ok_tbl or tbl_b.get_width() <= 0 or tbl_b.get_height() <= 0:
            return False
        if sample_target is None:
            return True
        if not sample_target.get_mapped():
            return False
        ok_dst, dst_b = sample_target.compute_bounds(overlay)
        return ok_dst and dst_b.get_width() > 0 and dst_b.get_height() > 0

    def _resolve_human_player_card(self) -> Optional[PlayerCard]:
        v = self.view
        if v.sp_session.active and v.sp_session.human_player is not None:
            return v.players_strip.get(v.sp_session.human_player)
        if v.mp_state.active and v.mp_state.you_name:
            direct = v.players_strip.get(v.mp_state.you_name)
            if direct is not None:
                return direct
            target_lower = v.mp_state.you_name.lower()
            for name, widget in v.player_cards.items():
                if isinstance(name, str) and name.lower() == target_lower:
                    return widget
        return None

    def _make_will_be_playable_check(self) -> Callable[[Card], bool]:
        snap = self.view.collect_table_snapshot()
        if snap is None or snap.is_thinking or not snap.is_your_turn:
            return lambda _card: False
        return self.view._active_source.is_card_playable

    def _build_opponent_steps(
        self,
        card_widget: PlayerCard,
        prev_count: int,
        new_count: int,
        token: int,
        *,
        neutral_bump: bool,
    ) -> list[DealFlightStep]:
        delta = max(0, new_count - prev_count)
        flights = min(delta, self._MAX_OPPONENT_FLIGHTS)
        steps: list[DealFlightStep] = []
        for idx in range(flights):
            landed_count = (
                new_count
                if idx == flights - 1
                else prev_count + max(idx + 1, int(round((idx + 1) * delta / flights)))
            )

            def _on_landed(
                _cw=card_widget,
                _cnt=landed_count,
                _tok=token,
                _neutral=neutral_bump,
            ):
                if _tok != self._session_token or not self._is_dealing:
                    return
                _cw.set_dealing_count(_cnt, bump=True, neutral=_neutral)

            steps.append(
                DealFlightStep(
                    target_widget=card_widget,
                    is_human=False,
                    hand_button=None,
                    on_landed=_on_landed,
                )
            )
        return steps

    # --- Initial deal sequence ---

    def begin_initial_deal(self):
        v = self.view
        snap = v.collect_table_snapshot()
        if snap is None:
            return

        if v.animations_reduced():
            v.update_game(animate_counts=False)
            v.hand_view.animate_drawn = True
            if v.sp_session.active and v.sp_session.should_schedule_computer:
                v.ai_controller.schedule(initial=True)
            return

        self._cancel_timers()
        self._session_token += 1
        token = self._session_token
        self._is_dealing = True
        self._is_draw_update = False
        self._pending_deal_start = True
        self._retry_count = 0

        source = v._active_source
        v.status_bar.update(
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
            v.table_card_view.render(
                snap.top_card,
                stack_count=1,
                stacked_underlays=None,
                animate=False,
                colorblind_mode=v.preferences.colorblind_mode,
                face_down=True,
            )
        v.table_halo.clear()

        for card_widget, _is_active, skipped_turns, _card_count in snap.player_rows:
            card_widget.set_active(False)
            card_widget.set_skipped_turns(skipped_turns)
            card_widget.set_dealing_count(0, bump=False)

        v.flight_animator.clear_hidden_hand_buttons()
        v.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=False,
            sort_hand=v.preferences.sort_hand,
            colorblind_mode=v.preferences.colorblind_mode,
            reduce_animations=False,
            dealing=True,
            sort_as_playable=snap.is_your_turn,
        )
        v.action_bar.clear()
        v.sync_history_sidebar_data()

        if not self._page_transitioning and v.get_mapped():
            self._schedule_deal_start()
        self._fallback_timer_id = GLib.timeout_add(450, self._on_deal_fallback_timeout, token)

    def _schedule_deal_start(self):
        if self._start_idle_id is not None:
            return
        self._start_idle_id = GLib.idle_add(self._try_start_pending_deal, self._session_token)

    def _on_deal_fallback_timeout(self, token: int) -> bool:
        self._fallback_timer_id = None
        if token != self._session_token or not self._is_dealing or not self._pending_deal_start:
            return False
        self._page_transitioning = False
        self._schedule_deal_start()
        return False

    def _on_deal_retry_timeout(self, token: int) -> bool:
        self._retry_timer_id = None
        if token != self._session_token or not self._is_dealing or not self._pending_deal_start:
            return False
        self._try_start_pending_deal(token)
        return False

    def _try_start_pending_deal(self, token: int) -> bool:
        self._start_idle_id = None
        if token != self._session_token or not self._is_dealing or not self._pending_deal_start:
            return False

        v = self.view
        snap = v.collect_table_snapshot()
        if snap is None:
            self.cancel(reveal_immediately=False)
            return False

        table_target = v.table_card_view.get_card_target_widget()
        hand_buttons = v.hand_view.get_buttons()
        sample_target: Optional[Gtk.Widget] = (
            hand_buttons[0]
            if hand_buttons
            else (snap.player_rows[0][0] if snap.player_rows else None)
        )
        if not self._bounds_ready(table_target, sample_target):
            if self._retry_count < 20:
                self._retry_count += 1
                self._retry_timer_id = GLib.timeout_add(30, self._on_deal_retry_timeout, token)
                return False
            self._complete_deal(token)
            return False

        self._pending_deal_start = False
        self._clear_source("_fallback_timer_id")

        human_card = self._resolve_human_player_card()
        seat_queues: list[list[DealFlightStep]] = []
        for card_widget, _is_active, _skipped, card_count in snap.player_rows:
            if card_widget is human_card:
                queue: list[DealFlightStep] = []
                for idx, btn in enumerate(hand_buttons):
                    def _on_human_landed(
                        _btn=btn,
                        _cw=card_widget,
                        _cnt=idx + 1,
                        _tok=token,
                    ):
                        if _tok != self._session_token or not self._is_dealing:
                            return
                        v.hand_view.reveal_dealt_card_back(_btn)
                        _cw.set_dealing_count(_cnt, bump=True, neutral=True)

                    queue.append(
                        DealFlightStep(
                            target_widget=btn,
                            is_human=True,
                            hand_button=btn,
                            on_landed=_on_human_landed,
                        )
                    )
                if not hand_buttons and card_count > 0:
                    card_widget.set_dealing_count(card_count, bump=False)
            else:
                queue = self._build_opponent_steps(
                    card_widget, 0, card_count, token, neutral_bump=True
                )
            if queue:
                seat_queues.append(queue)

        if human_card is None and hand_buttons:
            fallback_queue: list[DealFlightStep] = []
            for btn in hand_buttons:
                def _on_fallback_landed(_btn=btn, _tok=token):
                    if _tok != self._session_token or not self._is_dealing:
                        return
                    v.hand_view.reveal_dealt_card_back(_btn)

                fallback_queue.append(
                    DealFlightStep(
                        target_widget=btn,
                        is_human=True,
                        hand_button=btn,
                        on_landed=_on_fallback_landed,
                    )
                )
            seat_queues.insert(0, fallback_queue)

        steps = [
            queue[r]
            for r in range(max((len(q) for q in seat_queues), default=0))
            for queue in seat_queues
            if r < len(queue)
        ]
        if not steps:
            self._on_all_dealt_landed(token)
            return False

        total_steps = len(steps)
        stagger_ms = max(26, min(62, 840 // max(1, total_steps - 1))) if total_steps > 1 else 0
        duration_ms = 225 if total_steps <= 16 else 195
        v.flight_animator.deal_cards(
            steps,
            on_complete=lambda t=token: self._on_all_dealt_landed(t),
            duration_ms=duration_ms,
            stagger_ms=stagger_ms,
        )
        return False

    def _on_all_dealt_landed(self, token: int):
        if token != self._session_token or not self._is_dealing:
            return
        v = self.view
        snap = v.collect_table_snapshot()
        if snap is not None and snap.top_card is not None:
            v.table_halo.set_card(snap.top_card)
        v.table_card_view.reveal_card(animate=not v.animations_reduced(), duration_ms=230)
        self._reveal_timer_id = GLib.timeout_add(260, self._on_reveal_hand_timeout, token)

    def _on_reveal_hand_timeout(self, token: int) -> bool:
        self._reveal_timer_id = None
        if token != self._session_token or not self._is_dealing:
            return False
        self.view.hand_view.animate_flip_all_face_up(
            stagger_ms=45,
            duration_ms=260,
            will_be_playable=self._make_will_be_playable_check(),
            on_complete=lambda t=token: self._complete_deal(t),
        )
        return False

    def _complete_deal(self, token: int):
        if token != self._session_token or not self._is_dealing:
            return
        self._cancel_timers()
        is_draw_update = self._is_draw_update
        self._is_dealing = False
        self._is_draw_update = False
        self._pending_deal_start = False
        post_cb = self._post_deal_callback
        self._post_deal_callback = None

        v = self.view
        v.hand_view.cancel_deal_reveal(reveal_face_up=True)
        if is_draw_update:
            v.finalize_draw_update()
        else:
            v.table_card_view.reveal_card(animate=False)
            v.update_game(animate_counts=False)
        v.hand_view.animate_drawn = True

        if post_cb is not None:
            post_cb()
        elif v.sp_session.active and v.sp_session.should_schedule_computer:
            v.ai_controller.schedule(initial=True)

    # --- Mid-game draw animation sequence ---

    def _detect_drawn_seats(
        self,
        snap: TableSnapshot,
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

    def try_animate_draw_update(
        self,
        *,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> bool:
        v = self.view
        if v.animations_reduced():
            return False
        snap = v.collect_table_snapshot()
        if snap is None:
            return False

        allow_opponent_flight = (
            v.mp_state.active or v.preferences.computer_speed != "instant"
        )
        drawn_seats = self._detect_drawn_seats(
            snap,
            allow_opponent_flight=allow_opponent_flight,
        )
        if not drawn_seats:
            return False

        source = v._active_source
        animate_reverse = v.consume_direction_reverse_animation()
        v.status_bar.update(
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
            v.render_table_card(snap.top_card)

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
            v.players_strip.update_players(
                non_drawing_rows,
                animate_counts=True,
                reduce_animations=False,
            )

        v.flight_animator.clear_hidden_hand_buttons()
        can_interact_now = not snap.is_thinking and snap.is_your_turn
        drawn_buttons = v.hand_view.render(
            cards=snap.hand,
            is_playable=source.is_card_playable,
            can_interact=can_interact_now,
            sort_hand=v.preferences.sort_hand,
            colorblind_mode=v.preferences.colorblind_mode,
            reduce_animations=False,
            hide_drawn_for_flight=True,
            sort_as_playable=snap.is_your_turn,
        )
        v.sync_history_sidebar_data()

        self._cancel_timers()
        self._session_token += 1
        token = self._session_token
        self._is_dealing = True
        self._is_draw_update = True
        self._pending_deal_start = False
        self._retry_count = 0
        self._post_deal_callback = on_complete if on_complete is not None else (lambda: None)

        self._start_idle_id = GLib.idle_add(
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
        self._start_idle_id = None
        if token != self._session_token or not self._is_dealing:
            return False

        v = self.view
        table_target = v.table_card_view.get_card_target_widget()
        sample_target: Optional[Gtk.Widget] = (
            drawn_buttons[0] if drawn_buttons else drawn_seats[0][0]
        )
        if not self._bounds_ready(table_target, sample_target):
            if self._retry_count < 10:
                self._retry_count += 1
                self._retry_timer_id = GLib.timeout_add(
                    20,
                    self._on_draw_retry_timeout,
                    token,
                    drawn_seats,
                    drawn_buttons,
                )
                return False
            self._complete_deal(token)
            return False

        steps: list[DealFlightStep] = []
        for card_widget, prev_count, new_count, is_human in drawn_seats:
            if new_count <= prev_count:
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
                        if _tok != self._session_token or not self._is_dealing:
                            return
                        v.hand_view.reveal_dealt_card_back(_btn)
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
                steps.extend(
                    self._build_opponent_steps(
                        card_widget, prev_count, new_count, token, neutral_bump=False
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
        v.flight_animator.deal_cards(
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
        self._retry_timer_id = None
        if token != self._session_token or not self._is_dealing:
            return False
        self._launch_draw_flights_when_ready(token, drawn_seats, drawn_buttons)
        return False

    def _on_drawn_cards_landed(self, token: int, drawn_buttons: list[CardButton]):
        if token != self._session_token or not self._is_dealing:
            return
        if not drawn_buttons:
            self._complete_deal(token)
            return
        self._reveal_timer_id = GLib.timeout_add(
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
        self._reveal_timer_id = None
        if token != self._session_token or not self._is_dealing:
            return False
        self.view.hand_view.animate_flip_buttons_face_up(
            drawn_buttons,
            stagger_ms=45,
            duration_ms=230,
            will_be_playable=self._make_will_be_playable_check(),
            on_complete=lambda t=token: self._complete_deal(t),
        )
        return False
