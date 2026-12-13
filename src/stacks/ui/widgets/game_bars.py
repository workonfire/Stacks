from collections import Counter
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, GLib
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.cards import format_card_type, sort_hand_cards
from ...i18n import _, _n
from .game_widgets import CardButton


class TableStatusBar(Gtk.Box):
    """Displays cards-on-table counter, turn direction indicator, and active queued pills."""

    def __init__(self, *, on_cards_on_table_clicked: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.set_halign(Gtk.Align.CENTER)
        self._direction: Optional[int] = None
        self._direction_timer_id: Optional[int] = None
        self._on_cards_on_table_clicked = on_cards_on_table_clicked

        self.cards_left_label = Gtk.Label()
        if on_cards_on_table_clicked is not None:
            cards_btn = Gtk.Button()
            cards_btn.set_child(self.cards_left_label)
            cards_btn.add_css_class("flat")
            cards_btn.add_css_class("table-count-btn")
            cards_btn.set_tooltip_text(_("View card pile"))
            cards_btn.set_cursor_from_name("pointer")
            cards_btn.connect("clicked", lambda _b: self._on_cards_on_table_clicked())
            self.append(cards_btn)
        else:
            self.append(self.cards_left_label)

        self.direction_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.direction_pill.set_valign(Gtk.Align.CENTER)
        self.direction_pill.set_halign(Gtk.Align.CENTER)
        self.direction_pill.add_css_class("direction-indicator")

        self.direction_icon = Gtk.Image.new_from_icon_name("object-rotate-right-symbolic")
        self.direction_icon.set_pixel_size(16)
        self.direction_icon.set_halign(Gtk.Align.CENTER)
        self.direction_icon.set_valign(Gtk.Align.CENTER)
        self.direction_icon.set_hexpand(True)
        self.direction_icon.set_vexpand(True)
        self.direction_pill.append(self.direction_icon)
        self.append(self.direction_pill)

        self.pending_draw_pill, self.pending_draw_label = self._build_pill(
            "dialog-warning-symbolic", "pending-draw-pill"
        )
        self.append(self.pending_draw_pill)

        self.pending_skip_pill, self.pending_skip_label = self._build_pill(
            "cross-symbolic", "pending-skip-pill"
        )
        self.append(self.pending_skip_pill)

    @staticmethod
    def _build_pill(icon_name: str, css_class: str) -> tuple[Gtk.Box, Gtk.Label]:
        pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pill.set_valign(Gtk.Align.CENTER)
        pill.add_css_class(css_class)
        pill.set_visible(False)

        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(14)
        pill.append(icon)

        label = Gtk.Label(label="")
        label.add_css_class("numeric")
        pill.append(label)
        return pill, label

    def update(
        self,
        *,
        cards_on_table: int,
        pending_draw: int,
        pending_card_type: Optional[CardType],
        pending_skips: int,
        rules: dict[str, Any],
        direction: int = 1,
        animate_reverse: bool = False,
        animate: bool = True,
    ):
        self.cards_left_label.set_markup(
            _("<b>Cards on table:</b> {count}").format(count=cards_on_table)
        )
        self._update_direction(direction, force_animate=animate_reverse, animate=animate)
        self._update_draw_pill(pending_draw, pending_card_type)
        self._update_skip_pill(pending_skips, rules)

    def _update_direction(
        self,
        direction: int,
        *,
        force_animate: bool = False,
        animate: bool = True,
    ):
        normalized = -1 if direction < 0 else 1
        changed = self._direction is not None and normalized != self._direction
        self._direction = normalized

        if normalized < 0:
            self.direction_icon.set_from_icon_name("object-rotate-left-symbolic")
            self.direction_pill.add_css_class("direction-reversed")
            self.direction_pill.set_tooltip_text(
                _("Turn direction: counter-clockwise (right to left)")
            )
        else:
            self.direction_icon.set_from_icon_name("object-rotate-right-symbolic")
            self.direction_pill.remove_css_class("direction-reversed")
            self.direction_pill.set_tooltip_text(
                _("Turn direction: clockwise (left to right)")
            )

        if animate and (changed or force_animate):
            self._trigger_direction_animation(normalized)

    def _trigger_direction_animation(self, direction: int):
        self.stop_animations()
        spin_class = "direction-icon-spin-ccw" if direction < 0 else "direction-icon-spin-cw"
        self.direction_pill.add_css_class("direction-flash")
        self.direction_icon.add_css_class(spin_class)
        self._direction_timer_id = GLib.timeout_add(460, self._clear_direction_animation)

    def _clear_direction_animation(self) -> bool:
        self._direction_timer_id = None
        self.direction_pill.remove_css_class("direction-flash")
        self.direction_icon.remove_css_class("direction-icon-spin-cw")
        self.direction_icon.remove_css_class("direction-icon-spin-ccw")
        return False

    def stop_animations(self):
        if self._direction_timer_id is not None:
            GLib.source_remove(self._direction_timer_id)
            self._direction_timer_id = None
        self.direction_pill.remove_css_class("direction-flash")
        self.direction_icon.remove_css_class("direction-icon-spin-cw")
        self.direction_icon.remove_css_class("direction-icon-spin-ccw")

    def _update_draw_pill(self, pending_draw: int, pending_card_type: Optional[CardType]):
        if pending_draw <= 0:
            self.pending_draw_pill.set_visible(False)
            return
        if pending_card_type is not None:
            label = _("Queued draw: +{count} ({card})").format(
                count=pending_draw,
                card=format_card_type(pending_card_type),
            )
        else:
            label = _("Queued draw: +{count}").format(count=pending_draw)
        self.pending_draw_label.set_label(label)
        self.pending_draw_pill.set_visible(True)

    def _update_skip_pill(self, pending_skips: int, rules: dict[str, Any]):
        if pending_skips <= 0:
            self.pending_skip_pill.set_visible(False)
            return
        if rules.get("skip_multiple_turns", False):
            label = _n(
                "Queued skip: {count} turn",
                "Queued skips: {count} turns",
                pending_skips,
            ).format(count=pending_skips)
        elif rules.get("skip_multiple_players", False):
            label = _n(
                "Queued skip: {count} player",
                "Queued skips: {count} players",
                pending_skips,
            ).format(count=pending_skips)
        else:
            label = _n(
                "Queued skip: {count}",
                "Queued skips: {count}",
                pending_skips,
            ).format(count=pending_skips)
        self.pending_skip_label.set_label(label)
        self.pending_skip_pill.set_visible(True)

    def hide_pills(self):
        self.stop_animations()
        self._direction = None
        self.direction_icon.set_from_icon_name("object-rotate-right-symbolic")
        self.direction_pill.remove_css_class("direction-reversed")
        self.pending_draw_pill.set_visible(False)
        self.pending_skip_pill.set_visible(False)


class GameActionBar(Gtk.Box):
    """Renders turn status label or Draw / Pass / Accept skip action buttons."""

    def __init__(
        self,
        *,
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.set_halign(Gtk.Align.CENTER)
        self.set_margin_top(4)
        self._on_draw = on_draw
        self._on_pass = on_pass
        self.draw_btn: Optional[Gtk.Button] = None
        self.pass_btn: Optional[Gtk.Button] = None

        self._stack = Gtk.Stack()
        self._stack.set_vhomogeneous(True)
        self._stack.set_hhomogeneous(False)
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_halign(Gtk.Align.CENTER)

        self._status_label = Gtk.Label(label="")
        self._status_label.add_css_class("title-3")
        self._status_label.set_valign(Gtk.Align.CENTER)
        self._status_label.set_halign(Gtk.Align.CENTER)
        self._stack.add_named(self._status_label, "status")

        self._buttons_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._buttons_box.set_halign(Gtk.Align.CENTER)
        self._buttons_box.set_valign(Gtk.Align.CENTER)
        self._stack.add_named(self._buttons_box, "actions")

        self.append(self._stack)
        self._ensure_button_height_baseline()

    def _clear_buttons_box(self):
        for child in list(self._buttons_box):
            self._buttons_box.remove(child)

    def _ensure_button_height_baseline(self):
        if self._buttons_box.get_first_child() is None:
            placeholder = Gtk.Button(label=_("Draw a card"))
            placeholder.set_sensitive(False)
            self._buttons_box.append(placeholder)

    def clear(self):
        self._status_label.set_label("")
        self._clear_buttons_box()
        self._ensure_button_height_baseline()
        self.draw_btn = None
        self.pass_btn = None
        self._stack.set_visible_child_name("status")

    def render(
        self,
        *,
        is_thinking: bool,
        is_your_turn: bool,
        waiting_name: str,
        rules: dict[str, Any],
        pending_draw: int,
        pending_skips: int,
        has_drawn: bool,
        has_playable: bool,
    ):
        self.draw_btn = None
        self.pass_btn = None

        if is_thinking:
            self._status_label.set_label(_("Thinking..."))
            self._ensure_button_height_baseline()
            self._stack.set_visible_child_name("status")
            return

        if not is_your_turn:
            self._status_label.set_label(
                _("Waiting for move: {name}").format(name=waiting_name)
            )
            self._ensure_button_height_baseline()
            self._stack.set_visible_child_name("status")
            return

        self._clear_buttons_box()

        draw_until_playable = bool(rules.get("draw_until_playable", True))
        allow_pass = bool(rules.get("allow_pass", True))

        if pending_draw > 0:
            draw_label = _n(
                "Draw {count} card",
                "Draw {count} cards",
                pending_draw,
            ).format(count=pending_draw)
            draw_btn = Gtk.Button(label=draw_label)
            draw_btn.add_css_class("destructive-action")
        elif pending_skips > 0:
            draw_btn = Gtk.Button(label=_("Draw a card"))
            draw_btn.set_sensitive(False)
            draw_btn.set_tooltip_text(
                _("You must play a skip card or pass to accept the skip.")
            )
        else:
            draw_btn = Gtk.Button(label=_("Draw a card"))
            draw_btn.add_css_class("suggested-action")
            if draw_until_playable and has_playable:
                draw_btn.set_sensitive(False)
                draw_btn.set_tooltip_text(_("You already have a playable card."))
            elif not draw_until_playable and has_drawn:
                draw_btn.set_sensitive(False)
                draw_btn.set_tooltip_text(_("You can only draw one card per turn."))

        draw_btn.connect("clicked", lambda _w: self._on_draw())
        self.draw_btn = draw_btn
        self._buttons_box.append(draw_btn)

        if pending_skips > 0:
            skip_multiple_turns = bool(rules.get("skip_multiple_turns", False))
            if skip_multiple_turns and pending_skips > 1:
                skip_label = _n(
                    "Accept skip ({count} turn)",
                    "Accept skip ({count} turns)",
                    pending_skips,
                ).format(count=pending_skips)
            else:
                skip_label = _("Accept skip")
            pass_btn = Gtk.Button(label=skip_label)
            pass_btn.add_css_class("destructive-action")
            pass_btn.connect("clicked", lambda _w: self._on_pass())
            self.pass_btn = pass_btn
            self._buttons_box.append(pass_btn)
        elif allow_pass:
            pass_btn = Gtk.Button(label=_("Pass"))
            if pending_draw > 0:
                pass_btn.set_sensitive(False)
                pass_btn.set_tooltip_text(
                    _n(
                        "You must play a draw card or draw {count} card.",
                        "You must play a draw card or draw {count} cards.",
                        pending_draw,
                    ).format(count=pending_draw)
                )
            pass_btn.connect("clicked", lambda _w: self._on_pass())
            self.pass_btn = pass_btn
            self._buttons_box.append(pass_btn)

        self._stack.set_visible_child_name("actions")


class HandView(Gtk.ScrolledWindow):
    """Horizontally scrollable hand container with wheel scrolling and draw-in animations."""

    def __init__(self, *, on_card_clicked: Callable[[Card, CardButton], None]):
        super().__init__()
        self._on_card_clicked = on_card_clicked
        self._prev_len = 0
        self._prev_counts: Counter[tuple[Optional[CardType], Optional[CardColor]]] = Counter()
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

    def reset(self, initial_cards: Optional[list[Card]] = None):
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
        return [child for child in list(self.hand_box) if isinstance(child, CardButton)]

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
        for child in list(self.hand_box):
            self.hand_box.remove(child)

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

        for index, card in enumerate(displayed_cards):
            card_btn = CardButton(
                card,
                lambda btn, c=card: self._on_card_clicked(c, btn),
                colorblind_mode=colorblind_mode,
            )
            if not is_playable(card) or not can_interact:
                card_btn.set_sensitive(False)
            if sort_hand:
                card_key = (card.card_type, card.color)
                if added_counts[card_key] > 0:
                    card_btn.add_css_class("card-drawn")
                    added_counts[card_key] -= 1
            elif index >= animate_from_index:
                card_btn.add_css_class("card-drawn")
            self.hand_box.append(card_btn)

        self._prev_len = len(cards)
        self._prev_counts = cur_counts

        if self.scroll_to_end:
            self.scroll_to_end = False
            GLib.idle_add(self._scroll_right)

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
        adj = self.get_hadjustment()
        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
        return False
