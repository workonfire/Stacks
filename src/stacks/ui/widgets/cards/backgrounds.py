import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Graphene, Gtk
from .specs import (
    TRANSPARENT,
    append_linear,
    append_radial_circle,
    append_repeating_stripe,
    hex_rgba,
    point,
    rgba,
    stop,
)


def _paint_wildcard_bg(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    colorblind_mode: bool,
) -> None:
    snapshot.append_color(hex_rgba("#20242c"), bounds)
    if colorblind_mode:
        red, blue, green, yellow = (
            hex_rgba("#cc5200"),
            hex_rgba("#0072b2"),
            hex_rgba("#008763"),
            hex_rgba("#e69f00"),
        )
    else:
        red, blue, green, yellow = (
            hex_rgba("#e74c3c"),
            hex_rgba("#3498db"),
            hex_rgba("#2ecc71"),
            hex_rgba("#f39c12"),
        )
    divider = rgba(255, 255, 255, 0.42)
    conic_stops = [
        stop(0.0, red),
        stop(89.2 / 360.0, red),
        stop(89.2 / 360.0, divider),
        stop(90.8 / 360.0, divider),
        stop(90.8 / 360.0, blue),
        stop(179.2 / 360.0, blue),
        stop(179.2 / 360.0, divider),
        stop(180.8 / 360.0, divider),
        stop(180.8 / 360.0, green),
        stop(269.2 / 360.0, green),
        stop(269.2 / 360.0, divider),
        stop(270.8 / 360.0, divider),
        stop(270.8 / 360.0, yellow),
        stop(359.2 / 360.0, yellow),
        stop(359.2 / 360.0, divider),
        stop(1.0, divider),
    ]
    center = point(
        bounds.get_x() + bounds.get_width() * 0.5,
        bounds.get_y() + bounds.get_height() * 0.5,
    )
    snapshot.append_conic_gradient(bounds, center, 25.0, conic_stops)
    append_linear(
        snapshot,
        bounds,
        180.0,
        [stop(0.0, rgba(255, 255, 255, 0.16)), stop(0.42, rgba(255, 255, 255, 0.0))],
    )
    append_radial_circle(
        snapshot,
        bounds,
        0.5,
        0.5,
        [stop(0.0, rgba(0, 0, 0, 0.26)), stop(0.44, rgba(0, 0, 0, 0.0))],
    )
    append_radial_circle(
        snapshot,
        bounds,
        0.5,
        0.5,
        [stop(0.0, rgba(255, 255, 255, 0.28)), stop(0.56, rgba(255, 255, 255, 0.0))],
    )


def _paint_gray_bg(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    colorblind_mode: bool,
) -> None:
    snapshot.append_color(hex_rgba("#20242c"), bounds)
    if colorblind_mode:
        red = rgba(204, 82, 0, 0.92)
        blue = rgba(0, 114, 178, 0.92)
        green = rgba(0, 135, 99, 0.92)
        yellow = rgba(230, 159, 0, 0.92)
    else:
        red = rgba(231, 76, 60, 0.90)
        blue = rgba(52, 152, 219, 0.90)
        green = rgba(46, 204, 113, 0.90)
        yellow = rgba(243, 156, 18, 0.90)
    append_linear(
        snapshot,
        bounds,
        155.0,
        [stop(0.0, hex_rgba("#343942")), stop(1.0, hex_rgba("#171a20"))],
    )
    append_linear(
        snapshot,
        bounds,
        180.0,
        [stop(0.0, rgba(255, 255, 255, 0.14)), stop(0.42, rgba(255, 255, 255, 0.0))],
    )
    append_linear(
        snapshot,
        bounds,
        -26.0,
        [
            stop(0.0, TRANSPARENT),
            stop(0.26, TRANSPARENT),
            stop(0.26, red),
            stop(0.38, red),
            stop(0.38, blue),
            stop(0.50, blue),
            stop(0.50, green),
            stop(0.62, green),
            stop(0.62, yellow),
            stop(0.74, yellow),
            stop(0.74, TRANSPARENT),
            stop(1.0, TRANSPARENT),
        ],
    )
    append_radial_circle(
        snapshot,
        bounds,
        0.5,
        0.5,
        [stop(0.0, rgba(255, 255, 255, 0.26)), stop(0.58, rgba(255, 255, 255, 0.0))],
    )


def _paint_diagonal_band(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    band_edge,
    band_fill,
) -> None:
    append_linear(
        snapshot,
        bounds,
        -26.0,
        [
            stop(0.0, TRANSPARENT),
            stop(0.31, TRANSPARENT),
            stop(0.31, band_edge),
            stop(0.325, band_edge),
            stop(0.325, band_fill),
            stop(0.675, band_fill),
            stop(0.675, band_edge),
            stop(0.69, band_edge),
            stop(0.69, TRANSPARENT),
            stop(1.0, TRANSPARENT),
        ],
    )


