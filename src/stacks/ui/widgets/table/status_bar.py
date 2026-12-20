from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import GLib, Gtk
from stackslib.enums import CardType
from ....game.cards import format_card_type
from ....i18n import _, _n
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)

# (spacing, direction_icon_px, pill_icon_px)
_STATUS_BAR_METRICS: dict[str, tuple[int, int, int]] = {
    SIZE_TIER_NORMAL: (12, 16, 14),
    SIZE_TIER_MEDIUM: (9, 15, 13),
    SIZE_TIER_COMPACT: (7, 14, 12),
}


class TableStatusBar(Gtk.Box):
    """Displays cards-on-table counter, turn direction indicator, and active queued pills."""

    def __init__(self, *, on_cards_on_table_clicked: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.set_halign(Gtk.Align.CENTER)
        self._direction: Optional[int] = None
        self._direction_timer_id: Optional[int] = None
        self._on_cards_on_table_clicked = on_cards_on_table_clicked
        self._last_cards_on_table: Optional[int] = None
        self._last_draw_key: Optional[tuple[int, Optional[CardType], bool]] = None
        self._last_skip_key: Optional[tuple[int, bool, bool]] = None
        self._size_tier = SIZE_TIER_NORMAL
        self.add_css_class("table-status-bar")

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

        self.pending_draw_pill, self.pending_draw_label, self._pending_draw_icon = self._build_pill(
            "dialog-warning-symbolic", "pending-draw-pill"
        )
        self.append(self.pending_draw_pill)

        self.pending_skip_pill, self.pending_skip_label, self._pending_skip_icon = self._build_pill(
            "forbidden-symbolic", "pending-skip-pill"
        )
        self.append(self.pending_skip_pill)

    @staticmethod
    def _build_pill(icon_name: str, css_class: str) -> tuple[Gtk.Box, Gtk.Label, Gtk.Image]:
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
        return pill, label, icon

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, dir_px, pill_px = _STATUS_BAR_METRICS[normalized]
        self.set_spacing(spacing)
        self.direction_icon.set_pixel_size(dir_px)
        self._pending_draw_icon.set_pixel_size(pill_px)
        self._pending_skip_icon.set_pixel_size(pill_px)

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
        if self._last_cards_on_table != cards_on_table:
            self._last_cards_on_table = cards_on_table
            self.cards_left_label.set_markup(
                _("<b>Cards on table:</b> {count}").format(count=cards_on_table)
            )
        self._update_direction(direction, force_animate=animate_reverse, animate=animate)
        self._update_draw_pill(pending_draw, pending_card_type, rules)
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
        if self._direction != normalized:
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

    def _update_draw_pill(
        self,
        pending_draw: int,
        pending_card_type: Optional[CardType],
        rules: dict[str, Any],
    ):
        draw_queuing = bool(rules.get("draw_card_queuing", False))
        key = (pending_draw, pending_card_type, draw_queuing) if pending_draw > 0 else (0, None, False)
        if self._last_draw_key == key:
            return
        self._last_draw_key = key

        if pending_draw <= 0:
            self.pending_draw_pill.set_visible(False)
            return
        if draw_queuing:
            if pending_card_type is not None:
                label = _("Queued draw: +{count} ({card})").format(
                    count=pending_draw,
                    card=format_card_type(pending_card_type),
                )
            else:
                label = _("Queued draw: +{count}").format(count=pending_draw)
        else:
            label = _("Draw penalty: +{count}").format(count=pending_draw)
        self.pending_draw_label.set_label(label)
        self.pending_draw_pill.set_visible(True)

    def _update_skip_pill(self, pending_skips: int, rules: dict[str, Any]):
        skip_turns = bool(rules.get("skip_multiple_turns", False))
        skip_players = bool(rules.get("skip_multiple_players", False))
        key = (pending_skips, skip_turns, skip_players) if pending_skips > 0 else (0, False, False)
        if self._last_skip_key == key:
            return
        self._last_skip_key = key

        if pending_skips <= 0:
            self.pending_skip_pill.set_visible(False)
            return
        if skip_turns:
            label = _n(
                "Queued skip: {count} turn",
                "Queued skips: {count} turns",
                pending_skips,
            ).format(count=pending_skips)
        elif skip_players:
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
        self._last_cards_on_table = None
        self._last_draw_key = None
        self._last_skip_key = None
        self.direction_icon.set_from_icon_name("object-rotate-right-symbolic")
        self.direction_pill.remove_css_class("direction-reversed")
        self.pending_draw_pill.set_visible(False)
        self.pending_skip_pill.set_visible(False)
