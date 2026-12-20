from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import GLib, Graphene, Gsk, Gtk
from stackslib.game import Card
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)


_HALO_DIMENSIONS_BY_TIER: dict[str, tuple[int, int]] = {
    SIZE_TIER_NORMAL: (560, 440),
    SIZE_TIER_MEDIUM: (460, 360),
    SIZE_TIER_COMPACT: (380, 300),
}


class TableHaloBackdrop(Gtk.Widget):
    """Subtle static radial halo centered behind the active table card stack."""

    HALO_WIDTH = 560
    HALO_HEIGHT = 440
    HALO_KEYS = ("blue", "red", "green", "yellow", "wild")
    _MAX_UNRESOLVED_RETRIES = 6

    def __init__(self, get_anchor_widget: Callable[[], Optional[Gtk.Widget]]):
        super().__init__()
        self._get_anchor_widget = get_anchor_widget
        self._enabled = True
        self._active_key: Optional[str] = None
        self._last_pos: Optional[tuple[int, int]] = None
        self._last_size: Optional[tuple[int, int]] = None
        self._reposition_idle_id: Optional[int] = None
        self._unresolved_retries = 0
        self._alloc_point = Graphene.Point()
        self._size_tier = SIZE_TIER_NORMAL
        self._halo_width = self.HALO_WIDTH
        self._halo_height = self.HALO_HEIGHT

        self.set_can_target(False)
        self.set_focusable(False)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)

        self._stage: Optional[Gtk.Overlay] = Gtk.Overlay()
        self._stage.set_size_request(self._halo_width, self._halo_height)
        self._stage.set_can_target(False)
        self._stage.set_focusable(False)
        self._stage.add_css_class("table-halo-stage")

        self._layers: dict[str, Gtk.Box] = {}
        for idx, key in enumerate(self.HALO_KEYS):
            layer = Gtk.Box()
            layer.set_hexpand(True)
            layer.set_vexpand(True)
            layer.set_can_target(False)
            layer.set_focusable(False)
            layer.add_css_class("table-halo-layer")
            layer.add_css_class(f"table-halo-{key}")
            if idx == 0:
                self._stage.set_child(layer)
            else:
                self._stage.add_overlay(layer)
            self._layers[key] = layer

        self._stage.set_visible(False)
        self._stage.set_parent(self)
        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self._halo_width, self._halo_height = _HALO_DIMENSIONS_BY_TIER[normalized]
        self._last_pos = None
        if self._stage is not None:
            self._stage.set_size_request(self._halo_width, self._halo_height)
            if self._stage.get_visible():
                self.queue_allocate()

    def do_measure(self, _orientation: Gtk.Orientation, _for_size: int):
        return (0, 0, -1, -1)

    def _compute_target_pos(self, width: int, height: int) -> tuple[tuple[int, int], bool]:
        anchor = self._get_anchor_widget()
        cx = width / 2.0
        cy = height * 0.34
        anchor_resolved = False
        if anchor is not None and anchor.get_mapped():
            ok, bounds = anchor.compute_bounds(self)
            if ok and bounds.get_width() > 0 and bounds.get_height() > 0:
                cx = bounds.get_x() + bounds.get_width() / 2.0
                cy = bounds.get_y() + bounds.get_height() / 2.0
                anchor_resolved = True

        x = int(round(cx - self._halo_width / 2.0))
        y = int(round(cy - self._halo_height / 2.0))
        return (x, y), anchor_resolved

    def do_size_allocate(self, width: int, height: int, baseline: int):
        if self._stage is None or not self._stage.get_visible():
            return

        pos, anchor_resolved = self._compute_target_pos(width, height)
        self._last_pos = pos

        self._alloc_point.init(float(pos[0]), float(pos[1]))
        self._stage.allocate(
            self._halo_width,
            self._halo_height,
            baseline,
            Gsk.Transform().translate(self._alloc_point),
        )

        size_changed = self._last_size != (width, height)
        self._last_size = (width, height)
        if anchor_resolved:
            self._unresolved_retries = 0
            if size_changed:
                self.schedule_reposition()
        elif self.get_mapped() and self._unresolved_retries < self._MAX_UNRESOLVED_RETRIES:
            self._unresolved_retries += 1
            self.schedule_reposition()

    def do_dispose(self):
        self._cancel_reposition()
        if self._stage is not None:
            self._stage.unparent()
            self._stage = None
        Gtk.Widget.do_dispose(self)

    @staticmethod
    def _halo_key_for_card(card: Optional[Card]) -> Optional[str]:
        if card is None:
            return None
        if card.color is not None:
            key = card.color.name.lower()
            if key in ("blue", "red", "green", "yellow"):
                return key
        return "wild"

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self._unresolved_retries = 0
        self._sync_visibility()
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def set_card(self, card: Optional[Card]):
        new_key = self._halo_key_for_card(card)
        if new_key != self._active_key:
            self._active_key = new_key
            for key, layer in self._layers.items():
                if key == new_key:
                    layer.add_css_class("halo-active")
                else:
                    layer.remove_css_class("halo-active")
        self._unresolved_retries = 0
        self._sync_visibility()
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def clear(self):
        self._cancel_reposition()
        self._active_key = None
        self._last_pos = None
        self._unresolved_retries = 0
        for layer in self._layers.values():
            layer.remove_css_class("halo-active")
        if self._stage is not None:
            self._stage.set_visible(False)

    def _sync_visibility(self):
        if self._stage is None:
            return
        should_show = self._enabled and self._active_key is not None
        if self._stage.get_visible() != should_show:
            self._stage.set_visible(should_show)
            if should_show:
                self.queue_allocate()

    def _on_mapped(self, _widget):
        self._unresolved_retries = 0
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def _on_unmapped(self, _widget):
        self._cancel_reposition()

    def _cancel_reposition(self):
        if self._reposition_idle_id is not None:
            GLib.source_remove(self._reposition_idle_id)
            self._reposition_idle_id = None

    def schedule_reposition(self):
        if self._reposition_idle_id is not None or not self.get_mapped():
            return
        self._reposition_idle_id = GLib.idle_add(self._run_reposition)

    def _run_reposition(self) -> bool:
        self._reposition_idle_id = None
        self.sync_position()
        return False

    def sync_position(self):
        if (
            not self._enabled
            or self._stage is None
            or not self._stage.get_visible()
            or not self.get_mapped()
        ):
            return
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return
        new_pos, anchor_resolved = self._compute_target_pos(width, height)
        if anchor_resolved:
            self._unresolved_retries = 0
            if new_pos == self._last_pos:
                return
            self.queue_allocate()
            return
        if self._last_pos is None or new_pos != self._last_pos:
            self.queue_allocate()
