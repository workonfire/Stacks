from collections import Counter, defaultdict, deque
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import GLib, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.cards import sort_hand_cards
from .card_widgets import CardButton


class HandView(Gtk.ScrolledWindow):
    """Horizontally scrollable hand container with widget reuse and draw-in animations."""

    def __init__(self, *, on_card_clicked: Callable[[Card, CardButton], None]):
        super().__init__()
        self._on_card_clicked = on_card_clicked
        self._prev_len = 0
        self._prev_counts: Counter[tuple[Optional[CardType], Optional[CardColor]]] = Counter()
        self._buttons: list[CardButton] = []
        self._last_colorblind_mode: Optional[bool] = None
        self._scroll_idle_id: Optional[int] = None
        self.animate_drawn = False
        self.scroll_to_end = False

        self.hand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.hand_box.set_halign(Gtk.Align.CENTER)
        self.hand_box.set_valign(Gtk.Align.CENTER)
        self.hand_box.set_hexpand(True)
        self.hand_box.set_vexpand(False)
        self.hand_box.add_css_class("hand-box")

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_propagate_natural_height(True)
        self.set_overlay_scrolling(True)
        self.set_kinetic_scrolling(True)
        self.set_hexpand(True)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.add_css_class("card")
        self.add_css_class("hand-scroll")
        self.set_child(self.hand_box)

        scroll_controller = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.VERTICAL
        )
        scroll_controller.connect("scroll", self._on_wheel_scroll)
        self.add_controller(scroll_controller)

    def _on_button_clicked(self, btn: CardButton):
        self._on_card_clicked(btn.card, btn)

    def _clear_buttons(self):
        for btn in self._buttons:
            if btn.get_parent() is self.hand_box:
                self.hand_box.remove(btn)
        self._buttons.clear()
        child = self.hand_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.hand_box.remove(child)
            child = next_child

    def _cancel_pending_scroll(self):
        if self._scroll_idle_id is not None:
            GLib.source_remove(self._scroll_idle_id)
            self._scroll_idle_id = None

    def reset(self, initial_cards: Optional[list[Card]] = None):
        self._cancel_pending_scroll()
        self._clear_buttons()
        self._last_colorblind_mode = None
        cards = initial_cards or []
        self._prev_len = len(cards)
        self._prev_counts = Counter((c.card_type, c.color) for c in cards)
        self.animate_drawn = False
        self.scroll_to_end = False
        self.get_hadjustment().set_value(0.0)

    def sync_baseline(self, cards: list[Card]):
        self._prev_len = len(cards)
        self._prev_counts = Counter((c.card_type, c.color) for c in cards)

    def get_buttons(self) -> list[CardButton]:
        return list(self._buttons)

    def render(
        self,
        *,
        cards: list[Card],
        is_playable: Callable[[Card], bool],
        can_interact: bool,
        sort_hand: bool,
        colorblind_mode: bool,
        reduce_animations: bool = False,
    ):
        newly_added = (
            len(cards) - self._prev_len
            if not reduce_animations and self.animate_drawn and len(cards) > self._prev_len
            else 0
        )
        cur_counts = Counter((card.card_type, card.color) for card in cards)
        displayed_cards = sort_hand_cards(cards) if sort_hand else cards

        added_counts = (
            cur_counts - self._prev_counts
            if sort_hand and newly_added > 0
            else Counter()
        )
        animate_from_index = len(cards) - newly_added if newly_added > 0 else len(cards)

        if self._last_colorblind_mode != colorblind_mode:
            self._clear_buttons()
            self._last_colorblind_mode = colorblind_mode

        assigned = self._reconcile_buttons(displayed_cards)
        new_buttons: list[CardButton] = []
        prev_widget: Optional[Gtk.Widget] = None

        for index, card in enumerate(displayed_cards):
            btn = assigned[index]
            is_new = btn is None
            if btn is None:
                btn = CardButton(
                    card,
                    self._on_button_clicked,
                    colorblind_mode=colorblind_mode,
                )
                self.hand_box.insert_child_after(btn, prev_widget)
            else:
                btn.remove_css_class("card-drawn")
                btn.remove_css_class("card-flight-hidden")
                btn.remove_css_class("card-auto-stack-highlight")
                if not btn.get_can_target():
                    btn.set_can_target(True)
                if prev_widget is None:
                    if self.hand_box.get_first_child() is not btn:
                        self.hand_box.reorder_child_after(btn, None)
                elif prev_widget.get_next_sibling() is not btn:
                    self.hand_box.reorder_child_after(btn, prev_widget)

            should_be_sensitive = can_interact and is_playable(card)
            if btn.get_sensitive() != should_be_sensitive:
                btn.set_sensitive(should_be_sensitive)

            if sort_hand:
                card_key = (card.card_type, card.color)
                if added_counts[card_key] > 0:
                    if is_new:
                        btn.add_css_class("card-drawn")
                    added_counts[card_key] -= 1
            elif index >= animate_from_index and is_new:
                btn.add_css_class("card-drawn")

            prev_widget = btn
            new_buttons.append(btn)

        self._buttons = new_buttons
        self._prev_len = len(cards)
        self._prev_counts = cur_counts

        if self.scroll_to_end:
            self.scroll_to_end = False
            self._cancel_pending_scroll()
            self._scroll_idle_id = GLib.idle_add(self._scroll_right)

    def _reconcile_buttons(self, displayed_cards: list[Card]) -> list[Optional[CardButton]]:
        existing = self._buttons
        assigned: list[Optional[CardButton]] = [None] * len(displayed_cards)
        if not existing:
            return assigned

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

        for btn in existing:
            if id(btn) not in used_ids and btn.get_parent() is self.hand_box:
                self.hand_box.remove(btn)
        return assigned

    def _on_wheel_scroll(self, _controller, _dx: float, dy: float) -> bool:
        if dy == 0:
            return False
        adj = self.get_hadjustment()
        if adj.get_upper() <= adj.get_page_size():
            return False
        step = adj.get_step_increment() or 40.0
        max_value = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        adj.set_value(max(adj.get_lower(), min(adj.get_value() + dy * step, max_value)))
        return True

    def _scroll_right(self) -> bool:
        self._scroll_idle_id = None
        adj = self.get_hadjustment()
        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
        return False
