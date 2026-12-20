import math
from pathlib import Path
from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Adw, Gdk, GLib, Graphene, Gtk
from ..cards.specs import hex_rgba, rect, rgba, stop
from ..cards.texture_cache import CardTextureCache, get_card_texture_cache

_TEXTURES_DIR = Path(__file__).resolve().parents[3] / "assets" / "textures"
_LEATHER_TILE_SIZE = 256.0
_RESIZE_REBAKE_DELAY_MS = 90

_KNOWN_ACCENT_NICKS = frozenset({
    "blue",
    "teal",
    "green",
    "yellow",
    "orange",
    "red",
    "pink",
    "purple",
    "slate",
})

# (base_hex, base_mix_ratio, accent_overlay_alpha)
_DARK_ACCENT_PRESETS: dict[Optional[str], tuple[str, float, float]] = {
    None: ("#0b0e0f", 0.08, 0.10),
    "blue": ("#0b0e12", 0.08, 0.10),
    "teal": ("#0a0f10", 0.08, 0.10),
    "green": ("#0a100d", 0.08, 0.10),
    "yellow": ("#100d09", 0.06, 0.08),
    "orange": ("#100c09", 0.07, 0.09),
    "red": ("#100a0c", 0.08, 0.11),
    "pink": ("#0f0b0e", 0.07, 0.10),
    "purple": ("#0d0a10", 0.11, 0.14),
    "slate": ("#0b0d0f", 0.09, 0.10),
}

_LIGHT_ACCENT_PRESETS: dict[Optional[str], tuple[str, float, float]] = {
    None: ("#e6eae9", 0.08, 0.10),
    "blue": ("#e6ebef", 0.08, 0.10),
    "teal": ("#e5ecec", 0.08, 0.10),
    "green": ("#e5ece8", 0.09, 0.11),
    "yellow": ("#edeae1", 0.07, 0.10),
    "orange": ("#ede8e3", 0.07, 0.10),
    "red": ("#ede6e6", 0.07, 0.10),
    "pink": ("#ede6ea", 0.08, 0.10),
    "purple": ("#e9e6ed", 0.09, 0.11),
    "slate": ("#e5e9ec", 0.11, 0.11),
}

_FALLBACK_ACCENT_RGBA = hex_rgba("#3584e4")

_DARK_VIGNETTE_STOPS = (
    stop(0.0, rgba(255, 255, 255, 0.015)),
    stop(0.54, rgba(8, 10, 11, 0.14)),
    stop(1.0, rgba(8, 10, 11, 0.56)),
)

_LIGHT_VIGNETTE_STOPS = (
    stop(0.0, rgba(255, 255, 255, 0.65)),
    stop(0.56, rgba(255, 255, 255, 0.10)),
    stop(1.0, rgba(20, 28, 28, 0.18)),
)

_LEATHER_TEXTURE_CACHE: dict[bool, Optional[Gdk.Texture]] = {}


def _get_leather_texture(is_light: bool) -> Optional[Gdk.Texture]:
    if is_light in _LEATHER_TEXTURE_CACHE:
        return _LEATHER_TEXTURE_CACHE[is_light]
    filename = "tabletop_leather_light.png" if is_light else "tabletop_leather_dark.png"
    path = _TEXTURES_DIR / filename
    texture: Optional[Gdk.Texture] = None
    if path.is_file():
        try:
            texture = Gdk.Texture.new_from_filename(str(path))
        except Exception:
            texture = None
    _LEATHER_TEXTURE_CACHE[is_light] = texture
    return texture


def _mix_srgb(accent: Gdk.RGBA, ratio: float, base: Gdk.RGBA) -> Gdk.RGBA:
    inv = 1.0 - ratio
    return Gdk.RGBA(
        accent.red * ratio + base.red * inv,
        accent.green * ratio + base.green * inv,
        accent.blue * ratio + base.blue * inv,
        1.0,
    )


def _with_alpha(color: Gdk.RGBA, alpha: float) -> Gdk.RGBA:
    return Gdk.RGBA(color.red, color.green, color.blue, alpha)


