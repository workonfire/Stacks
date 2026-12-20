from collections import Counter, defaultdict, deque
import math
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')

from gi.repository import Adw, Gdk, GLib, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ....game.cards import sort_hand_cards
from ...size_tier import (
    SCALE_ANIM_CLASSES,
    SCALE_ANIM_DURATION_MS,
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
    scale_anim_class_for_transition,
    tighter_size_tier,
)
from .button import CardButton
from .canvas import (
    MEDIUM_CARD_WIDTH,
    NORMAL_CARD_OUTER_WIDTH,
)

HAND_CARD_SPACING = 8
HAND_LINE_SPACING = 8
HAND_HORIZONTAL_PADDING = 28
HAND_COMPACT_HORIZONTAL_PADDING = 24
DEFAULT_MEDIUM_THRESHOLD = 8
DEFAULT_COMPACT_THRESHOLD = 10
MAX_HAND_HEIGHT = 236
LAYOUT_SHIFT_DURATION_MS = 240

_HAND_SPACING_BY_TIER: dict[str, tuple[int, int]] = {
    SIZE_TIER_NORMAL: (HAND_CARD_SPACING, HAND_LINE_SPACING),
    SIZE_TIER_MEDIUM: (7, 7),
    SIZE_TIER_COMPACT: (6, 6),
}
_HAND_MAX_HEIGHT_BY_WINDOW_TIER: dict[str, int] = {
    SIZE_TIER_NORMAL: MAX_HAND_HEIGHT,
    SIZE_TIER_MEDIUM: 196,
    SIZE_TIER_COMPACT: 156,
}
_HAND_BOX_TIER_CLASSES = (
    "hand-box-medium",
    "hand-box-compact",
)


