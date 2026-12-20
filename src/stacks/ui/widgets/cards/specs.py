from dataclasses import dataclass
import math
from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Gdk, Graphene, Gsk, Gtk
from stackslib.enums import CardType
from stackslib.game import Card
from ....game.cards import CARD_LABELS

CARD_ICON_NAMES = {
    CardType.CARD_REVERSE: "arrows-bidirectional-symbolic",
    CardType.CARD_SKIP: "forbidden-symbolic",
    CardType.CARD_WILDCARD: "starred-symbolic",
}


def card_color_css_class(card: Card) -> str:
    if card.color is not None:
        return f"card-{card.color.name.lower()}"
    if card.card_type in (CardType.CARD_WILDCARD, None):
        return "card-wildcard"
    return "card-gray"


def card_icon_name(card: Card) -> Optional[str]:
    if card.card_type is None:
        return "starred-symbolic"
    return CARD_ICON_NAMES.get(card.card_type)


def card_text(card: Card) -> str:
    assert card.card_type is not None
    return CARD_LABELS.get(card.card_type, card.card_type.name.replace('CARD_', ''))


def rgba(r: int, g: int, b: int, a: float = 1.0) -> Gdk.RGBA:
    return Gdk.RGBA(r / 255.0, g / 255.0, b / 255.0, a)


def hex_rgba(hex_str: str, a: float = 1.0) -> Gdk.RGBA:
    cleaned = hex_str.lstrip("#")
    return rgba(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16), a)


def stop(offset: float, color: Gdk.RGBA) -> Gsk.ColorStop:
    color_stop = Gsk.ColorStop()
    color_stop.offset = offset
    color_stop.color = color
    return color_stop


def gsk_shadow(dx: float, dy: float, radius: float, color: Gdk.RGBA) -> Gsk.Shadow:
    shadow = Gsk.Shadow()
    shadow.dx = dx
    shadow.dy = dy
    shadow.radius = radius
    shadow.color = color
    return shadow


@dataclass(frozen=True, slots=True)
class CardSizeSpec:
    width: int
    height: int
    border_width: float
    border_radius: float
    padding: float
    face_icon_size: int
    corner_icon_size: int
    cb_margin_bottom: int
    font_label: float
    font_label_text: float
    font_corner: float
    font_cb_symbol: float
    font_cb_label: float
    cb_label_pad_x: float
    cb_label_pad_y: float
    cb_label_radius: float
    show_corners: bool


CARD_SIZE_SPECS: dict[str, CardSizeSpec] = {
    "normal": CardSizeSpec(
        width=100,
        height=140,
        border_width=3.0,
        border_radius=12.0,
        padding=5.0,
        face_icon_size=40,
        corner_icon_size=12,
        cb_margin_bottom=10,
        font_label=31.0,
        font_label_text=14.0,
        font_corner=11.0,
        font_cb_symbol=13.0,
        font_cb_label=9.0,
        cb_label_pad_x=4.0,
        cb_label_pad_y=2.0,
        cb_label_radius=5.0,
        show_corners=True,
    ),
    "medium": CardSizeSpec(
        width=80,
        height=116,
        border_width=2.5,
        border_radius=11.0,
        padding=4.0,
        face_icon_size=34,
        corner_icon_size=11,
        cb_margin_bottom=9,
        font_label=27.0,
        font_label_text=13.0,
        font_corner=10.0,
        font_cb_symbol=11.5,
        font_cb_label=8.5,
        cb_label_pad_x=3.5,
        cb_label_pad_y=1.5,
        cb_label_radius=5.0,
        show_corners=True,
    ),
    "compact": CardSizeSpec(
        width=66,
        height=96,
        border_width=2.5,
        border_radius=10.0,
        padding=4.0,
        face_icon_size=30,
        corner_icon_size=10,
        cb_margin_bottom=8,
        font_label=24.0,
        font_label_text=12.0,
        font_corner=9.5,
        font_cb_symbol=10.5,
        font_cb_label=8.0,
        cb_label_pad_x=3.0,
        cb_label_pad_y=1.0,
        cb_label_radius=5.0,
        show_corners=True,
    ),
    "preview": CardSizeSpec(
        width=73,
        height=101,
        border_width=2.5,
        border_radius=9.0,
        padding=4.0,
        face_icon_size=26,
        corner_icon_size=10,
        cb_margin_bottom=10,
        font_label=22.0,
        font_label_text=11.0,
        font_corner=9.5,
        font_cb_symbol=10.0,
        font_cb_label=7.5,
        cb_label_pad_x=3.0,
        cb_label_pad_y=1.0,
        cb_label_radius=5.0,
        show_corners=True,
    ),
    "mini": CardSizeSpec(
        width=30,
        height=44,
        border_width=2.0,
        border_radius=6.0,
        padding=1.0,
        face_icon_size=16,
        corner_icon_size=0,
        cb_margin_bottom=0,
        font_label=14.0,
        font_label_text=11.0,
        font_corner=0.0,
        font_cb_symbol=7.5,
        font_cb_label=0.0,
        cb_label_pad_x=0.0,
        cb_label_pad_y=0.0,
        cb_label_radius=0.0,
        show_corners=False,
    ),
    "mini_sm": CardSizeSpec(
        width=24,
        height=34,
        border_width=2.0,
        border_radius=5.0,
        padding=1.0,
        face_icon_size=13,
        corner_icon_size=0,
        cb_margin_bottom=0,
        font_label=12.0,
        font_label_text=9.5,
        font_corner=0.0,
        font_cb_symbol=6.5,
        font_cb_label=0.0,
        cb_label_pad_x=0.0,
        cb_label_pad_y=0.0,
        cb_label_radius=0.0,
        show_corners=False,
    ),
}


