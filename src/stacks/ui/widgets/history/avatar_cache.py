from collections import OrderedDict
import math
from typing import Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")

from gi.repository import Adw, Gdk, Gtk, Pango
from ..cards.face_painter import draw_layout, draw_symbolic_icon, make_pango_layout
from ..cards.specs import WHITE, append_linear, hex_rgba, rect, rounded_rect, stop
from ..cards.texture_cache import CardTextureCache, get_card_texture_cache

__all__ = [
    "AvatarTextureCache",
    "FixedAvatarPicture",
    "get_avatar_texture_cache",
]

# Libadwaita Adw.Avatar palette (color1 .. color14): (top_color, bottom_color, fg_color)
_ADW_AVATAR_PALETTE: tuple[tuple[Gdk.RGBA, Gdk.RGBA, Gdk.RGBA], ...] = (
    (hex_rgba("#83b6ec"), hex_rgba("#337fdc"), hex_rgba("#cfe1f5")),
    (hex_rgba("#7ad9f1"), hex_rgba("#0f9ac8"), hex_rgba("#caeaf2")),
    (hex_rgba("#8de6b1"), hex_rgba("#29ae74"), hex_rgba("#cef8d8")),
    (hex_rgba("#b5e98a"), hex_rgba("#6ab85b"), hex_rgba("#e6f9d7")),
    (hex_rgba("#f8e359"), hex_rgba("#d29d09"), hex_rgba("#f9f4e1")),
    (hex_rgba("#ffcb62"), hex_rgba("#d68400"), hex_rgba("#ffead1")),
    (hex_rgba("#ffa95a"), hex_rgba("#ed5b00"), hex_rgba("#ffe5c5")),
    (hex_rgba("#f78773"), hex_rgba("#e62d42"), hex_rgba("#f8d2ce")),
    (hex_rgba("#e973ab"), hex_rgba("#e33b6a"), hex_rgba("#fac7de")),
    (hex_rgba("#cb78d4"), hex_rgba("#9945b5"), hex_rgba("#e7c2e8")),
    (hex_rgba("#9e91e8"), hex_rgba("#7a59ca"), hex_rgba("#d5d2f5")),
    (hex_rgba("#e3cf9c"), hex_rgba("#b08952"), hex_rgba("#f2eade")),
    (hex_rgba("#be916d"), hex_rgba("#785336"), hex_rgba("#e5d6ca")),
    (hex_rgba("#c0bfbc"), hex_rgba("#6e6d71"), hex_rgba("#d8d7d3")),
)


def _g_str_hash(text: str) -> int:
    """Match GLib's g_str_hash() so avatar colors align with Adw.Avatar."""
    hash_value = 5381
    for byte in text.encode("utf-8"):
        signed_byte = byte - 256 if byte >= 128 else byte
        hash_value = ((hash_value << 5) + hash_value + signed_byte) & 0xFFFFFFFF
    return hash_value


def _extract_initials(text: str) -> str:
    parts = text.strip().split()
    if not parts:
        return ""
    if len(parts) == 1:
        return parts[0][0].upper()
    return (parts[0][0] + parts[-1][0]).upper()


