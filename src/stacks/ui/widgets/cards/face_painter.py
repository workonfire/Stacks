import math
from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Pango', '1.0')

from gi.repository import Gdk, Gsk, Gtk, Pango
from stackslib.game import Card
from ....game.cards import format_color, format_color_symbol
from .specs import (
    DARK_TEXT,
    WHITE,
    CardSizeSpec,
    card_icon_name,
    card_text,
    gsk_shadow,
    point,
    rect,
    rgba,
    rounded_rect,
)


def make_pango_layout(
    pango_ctx: Pango.Context,
    text: str,
    font_size_px: float,
    weight: Pango.Weight,
    *,
    max_width_px: Optional[float] = None,
    center: bool = False,
    ellipsize: bool = False,
    wrap: bool = False,
) -> Pango.Layout:
    layout = Pango.Layout.new(pango_ctx)
    font_desc = pango_ctx.get_font_description()
    font = font_desc.copy() if font_desc is not None else Pango.FontDescription()
    font.set_absolute_size(font_size_px * Pango.SCALE)
    font.set_weight(weight)
    layout.set_font_description(font)
    if max_width_px is not None:
        layout.set_width(max(1, int(round(max_width_px * Pango.SCALE))))
    if center:
        layout.set_alignment(Pango.Alignment.CENTER)
    if ellipsize:
        layout.set_ellipsize(Pango.EllipsizeMode.END)
    elif wrap:
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
    layout.set_text(text, -1)
    return layout


def draw_layout(
    snapshot: Gtk.Snapshot,
    layout: Pango.Layout,
    x: float,
    y: float,
    color: Gdk.RGBA,
    shadow: Optional[Gsk.Shadow] = None,
) -> None:
    snapshot.save()
    snapshot.translate(point(x, y))
    if shadow is not None:
        snapshot.push_shadow([shadow])
    snapshot.append_layout(layout, color)
    if shadow is not None:
        snapshot.pop()
    snapshot.restore()


def draw_symbolic_icon(
    snapshot: Gtk.Snapshot,
    icon_theme: Optional[Gtk.IconTheme],
    icon_name: str,
    size: int,
    icon_scale: int,
    x: float,
    y: float,
    color: Gdk.RGBA,
    shadow: Optional[Gsk.Shadow] = None,
) -> None:
    if icon_theme is None or size <= 0:
        return
    paintable = icon_theme.lookup_icon(
        icon_name,
        None,
        size,
        max(1, icon_scale),
        Gtk.TextDirection.LTR,
        Gtk.IconLookupFlags.NONE,
    )
    snapshot.save()
    snapshot.translate(point(x, y))
    if shadow is not None:
        snapshot.push_shadow([shadow])
    paintable.snapshot_symbolic(snapshot, float(size), float(size), [color])
    if shadow is not None:
        snapshot.pop()
    snapshot.restore()