def _resolve_accent(style_manager: Adw.StyleManager) -> tuple[Optional[str], Gdk.RGBA]:
    accent_rgba = _FALLBACK_ACCENT_RGBA
    if hasattr(style_manager, "get_accent_color_rgba"):
        try:
            accent_rgba = style_manager.get_accent_color_rgba()
        except Exception:
            accent_rgba = _FALLBACK_ACCENT_RGBA

    nick: Optional[str] = None
    if hasattr(style_manager, "get_accent_color"):
        accent_color = style_manager.get_accent_color()
        candidate = getattr(accent_color, "value_nick", None)
        if candidate in _KNOWN_ACCENT_NICKS:
            nick = candidate
            if hasattr(accent_color, "to_rgba"):
                expected = accent_color.to_rgba()
                if (
                    abs(accent_rgba.red - expected.red) > 0.02
                    or abs(accent_rgba.green - expected.green) > 0.02
                    or abs(accent_rgba.blue - expected.blue) > 0.02
                ):
                    nick = None
    return nick, accent_rgba


class TabletopBackdrop(Gtk.Widget):
    """Pre-rendered cached tabletop surface replacing multi-layer CSS gradients and tiled PNG."""

    def __init__(self):
        super().__init__()
        self._enabled = True
        self._texture: Optional[Gdk.Texture] = None
        self._texture_style_key: Optional[tuple] = None
        self._texture_size: Optional[tuple[int, int]] = None
        self._resize_timer_id: Optional[int] = None
        self._style_manager = Adw.StyleManager.get_default()
        self._style_handlers: list[int] = []

        self.set_can_target(False)
        self.set_focusable(False)
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._style_handlers.append(
            self._style_manager.connect("notify::dark", self._on_style_changed)
        )
        if self._style_manager.find_property("accent-color") is not None:
            self._style_handlers.append(
                self._style_manager.connect("notify::accent-color", self._on_style_changed)
            )
        if self._style_manager.find_property("accent-color-rgba") is not None:
            self._style_handlers.append(
                self._style_manager.connect("notify::accent-color-rgba", self._on_style_changed)
            )

        self.connect("unmap", self._on_unmapped)

    def do_measure(self, _orientation: Gtk.Orientation, _for_size: int):
        return (0, 0, -1, -1)

    def do_dispose(self):
        self._cancel_resize_timer()
        for handler_id in self._style_handlers:
            self._style_manager.disconnect(handler_id)
        self._style_handlers.clear()
        self._texture = None
        self._texture_style_key = None
        self._texture_size = None
        Gtk.Widget.do_dispose(self)

    def _on_unmapped(self, _widget):
        self._cancel_resize_timer()

    def _on_style_changed(self, *_args):
        self._cancel_resize_timer()
        self._texture = None
        self._texture_style_key = None
        self._texture_size = None
        if self._enabled:
            self.queue_draw()

    def _cancel_resize_timer(self):
        if self._resize_timer_id is not None:
            GLib.source_remove(self._resize_timer_id)
            self._resize_timer_id = None

    def set_enabled(self, enabled: bool):
        enabled = bool(enabled)
        if self._enabled == enabled and self.get_visible() == enabled:
            return
        self._enabled = enabled
        self._cancel_resize_timer()
        if not enabled:
            self._texture = None
            self._texture_style_key = None
            self._texture_size = None
            self.set_visible(False)
        else:
            self.set_visible(True)
            self.queue_draw()

    def _build_style_key(
        self,
        scale: float,
    ) -> tuple[bool, Optional[str], tuple[int, int, int], float, Gdk.RGBA]:
        is_light = not bool(self._style_manager.get_dark())
        accent_nick, accent_rgba = _resolve_accent(self._style_manager)
        rgba_sig = (
            int(round(accent_rgba.red * 255.0)),
            int(round(accent_rgba.green * 255.0)),
            int(round(accent_rgba.blue * 255.0)),
        )
        return is_light, accent_nick, rgba_sig, scale, accent_rgba

    def _bake_texture(
        self,
        width: int,
        height: int,
        *,
        is_light: bool,
        accent_nick: Optional[str],
        accent_rgba: Gdk.RGBA,
        scale: float,
    ) -> Gdk.Texture:
        w = float(width)
        h = float(height)
        px_w = max(1, int(math.ceil(w * scale)))
        px_h = max(1, int(math.ceil(h * scale)))

        presets = _LIGHT_ACCENT_PRESETS if is_light else _DARK_ACCENT_PRESETS
        base_hex, mix_ratio, overlay_alpha = presets.get(accent_nick, presets[None])
        base_color = _mix_srgb(accent_rgba, mix_ratio, hex_rgba(base_hex))
        accent_overlay = _with_alpha(accent_rgba, overlay_alpha)
        accent_transparent = _with_alpha(accent_rgba, 0.0)

        full_rect = rect(0.0, 0.0, w, h)
        center = Graphene.Point()
        center.init(w * 0.5, h * 0.42)

        snap = Gtk.Snapshot.new()
        snap.scale(px_w / w, px_h / h)

        # 1. Base solid tabletop color
        snap.append_color(base_color, full_rect)

        # 2. Tiled leather texture (256x256 logical px, repeated)
        leather = _get_leather_texture(is_light)
        if leather is not None:
            tile_rect = rect(0.0, 0.0, _LEATHER_TILE_SIZE, _LEATHER_TILE_SIZE)
            snap.push_repeat(full_rect, tile_rect)
            snap.append_texture(leather, tile_rect)
            snap.pop()

        # 3. Accent radial gradient + vignette radial gradient
        if is_light:
            edge_stops = [
                stop(0.48, accent_transparent),
                stop(1.0, accent_overlay),
            ]
            snap.append_radial_gradient(
                full_rect,
                center,
                w * 0.80,
                h * 0.72,
                0.0,
                1.0,
                edge_stops,
            )
            snap.append_radial_gradient(
                full_rect,
                center,
                w * 0.80,
                h * 0.72,
                0.0,
                1.0,
                list(_LIGHT_VIGNETTE_STOPS),
            )
        else:
            glow_stops = [
                stop(0.0, accent_overlay),
                stop(0.72, accent_transparent),
            ]
            snap.append_radial_gradient(
                full_rect,
                center,
                w * 0.76,
                h * 0.68,
                0.0,
                1.0,
                glow_stops,
            )
            snap.append_radial_gradient(
                full_rect,
                center,
                w * 0.80,
                h * 0.72,
                0.0,
                1.0,
                list(_DARK_VIGNETTE_STOPS),
            )

        return get_card_texture_cache().render_snapshot(self, snap, px_w, px_h)

    def _schedule_resize_rebake(self):
        self._cancel_resize_timer()
        self._resize_timer_id = GLib.timeout_add(
            _RESIZE_REBAKE_DELAY_MS,
            self._on_resize_rebake,
        )

    def _on_resize_rebake(self) -> bool:
        self._resize_timer_id = None
        if not self._enabled or not self.get_mapped():
            return False
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return False
        scale = CardTextureCache.widget_scale(self)
        is_light, accent_nick, rgba_sig, scale, accent_rgba = self._build_style_key(scale)
        style_key = (is_light, accent_nick, rgba_sig, scale)
        if self._texture_style_key == style_key and self._texture_size == (width, height):
            return False
        self._texture = self._bake_texture(
            width,
            height,
            is_light=is_light,
            accent_nick=accent_nick,
            accent_rgba=accent_rgba,
            scale=scale,
        )
        self._texture_style_key = style_key
        self._texture_size = (width, height)
        self.queue_draw()
        return False

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if not self._enabled:
            return
        width = self.get_width()
        height = self.get_height()
        if width <= 0 or height <= 0:
            return

        scale = CardTextureCache.widget_scale(self)
        is_light, accent_nick, rgba_sig, scale, accent_rgba = self._build_style_key(scale)
        style_key = (is_light, accent_nick, rgba_sig, scale)

        if self._texture is None or self._texture_style_key != style_key:
            self._cancel_resize_timer()
            self._texture = self._bake_texture(
                width,
                height,
                is_light=is_light,
                accent_nick=accent_nick,
                accent_rgba=accent_rgba,
                scale=scale,
            )
            self._texture_style_key = style_key
            self._texture_size = (width, height)
        elif self._texture_size != (width, height):
            self._schedule_resize_rebake()

        if self._texture is not None:
            snapshot.append_texture(self._texture, rect(0.0, 0.0, float(width), float(height)))