@dataclass(frozen=True, slots=True)
class ShadowSpec:
    dx: float
    dy: float
    spread: float
    blur: float
    color: Gdk.RGBA


@dataclass(frozen=True, slots=True)
class ShadowProfile:
    pad_left: float
    pad_top: float
    pad_right: float
    pad_bottom: float
    dark_outset: tuple[ShadowSpec, ...]
    dark_inset: tuple[ShadowSpec, ...]
    light_outset: tuple[ShadowSpec, ...]
    light_inset: tuple[ShadowSpec, ...]


SHADOW_PROFILES: dict[str, ShadowProfile] = {
    "hand": ShadowProfile(
        pad_left=12.0,
        pad_top=10.0,
        pad_right=12.0,
        pad_bottom=16.0,
        dark_outset=(ShadowSpec(0.0, 3.0, 0.0, 9.0, rgba(0, 0, 0, 0.36)),),
        dark_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.24)),),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.24)),
            ShadowSpec(0.0, 3.0, 0.0, 8.0, rgba(20, 24, 34, 0.16)),
        ),
        light_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.28)),),
    ),
    "table": ShadowProfile(
        pad_left=36.0,
        pad_top=20.0,
        pad_right=36.0,
        pad_bottom=52.0,
        dark_outset=(
            ShadowSpec(0.0, 16.0, 0.0, 32.0, rgba(0, 0, 0, 0.56)),
            ShadowSpec(0.0, 6.0, 0.0, 14.0, rgba(0, 0, 0, 0.42)),
            ShadowSpec(0.0, 2.0, 0.0, 5.0, rgba(0, 0, 0, 0.32)),
        ),
        dark_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.26)),),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.24)),
            ShadowSpec(0.0, 14.0, 0.0, 28.0, rgba(18, 30, 28, 0.24)),
            ShadowSpec(0.0, 5.0, 0.0, 12.0, rgba(18, 30, 28, 0.16)),
        ),
        light_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.30)),),
    ),
    "table_underlay": ShadowProfile(
        pad_left=28.0,
        pad_top=16.0,
        pad_right=28.0,
        pad_bottom=40.0,
        dark_outset=(
            ShadowSpec(0.0, 12.0, 0.0, 24.0, rgba(0, 0, 0, 0.44)),
            ShadowSpec(0.0, 4.0, 0.0, 10.0, rgba(0, 0, 0, 0.30)),
        ),
        dark_inset=(),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.18)),
            ShadowSpec(0.0, 10.0, 0.0, 20.0, rgba(18, 30, 28, 0.18)),
            ShadowSpec(0.0, 3.0, 0.0, 8.0, rgba(18, 30, 28, 0.12)),
        ),
        light_inset=(),
    ),
    "flying": ShadowProfile(
        pad_left=28.0,
        pad_top=16.0,
        pad_right=28.0,
        pad_bottom=40.0,
        dark_outset=(ShadowSpec(0.0, 12.0, 0.0, 24.0, rgba(0, 0, 0, 0.38)),),
        dark_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.24)),),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.24)),
            ShadowSpec(0.0, 12.0, 0.0, 24.0, rgba(20, 24, 34, 0.28)),
        ),
        light_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.28)),),
    ),
    "underlay": ShadowProfile(
        pad_left=12.0,
        pad_top=8.0,
        pad_right=12.0,
        pad_bottom=14.0,
        dark_outset=(ShadowSpec(0.0, 3.0, 0.0, 8.0, rgba(0, 0, 0, 0.22)),),
        dark_inset=(),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.18)),
            ShadowSpec(0.0, 3.0, 0.0, 8.0, rgba(20, 24, 34, 0.14)),
        ),
        light_inset=(),
    ),
    "mini": ShadowProfile(
        pad_left=8.0,
        pad_top=6.0,
        pad_right=8.0,
        pad_bottom=10.0,
        dark_outset=(ShadowSpec(0.0, 2.0, 0.0, 5.0, rgba(0, 0, 0, 0.30)),),
        dark_inset=(),
        light_outset=(
            ShadowSpec(0.0, 0.0, 1.0, 0.0, rgba(20, 24, 34, 0.22)),
            ShadowSpec(0.0, 2.0, 0.0, 4.0, rgba(20, 24, 34, 0.14)),
        ),
        light_inset=(),
    ),
    "mini_flat": ShadowProfile(
        pad_left=0.0,
        pad_top=0.0,
        pad_right=0.0,
        pad_bottom=0.0,
        dark_outset=(),
        dark_inset=(),
        light_outset=(),
        light_inset=(),
    ),
    "preview_flat": ShadowProfile(
        pad_left=0.0,
        pad_top=0.0,
        pad_right=0.0,
        pad_bottom=0.0,
        dark_outset=(),
        dark_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.24)),),
        light_outset=(),
        light_inset=(ShadowSpec(0.0, 1.0, 0.0, 0.0, rgba(255, 255, 255, 0.28)),),
    ),
}