class HandView(Gtk.ScrolledWindow):
    """Multi-row wrapping hand container with progressive scaling, animations, and widget reuse."""

    def __init__(self, *, on_card_clicked: Callable[[Card, CardButton], None]):
        super().__init__()
        self._on_card_clicked = on_card_clicked
        self._prev_len = 0
        self._prev_counts: Counter[tuple[Optional[CardType], Optional[CardColor]]] = Counter()
        self._buttons: list[CardButton] = []
        self._last_colorblind_mode: Optional[bool] = None
        self._scroll_idle_id: Optional[int] = None
        self._size_sync_idle_id: Optional[int] = None
        self._scale_anim_timer_id: Optional[int] = None
        self._flip_timer_ids: list[int] = []
        self._flip_batch_cancelled = False
        self._deal_reveal_active = False
        self._has_drawn_anim_classes = False
        self._scale_anim_active = False
        self._last_has_playable = False
        self._layout_shift_anim: Optional[Adw.TimedAnimation] = None
        self._layout_shift_done_id: Optional[int] = None
        self._layout_shift_entries: list[tuple[CardButton, float, float]] = []
        self._pending_layout_origins: Optional[dict[CardButton, tuple[float, float]]] = None
        self._layout_hook_clock: Optional[Gdk.FrameClock] = None
        self._layout_hook_handler_id: Optional[int] = None
        self._allocated_width = 0
        self._window_size_tier = SIZE_TIER_NORMAL
        self._size_tier = SIZE_TIER_NORMAL
        self._reduce_animations = False
        self.animate_drawn = False
        self.scroll_to_end = False

        self._uses_wrap_box = hasattr(Adw, "WrapBox")
        if self._uses_wrap_box:
            wrap_box = Adw.WrapBox()
            wrap_box.set_child_spacing(HAND_CARD_SPACING)
            wrap_box.set_line_spacing(HAND_LINE_SPACING)
            wrap_box.set_align(0.5)
            wrap_box.set_justify(Adw.JustifyMode.NONE)
            wrap_box.set_halign(Gtk.Align.FILL)
            wrap_box.set_valign(Gtk.Align.CENTER)
            wrap_box.set_hexpand(True)
            wrap_box.set_vexpand(False)
            self.hand_box: Gtk.Widget = wrap_box
        else:
            flow_box = Gtk.FlowBox()
            flow_box.set_selection_mode(Gtk.SelectionMode.NONE)
            flow_box.set_homogeneous(True)
            flow_box.set_column_spacing(HAND_CARD_SPACING)
            flow_box.set_row_spacing(HAND_LINE_SPACING)
            flow_box.set_min_children_per_line(1)
            flow_box.set_max_children_per_line(30)
            flow_box.set_halign(Gtk.Align.CENTER)
            flow_box.set_valign(Gtk.Align.CENTER)
            flow_box.set_hexpand(True)
            flow_box.set_vexpand(False)
            self.hand_box = flow_box

        self.hand_box.add_css_class("hand-box")

        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.set_propagate_natural_height(True)
        self.set_max_content_height(MAX_HAND_HEIGHT)
        self.set_overlay_scrolling(True)
        self.set_kinetic_scrolling(True)
        self.set_hexpand(True)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.add_css_class("card")
        self.add_css_class("hand-scroll")
        self.set_child(self.hand_box)

        viewport = self.get_child()
        if isinstance(viewport, Gtk.Viewport):
            viewport.set_scroll_to_focus(False)
        self.connect("unmap", lambda _w: self._cancel_layout_shift())

    def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
        Gtk.ScrolledWindow.do_size_allocate(self, width, height, baseline)
        if width > 0 and width != self._allocated_width:
            self._allocated_width = width
            if self._buttons:
                self._schedule_size_sync()

    def set_window_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._window_size_tier:
            return
        self._window_size_tier = normalized
        self.set_max_content_height(_HAND_MAX_HEIGHT_BY_WINDOW_TIER[normalized])
        target_tier = self._choose_size_tier(len(self._buttons))
        if target_tier != self._size_tier:
            self._apply_size_tier(target_tier, animate=self.animate_drawn and bool(self._buttons))

    def _choose_card_count_tier(self, card_count: int) -> str:
        if card_count <= 1:
            return SIZE_TIER_NORMAL
        if self._allocated_width <= 0:
            if card_count >= DEFAULT_COMPACT_THRESHOLD:
                return SIZE_TIER_COMPACT
            if card_count >= DEFAULT_MEDIUM_THRESHOLD:
                return SIZE_TIER_MEDIUM
            return SIZE_TIER_NORMAL

        normal_spacing = _HAND_SPACING_BY_TIER[SIZE_TIER_NORMAL][0]
        available_normal = max(
            NORMAL_CARD_OUTER_WIDTH,
            self._allocated_width - HAND_HORIZONTAL_PADDING,
        )
        max_normal_per_row = max(
            1,
            (available_normal + normal_spacing) // (NORMAL_CARD_OUTER_WIDTH + normal_spacing),
        )
        if card_count <= max_normal_per_row:
            return SIZE_TIER_NORMAL

        medium_spacing = _HAND_SPACING_BY_TIER[SIZE_TIER_MEDIUM][0]
        available_medium = max(
            MEDIUM_CARD_WIDTH,
            self._allocated_width - HAND_COMPACT_HORIZONTAL_PADDING,
        )
        max_medium_per_row = max(
            1,
            (available_medium + medium_spacing) // (MEDIUM_CARD_WIDTH + medium_spacing),
        )
        if card_count <= max_medium_per_row:
            return SIZE_TIER_MEDIUM
        return SIZE_TIER_COMPACT

    def _choose_size_tier(self, card_count: int) -> str:
        return tighter_size_tier(
            self._choose_card_count_tier(card_count),
            self._window_size_tier,
        )

    def _apply_hand_box_tier_class(self, size_tier: str):
        col_spacing, row_spacing = _HAND_SPACING_BY_TIER.get(
            size_tier,
            _HAND_SPACING_BY_TIER[SIZE_TIER_NORMAL],
        )
        if self._uses_wrap_box:
            self.hand_box.set_child_spacing(col_spacing)  # type: ignore[attr-defined]
            self.hand_box.set_line_spacing(row_spacing)  # type: ignore[attr-defined]
        else:
            self.hand_box.set_column_spacing(col_spacing)  # type: ignore[attr-defined]
            self.hand_box.set_row_spacing(row_spacing)  # type: ignore[attr-defined]

        target_cls = f"hand-box-{size_tier}" if size_tier != SIZE_TIER_NORMAL else None
        for cls in _HAND_BOX_TIER_CLASSES:
            if cls == target_cls:
                self.hand_box.add_css_class(cls)
            else:
                self.hand_box.remove_css_class(cls)

    @staticmethod
    def _clear_button_scale_classes(btn: CardButton):
        for cls in SCALE_ANIM_CLASSES:
            btn.remove_css_class(cls)

    def _cancel_scale_anim_timer(self):
        if self._scale_anim_timer_id is not None:
            GLib.source_remove(self._scale_anim_timer_id)
            self._scale_anim_timer_id = None

    def _clear_scale_anim_classes(self) -> bool:
        self._scale_anim_timer_id = None
        self._scale_anim_active = False
        for btn in self._buttons:
            self._clear_button_scale_classes(btn)
        return False

    def _schedule_scale_anim_cleanup(self):
        self._cancel_scale_anim_timer()
        self._scale_anim_timer_id = GLib.timeout_add(
            SCALE_ANIM_DURATION_MS,
            self._clear_scale_anim_classes,
        )

    def _apply_size_tier(self, size_tier: str, *, animate: bool = False):
        prev_tier = self._size_tier
        self._size_tier = size_tier
        self._apply_hand_box_tier_class(size_tier)

        anim_cls = (
            scale_anim_class_for_transition(prev_tier, size_tier)
            if animate and not self._reduce_animations
            else None
        )
        clear_scale = self._scale_anim_active
        for btn in self._buttons:
            btn.set_size_tier(size_tier)
            if clear_scale:
                self._clear_button_scale_classes(btn)
            if anim_cls is not None:
                btn.add_css_class(anim_cls)
        if anim_cls is not None:
            self._scale_anim_active = True
            self._schedule_scale_anim_cleanup()
        else:
            self._scale_anim_active = False

    def _schedule_size_sync(self):
        if self._size_sync_idle_id is not None:
            return
        self._size_sync_idle_id = GLib.idle_add(self._run_size_sync)

    def _run_size_sync(self) -> bool:
        self._size_sync_idle_id = None
        target_tier = self._choose_size_tier(len(self._buttons))
        if target_tier != self._size_tier:
            self._apply_size_tier(target_tier, animate=self.animate_drawn)
        return False

    def _cancel_pending_size_sync(self):
        if self._size_sync_idle_id is not None:
            GLib.source_remove(self._size_sync_idle_id)
            self._size_sync_idle_id = None

    def _on_button_clicked(self, btn: CardButton):
        self._on_card_clicked(btn.card, btn)

    def _remove_button(self, btn: CardButton):
        if self._uses_wrap_box:
            if btn.get_parent() is self.hand_box:
                self.hand_box.remove(btn)  # type: ignore[attr-defined]
        else:
            parent = btn.get_parent()
            if isinstance(parent, Gtk.FlowBoxChild) and parent.get_parent() is self.hand_box:
                self.hand_box.remove(parent)  # type: ignore[attr-defined]

    def _clear_buttons(self):
        for btn in self._buttons:
            self._remove_button(btn)
        self._buttons.clear()
        if self._uses_wrap_box:
            child = self.hand_box.get_first_child()
            while child is not None:
                next_child = child.get_next_sibling()
                self.hand_box.remove(child)  # type: ignore[attr-defined]
                child = next_child
        else:
            self.hand_box.remove_all()  # type: ignore[attr-defined]

    def _cancel_pending_scroll(self):
        if self._scroll_idle_id is not None:
            GLib.source_remove(self._scroll_idle_id)
            self._scroll_idle_id = None

    def cancel_deal_reveal(self, *, reveal_face_up: bool = True):
        self._flip_batch_cancelled = True
        had_timers = bool(self._flip_timer_ids)
        if had_timers:
            for timer_id in self._flip_timer_ids:
                GLib.source_remove(timer_id)
            self._flip_timer_ids.clear()
        if not self._deal_reveal_active and not had_timers:
            return
        for btn in self._buttons:
            if reveal_face_up:
                btn.cancel_flip(face_down=False)
                if btn.has_css_class("card-flight-hidden"):
                    btn.remove_css_class("card-flight-hidden")
                if btn.has_css_class("card-dealing"):
                    btn.remove_css_class("card-dealing")
                if not btn.get_can_target():
                    btn.set_can_target(True)
            else:
                btn.cancel_flip()
        if reveal_face_up:
            self._deal_reveal_active = False

    def reveal_dealt_card_back(self, btn: CardButton):
        if self.contains_button(btn):
            btn.remove_css_class("card-flight-hidden")

    def animate_flip_buttons_face_up(
        self,
        buttons: list[CardButton],
        *,
        stagger_ms: int = 45,
        duration_ms: int = 260,
        will_be_playable: Optional[Callable[[Card], bool]] = None,
        on_complete: Optional[Callable[[], None]] = None,
    ):
        self.cancel_deal_reveal(reveal_face_up=False)
        button_set = set(self._buttons)
        targets = [b for b in buttons if b in button_set and self._has_hand_parent(b)]
        if not targets:
            if on_complete is not None:
                on_complete()
            return

        if self._reduce_animations:
            for btn in targets:
                btn.remove_css_class("card-flight-hidden")
                btn.set_face_down(False)
                btn.set_can_target(True)
            self._deal_reveal_active = False
            if on_complete is not None:
                on_complete()
            return

        self._deal_reveal_active = True
        self._flip_batch_cancelled = False
        remaining = [len(targets)]

        def _on_one_done(finished_btn: CardButton) -> None:
            if self._flip_batch_cancelled:
                return
            if will_be_playable is not None and not will_be_playable(finished_btn.card):
                finished_btn.remove_css_class("card-dealing")
            remaining[0] -= 1
            if remaining[0] <= 0:
                for b in targets:
                    b.remove_css_class("card-dealing")
                    b.set_can_target(True)
                self._deal_reveal_active = False
                if on_complete is not None:
                    on_complete()

        def _flip_one(btn: CardButton) -> bool:
            if self._flip_batch_cancelled:
                return False
            btn.remove_css_class("card-flight-hidden")
            btn.animate_flip_to_face_up(
                duration_ms=duration_ms,
                on_complete=lambda _b=btn: _on_one_done(_b),
            )
            return False

        effective_stagger = (
            min(stagger_ms, max(18, 280 // max(1, len(targets) - 1)))
            if len(targets) > 1
            else 0
        )
        for idx, btn in enumerate(targets):
            if idx == 0 or effective_stagger <= 0:
                _flip_one(btn)
            else:
                holder: list[int] = []

                def _run_delayed(_holder=holder, _btn=btn) -> bool:
                    if _holder and _holder[0] in self._flip_timer_ids:
                        self._flip_timer_ids.remove(_holder[0])
                    return _flip_one(_btn)

                tid = GLib.timeout_add(idx * effective_stagger, _run_delayed)
                holder.append(tid)
                self._flip_timer_ids.append(tid)

    def animate_flip_all_face_up(
        self,
        *,
        stagger_ms: int = 45,
        duration_ms: int = 260,
        will_be_playable: Optional[Callable[[Card], bool]] = None,
        on_complete: Optional[Callable[[], None]] = None,
    ):
        self.animate_flip_buttons_face_up(
            list(self._buttons),
            stagger_ms=stagger_ms,
            duration_ms=duration_ms,
            will_be_playable=will_be_playable,
            on_complete=on_complete,
        )

    def _disconnect_layout_hook(self):
        if self._layout_hook_clock is not None and self._layout_hook_handler_id is not None:
            self._layout_hook_clock.disconnect(self._layout_hook_handler_id)
        self._layout_hook_clock = None
        self._layout_hook_handler_id = None

    def _stop_layout_shift_anim(self, *, clear_shifts: bool):
        if self._layout_shift_anim is not None:
            if self._layout_shift_done_id is not None:
                self._layout_shift_anim.disconnect(self._layout_shift_done_id)
                self._layout_shift_done_id = None
            self._layout_shift_anim.pause()
            self._layout_shift_anim = None
        if clear_shifts:
            for btn, _dx, _dy in self._layout_shift_entries:
                btn.clear_shift()
            for btn in self._buttons:
                btn.clear_shift()
        self._layout_shift_entries.clear()

    def _cancel_layout_shift(self):
        self._disconnect_layout_hook()
        self._pending_layout_origins = None
        self._stop_layout_shift_anim(clear_shifts=True)

    def _capture_button_centers(self) -> dict[CardButton, tuple[float, float]]:
        if not self.hand_box.get_mapped():
            return {}
        centers: dict[CardButton, tuple[float, float]] = {}
        for btn in self._buttons:
            if not btn.get_mapped() or btn.has_css_class("card-flight-hidden"):
                continue
            ok, bounds = btn.compute_bounds(self.hand_box)
            if ok and bounds.get_width() > 0 and bounds.get_height() > 0:
                centers[btn] = (
                    bounds.get_x() + bounds.get_width() / 2.0 + btn.shift_x,
                    bounds.get_y() + bounds.get_height() / 2.0 + btn.shift_y,
                )
        return centers

    def _schedule_layout_shift(self, origins: dict[CardButton, tuple[float, float]]):
        self._disconnect_layout_hook()
        self._stop_layout_shift_anim(clear_shifts=False)
        frame_clock = self.get_frame_clock()
        if frame_clock is None or not origins:
            self._pending_layout_origins = None
            for btn in self._buttons:
                btn.clear_shift()
            return
        self._pending_layout_origins = origins
        self._layout_hook_clock = frame_clock
        self._layout_hook_handler_id = frame_clock.connect_after(
            "layout", self._on_after_hand_layout
        )

    def _on_after_hand_layout(self, _frame_clock: Gdk.FrameClock):
        self._disconnect_layout_hook()
        origins = self._pending_layout_origins
        self._pending_layout_origins = None
        if not origins or self._reduce_animations or not self.hand_box.get_mapped():
            for btn in self._buttons:
                btn.clear_shift()
            return

        entries: list[tuple[CardButton, float, float]] = []
        for btn in self._buttons:
            old_center = origins.get(btn)
            if old_center is None or not btn.get_mapped() or btn.has_css_class("card-flight-hidden"):
                btn.clear_shift()
                continue
            ok, bounds = btn.compute_bounds(self.hand_box)
            if not ok or bounds.get_width() <= 0 or bounds.get_height() <= 0:
                btn.clear_shift()
                continue
            new_cx = bounds.get_x() + bounds.get_width() / 2.0
            new_cy = bounds.get_y() + bounds.get_height() / 2.0
            dx = old_center[0] - new_cx
            dy = old_center[1] - new_cy
            if math.hypot(dx, dy) > 1.0:
                btn.set_shift(dx, dy)
                entries.append((btn, dx, dy))
            else:
                btn.clear_shift()

        if not entries:
            return

        self._layout_shift_entries = entries
        self.hand_box.queue_draw()

        def _apply_shift(progress: float):
            for btn, dx, dy in self._layout_shift_entries:
                btn.set_shift(dx * progress, dy * progress)
            self.hand_box.queue_draw()

        def _on_shift_done(_anim):
            if self._layout_shift_anim is not None and self._layout_shift_done_id is not None:
                self._layout_shift_anim.disconnect(self._layout_shift_done_id)
            self._layout_shift_done_id = None
            self._layout_shift_anim = None
            for btn, _dx, _dy in self._layout_shift_entries:
                btn.clear_shift()
            self._layout_shift_entries.clear()
            self.hand_box.queue_draw()

        target = Adw.CallbackAnimationTarget.new(_apply_shift)
        anim = Adw.TimedAnimation.new(
            self.hand_box,
            1.0,
            0.0,
            LAYOUT_SHIFT_DURATION_MS,
            target,
        )
        anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        self._layout_shift_anim = anim
        self._layout_shift_done_id = anim.connect("done", _on_shift_done)
        anim.play()

    def reset(self, initial_cards: Optional[list[Card]] = None):
        self._cancel_layout_shift()
        self.cancel_deal_reveal(reveal_face_up=False)
        self._deal_reveal_active = False
        self._has_drawn_anim_classes = False
        self._scale_anim_active = False
        self._last_has_playable = False
        self._cancel_pending_scroll()
        self._cancel_pending_size_sync()
        self._cancel_scale_anim_timer()
        self._clear_buttons()
        self._last_colorblind_mode = None
        self._size_tier = self._window_size_tier
        self._apply_hand_box_tier_class(self._size_tier)
        cards = initial_cards or []
        self._prev_len = len(cards)
        self._prev_counts = Counter((c.card_type, c.color) for c in cards)
        self.animate_drawn = False
        self.scroll_to_end = False
        self.get_vadjustment().set_value(0.0)

    def sync_baseline(self, cards: list[Card]):
        self._prev_len = len(cards)
        self._prev_counts = Counter((c.card_type, c.color) for c in cards)

    @property
    def has_playable(self) -> bool:
        return self._last_has_playable

    def disable_interaction(self):
        self._last_has_playable = False
        for btn in self._buttons:
            if btn.get_sensitive():
                btn.set_sensitive(False)

    def finalize_draw_interaction(
        self,
        *,
        is_playable: Callable[[Card], bool],
        can_interact: bool,
    ) -> bool:
        playable_cache: dict[tuple[Optional[CardType], Optional[CardColor]], bool] = {}
        has_playable = False
        for btn in self._buttons:
            if not btn.get_can_target():
                btn.set_can_target(True)
            if can_interact:
                key = (btn.card.card_type, btn.card.color)
                card_playable = playable_cache.get(key)
                if card_playable is None:
                    card_playable = bool(is_playable(btn.card))
                    playable_cache[key] = card_playable
                should_be_sensitive = card_playable
                if card_playable:
                    has_playable = True
            else:
                should_be_sensitive = False
            if btn.get_sensitive() != should_be_sensitive:
                btn.set_sensitive(should_be_sensitive)
        self._last_has_playable = has_playable
        return has_playable

    def get_buttons(self) -> list[CardButton]:
        return list(self._buttons)

    def _has_hand_parent(self, btn: CardButton) -> bool:
        parent = btn.get_parent()
        if self._uses_wrap_box:
            return parent is self.hand_box
        return isinstance(parent, Gtk.FlowBoxChild) and parent.get_parent() is self.hand_box

    def contains_button(self, btn: Optional[CardButton]) -> bool:
        if btn is None or btn not in self._buttons:
            return False
        return self._has_hand_parent(btn)

    def render(
        self,
        *,
        cards: list[Card],
        is_playable: Callable[[Card], bool],
        can_interact: bool,
        sort_hand: bool,
        colorblind_mode: bool,
        reduce_animations: bool = False,
        dealing: bool = False,
        hide_drawn_for_flight: bool = False,
        sort_as_playable: Optional[bool] = None,
    ) -> list[CardButton]:
        self._reduce_animations = reduce_animations
        if reduce_animations or dealing:
            self._cancel_layout_shift()
        if not dealing:
            self.cancel_deal_reveal(reveal_face_up=True)

        prev_buttons = list(self._buttons)
        newly_added = (
            len(cards) - self._prev_len
            if not dealing and not reduce_animations and self.animate_drawn and len(cards) > self._prev_len
            else 0
        )
        cur_counts = Counter((card.card_type, card.color) for card in cards)
        playable_cache: dict[tuple[Optional[CardType], Optional[CardColor]], bool] = {}

        def _is_card_playable(card: Card) -> bool:
            key = (card.card_type, card.color)
            cached = playable_cache.get(key)
            if cached is None:
                cached = bool(is_playable(card))
                playable_cache[key] = cached
            return cached

        use_playable_sort = can_interact if sort_as_playable is None else sort_as_playable
        displayed_cards = (
            sort_hand_cards(cards, is_playable=_is_card_playable if use_playable_sort else None)
            if sort_hand
            else cards
        )

        added_counts = (
            cur_counts - self._prev_counts
            if sort_hand and newly_added > 0
            else Counter()
        )
        animate_from_index = len(cards) - newly_added if newly_added > 0 else len(cards)

        had_existing_buttons = bool(self._buttons)
        if self._last_colorblind_mode != colorblind_mode:
            self._last_colorblind_mode = colorblind_mode
            for existing_btn in self._buttons:
                existing_btn.set_colorblind_mode(colorblind_mode)

        prev_tier = self._size_tier
        target_tier = self._choose_size_tier(len(displayed_cards))
        self._size_tier = target_tier
        if prev_tier != target_tier:
            self._apply_hand_box_tier_class(target_tier)

        scale_anim_cls = (
            scale_anim_class_for_transition(prev_tier, target_tier)
            if (
                not reduce_animations
                and self.animate_drawn
                and had_existing_buttons
                and prev_tier != target_tier
            )
            else None
        )

        assigned, removed_buttons = self._match_buttons(displayed_cards)
        layout_changed = (
            (prev_tier != target_tier)
            or bool(removed_buttons)
            or (len(assigned) != len(prev_buttons))
            or any(a is not b for a, b in zip(assigned, prev_buttons))
        )
        can_animate_shift = (
            not dealing and not reduce_animations and self.animate_drawn and bool(prev_buttons)
        )
        prev_centers = (
            self._capture_button_centers()
            if layout_changed and can_animate_shift
            else {}
        )
        for btn in removed_buttons:
            self._remove_button(btn)

        clear_drawn_classes = self._has_drawn_anim_classes
        clear_scale_classes = self._scale_anim_active
        new_buttons: list[CardButton] = []
        drawn_flight_buttons: list[CardButton] = []
        prev_widget: Optional[Gtk.Widget] = None
        applied_scale_anim = False
        applied_drawn_anim = False
        has_playable = False

        for index, card in enumerate(displayed_cards):
            btn = assigned[index]
            is_new = btn is None
            is_draw_flight_card = bool(
                hide_drawn_for_flight and not dealing and not reduce_animations and newly_added > 0 and is_new
            )
            start_face_down = dealing or is_draw_flight_card
            if btn is None:
                btn = CardButton(
                    card,
                    self._on_button_clicked,
                    colorblind_mode=colorblind_mode,
                    size_tier=target_tier,
                    face_down=start_face_down,
                )
                if self._uses_wrap_box:
                    self.hand_box.insert_child_after(btn, prev_widget)  # type: ignore[attr-defined]
                else:
                    flow_child = Gtk.FlowBoxChild()
                    flow_child.set_focusable(False)
                    flow_child.set_overflow(Gtk.Overflow.VISIBLE)
                    flow_child.set_child(btn)
                    self.hand_box.insert(flow_child, index)  # type: ignore[attr-defined]
            else:
                btn.set_size_tier(target_tier)
                if clear_drawn_classes:
                    btn.remove_css_class("card-drawn")
                if btn.has_css_class("card-flight-hidden"):
                    btn.remove_css_class("card-flight-hidden")
                if btn.has_css_class("card-auto-stack-highlight"):
                    btn.remove_css_class("card-auto-stack-highlight")
                if clear_scale_classes:
                    self._clear_button_scale_classes(btn)
                btn.set_face_down(start_face_down)
                if not start_face_down and not btn.get_can_target():
                    btn.set_can_target(True)
                if layout_changed:
                    if self._uses_wrap_box:
                        if prev_widget is None:
                            if self.hand_box.get_first_child() is not btn:
                                self.hand_box.reorder_child_after(btn, None)  # type: ignore[attr-defined]
                        elif prev_widget.get_next_sibling() is not btn:
                            self.hand_box.reorder_child_after(btn, prev_widget)  # type: ignore[attr-defined]
                    else:
                        parent = btn.get_parent()
                        if isinstance(parent, Gtk.FlowBoxChild) and parent.get_index() != index:
                            self.hand_box.remove(parent)  # type: ignore[attr-defined]
                            self.hand_box.insert(parent, index)  # type: ignore[attr-defined]

            if start_face_down:
                btn.add_css_class("card-flight-hidden")
                btn.add_css_class("card-dealing")
                btn.set_can_target(False)
                btn.set_sensitive(False)
                if is_draw_flight_card:
                    drawn_flight_buttons.append(btn)
            else:
                should_be_sensitive = can_interact and _is_card_playable(card)
                if should_be_sensitive:
                    has_playable = True
                if btn.get_sensitive() != should_be_sensitive:
                    btn.set_sensitive(should_be_sensitive)
                if hide_drawn_for_flight and btn.get_can_target():
                    btn.set_can_target(False)

            is_drawn_anim = is_draw_flight_card
            if not is_draw_flight_card:
                if sort_hand:
                    card_key = (card.card_type, card.color)
                    if added_counts[card_key] > 0:
                        if is_new:
                            btn.add_css_class("card-drawn")
                            is_drawn_anim = True
                            applied_drawn_anim = True
                        added_counts[card_key] -= 1
                elif index >= animate_from_index and is_new:
                    btn.add_css_class("card-drawn")
                    is_drawn_anim = True
                    applied_drawn_anim = True

            if scale_anim_cls is not None and not is_drawn_anim:
                btn.add_css_class(scale_anim_cls)
                applied_scale_anim = True

            prev_widget = btn
            new_buttons.append(btn)

        self._buttons = new_buttons
        self._prev_len = len(cards)
        self._prev_counts = cur_counts
        self._last_has_playable = has_playable
        self._has_drawn_anim_classes = applied_drawn_anim
        if dealing or bool(drawn_flight_buttons) or hide_drawn_for_flight:
            self._deal_reveal_active = True

        if layout_changed:
            if prev_centers:
                surviving_origins = {
                    btn: prev_centers[btn]
                    for btn in new_buttons
                    if btn in prev_centers
                }
                if surviving_origins:
                    self._schedule_layout_shift(surviving_origins)
                else:
                    self._cancel_layout_shift()
            elif not reduce_animations:
                self._cancel_layout_shift()
        elif not can_animate_shift and not reduce_animations:
            self._cancel_layout_shift()

        if applied_scale_anim:
            self._scale_anim_active = True
            self._schedule_scale_anim_cleanup()
        else:
            self._scale_anim_active = False

        if self.scroll_to_end:
            self.scroll_to_end = False
            self._cancel_pending_scroll()
            if sort_hand:
                if use_playable_sort and displayed_cards and _is_card_playable(displayed_cards[0]):
                    self._scroll_idle_id = GLib.idle_add(self._scroll_to_top)
            else:
                self._scroll_idle_id = GLib.idle_add(self._scroll_to_bottom)

        return drawn_flight_buttons

    def _match_buttons(
        self,
        displayed_cards: list[Card],
    ) -> tuple[list[Optional[CardButton]], list[CardButton]]:
        existing = self._buttons
        assigned: list[Optional[CardButton]] = [None] * len(displayed_cards)
        if not existing:
            return assigned, []

        used_ids: set[int] = set()
        by_card_id: dict[int, CardButton] = {id(btn.card): btn for btn in existing}
        for idx, card in enumerate(displayed_cards):
            match = by_card_id.get(id(card))
            if match is not None and id(match) not in used_ids:
                assigned[idx] = match
                used_ids.add(id(match))

        if len(used_ids) < len(existing) and len(used_ids) < len(displayed_cards):
            by_key: dict[tuple[Optional[CardType], Optional[CardColor]], deque[CardButton]] = defaultdict(deque)
            for btn in existing:
                if id(btn) not in used_ids:
                    by_key[(btn.card.card_type, btn.card.color)].append(btn)
            for idx, card in enumerate(displayed_cards):
                if assigned[idx] is not None:
                    continue
                pool = by_key.get((card.card_type, card.color))
                if pool:
                    match = pool.popleft()
                    match.card = card
                    assigned[idx] = match
                    used_ids.add(id(match))

        removed = [btn for btn in existing if id(btn) not in used_ids]
        return assigned, removed

    def _scroll_to_top(self) -> bool:
        self._scroll_idle_id = None
        adj = self.get_vadjustment()
        adj.set_value(adj.get_lower())
        return False

    def _scroll_to_bottom(self) -> bool:
        self._scroll_idle_id = None
        adj = self.get_vadjustment()
        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
        return False