def _paint_colorblind_bg(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    color_cls: str,
) -> None:
    if color_cls == "card-yellow":
        snapshot.append_color(hex_rgba("#e69f00"), bounds)
        append_linear(
            snapshot,
            bounds,
            155.0,
            [stop(0.0, hex_rgba("#f5b525")), stop(1.0, hex_rgba("#cc8a00"))],
        )
        stripe_color = rgba(0, 0, 0, 0.06)
        append_repeating_stripe(snapshot, bounds, -45.0, 1.5, 12.0, stripe_color)
        append_repeating_stripe(snapshot, bounds, 45.0, 1.5, 12.0, stripe_color)
        _paint_diagonal_band(snapshot, bounds, rgba(0, 0, 0, 0.18), rgba(0, 0, 0, 0.08))
        append_radial_circle(
            snapshot,
            bounds,
            0.5,
            0.47,
            [stop(0.0, rgba(255, 255, 255, 0.30)), stop(0.58, rgba(255, 255, 255, 0.0))],
        )
        return

    colorblind_palettes = {
        "card-blue": (
            hex_rgba("#0072b2"),
            hex_rgba("#1b8bd4"),
            hex_rgba("#005a94"),
            rgba(255, 255, 255, 0.26),
            -45.0,
            rgba(255, 255, 255, 0.08),
        ),
        "card-red": (
            hex_rgba("#cc5200"),
            hex_rgba("#e56510"),
            hex_rgba("#a63e00"),
            rgba(255, 255, 255, 0.26),
            45.0,
            rgba(255, 255, 255, 0.09),
        ),
        "card-green": (
            hex_rgba("#008763"),
            hex_rgba("#00a67c"),
            hex_rgba("#00694d"),
            rgba(255, 255, 255, 0.24),
            0.0,
            rgba(255, 255, 255, 0.08),
        ),
    }
    base_color, gradient_start, gradient_end, glow_color, stripe_angle, stripe_color = (
        colorblind_palettes.get(color_cls, colorblind_palettes["card-blue"])
    )
    snapshot.append_color(base_color, bounds)
    append_linear(snapshot, bounds, 155.0, [stop(0.0, gradient_start), stop(1.0, gradient_end)])
    append_repeating_stripe(snapshot, bounds, stripe_angle, 2.0, 10.0, stripe_color)
    _paint_diagonal_band(snapshot, bounds, rgba(255, 255, 255, 0.30), rgba(255, 255, 255, 0.14))
    append_radial_circle(
        snapshot,
        bounds,
        0.5,
        0.47,
        [stop(0.0, glow_color), stop(0.60, rgba(255, 255, 255, 0.0))],
    )


def paint_card_background(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    color_cls: str,
    colorblind_mode: bool,
) -> None:
    if color_cls == "card-wildcard":
        _paint_wildcard_bg(snapshot, bounds, colorblind_mode)
        return
    if color_cls == "card-gray":
        _paint_gray_bg(snapshot, bounds, colorblind_mode)
        return
    if colorblind_mode:
        _paint_colorblind_bg(snapshot, bounds, color_cls)
        return

    standard_palettes = {
        "card-blue": (
            hex_rgba("#2176d2"),
            hex_rgba("#3b9eff"),
            hex_rgba("#1565c0"),
            rgba(255, 255, 255, 0.28),
            rgba(255, 255, 255, 0.34),
            rgba(255, 255, 255, 0.16),
            rgba(255, 255, 255, 0.18),
        ),
        "card-red": (
            hex_rgba("#d62828"),
            hex_rgba("#ff5f52"),
            hex_rgba("#c82333"),
            rgba(255, 255, 255, 0.28),
            rgba(255, 255, 255, 0.34),
            rgba(255, 255, 255, 0.16),
            rgba(255, 255, 255, 0.18),
        ),
        "card-green": (
            hex_rgba("#1ea85a"),
            hex_rgba("#35d47a"),
            hex_rgba("#148f4b"),
            rgba(255, 255, 255, 0.26),
            rgba(255, 255, 255, 0.34),
            rgba(255, 255, 255, 0.16),
            rgba(255, 255, 255, 0.18),
        ),
        "card-yellow": (
            hex_rgba("#ebb014"),
            hex_rgba("#ffd43b"),
            hex_rgba("#e08e00"),
            rgba(255, 255, 255, 0.30),
            rgba(255, 255, 255, 0.38),
            rgba(255, 255, 255, 0.18),
            rgba(255, 255, 255, 0.22),
        ),
    }
    base_color, gradient_start, gradient_end, glow_color, band_edge, band_fill, top_sheen = (
        standard_palettes.get(color_cls, standard_palettes["card-blue"])
    )
    snapshot.append_color(base_color, bounds)
    append_linear(snapshot, bounds, 155.0, [stop(0.0, gradient_start), stop(1.0, gradient_end)])
    append_linear(
        snapshot,
        bounds,
        180.0,
        [stop(0.0, top_sheen), stop(0.45, rgba(255, 255, 255, 0.0))],
    )
    _paint_diagonal_band(snapshot, bounds, band_edge, band_fill)
    append_radial_circle(
        snapshot,
        bounds,
        0.5,
        0.5,
        [stop(0.0, glow_color), stop(0.62, rgba(255, 255, 255, 0.0))],
    )
