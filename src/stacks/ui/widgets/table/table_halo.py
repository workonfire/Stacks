from collections import OrderedDict
import math
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Adw, Gdk, GLib, Graphene, Gtk
from stackslib.game import Card
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from ..cards.specs import rect, rgba, stop
from ..cards.texture_cache import CardTextureCache, get_card_texture_cache


_HALO_DIMENSIONS_BY_TIER: dict[str, tuple[int, int]] = {
    SIZE_TIER_NORMAL: (560, 440),
    SIZE_TIER_MEDIUM: (460, 360),
    SIZE_TIER_COMPACT: (380, 300),
}

_HALO_FADE_DURATION_MS = 550
_HALO_CACHE_MAX_ENTRIES = 16

# Each layer tuple: (cx_ratio, cy_ratio, hradius_ratio, vradius_ratio, stops)
# Layers are ordered bottom-to-top for painting.
_HaloLayerSpec = tuple[float, float, float, float, tuple]


def _single_halo(
    c0: tuple[int, int, int, float],
    c1: tuple[int, int, int, float],
    c2: tuple[int, int, int, float],
) -> tuple[_HaloLayerSpec, ...]:
    return (
        (
            0.50,
            0.50,
            0.48,
            0.48,
            (
                stop(0.0, rgba(*c0)),
                stop(0.42, rgba(*c1)),
                stop(0.72, rgba(*c2)),
            ),
        ),
    )


_DARK_WILD_HALO: tuple[_HaloLayerSpec, ...] = (
    (
        0.50,
        0.50,
        0.42,
        0.42,
        (stop(0.0, rgba(243, 156, 18, 0.075)), stop(0.72, rgba(243, 156, 18, 0.0))),
    ),
    (
        0.56,
        0.54,
        0.38,
        0.38,
        (stop(0.0, rgba(231, 76, 60, 0.09)), stop(0.70, rgba(231, 76, 60, 0.0))),
    ),
    (
        0.44,
        0.46,
        0.38,
        0.38,
        (stop(0.0, rgba(52, 152, 219, 0.10)), stop(0.70, rgba(52, 152, 219, 0.0))),
    ),
)

_LIGHT_WILD_HALO: tuple[_HaloLayerSpec, ...] = (
    (
        0.50,
        0.50,
        0.42,
        0.42,
        (stop(0.0, rgba(224, 148, 12, 0.08)), stop(0.72, rgba(224, 148, 12, 0.0))),
    ),
    (
        0.56,
        0.54,
        0.38,
        0.38,
        (stop(0.0, rgba(214, 40, 40, 0.085)), stop(0.70, rgba(214, 40, 40, 0.0))),
    ),
    (
        0.44,
        0.46,
        0.38,
        0.38,
        (stop(0.0, rgba(33, 118, 210, 0.10)), stop(0.70, rgba(33, 118, 210, 0.0))),
    ),
)

# Keyed by (is_light, colorblind_mode) -> {halo_key: layers}
_HALO_PALETTES: dict[tuple[bool, bool], dict[str, tuple[_HaloLayerSpec, ...]]] = {
    (False, False): {
        "blue": _single_halo((52, 152, 219, 0.16), (33, 118, 210, 0.08), (33, 118, 210, 0.0)),
        "red": _single_halo((231, 76, 60, 0.15), (214, 40, 40, 0.075), (214, 40, 40, 0.0)),
        "green": _single_halo((46, 204, 113, 0.14), (30, 168, 90, 0.07), (30, 168, 90, 0.0)),
        "yellow": _single_halo((243, 156, 18, 0.15), (235, 176, 20, 0.075), (235, 176, 20, 0.0)),
        "wild": _DARK_WILD_HALO,
    },
    (False, True): {
        "blue": _single_halo((0, 114, 178, 0.18), (0, 114, 178, 0.09), (0, 114, 178, 0.0)),
        "red": _single_halo((204, 82, 0, 0.17), (204, 82, 0, 0.085), (204, 82, 0, 0.0)),
        "green": _single_halo((0, 135, 99, 0.16), (0, 135, 99, 0.08), (0, 135, 99, 0.0)),
        "yellow": _single_halo((230, 159, 0, 0.16), (230, 159, 0, 0.08), (230, 159, 0, 0.0)),
        "wild": _DARK_WILD_HALO,
    },
    (True, False): {
        "blue": _single_halo((33, 118, 210, 0.15), (33, 118, 210, 0.07), (33, 118, 210, 0.0)),
        "red": _single_halo((214, 40, 40, 0.13), (214, 40, 40, 0.06), (214, 40, 40, 0.0)),
        "green": _single_halo((24, 158, 82, 0.13), (24, 158, 82, 0.06), (24, 158, 82, 0.0)),
        "yellow": _single_halo((224, 148, 12, 0.16), (224, 148, 12, 0.075), (224, 148, 12, 0.0)),
        "wild": _LIGHT_WILD_HALO,
    },
    (True, True): {
        "blue": _single_halo((0, 114, 178, 0.16), (0, 114, 178, 0.075), (0, 114, 178, 0.0)),
        "red": _single_halo((204, 82, 0, 0.15), (204, 82, 0, 0.07), (204, 82, 0, 0.0)),
        "green": _single_halo((0, 135, 99, 0.14), (0, 135, 99, 0.065), (0, 135, 99, 0.0)),
        "yellow": _single_halo((230, 159, 0, 0.16), (230, 159, 0, 0.075), (230, 159, 0, 0.0)),
        "wild": _LIGHT_WILD_HALO,
    },
}

