from collections import OrderedDict
from dataclasses import dataclass
import math
from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')
gi.require_version('Pango', '1.0')

from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.cards import CARD_LABELS, format_color, format_color_symbol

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

CARD_ICON_NAMES = {
    CardType.CARD_REVERSE: "arrows-bidirectional-symbolic",
    CardType.CARD_SKIP: "cross-symbolic",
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


def _rgba(r: int, g: int, b: int, a: float = 1.0) -> Gdk.RGBA:
    return Gdk.RGBA(r / 255.0, g / 255.0, b / 255.0, a)


def _hex(hex_str: str, a: float = 1.0) -> Gdk.RGBA:
    s = hex_str.lstrip("#")
    return _rgba(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16), a)


def _stop(offset: float, color: Gdk.RGBA) -> Gsk.ColorStop:
    stop = Gsk.ColorStop()
    stop.offset = offset
    stop.color = color
    return stop


def _gsk_shadow(dx: float, dy: float, radius: float, color: Gdk.RGBA) -> Gsk.Shadow:
    sh = Gsk.Shadow()
    sh.dx = dx
    sh.dy = dy
    sh.radius = radius
    sh.color = color
    return sh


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
class _ShadowSpec:
    dx: float
    dy: float
    spread: float
    blur: float
    color: Gdk.RGBA


@dataclass(frozen=True, slots=True)
class _ShadowProfile:
    pad_left: float
    pad_top: float
    pad_right: float
    pad_bottom: float
    dark_outset: tuple[_ShadowSpec, ...]
    dark_inset: tuple[_ShadowSpec, ...]
    light_outset: tuple[_ShadowSpec, ...]
    light_inset: tuple[_ShadowSpec, ...]


_SHADOW_PROFILES: dict[str, _ShadowProfile] = {
    "hand": _ShadowProfile(
        pad_left=12.0,
        pad_top=10.0,
        pad_right=12.0,
        pad_bottom=16.0,
        dark_outset=(
            _ShadowSpec(0.0, 3.0, 0.0, 9.0, _rgba(0, 0, 0, 0.36)),
        ),
        dark_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.24)),
        ),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.24)),
            _ShadowSpec(0.0, 3.0, 0.0, 8.0, _rgba(20, 24, 34, 0.16)),
        ),
        light_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.28)),
        ),
    ),
    "table": _ShadowProfile(
        pad_left=36.0,
        pad_top=20.0,
        pad_right=36.0,
        pad_bottom=52.0,
        dark_outset=(
            _ShadowSpec(0.0, 16.0, 0.0, 32.0, _rgba(0, 0, 0, 0.56)),
            _ShadowSpec(0.0, 6.0, 0.0, 14.0, _rgba(0, 0, 0, 0.42)),
            _ShadowSpec(0.0, 2.0, 0.0, 5.0, _rgba(0, 0, 0, 0.32)),
        ),
        dark_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.26)),
        ),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.24)),
            _ShadowSpec(0.0, 14.0, 0.0, 28.0, _rgba(18, 30, 28, 0.24)),
            _ShadowSpec(0.0, 5.0, 0.0, 12.0, _rgba(18, 30, 28, 0.16)),
        ),
        light_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.30)),
        ),
    ),
    "table_underlay": _ShadowProfile(
        pad_left=28.0,
        pad_top=16.0,
        pad_right=28.0,
        pad_bottom=40.0,
        dark_outset=(
            _ShadowSpec(0.0, 12.0, 0.0, 24.0, _rgba(0, 0, 0, 0.44)),
            _ShadowSpec(0.0, 4.0, 0.0, 10.0, _rgba(0, 0, 0, 0.30)),
        ),
        dark_inset=(),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.18)),
            _ShadowSpec(0.0, 10.0, 0.0, 20.0, _rgba(18, 30, 28, 0.18)),
            _ShadowSpec(0.0, 3.0, 0.0, 8.0, _rgba(18, 30, 28, 0.12)),
        ),
        light_inset=(),
    ),
    "flying": _ShadowProfile(
        pad_left=28.0,
        pad_top=16.0,
        pad_right=28.0,
        pad_bottom=40.0,
        dark_outset=(
            _ShadowSpec(0.0, 12.0, 0.0, 24.0, _rgba(0, 0, 0, 0.38)),
        ),
        dark_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.24)),
        ),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.24)),
            _ShadowSpec(0.0, 12.0, 0.0, 24.0, _rgba(20, 24, 34, 0.28)),
        ),
        light_inset=(
            _ShadowSpec(0.0, 1.0, 0.0, 0.0, _rgba(255, 255, 255, 0.28)),
        ),
    ),
    "underlay": _ShadowProfile(
        pad_left=12.0,
        pad_top=8.0,
        pad_right=12.0,
        pad_bottom=14.0,
        dark_outset=(
            _ShadowSpec(0.0, 3.0, 0.0, 8.0, _rgba(0, 0, 0, 0.22)),
        ),
        dark_inset=(),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.18)),
            _ShadowSpec(0.0, 3.0, 0.0, 8.0, _rgba(20, 24, 34, 0.14)),
        ),
        light_inset=(),
    ),
    "mini": _ShadowProfile(
        pad_left=8.0,
        pad_top=6.0,
        pad_right=8.0,
        pad_bottom=10.0,
        dark_outset=(
            _ShadowSpec(0.0, 2.0, 0.0, 5.0, _rgba(0, 0, 0, 0.30)),
        ),
        dark_inset=(),
        light_outset=(
            _ShadowSpec(0.0, 0.0, 1.0, 0.0, _rgba(20, 24, 34, 0.22)),
            _ShadowSpec(0.0, 2.0, 0.0, 4.0, _rgba(20, 24, 34, 0.14)),
        ),
        light_inset=(),
    ),
}