def paint_card_face(
    *,
    snapshot: Gtk.Snapshot,
    widget: Gtk.Widget,
    pango_ctx: Pango.Context,
    card: Card,
    color_cls: str,
    spec: CardSizeSpec,
    pad_l: float,
    pad_t: float,
    colorblind_mode: bool,
    scale: float,
) -> None:
    is_colorblind_yellow = colorblind_mode and color_cls == "card-yellow"
    foreground_color = DARK_TEXT if is_colorblind_yellow else WHITE
    show_colorblind_markers = colorblind_mode and card.color is not None

    inset = spec.border_width + spec.padding
    inner_x = pad_l + inset
    inner_y = pad_t + inset
    inner_w = max(1.0, float(spec.width) - 2.0 * inset)
    inner_h = max(1.0, float(spec.height) - 2.0 * inset)

    display = widget.get_display() or Gdk.Display.get_default()
    icon_theme = Gtk.IconTheme.get_for_display(display) if display is not None else None
    icon_scale = max(1, int(math.ceil(scale)))

    icon_name = card_icon_name(card)
    text = None if icon_name is not None else card_text(card)

    # --- Center face ---
    avail_h = inner_h - (
        float(spec.cb_margin_bottom) if (show_colorblind_markers and spec.show_corners) else 0.0
    )
    if icon_name is not None:
        face_shadow = (
            None
            if is_colorblind_yellow
            else gsk_shadow(0.0, 2.0, 4.0, rgba(0, 0, 0, 0.34))
        )
        ix = inner_x + (inner_w - spec.face_icon_size) * 0.5
        iy = inner_y + (avail_h - spec.face_icon_size) * 0.5
        draw_symbolic_icon(
            snapshot,
            icon_theme,
            icon_name,
            spec.face_icon_size,
            icon_scale,
            ix,
            iy,
            foreground_color,
            face_shadow,
        )
    else:
        assert text is not None
        if spec.show_corners:
            is_short = len(text) <= 2
            font_px = spec.font_label if is_short else spec.font_label_text
            weight = Pango.Weight.HEAVY if is_short else Pango.Weight.ULTRABOLD
            face_shadow = (
                None
                if is_colorblind_yellow
                else (
                    gsk_shadow(0.0, 2.0, 4.0, rgba(0, 0, 0, 0.34))
                    if is_short
                    else gsk_shadow(0.0, 1.0, 3.0, rgba(0, 0, 0, 0.34))
                )
            )
        else:
            is_small = len(text) >= 2
            font_px = spec.font_label_text if is_small else spec.font_label
            weight = Pango.Weight.HEAVY
            face_shadow = (
                None
                if is_colorblind_yellow
                else gsk_shadow(0.0, 1.0, 2.0, rgba(0, 0, 0, 0.35))
            )

        layout = make_pango_layout(
            pango_ctx,
            text,
            font_px,
            weight,
            max_width_px=inner_w,
            center=True,
            wrap=spec.show_corners,
        )
        _lw, lh = layout.get_pixel_size()
        draw_layout(
            snapshot,
            layout,
            inner_x,
            inner_y + (avail_h - float(lh)) * 0.5,
            foreground_color,
            face_shadow,
        )

    # --- Mini card colorblind symbol ---
    if not spec.show_corners:
        if show_colorblind_markers and card.color is not None:
            symbol = format_color_symbol(card.color)
            if symbol:
                symbol_layout = make_pango_layout(
                    pango_ctx,
                    symbol,
                    spec.font_cb_symbol,
                    Pango.Weight.HEAVY,
                )
                sw, _sh = symbol_layout.get_pixel_size()
                symbol_shadow = (
                    None
                    if is_colorblind_yellow
                    else gsk_shadow(0.0, 1.0, 1.0, rgba(0, 0, 0, 0.35))
                )
                draw_layout(
                    snapshot,
                    symbol_layout,
                    inner_x + inner_w - float(sw) - 2.0,
                    inner_y + 1.0,
                    foreground_color,
                    symbol_shadow,
                )
        return

    # --- Top-left corner ---
    corner_shadow = (
        None
        if is_colorblind_yellow
        else gsk_shadow(0.0, 1.0, 2.0, rgba(0, 0, 0, 0.36))
    )
    if icon_name is not None:
        draw_symbolic_icon(
            snapshot,
            icon_theme,
            icon_name,
            spec.corner_icon_size,
            icon_scale,
            inner_x + 2.0,
            inner_y + 1.0,
            foreground_color,
            corner_shadow,
        )
    else:
        assert text is not None
        corner_layout = make_pango_layout(
            pango_ctx,
            text,
            spec.font_corner,
            Pango.Weight.ULTRABOLD,
        )
        draw_layout(
            snapshot,
            corner_layout,
            inner_x + 2.0,
            inner_y + 1.0,
            foreground_color,
            corner_shadow,
        )

    # --- Colorblind markers OR rotated bottom-right corner ---
    if show_colorblind_markers:
        assert card.color is not None
        symbol = format_color_symbol(card.color)
        if symbol:
            symbol_layout = make_pango_layout(
                pango_ctx,
                symbol,
                spec.font_cb_symbol,
                Pango.Weight.ULTRABOLD,
            )
            sw, _sh = symbol_layout.get_pixel_size()
            symbol_shadow = (
                None
                if is_colorblind_yellow
                else gsk_shadow(0.0, 1.0, 2.0, rgba(0, 0, 0, 0.34))
            )
            symbol_color = foreground_color if is_colorblind_yellow else rgba(255, 255, 255, 0.96)
            draw_layout(
                snapshot,
                symbol_layout,
                inner_x + inner_w - float(sw) - 2.0,
                inner_y,
                symbol_color,
                symbol_shadow,
            )

        color_name = format_color(card.color).upper()
        pill_text_w = max(1.0, inner_w - 2.0 * spec.cb_label_pad_x)
        color_label_layout = make_pango_layout(
            pango_ctx,
            color_name,
            spec.font_cb_label,
            Pango.Weight.ULTRABOLD,
            max_width_px=pill_text_w,
            center=True,
            ellipsize=True,
        )
        _cw, ch = color_label_layout.get_pixel_size()
        pill_h = float(ch) + 2.0 * spec.cb_label_pad_y
        pill_y = inner_y + inner_h - pill_h
        pill_rect = rect(inner_x, pill_y, inner_w, pill_h)
        pill_rounded_rect = rounded_rect(pill_rect, spec.cb_label_radius)
        pill_background = (
            rgba(255, 255, 255, 0.58) if is_colorblind_yellow else rgba(0, 0, 0, 0.34)
        )
        snapshot.push_rounded_clip(pill_rounded_rect)
        snapshot.append_color(pill_background, pill_rect)
        snapshot.pop()
        draw_layout(
            snapshot,
            color_label_layout,
            inner_x + spec.cb_label_pad_x,
            pill_y + spec.cb_label_pad_y,
            foreground_color,
            None,
        )
        return

    # Rotated bottom-right corner
    if icon_name is not None:
        corner_size = float(spec.corner_icon_size)
        cx = inner_x + inner_w - 2.0 - corner_size * 0.5
        cy = inner_y + inner_h - 1.0 - corner_size * 0.5
        snapshot.save()
        snapshot.translate(point(cx, cy))
        snapshot.rotate(180.0)
        draw_symbolic_icon(
            snapshot,
            icon_theme,
            icon_name,
            spec.corner_icon_size,
            icon_scale,
            -corner_size * 0.5,
            -corner_size * 0.5,
            foreground_color,
            corner_shadow,
        )
        snapshot.restore()
    else:
        assert text is not None
        corner_layout = make_pango_layout(
            pango_ctx,
            text,
            spec.font_corner,
            Pango.Weight.ULTRABOLD,
        )
        cw, ch = corner_layout.get_pixel_size()
        cx = inner_x + inner_w - 2.0 - float(cw) * 0.5
        cy = inner_y + inner_h - 1.0 - float(ch) * 0.5
        snapshot.save()
        snapshot.translate(point(cx, cy))
        snapshot.rotate(180.0)
        draw_layout(
            snapshot,
            corner_layout,
            -float(cw) * 0.5,
            -float(ch) * 0.5,
            foreground_color,
            corner_shadow,
        )
        snapshot.restore()