class AvatarTextureCache:
    """Offscreen texture cache for circular Adw.Avatar-style player badges."""

    def __init__(self, max_entries: int = 128):
        self._max_entries = max_entries
        self._cache: OrderedDict[tuple, Gdk.Texture] = OrderedDict()
        self._style_manager = Adw.StyleManager.get_default()
        self._high_contrast = bool(self._style_manager.get_high_contrast())
        self._style_manager.connect("notify::high-contrast", self._on_high_contrast_changed)

    def _on_high_contrast_changed(self, _manager, _param) -> None:
        self._high_contrast = bool(self._style_manager.get_high_contrast())

    @property
    def state_token(self) -> tuple[bool, tuple[str, int]]:
        return (self._high_contrast, get_card_texture_cache().font_sig)

    def clear(self) -> None:
        self._cache.clear()

    def get_texture(
        self,
        widget: Gtk.Widget,
        player_name: str,
        *,
        is_computer: bool = False,
        size: int = 26,
        scale: Optional[float] = None,
    ) -> Gdk.Texture:
        card_cache = get_card_texture_cache()
        resolved_scale = CardTextureCache.widget_scale(widget) if scale is None else scale
        color_idx = _g_str_hash(player_name) % len(_ADW_AVATAR_PALETTE)
        initials = "" if is_computer else _extract_initials(player_name)
        key = (
            color_idx,
            is_computer,
            initials,
            size,
            resolved_scale,
            self._high_contrast,
            card_cache.font_sig if initials else None,
        )
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached

        rendered = self._render_avatar_texture(
            widget=widget,
            color_idx=color_idx,
            is_computer=is_computer,
            initials=initials,
            size=size,
            scale=resolved_scale,
        )
        self._cache[key] = rendered
        while len(self._cache) > self._max_entries:
            self._cache.popitem(last=False)
        return rendered

    def _render_avatar_texture(
        self,
        *,
        widget: Gtk.Widget,
        color_idx: int,
        is_computer: bool,
        initials: str,
        size: int,
        scale: float,
    ) -> Gdk.Texture:
        px_size = max(1, int(math.ceil(float(size) * scale)))
        top_color, bottom_color, palette_fg = _ADW_AVATAR_PALETTE[color_idx]
        fg_color = WHITE if self._high_contrast else palette_fg

        snapshot = Gtk.Snapshot.new()
        snapshot.scale(scale, scale)

        bounds = rect(0.0, 0.0, float(size), float(size))
        circle_rounded_rect = rounded_rect(bounds, float(size) * 0.5)

        snapshot.push_rounded_clip(circle_rounded_rect)
        append_linear(
            snapshot,
            bounds,
            180.0,
            [stop(0.0, top_color), stop(1.0, bottom_color)],
        )

        if is_computer or not initials:
            icon_name = "computer-symbolic" if is_computer else "avatar-default-symbolic"
            display = widget.get_display() or Gdk.Display.get_default()
            icon_theme = Gtk.IconTheme.get_for_display(display) if display is not None else None
            icon_size = max(12, size // 2)
            icon_scale = max(1, int(math.ceil(scale)))
            offset = (float(size) - float(icon_size)) * 0.5
            draw_symbolic_icon(
                snapshot,
                icon_theme,
                icon_name,
                icon_size,
                icon_scale,
                offset,
                offset,
                fg_color,
            )
        else:
            pango_ctx = widget.get_pango_context()
            font_px = max(8.0, float(size) * 0.42)
            layout = make_pango_layout(
                pango_ctx,
                initials,
                font_px,
                Pango.Weight.BOLD,
                max_width_px=float(size),
                center=True,
            )
            _lw, lh = layout.get_pixel_size()
            draw_layout(
                snapshot,
                layout,
                0.0,
                (float(size) - float(lh)) * 0.5,
                fg_color,
            )

        snapshot.pop()
        return get_card_texture_cache().render_snapshot(widget, snapshot, px_size, px_size)


class FixedAvatarPicture(Gtk.Picture):
    """Pure-C snapshot circular avatar widget backed by AvatarTextureCache."""

    def __init__(self, size: int = 26):
        super().__init__()
        self._size = size
        self._player_name: Optional[str] = None
        self._is_computer = False
        self._bound_key: Optional[tuple] = None

        self.set_can_shrink(True)
        self.set_content_fit(Gtk.ContentFit.FILL)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_focusable(False)
        self.set_can_target(False)

    def do_measure(self, _orientation: Gtk.Orientation, _for_size: int):
        return (self._size, self._size, -1, -1)

    def set_avatar(
        self,
        player_name: str,
        *,
        is_computer: bool = False,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ) -> None:
        self._player_name = player_name
        self._is_computer = is_computer
        cache = get_avatar_texture_cache()
        target_widget = ref_widget if ref_widget is not None else self
        resolved_scale = CardTextureCache.widget_scale(target_widget) if scale is None else scale
        bind_key = (
            player_name,
            is_computer,
            cache.state_token,
            resolved_scale,
        )
        if bind_key == self._bound_key:
            return
        texture = cache.get_texture(
            target_widget,
            player_name,
            is_computer=is_computer,
            size=self._size,
            scale=resolved_scale,
        )
        self._bound_key = bind_key
        self.set_paintable(texture)

    def refresh_texture(
        self,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ) -> None:
        if self._player_name is None:
            return
        self.set_avatar(
            self._player_name,
            is_computer=self._is_computer,
            ref_widget=ref_widget,
            scale=scale,
        )

    def clear_avatar(self) -> None:
        self._player_name = None
        if self._bound_key is not None:
            self._bound_key = None
            self.set_paintable(None)


_DEFAULT_AVATAR_CACHE: Optional[AvatarTextureCache] = None


def get_avatar_texture_cache() -> AvatarTextureCache:
    global _DEFAULT_AVATAR_CACHE
    if _DEFAULT_AVATAR_CACHE is None:
        _DEFAULT_AVATAR_CACHE = AvatarTextureCache()
    return _DEFAULT_AVATAR_CACHE