_TRANSPARENT = _rgba(0, 0, 0, 0.0)
_WHITE = _rgba(255, 255, 255, 1.0)
_DARK_TEXT = _hex("#1a1a1a")
_DARK_BORDER = _rgba(255, 255, 255, 0.94)
_MINI_DARK_BORDER = _rgba(255, 255, 255, 0.92)
_LIGHT_BORDER = _hex("#f3f5f9")


@dataclass(frozen=True, slots=True)
class CachedCardTexture:
    texture: Gdk.Texture
    pad_left: float
    pad_top: float
    logical_width: float
    logical_height: float


def _rect(x: float, y: float, w: float, h: float) -> Graphene.Rect:
    r = Graphene.Rect()
    r.init(x, y, w, h)
    return r


def _point(x: float, y: float) -> Graphene.Point:
    p = Graphene.Point()
    p.init(x, y)
    return p


def _rounded_rect(rect: Graphene.Rect, radius: float) -> Gsk.RoundedRect:
    rr = Gsk.RoundedRect()
    rr.init_from_rect(rect, radius)
    return rr


def _linear_points(rect: Graphene.Rect, angle_deg: float) -> tuple[Graphene.Point, Graphene.Point]:
    rad = math.radians(angle_deg)
    dx = math.sin(rad)
    dy = -math.cos(rad)
    w = rect.get_width()
    h = rect.get_height()
    cx = rect.get_x() + w * 0.5
    cy = rect.get_y() + h * 0.5
    half_len = (abs(w * dx) + abs(h * dy)) * 0.5
    return (
        _point(cx - dx * half_len, cy - dy * half_len),
        _point(cx + dx * half_len, cy + dy * half_len),
    )


def _append_linear(
    snapshot: Gtk.Snapshot,
    rect: Graphene.Rect,
    angle_deg: float,
    stops: list[Gsk.ColorStop],
) -> None:
    start, end = _linear_points(rect, angle_deg)
    snapshot.append_linear_gradient(rect, start, end, stops)


def _append_repeating_stripe(
    snapshot: Gtk.Snapshot,
    rect: Graphene.Rect,
    angle_deg: float,
    stripe_px: float,
    period_px: float,
    color: Gdk.RGBA,
) -> None:
    rad = math.radians(angle_deg)
    dx = math.sin(rad)
    dy = -math.cos(rad)
    cx = rect.get_x() + rect.get_width() * 0.5
    cy = rect.get_y() + rect.get_height() * 0.5
    start = _point(cx, cy)
    end = _point(cx + dx * period_px, cy + dy * period_px)
    ratio = stripe_px / period_px
    stops = [
        _stop(0.0, color),
        _stop(ratio, color),
        _stop(ratio, _TRANSPARENT),
        _stop(1.0, _TRANSPARENT),
    ]
    snapshot.append_repeating_linear_gradient(rect, start, end, stops)


