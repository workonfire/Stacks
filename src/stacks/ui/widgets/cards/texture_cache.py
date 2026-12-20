from collections import OrderedDict
from dataclasses import dataclass
import math
from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Pango', '1.0')

from gi.repository import Adw, Gdk, Gsk, Gtk, Pango
from stackslib.game import Card
from .back_painter import paint_card_back
from .backgrounds import paint_card_background
from .face_painter import paint_card_face
from .specs import (
    CARD_ICON_NAMES,
    CARD_SIZE_SPECS,
    DARK_BORDER,
    LIGHT_BORDER,
    MINI_DARK_BORDER,
    SHADOW_PROFILES,
    CardSizeSpec,
    card_color_css_class,
    card_icon_name,
    card_text,
    rect,
    rounded_rect,
)

__all__ = [
    "CARD_ICON_NAMES",
    "CardSizeSpec",
    "CARD_SIZE_SPECS",
    "CachedCardTexture",
    "CardTextureCache",
    "card_color_css_class",
    "card_icon_name",
    "card_text",
    "get_card_texture_cache",
]


@dataclass(frozen=True, slots=True)
class CachedCardTexture:
    texture: Gdk.Texture
    pad_left: float
    pad_top: float
    logical_width: float
    logical_height: float
    scale: float


class CardTextureCache:
    """Offscreen GSK texture cache that pre-renders card appearances once per unique key."""

    def __init__(self, max_entries: int = 512):
        self._max_entries = max_entries
        self._cache: OrderedDict[tuple, CachedCardTexture] = OrderedDict()
        self._renderer: Optional[Gsk.CairoRenderer] = None
        self._renderer_display: Optional[Gdk.Display] = None
        self._style_manager = Adw.StyleManager.get_default()
        self._is_light = not bool(self._style_manager.get_dark())
        self._style_manager.connect("notify::dark", self._on_dark_changed)

        self._settings = Gtk.Settings.get_default()
        self._font_sig = self._read_font_sig()
        self._state_token = (self._is_light, self._font_sig)
        if self._settings is not None:
            self._settings.connect("notify::gtk-font-name", self._on_font_settings_changed)
            self._settings.connect("notify::gtk-xft-dpi", self._on_font_settings_changed)

    @property
    def state_token(self) -> tuple[bool, tuple[str, int]]:
        return self._state_token

    @property
    def font_sig(self) -> tuple[str, int]:
        return self._font_sig

    def render_snapshot(
        self,
        widget: Gtk.Widget,
        snapshot: Gtk.Snapshot,
        px_w: int,
        px_h: int,
    ) -> Gdk.Texture:
        node = snapshot.to_node()
        display = widget.get_display() or Gdk.Display.get_default()
        renderer = self._ensure_renderer(display)
        viewport = rect(0.0, 0.0, float(px_w), float(px_h))
        return renderer.render_texture(node, viewport)

    def _on_dark_changed(self, _manager, _param) -> None:
        self._is_light = not bool(self._style_manager.get_dark())
        self._state_token = (self._is_light, self._font_sig)

    def _read_font_sig(self) -> tuple[str, int]:
        if self._settings is None:
            return ("", -1)
        font_name = self._settings.get_property("gtk-font-name") or ""
        xft_dpi = int(self._settings.get_property("gtk-xft-dpi") or -1)
        return (str(font_name), xft_dpi)

    def _on_font_settings_changed(self, _settings, _param) -> None:
        new_sig = self._read_font_sig()
        if new_sig != self._font_sig:
            self._font_sig = new_sig
            self._state_token = (self._is_light, self._font_sig)

    def clear(self) -> None:
        self._cache.clear()

    def _ensure_renderer(self, display: Optional[Gdk.Display]) -> Gsk.CairoRenderer:
        if self._renderer is not None and self._renderer_display is display:
            return self._renderer
        if self._renderer is not None:
            self._renderer.unrealize()
            self._renderer = None
        renderer = Gsk.CairoRenderer.new()
        if display is not None and hasattr(renderer, "realize_for_display"):
            renderer.realize_for_display(display)
        else:
            renderer.realize(None)
        self._renderer = renderer
        self._renderer_display = display
        return renderer

    @staticmethod
    def widget_scale(widget: Gtk.Widget) -> float:
        native = widget.get_native()
        if native is not None:
            surface = native.get_surface()
            if surface is not None and hasattr(surface, "get_scale"):
                scale = float(surface.get_scale())
                if scale > 0.0:
                    return round(scale, 4)
        return float(max(1, widget.get_scale_factor()))

    @staticmethod
    def _widget_scale(widget: Gtk.Widget) -> float:
        return CardTextureCache.widget_scale(widget)

    def _build_face_key(
        self,
        card: Card,
        *,
        size_tier: str,
        shadow_profile: str,
        colorblind_mode: bool,
        is_light: bool,
        scale: float,
        show_face: bool,
    ) -> tuple:
        return (
            card.card_type if show_face else None,
            card.color,
            size_tier,
            shadow_profile,
            colorblind_mode,
            is_light,
            scale,
            show_face,
            self._font_sig,
        )

    def has_texture(
        self,
        card: Card,
        *,
        size_tier: str = "normal",
        shadow_profile: str = "hand",
        colorblind_mode: bool = False,
        show_face: bool = True,
        scale: float = 1.0,
    ) -> bool:
        key = self._build_face_key(
            card,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            is_light=self._is_light,
            scale=scale,
            show_face=show_face,
        )
        return key in self._cache

    def get_texture(
        self,
        widget: Gtk.Widget,
        card: Optional[Card],
        *,
        size_tier: str = "normal",
        shadow_profile: str = "hand",
        colorblind_mode: bool = False,
        show_face: bool = True,
        face_down: bool = False,
        scale: Optional[float] = None,
    ) -> CachedCardTexture:
        is_light = self._is_light
        resolved_scale = self.widget_scale(widget) if scale is None else scale

        if face_down:
            key = (
                "card-back",
                size_tier,
                shadow_profile,
                colorblind_mode,
                is_light,
                resolved_scale,
            )
            cached = self._cache.get(key)
            if cached is not None:
                self._cache.move_to_end(key)
                return cached
            rendered = self._render_card_texture(
                widget=widget,
                pango_ctx=None,
                card=None,
                color_cls="card-back",
                size_tier=size_tier,
                shadow_profile=shadow_profile,
                colorblind_mode=colorblind_mode,
                is_light=is_light,
                scale=resolved_scale,
                show_face=False,
                face_down=True,
            )
            self._store(key, rendered)
            return rendered

        assert card is not None
        key = self._build_face_key(
            card,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            is_light=is_light,
            scale=resolved_scale,
            show_face=show_face,
        )
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached

        pango_ctx = widget.get_pango_context()
        color_cls = card_color_css_class(card)
        rendered = self._render_card_texture(
            widget=widget,
            pango_ctx=pango_ctx,
            card=card,
            color_cls=color_cls,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            is_light=is_light,
            scale=resolved_scale,
            show_face=show_face,
            face_down=False,
        )
        self._store(key, rendered)
        return rendered

    def _store(self, key: tuple, rendered: CachedCardTexture) -> None:
        self._cache[key] = rendered
        while len(self._cache) > self._max_entries:
            self._cache.popitem(last=False)

    def _render_card_texture(
        self,
        *,
        widget: Gtk.Widget,
        pango_ctx: Optional[Pango.Context],
        card: Optional[Card],
        color_cls: str,
        size_tier: str,
        shadow_profile: str,
        colorblind_mode: bool,
        is_light: bool,
        scale: float,
        show_face: bool,
        face_down: bool = False,
    ) -> CachedCardTexture:
        spec = CARD_SIZE_SPECS[size_tier]
        shadows = SHADOW_PROFILES[shadow_profile]

        pad_l_px = int(math.ceil(shadows.pad_left * scale))
        pad_t_px = int(math.ceil(shadows.pad_top * scale))
        pad_r_px = int(math.ceil(shadows.pad_right * scale))
        pad_b_px = int(math.ceil(shadows.pad_bottom * scale))

        pad_l = pad_l_px / scale
        pad_t = pad_t_px / scale
        px_w = max(1, pad_l_px + int(math.ceil(float(spec.width) * scale)) + pad_r_px)
        px_h = max(1, pad_t_px + int(math.ceil(float(spec.height) * scale)) + pad_b_px)
        logical_w = px_w / scale
        logical_h = px_h / scale

        snapshot = Gtk.Snapshot.new()
        snapshot.scale(scale, scale)

        card_rect = rect(pad_l, pad_t, float(spec.width), float(spec.height))
        outer_rounded_rect = rounded_rect(card_rect, spec.border_radius)

        outset_shadows = shadows.light_outset if is_light else shadows.dark_outset
        for shadow in outset_shadows:
            snapshot.append_outset_shadow(
                outer_rounded_rect,
                shadow.color,
                shadow.dx,
                shadow.dy,
                shadow.spread,
                shadow.blur,
            )

        snapshot.push_rounded_clip(outer_rounded_rect)
        if face_down:
            paint_card_back(snapshot, card_rect, colorblind_mode)
        else:
            paint_card_background(snapshot, card_rect, color_cls, colorblind_mode)

        border_width = spec.border_width
        inner_border_rect = rect(
            pad_l + border_width,
            pad_t + border_width,
            max(1.0, float(spec.width) - 2.0 * border_width),
            max(1.0, float(spec.height) - 2.0 * border_width),
        )
        inner_radius = max(0.0, spec.border_radius - border_width)
        inner_rounded_rect = rounded_rect(inner_border_rect, inner_radius)
        inset_shadows = shadows.light_inset if is_light else shadows.dark_inset
        for shadow in inset_shadows:
            snapshot.append_inset_shadow(
                inner_rounded_rect,
                shadow.color,
                shadow.dx,
                shadow.dy,
                shadow.spread,
                shadow.blur,
            )
        snapshot.pop()

        if is_light:
            border_color = LIGHT_BORDER
        elif size_tier == "mini":
            border_color = MINI_DARK_BORDER
        else:
            border_color = DARK_BORDER
        snapshot.append_border(
            outer_rounded_rect,
            [border_width] * 4,
            [border_color] * 4,
        )

        if show_face and not face_down and card is not None and pango_ctx is not None:
            paint_card_face(
                snapshot=snapshot,
                widget=widget,
                pango_ctx=pango_ctx,
                card=card,
                color_cls=color_cls,
                spec=spec,
                pad_l=pad_l,
                pad_t=pad_t,
                colorblind_mode=colorblind_mode,
                scale=scale,
            )

        texture = self.render_snapshot(widget, snapshot, px_w, px_h)
        return CachedCardTexture(
            texture=texture,
            pad_left=pad_l,
            pad_top=pad_t,
            logical_width=logical_w,
            logical_height=logical_h,
            scale=scale,
        )


_DEFAULT_CACHE: Optional[CardTextureCache] = None


def get_card_texture_cache() -> CardTextureCache:
    global _DEFAULT_CACHE
    if _DEFAULT_CACHE is None:
        _DEFAULT_CACHE = CardTextureCache()
    return _DEFAULT_CACHE