_HALO_TEXTURE_CACHE: OrderedDict[tuple, Gdk.Texture] = OrderedDict()


def _get_halo_texture(
    widget: Gtk.Widget,
    *,
    key: str,
    size_tier: str,
    is_light: bool,
    colorblind_mode: bool,
    scale: float,
) -> Gdk.Texture:
    cache_key = (key, size_tier, is_light, colorblind_mode, scale)
    cached = _HALO_TEXTURE_CACHE.get(cache_key)
    if cached is not None:
        _HALO_TEXTURE_CACHE.move_to_end(cache_key)
        return cached

    halo_w, halo_h = _HALO_DIMENSIONS_BY_TIER[size_tier]
    w = float(halo_w)
    h = float(halo_h)
    px_w = max(1, int(math.ceil(w * scale)))
    px_h = max(1, int(math.ceil(h * scale)))

    palette = _HALO_PALETTES[(is_light, colorblind_mode)]
    layers = palette.get(key, palette["wild"])
    bounds = rect(0.0, 0.0, w, h)

    snap = Gtk.Snapshot.new()
    snap.scale(px_w / w, px_h / h)
    for cx_r, cy_r, hr_r, vr_r, stops in layers:
        center = Graphene.Point()
        center.init(w * cx_r, h * cy_r)
        snap.append_radial_gradient(
            bounds,
            center,
            w * hr_r,
            h * vr_r,
            0.0,
            1.0,
            list(stops),
        )

    texture = get_card_texture_cache().render_snapshot(widget, snap, px_w, px_h)
    _HALO_TEXTURE_CACHE[cache_key] = texture
    while len(_HALO_TEXTURE_CACHE) > _HALO_CACHE_MAX_ENTRIES:
        _HALO_TEXTURE_CACHE.popitem(last=False)
    return texture