def _append_radial_circle(
    snapshot: Gtk.Snapshot,
    rect: Graphene.Rect,
    cx_frac: float,
    cy_frac: float,
    stops: list[Gsk.ColorStop],
) -> None:
    x0 = rect.get_x()
    y0 = rect.get_y()
    w = rect.get_width()
    h = rect.get_height()
    cx = x0 + w * cx_frac
    cy = y0 + h * cy_frac
    radius = math.hypot(max(cx - x0, x0 + w - cx), max(cy - y0, y0 + h - cy))
    snapshot.append_radial_gradient(
        rect,
        _point(cx, cy),
        radius,
        radius,
        0.0,
        1.0,
        stops,
    )


def _paint_card_background(
    snapshot: Gtk.Snapshot,
    rect: Graphene.Rect,
    color_cls: str,
    colorblind_mode: bool,
) -> None:
    if color_cls == "card-wildcard":
        snapshot.append_color(_hex("#20242c"), rect)
        if colorblind_mode:
            c1, c2, c3, c4 = _hex("#cc5200"), _hex("#0072b2"), _hex("#008763"), _hex("#e69f00")
        else:
            c1, c2, c3, c4 = _hex("#e74c3c"), _hex("#3498db"), _hex("#2ecc71"), _hex("#f39c12")
        divider = _rgba(255, 255, 255, 0.42)
        conic_stops = [
            _stop(0.0, c1),
            _stop(89.2 / 360.0, c1),
            _stop(89.2 / 360.0, divider),
            _stop(90.8 / 360.0, divider),
            _stop(90.8 / 360.0, c2),
            _stop(179.2 / 360.0, c2),
            _stop(179.2 / 360.0, divider),
            _stop(180.8 / 360.0, divider),
            _stop(180.8 / 360.0, c3),
            _stop(269.2 / 360.0, c3),
            _stop(269.2 / 360.0, divider),
            _stop(270.8 / 360.0, divider),
            _stop(270.8 / 360.0, c4),
            _stop(359.2 / 360.0, c4),
            _stop(359.2 / 360.0, divider),
            _stop(1.0, divider),
        ]
        center = _point(
            rect.get_x() + rect.get_width() * 0.5,
            rect.get_y() + rect.get_height() * 0.5,
        )
        snapshot.append_conic_gradient(rect, center, 25.0, conic_stops)
        _append_linear(
            snapshot,
            rect,
            180.0,
            [_stop(0.0, _rgba(255, 255, 255, 0.16)), _stop(0.42, _rgba(255, 255, 255, 0.0))],
        )
        _append_radial_circle(
            snapshot,
            rect,
            0.5,
            0.5,
            [_stop(0.0, _rgba(0, 0, 0, 0.26)), _stop(0.44, _rgba(0, 0, 0, 0.0))],
        )
        _append_radial_circle(
            snapshot,
            rect,
            0.5,
            0.5,
            [_stop(0.0, _rgba(255, 255, 255, 0.28)), _stop(0.56, _rgba(255, 255, 255, 0.0))],
        )
        return

    if color_cls == "card-gray":
        snapshot.append_color(_hex("#20242c"), rect)
        if colorblind_mode:
            c1 = _rgba(204, 82, 0, 0.92)
            c2 = _rgba(0, 114, 178, 0.92)
            c3 = _rgba(0, 135, 99, 0.92)
            c4 = _rgba(230, 159, 0, 0.92)
        else:
            c1 = _rgba(231, 76, 60, 0.90)
            c2 = _rgba(52, 152, 219, 0.90)
            c3 = _rgba(46, 204, 113, 0.90)
            c4 = _rgba(243, 156, 18, 0.90)
        _append_linear(
            snapshot,
            rect,
            155.0,
            [_stop(0.0, _hex("#343942")), _stop(1.0, _hex("#171a20"))],
        )
        _append_linear(
            snapshot,
            rect,
            180.0,
            [_stop(0.0, _rgba(255, 255, 255, 0.14)), _stop(0.42, _rgba(255, 255, 255, 0.0))],
        )
        _append_linear(
            snapshot,
            rect,
            -26.0,
            [
                _stop(0.0, _TRANSPARENT),
                _stop(0.26, _TRANSPARENT),
                _stop(0.26, c1),
                _stop(0.38, c1),
                _stop(0.38, c2),
                _stop(0.50, c2),
                _stop(0.50, c3),
                _stop(0.62, c3),
                _stop(0.62, c4),
                _stop(0.74, c4),
                _stop(0.74, _TRANSPARENT),
                _stop(1.0, _TRANSPARENT),
            ],
        )
        _append_radial_circle(
            snapshot,
            rect,
            0.5,
            0.5,
            [_stop(0.0, _rgba(255, 255, 255, 0.26)), _stop(0.58, _rgba(255, 255, 255, 0.0))],
        )
        return

    if colorblind_mode:
        if color_cls == "card-yellow":
            snapshot.append_color(_hex("#e69f00"), rect)
            _append_linear(
                snapshot,
                rect,
                155.0,
                [_stop(0.0, _hex("#f5b525")), _stop(1.0, _hex("#cc8a00"))],
            )
            stripe_color = _rgba(0, 0, 0, 0.06)
            _append_repeating_stripe(snapshot, rect, -45.0, 1.5, 12.0, stripe_color)
            _append_repeating_stripe(snapshot, rect, 45.0, 1.5, 12.0, stripe_color)
            r_edge = _rgba(0, 0, 0, 0.18)
            r_fill = _rgba(0, 0, 0, 0.08)
            _append_linear(
                snapshot,
                rect,
                -26.0,
                [
                    _stop(0.0, _TRANSPARENT),
                    _stop(0.31, _TRANSPARENT),
                    _stop(0.31, r_edge),
                    _stop(0.325, r_edge),
                    _stop(0.325, r_fill),
                    _stop(0.675, r_fill),
                    _stop(0.675, r_edge),
                    _stop(0.69, r_edge),
                    _stop(0.69, _TRANSPARENT),
                    _stop(1.0, _TRANSPARENT),
                ],
            )
            _append_radial_circle(
                snapshot,
                rect,
                0.5,
                0.47,
                [_stop(0.0, _rgba(255, 255, 255, 0.30)), _stop(0.58, _rgba(255, 255, 255, 0.0))],
            )
            return

        cb_specs = {
            "card-blue": (
                _hex("#0072b2"),
                _hex("#1b8bd4"),
                _hex("#005a94"),
                _rgba(255, 255, 255, 0.26),
                -45.0,
                _rgba(255, 255, 255, 0.08),
            ),
            "card-red": (
                _hex("#cc5200"),
                _hex("#e56510"),
                _hex("#a63e00"),
                _rgba(255, 255, 255, 0.26),
                45.0,
                _rgba(255, 255, 255, 0.09),
            ),
            "card-green": (
                _hex("#008763"),
                _hex("#00a67c"),
                _hex("#00694d"),
                _rgba(255, 255, 255, 0.24),
                0.0,
                _rgba(255, 255, 255, 0.08),
            ),
        }
        base_c, grad_start, grad_end, glow_c, pat_angle, pat_c = cb_specs.get(
            color_cls, cb_specs["card-blue"]
        )
        snapshot.append_color(base_c, rect)
        _append_linear(
            snapshot,
            rect,
            155.0,
            [_stop(0.0, grad_start), _stop(1.0, grad_end)],
        )
        _append_repeating_stripe(snapshot, rect, pat_angle, 2.0, 10.0, pat_c)
        r_edge = _rgba(255, 255, 255, 0.30)
        r_fill = _rgba(255, 255, 255, 0.14)
        _append_linear(
            snapshot,
            rect,
            -26.0,
            [
                _stop(0.0, _TRANSPARENT),
                _stop(0.31, _TRANSPARENT),
                _stop(0.31, r_edge),
                _stop(0.325, r_edge),
                _stop(0.325, r_fill),
                _stop(0.675, r_fill),
                _stop(0.675, r_edge),
                _stop(0.69, r_edge),
                _stop(0.69, _TRANSPARENT),
                _stop(1.0, _TRANSPARENT),
            ],
        )
        _append_radial_circle(
            snapshot,
            rect,
            0.5,
            0.47,
            [_stop(0.0, glow_c), _stop(0.60, _rgba(255, 255, 255, 0.0))],
        )
        return

    std_specs = {
        "card-blue": (
            _hex("#2176d2"),
            _hex("#3b9eff"),
            _hex("#1565c0"),
            _rgba(255, 255, 255, 0.28),
            _rgba(255, 255, 255, 0.34),
            _rgba(255, 255, 255, 0.16),
            _rgba(255, 255, 255, 0.18),
        ),
        "card-red": (
            _hex("#d62828"),
            _hex("#ff5f52"),
            _hex("#c82333"),
            _rgba(255, 255, 255, 0.28),
            _rgba(255, 255, 255, 0.34),
            _rgba(255, 255, 255, 0.16),
            _rgba(255, 255, 255, 0.18),
        ),
        "card-green": (
            _hex("#1ea85a"),
            _hex("#35d47a"),
            _hex("#148f4b"),
            _rgba(255, 255, 255, 0.26),
            _rgba(255, 255, 255, 0.34),
            _rgba(255, 255, 255, 0.16),
            _rgba(255, 255, 255, 0.18),
        ),
        "card-yellow": (
            _hex("#ebb014"),
            _hex("#ffd43b"),
            _hex("#e08e00"),
            _rgba(255, 255, 255, 0.30),
            _rgba(255, 255, 255, 0.38),
            _rgba(255, 255, 255, 0.18),
            _rgba(255, 255, 255, 0.22),
        ),
    }
    base_c, grad_start, grad_end, glow_c, r_edge, r_fill, top_sheen = std_specs.get(
        color_cls, std_specs["card-blue"]
    )
    snapshot.append_color(base_c, rect)
    _append_linear(
        snapshot,
        rect,
        155.0,
        [_stop(0.0, grad_start), _stop(1.0, grad_end)],
    )
    _append_linear(
        snapshot,
        rect,
        180.0,
        [_stop(0.0, top_sheen), _stop(0.45, _rgba(255, 255, 255, 0.0))],
    )
    _append_linear(
        snapshot,
        rect,
        -26.0,
        [
            _stop(0.0, _TRANSPARENT),
            _stop(0.31, _TRANSPARENT),
            _stop(0.31, r_edge),
            _stop(0.325, r_edge),
            _stop(0.325, r_fill),
            _stop(0.675, r_fill),
            _stop(0.675, r_edge),
            _stop(0.69, r_edge),
            _stop(0.69, _TRANSPARENT),
            _stop(1.0, _TRANSPARENT),
        ],
    )
    _append_radial_circle(
        snapshot,
        rect,
        0.5,
        0.5,
        [_stop(0.0, glow_c), _stop(0.62, _rgba(255, 255, 255, 0.0))],
    )