TRANSPARENT = rgba(0, 0, 0, 0.0)
WHITE = rgba(255, 255, 255, 1.0)
DARK_TEXT = hex_rgba("#1a1a1a")
DARK_BORDER = rgba(255, 255, 255, 0.94)
MINI_DARK_BORDER = rgba(255, 255, 255, 0.92)
LIGHT_BORDER = hex_rgba("#f3f5f9")


def rect(x: float, y: float, w: float, h: float) -> Graphene.Rect:
    r = Graphene.Rect()
    r.init(x, y, w, h)
    return r


def point(x: float, y: float) -> Graphene.Point:
    p = Graphene.Point()
    p.init(x, y)
    return p


def rounded_rect(bounds: Graphene.Rect, radius: float) -> Gsk.RoundedRect:
    rounded = Gsk.RoundedRect()
    rounded.init_from_rect(bounds, radius)
    return rounded


def linear_points(bounds: Graphene.Rect, angle_deg: float) -> tuple[Graphene.Point, Graphene.Point]:
    rad = math.radians(angle_deg)
    dx = math.sin(rad)
    dy = -math.cos(rad)
    w = bounds.get_width()
    h = bounds.get_height()
    cx = bounds.get_x() + w * 0.5
    cy = bounds.get_y() + h * 0.5
    half_len = (abs(w * dx) + abs(h * dy)) * 0.5
    return (
        point(cx - dx * half_len, cy - dy * half_len),
        point(cx + dx * half_len, cy + dy * half_len),
    )


def append_linear(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    angle_deg: float,
    stops: list[Gsk.ColorStop],
) -> None:
    start, end = linear_points(bounds, angle_deg)
    snapshot.append_linear_gradient(bounds, start, end, stops)


def append_repeating_stripe(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    angle_deg: float,
    stripe_px: float,
    period_px: float,
    color: Gdk.RGBA,
) -> None:
    rad = math.radians(angle_deg)
    dx = math.sin(rad)
    dy = -math.cos(rad)
    cx = bounds.get_x() + bounds.get_width() * 0.5
    cy = bounds.get_y() + bounds.get_height() * 0.5
    start = point(cx, cy)
    end = point(cx + dx * period_px, cy + dy * period_px)
    ratio = stripe_px / period_px
    stops = [
        stop(0.0, color),
        stop(ratio, color),
        stop(ratio, TRANSPARENT),
        stop(1.0, TRANSPARENT),
    ]
    snapshot.append_repeating_linear_gradient(bounds, start, end, stops)


def append_radial_circle(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    cx_frac: float,
    cy_frac: float,
    stops: list[Gsk.ColorStop],
) -> None:
    x0 = bounds.get_x()
    y0 = bounds.get_y()
    w = bounds.get_width()
    h = bounds.get_height()
    cx = x0 + w * cx_frac
    cy = y0 + h * cy_frac
    radius = math.hypot(max(cx - x0, x0 + w - cx), max(cy - y0, y0 + h - cy))
    snapshot.append_radial_gradient(
        bounds,
        point(cx, cy),
        radius,
        radius,
        0.0,
        1.0,
        stops,
    )
