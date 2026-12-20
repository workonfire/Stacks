import logging
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')

from gi.repository import GLib, Gtk, Pango
from ....i18n import _
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)

# (spacing, icon_px)
_EVENT_BANNER_METRICS: dict[str, tuple[int, int]] = {
    SIZE_TIER_NORMAL: (8, 16),
    SIZE_TIER_MEDIUM: (7, 15),
    SIZE_TIER_COMPACT: (6, 14),
}


class EventBanner(Gtk.Box):
    EVENT_CLASSES = (
        "event-neutral",
        "event-stack",
        "event-penalty",
        "event-skip",
        "event-reverse",
        "event-wild",
    )

    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pulse_timer_id: Optional[int] = None
        self._on_activate = on_activate
        self._size_tier = SIZE_TIER_NORMAL

        self.set_halign(Gtk.Align.CENTER)
        self.add_css_class("event-banner")
        self.add_css_class("event-neutral")

        if on_activate is not None:
            self.add_css_class("clickable-pill")
            self.set_tooltip_text(_("View move history"))
            self.set_cursor_from_name("pointer")
            click = Gtk.GestureClick.new()
            click.connect("released", self._on_clicked)
            self.add_controller(click)

        self.event_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.event_icon.set_pixel_size(16)
        self.append(self.event_icon)

        self.event_label = Gtk.Label(label="")
        self.event_label.add_css_class("heading")
        self.event_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.append(self.event_label)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, icon_px = _EVENT_BANNER_METRICS[normalized]
        self.set_spacing(spacing)
        self.event_icon.set_pixel_size(icon_px)

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

    def set_event(
        self,
        message: str,
        icon_name: str = "dialog-information-symbolic",
        style: str = "neutral",
        pulse: bool = True,
    ):
        logging.info(f"[EVENT] {message}")
        self.event_icon.set_from_icon_name(icon_name)
        self.event_label.set_label(message)

        for css_class in self.EVENT_CLASSES:
            self.remove_css_class(css_class)
        self.add_css_class(f"event-{style}")

        if pulse:
            self.stop_animations()
            self.remove_css_class("event-banner-pulse")
            self.add_css_class("event-banner-pulse")
            self._pulse_timer_id = GLib.timeout_add(240, self._clear_pulse)

    def _clear_pulse(self) -> bool:
        self._pulse_timer_id = None
        self.remove_css_class("event-banner-pulse")
        return False

    def stop_animations(self):
        if self._pulse_timer_id is not None:
            GLib.source_remove(self._pulse_timer_id)
            self._pulse_timer_id = None
        self.remove_css_class("event-banner-pulse")