def _make_pango_layout(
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
    fd = font_desc.copy() if font_desc is not None else Pango.FontDescription()
    fd.set_absolute_size(font_size_px * Pango.SCALE)
    fd.set_weight(weight)
    layout.set_font_description(fd)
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


def _draw_layout(
    snapshot: Gtk.Snapshot,
    layout: Pango.Layout,
    x: float,
    y: float,
    color: Gdk.RGBA,
    shadow: Optional[Gsk.Shadow] = None,
) -> None:
    snapshot.save()
    snapshot.translate(_point(x, y))
    if shadow is not None:
        snapshot.push_shadow([shadow])
    snapshot.append_layout(layout, color)
    if shadow is not None:
        snapshot.pop()
    snapshot.restore()


def _draw_symbolic_icon(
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
    snapshot.translate(_point(x, y))
    if shadow is not None:
        snapshot.push_shadow([shadow])
    paintable.snapshot_symbolic(snapshot, float(size), float(size), [color])
    if shadow is not None:
        snapshot.pop()
    snapshot.restore()


class CardTextureCache:
    """Offscreen GSK texture cache that pre-renders card appearances once per unique key."""

    def __init__(self, max_entries: int = 384):
        self._max_entries = max_entries
        self._cache: OrderedDict[tuple, CachedCardTexture] = OrderedDict()
        self._renderer: Optional[Gsk.CairoRenderer] = None
        self._renderer_display: Optional[Gdk.Display] = None
        self._style_manager = Adw.StyleManager.get_default()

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
    def _widget_scale(widget: Gtk.Widget) -> float:
        native = widget.get_native()
        if native is not None:
            surface = native.get_surface()
            if surface is not None and hasattr(surface, "get_scale"):
                scale = float(surface.get_scale())
                if scale > 0.0:
                    return round(scale, 2)
        return float(max(1, widget.get_scale_factor()))

    def get_texture(
        self,
        widget: Gtk.Widget,
        card: Card,
        *,
        size_tier: str = "normal",
        shadow_profile: str = "hand",
        colorblind_mode: bool = False,
        show_face: bool = True,
    ) -> CachedCardTexture:
        is_light = not bool(self._style_manager.get_dark())
        scale = self._widget_scale(widget)
        pango_ctx = widget.get_pango_context()
        font_desc = pango_ctx.get_font_description()
        font_sig = font_desc.to_string() if font_desc is not None else ""

        color_cls = card_color_css_class(card)
        key = (
            card.card_type if show_face else None,
            card.color,
            color_cls,
            size_tier,
            shadow_profile,
            colorblind_mode,
            is_light,
            scale,
            show_face,
            font_sig,
        )
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached

        rendered = self._render_card_texture(
            widget=widget,
            pango_ctx=pango_ctx,
            card=card,
            color_cls=color_cls,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            is_light=is_light,
            scale=scale,
            show_face=show_face,
        )
        self._cache[key] = rendered
        while len(self._cache) > self._max_entries:
            self._cache.popitem(last=False)
        return rendered

    def _render_card_texture(
        self,
        *,
        widget: Gtk.Widget,
        pango_ctx: Pango.Context,
        card: Card,
        color_cls: str,
        size_tier: str,
        shadow_profile: str,
        colorblind_mode: bool,
        is_light: bool,
        scale: float,
        show_face: bool,
    ) -> CachedCardTexture:
        spec = CARD_SIZE_SPECS[size_tier]
        shadows = _SHADOW_PROFILES[shadow_profile]

        pad_l = shadows.pad_left
        pad_t = shadows.pad_top
        pad_r = shadows.pad_right
        pad_b = shadows.pad_bottom
        logical_w = float(spec.width) + pad_l + pad_r
        logical_h = float(spec.height) + pad_t + pad_b

        px_w = max(1, int(math.ceil(logical_w * scale)))
        px_h = max(1, int(math.ceil(logical_h * scale)))
        sx = px_w / logical_w
        sy = px_h / logical_h

        snapshot = Gtk.Snapshot.new()
        snapshot.scale(sx, sy)

        card_rect = _rect(pad_l, pad_t, float(spec.width), float(spec.height))
        outer_rr = _rounded_rect(card_rect, spec.border_radius)

        outset_list = shadows.light_outset if is_light else shadows.dark_outset
        for sh in outset_list:
            snapshot.append_outset_shadow(
                outer_rr,
                sh.color,
                sh.dx,
                sh.dy,
                sh.spread,
                sh.blur,
            )

        # Paint layered card background clipped to rounded border box.
        snapshot.push_rounded_clip(outer_rr)
        _paint_card_background(snapshot, card_rect, color_cls, colorblind_mode)

        # Inset highlight shadow inside border box.
        bw = spec.border_width
        inner_border_rect = _rect(
            pad_l + bw,
            pad_t + bw,
            max(1.0, float(spec.width) - 2.0 * bw),
            max(1.0, float(spec.height) - 2.0 * bw),
        )
        inner_radius = max(0.0, spec.border_radius - bw)
        inner_rr = _rounded_rect(inner_border_rect, inner_radius)
        inset_list = shadows.light_inset if is_light else shadows.dark_inset
        for sh in inset_list:
            snapshot.append_inset_shadow(
                inner_rr,
                sh.color,
                sh.dx,
                sh.dy,
                sh.spread,
                sh.blur,
            )
        snapshot.pop()

        # Crisp border around the card.
        if is_light:
            border_color = _LIGHT_BORDER
        elif size_tier == "mini":
            border_color = _MINI_DARK_BORDER
        else:
            border_color = _DARK_BORDER
        snapshot.append_border(
            outer_rr,
            [bw, bw, bw, bw],
            [border_color, border_color, border_color, border_color],
        )

        if show_face:
            self._paint_card_face(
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

        node = snapshot.to_node()
        display = widget.get_display() or Gdk.Display.get_default()
        renderer = self._ensure_renderer(display)
        viewport = _rect(0.0, 0.0, float(px_w), float(px_h))
        texture = renderer.render_texture(node, viewport)
        return CachedCardTexture(
            texture=texture,
            pad_left=pad_l,
            pad_top=pad_t,
            logical_width=logical_w,
            logical_height=logical_h,
        )

    def _paint_card_face(
        self,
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
        is_cb_yellow = colorblind_mode and color_cls == "card-yellow"
        fg_color = _DARK_TEXT if is_cb_yellow else _WHITE
        show_cb_markers = colorblind_mode and card.color is not None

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
        avail_h = inner_h - (float(spec.cb_margin_bottom) if (show_cb_markers and spec.show_corners) else 0.0)
        if icon_name is not None:
            face_shadow = (
                None
                if is_cb_yellow
                else _gsk_shadow(0.0, 2.0, 4.0, _rgba(0, 0, 0, 0.34))
            )
            ix = inner_x + (inner_w - spec.face_icon_size) * 0.5
            iy = inner_y + (avail_h - spec.face_icon_size) * 0.5
            _draw_symbolic_icon(
                snapshot,
                icon_theme,
                icon_name,
                spec.face_icon_size,
                icon_scale,
                ix,
                iy,
                fg_color,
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
                    if is_cb_yellow
                    else (
                        _gsk_shadow(0.0, 2.0, 4.0, _rgba(0, 0, 0, 0.34))
                        if is_short
                        else _gsk_shadow(0.0, 1.0, 3.0, _rgba(0, 0, 0, 0.34))
                    )
                )
            else:
                is_small = len(text) >= 2
                font_px = spec.font_label_text if is_small else spec.font_label
                weight = Pango.Weight.HEAVY
                face_shadow = (
                    None
                    if is_cb_yellow
                    else _gsk_shadow(0.0, 1.0, 2.0, _rgba(0, 0, 0, 0.35))
                )

            layout = _make_pango_layout(
                pango_ctx,
                text,
                font_px,
                weight,
                max_width_px=inner_w,
                center=True,
                wrap=spec.show_corners,
            )
            _lw, lh = layout.get_pixel_size()
            _draw_layout(
                snapshot,
                layout,
                inner_x,
                inner_y + (avail_h - float(lh)) * 0.5,
                fg_color,
                face_shadow,
            )

        # --- Mini card colorblind symbol ---
        if not spec.show_corners:
            if show_cb_markers and card.color is not None:
                symbol = format_color_symbol(card.color)
                if symbol:
                    sym_layout = _make_pango_layout(
                        pango_ctx,
                        symbol,
                        spec.font_cb_symbol,
                        Pango.Weight.HEAVY,
                    )
                    sw, _sh = sym_layout.get_pixel_size()
                    sym_shadow = (
                        None
                        if is_cb_yellow
                        else _gsk_shadow(0.0, 1.0, 1.0, _rgba(0, 0, 0, 0.35))
                    )
                    _draw_layout(
                        snapshot,
                        sym_layout,
                        inner_x + inner_w - float(sw) - 2.0,
                        inner_y + 1.0,
                        fg_color,
                        sym_shadow,
                    )
            return

        # --- Top-left corner ---
        corner_shadow = (
            None
            if is_cb_yellow
            else _gsk_shadow(0.0, 1.0, 2.0, _rgba(0, 0, 0, 0.36))
        )
        if icon_name is not None:
            _draw_symbolic_icon(
                snapshot,
                icon_theme,
                icon_name,
                spec.corner_icon_size,
                icon_scale,
                inner_x + 2.0,
                inner_y + 1.0,
                fg_color,
                corner_shadow,
            )
        else:
            assert text is not None
            corner_layout = _make_pango_layout(
                pango_ctx,
                text,
                spec.font_corner,
                Pango.Weight.ULTRABOLD,
            )
            _draw_layout(
                snapshot,
                corner_layout,
                inner_x + 2.0,
                inner_y + 1.0,
                fg_color,
                corner_shadow,
            )

        # --- Colorblind markers OR rotated bottom-right corner ---
        if show_cb_markers:
            assert card.color is not None
            symbol = format_color_symbol(card.color)
            if symbol:
                sym_layout = _make_pango_layout(
                    pango_ctx,
                    symbol,
                    spec.font_cb_symbol,
                    Pango.Weight.ULTRABOLD,
                )
                sw, _sh = sym_layout.get_pixel_size()
                sym_shadow = (
                    None
                    if is_cb_yellow
                    else _gsk_shadow(0.0, 1.0, 2.0, _rgba(0, 0, 0, 0.34))
                )
                sym_color = (
                    fg_color
                    if is_cb_yellow
                    else _rgba(255, 255, 255, 0.96)
                )
                _draw_layout(
                    snapshot,
                    sym_layout,
                    inner_x + inner_w - float(sw) - 2.0,
                    inner_y,
                    sym_color,
                    sym_shadow,
                )

            color_name = format_color(card.color).upper()
            pill_text_w = max(1.0, inner_w - 2.0 * spec.cb_label_pad_x)
            cb_layout = _make_pango_layout(
                pango_ctx,
                color_name,
                spec.font_cb_label,
                Pango.Weight.ULTRABOLD,
                max_width_px=pill_text_w,
                center=True,
                ellipsize=True,
            )
            _cw, ch = cb_layout.get_pixel_size()
            pill_h = float(ch) + 2.0 * spec.cb_label_pad_y
            pill_y = inner_y + inner_h - pill_h
            pill_rect = _rect(inner_x, pill_y, inner_w, pill_h)
            pill_rr = _rounded_rect(pill_rect, spec.cb_label_radius)
            pill_bg = _rgba(255, 255, 255, 0.58) if is_cb_yellow else _rgba(0, 0, 0, 0.34)
            snapshot.push_rounded_clip(pill_rr)
            snapshot.append_color(pill_bg, pill_rect)
            snapshot.pop()
            _draw_layout(
                snapshot,
                cb_layout,
                inner_x + spec.cb_label_pad_x,
                pill_y + spec.cb_label_pad_y,
                fg_color,
                None,
            )
            return

        # Rotated bottom-right corner
        if icon_name is not None:
            cs = float(spec.corner_icon_size)
            cx = inner_x + inner_w - 2.0 - cs * 0.5
            cy = inner_y + inner_h - 1.0 - cs * 0.5
            snapshot.save()
            snapshot.translate(_point(cx, cy))
            snapshot.rotate(180.0)
            _draw_symbolic_icon(
                snapshot,
                icon_theme,
                icon_name,
                spec.corner_icon_size,
                icon_scale,
                -cs * 0.5,
                -cs * 0.5,
                fg_color,
                corner_shadow,
            )
            snapshot.restore()
        else:
            assert text is not None
            corner_layout = _make_pango_layout(
                pango_ctx,
                text,
                spec.font_corner,
                Pango.Weight.ULTRABOLD,
            )
            cw, ch = corner_layout.get_pixel_size()
            cx = inner_x + inner_w - 2.0 - float(cw) * 0.5
            cy = inner_y + inner_h - 1.0 - float(ch) * 0.5
            snapshot.save()
            snapshot.translate(_point(cx, cy))
            snapshot.rotate(180.0)
            _draw_layout(
                snapshot,
                corner_layout,
                -float(cw) * 0.5,
                -float(ch) * 0.5,
                fg_color,
                corner_shadow,
            )
            snapshot.restore()


_DEFAULT_CACHE: Optional[CardTextureCache] = None


def get_card_texture_cache() -> CardTextureCache:
    global _DEFAULT_CACHE
    if _DEFAULT_CACHE is None:
        _DEFAULT_CACHE = CardTextureCache()
    return _DEFAULT_CACHE