class TableHaloBackdrop(Gtk.Widget):
    """Pre-rendered cached radial halo centered behind the active table card stack."""

    HALO_WIDTH = 560
    HALO_HEIGHT = 440
    HALO_KEYS = ("blue", "red", "green", "yellow", "wild")
    _MAX_UNRESOLVED_RETRIES = 6

    def __init__(self, get_anchor_widget: Callable[[], Optional[Gtk.Widget]]):
        super().__init__()
        self._get_anchor_widget = get_anchor_widget
        self._enabled = True
        self._colorblind_mode = False
        self._reduce_animations = False
        self._active_key: Optional[str] = None
        self._opacities: dict[str, float] = {}
        self._fade_anim: Optional[Adw.TimedAnimation] = None
        self._fade_done_id: Optional[int] = None
        self._last_pos: Optional[tuple[int, int]] = None
        self._last_size: Optional[tuple[int, int]] = None
        self._reposition_idle_id: Optional[int] = None
        self._unresolved_retries = 0
        self._size_tier = SIZE_TIER_NORMAL
        self._halo_width = self.HALO_WIDTH
        self._halo_height = self.HALO_HEIGHT

        self._style_manager = Adw.StyleManager.get_default()
        self._is_light = not bool(self._style_manager.get_dark())
        self._dark_handler_id: Optional[int] = self._style_manager.connect(
            "notify::dark", self._on_dark_changed
        )

        self.set_can_target(False)
        self.set_focusable(False)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)

        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    def _on_dark_changed(self, _manager, _param):
        self._is_light = not bool(self._style_manager.get_dark())
        if self._enabled and self._opacities:
            self.queue_draw()

    def set_colorblind_mode(self, colorblind_mode: bool):
        colorblind_mode = bool(colorblind_mode)
        if self._colorblind_mode == colorblind_mode:
            return
        self._colorblind_mode = colorblind_mode
        if self._enabled and self._opacities:
            self.queue_draw()

    def set_reduce_animations(self, reduce_animations: bool):
        reduce_animations = bool(reduce_animations)
        if self._reduce_animations == reduce_animations:
            return
        self._reduce_animations = reduce_animations
        if reduce_animations and self._fade_anim is not None:
            self._stop_fade_anim()
            self._opacities = {self._active_key: 1.0} if self._active_key is not None else {}
            self.queue_draw()

    def _animations_disabled(self) -> bool:
        if self._reduce_animations:
            return True
        gtk_settings = Gtk.Settings.get_default()
        return gtk_settings is not None and not bool(
            gtk_settings.get_property("gtk-enable-animations")
        )

    def _stop_fade_anim(self):
        if self._fade_anim is not None:
            if self._fade_done_id is not None:
                self._fade_anim.disconnect(self._fade_done_id)
                self._fade_done_id = None
            self._fade_anim.pause()
            self._fade_anim = None

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self._halo_width, self._halo_height = _HALO_DIMENSIONS_BY_TIER[normalized]
        self._last_pos = None
        if self._enabled and self._opacities:
            self.queue_allocate()
            self.queue_draw()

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
        if not self._enabled or not self._opacities:
            return

        pos, anchor_resolved = self._compute_target_pos(width, height)
        if pos != self._last_pos:
            self._last_pos = pos
            self.queue_draw()

        size_changed = self._last_size != (width, height)
        self._last_size = (width, height)
        if anchor_resolved:
            self._unresolved_retries = 0
            if size_changed:
                self.schedule_reposition()
        elif self.get_mapped() and self._unresolved_retries < self._MAX_UNRESOLVED_RETRIES:
            self._unresolved_retries += 1
            self.schedule_reposition()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if not self._enabled or not self._opacities:
            return
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        if self._last_pos is None:
            pos, _resolved = self._compute_target_pos(width, height)
            self._last_pos = pos
        x, y = self._last_pos

        scale = CardTextureCache.widget_scale(self)
        draw_rect = rect(float(x), float(y), float(self._halo_width), float(self._halo_height))

        for key in self.HALO_KEYS:
            opacity = self._opacities.get(key, 0.0)
            if opacity <= 0.001:
                continue
            texture = _get_halo_texture(
                self,
                key=key,
                size_tier=self._size_tier,
                is_light=self._is_light,
                colorblind_mode=self._colorblind_mode,
                scale=scale,
            )
            if opacity >= 0.999:
                snapshot.append_texture(texture, draw_rect)
            else:
                snapshot.push_opacity(opacity)
                snapshot.append_texture(texture, draw_rect)
                snapshot.pop()

    def do_dispose(self):
        self._cancel_reposition()
        self._stop_fade_anim()
        if self._dark_handler_id is not None:
            self._style_manager.disconnect(self._dark_handler_id)
            self._dark_handler_id = None
        self._opacities.clear()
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
        if not self._enabled:
            self._stop_fade_anim()
            self._cancel_reposition()
        elif self._active_key is not None:
            if not self._opacities:
                self._opacities = {self._active_key: 1.0}
            self.schedule_reposition()
        self.queue_draw()

    def _start_crossfade(self, target_key: Optional[str]):
        self._stop_fade_anim()
        if not self._enabled or not self.get_mapped() or self._animations_disabled():
            self._opacities = {target_key: 1.0} if target_key is not None else {}
            self.queue_draw()
            return

        start_opacities: dict[str, float] = {
            k: v for k, v in self._opacities.items() if v > 0.001
        }
        if target_key is not None and target_key not in start_opacities:
            start_opacities[target_key] = 0.0

        targets: dict[str, float] = {
            k: (1.0 if k == target_key else 0.0) for k in start_opacities
        }
        if all(abs(start_opacities[k] - targets[k]) <= 1e-4 for k in start_opacities):
            self._opacities = {target_key: 1.0} if target_key is not None else {}
            self.queue_draw()
            return

        def _on_value(p: float):
            updated: dict[str, float] = {}
            for k, start_v in start_opacities.items():
                val = start_v + (targets[k] - start_v) * p
                if val > 0.001:
                    updated[k] = val
            self._opacities = updated
            self.queue_draw()

        def _on_done(_anim):
            if self._fade_anim is not None and self._fade_done_id is not None:
                self._fade_anim.disconnect(self._fade_done_id)
            self._fade_done_id = None
            self._fade_anim = None
            self._opacities = {target_key: 1.0} if target_key is not None else {}
            self.queue_draw()

        target = Adw.CallbackAnimationTarget.new(_on_value)
        anim = Adw.TimedAnimation.new(self, 0.0, 1.0, _HALO_FADE_DURATION_MS, target)
        anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        self._fade_anim = anim
        self._fade_done_id = anim.connect("done", _on_done)
        anim.play()

    def set_card(self, card: Optional[Card]):
        new_key = self._halo_key_for_card(card)
        if new_key != self._active_key:
            self._active_key = new_key
            self._start_crossfade(new_key)
        elif new_key is not None and new_key not in self._opacities:
            self._opacities = {new_key: 1.0}
            self.queue_draw()
        self._unresolved_retries = 0
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def clear(self):
        self._cancel_reposition()
        self._stop_fade_anim()
        self._active_key = None
        self._opacities.clear()
        self._last_pos = None
        self._unresolved_retries = 0
        self.queue_draw()

    def _on_mapped(self, _widget):
        self._unresolved_retries = 0
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def _on_unmapped(self, _widget):
        self._cancel_reposition()
        self._stop_fade_anim()
        if self._active_key is not None:
            self._opacities = {self._active_key: 1.0}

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
        if not self._enabled or not self._opacities or not self.get_mapped():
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
            self._last_pos = new_pos
            self.queue_draw()
            return
        if self._last_pos is None or new_pos != self._last_pos:
            self._last_pos = new_pos
            self.queue_draw()
