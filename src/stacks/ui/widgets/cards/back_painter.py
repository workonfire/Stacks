import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Graphene, Gtk
from .specs import (
    TRANSPARENT,
    WHITE,
    append_linear,
    hex_rgba,
    point,
    rect,
    rgba,
    rounded_rect,
    stop,
)


def paint_card_back(
    snapshot: Gtk.Snapshot,
    bounds: Graphene.Rect,
    colorblind_mode: bool,
) -> None:
    """Renders the face-down card back design using GSK primitives."""
    x0 = bounds.get_x()
    y0 = bounds.get_y()
    w = bounds.get_width()
    h = bounds.get_height()
    scale_x = w / 100.0
    scale_y = h / 140.0
    uniform_scale = min(scale_x, scale_y)

    # 1. Deep midnight-navy base gradient
    snapshot.append_color(hex_rgba("#172133"), bounds)
    append_linear(
        snapshot,
        bounds,
        155.0,
        [stop(0.0, hex_rgba("#24344d")), stop(1.0, hex_rgba("#111826"))],
    )

    # 2. Signature -26deg tonal diagonal band with crisp specular hairlines
    ribbon_edge = rgba(255, 255, 255, 0.16)
    ribbon_fill = rgba(255, 255, 255, 0.055)
    append_linear(
        snapshot,
        bounds,
        -26.0,
        [
            stop(0.0, TRANSPARENT),
            stop(0.31, TRANSPARENT),
            stop(0.31, ribbon_edge),
            stop(0.324, ribbon_edge),
            stop(0.324, ribbon_fill),
            stop(0.676, ribbon_fill),
            stop(0.676, ribbon_edge),
            stop(0.69, ribbon_edge),
            stop(0.69, TRANSPARENT),
            stop(1.0, TRANSPARENT),
        ],
    )

    # 3. Inner hairline frame and corner diamonds (skipped on tiny mini cards)
    if w >= 48.0:
        frame_inset_x = 9.0 * scale_x
        frame_inset_y = 9.0 * scale_y
        frame_rect = rect(
            x0 + frame_inset_x,
            y0 + frame_inset_y,
            max(1.0, w - 2.0 * frame_inset_x),
            max(1.0, h - 2.0 * frame_inset_y),
        )
        frame_rounded_rect = rounded_rect(frame_rect, max(2.0, 6.0 * uniform_scale))
        frame_border_width = max(0.75, 1.0 * uniform_scale)
        frame_color = rgba(255, 255, 255, 0.18)
        snapshot.append_border(
            frame_rounded_rect,
            [frame_border_width] * 4,
            [frame_color] * 4,
        )

        pip_half = max(1.3, 2.0 * uniform_scale)
        pip_rect = rect(-pip_half, -pip_half, pip_half * 2.0, pip_half * 2.0)
        pip_color = rgba(255, 255, 255, 0.42)
        for px, py in (
            (x0 + 16.0 * scale_x, y0 + 16.0 * scale_y),
            (x0 + w - 16.0 * scale_x, y0 + 16.0 * scale_y),
            (x0 + 16.0 * scale_x, y0 + h - 16.0 * scale_y),
            (x0 + w - 16.0 * scale_x, y0 + h - 16.0 * scale_y),
        ):
            snapshot.save()
            snapshot.translate(point(px, py))
            snapshot.rotate(45.0)
            snapshot.append_color(pip_color, pip_rect)
            snapshot.restore()

    # 4. Soft center radial glow + dark frosted medallion
    cx = x0 + w * 0.5
    cy = y0 + h * 0.5
    glow_radius = 34.0 * uniform_scale
    snapshot.append_radial_gradient(
        bounds,
        point(cx, cy),
        glow_radius,
        glow_radius,
        0.0,
        1.0,
        [stop(0.0, hex_rgba("#62a0ea", 0.30)), stop(1.0, hex_rgba("#62a0ea", 0.0))],
    )

    medallion_radius = 24.5 * uniform_scale
    medallion_rect = rect(
        cx - medallion_radius,
        cy - medallion_radius,
        medallion_radius * 2.0,
        medallion_radius * 2.0,
    )
    medallion_rounded_rect = rounded_rect(medallion_rect, medallion_radius)
    snapshot.push_rounded_clip(medallion_rounded_rect)
    snapshot.append_color(rgba(10, 16, 26, 0.56), medallion_rect)
    snapshot.pop()

    medallion_border_width = max(0.9, 1.3 * uniform_scale)
    medallion_border_color = rgba(255, 255, 255, 0.34)
    snapshot.append_border(
        medallion_rounded_rect,
        [medallion_border_width] * 4,
        [medallion_border_color] * 4,
    )

    if w >= 48.0:
        inner_radius = 21.5 * uniform_scale
        inner_medallion_rect = rect(
            cx - inner_radius,
            cy - inner_radius,
            inner_radius * 2.0,
            inner_radius * 2.0,
        )
        inner_medallion_rounded_rect = rounded_rect(inner_medallion_rect, inner_radius)
        inner_border_width = max(0.6, 0.8 * uniform_scale)
        inner_border_color = rgba(255, 255, 255, 0.12)
        snapshot.append_border(
            inner_medallion_rounded_rect,
            [inner_border_width] * 4,
            [inner_border_color] * 4,
        )

    # 5. Center 3-card Stacks fan (blue, red, green — Okabe-Ito in colorblind mode)
    if colorblind_mode:
        fan_palettes = (
            (hex_rgba("#1b8bd4"), hex_rgba("#005a94")),
            (hex_rgba("#e56510"), hex_rgba("#a63e00")),
            (hex_rgba("#00a67c"), hex_rgba("#00694d")),
        )
    else:
        fan_palettes = (
            (hex_rgba("#62a0ea"), hex_rgba("#1c71d8")),
            (hex_rgba("#f66151"), hex_rgba("#c01c28")),
            (hex_rgba("#57e389"), hex_rgba("#26a269")),
        )

    fan_scale = 0.86 * uniform_scale
    mini_w = 21.0 * fan_scale
    mini_h = 30.0 * fan_scale
    mini_radius = 3.6 * fan_scale
    mini_border_width = 1.9 * fan_scale
    face_w = max(1.0, mini_w - 2.0 * mini_border_width)
    face_h = max(1.0, mini_h - 2.0 * mini_border_width)
    face_radius = max(1.0, mini_radius - mini_border_width * 0.6)

    mini_cards = (
        (-7.0 * fan_scale, 2.0 * fan_scale, -16.0, fan_palettes[0]),
        (0.0, -2.0 * fan_scale, 0.0, fan_palettes[1]),
        (7.0 * fan_scale, 2.0 * fan_scale, 16.0, fan_palettes[2]),
    )
    for index, (tx, ty, angle_deg, (gradient_top, gradient_bottom)) in enumerate(mini_cards):
        snapshot.save()
        snapshot.translate(point(cx + tx, cy + ty))
        if angle_deg != 0.0:
            snapshot.rotate(angle_deg)

        if index > 0:
            shadow_rect = rect(
                -mini_w * 0.5 - 1.5 * fan_scale,
                -mini_h * 0.5 + 1.0 * fan_scale,
                mini_w + 1.0 * fan_scale,
                mini_h + 1.0 * fan_scale,
            )
            shadow_rounded_rect = rounded_rect(shadow_rect, mini_radius + 0.4 * fan_scale)
            snapshot.push_rounded_clip(shadow_rounded_rect)
            snapshot.append_color(rgba(0, 0, 0, 0.24), shadow_rect)
            snapshot.pop()

        card_box = rect(-mini_w * 0.5, -mini_h * 0.5, mini_w, mini_h)
        card_rounded_rect = rounded_rect(card_box, mini_radius)
        snapshot.push_rounded_clip(card_rounded_rect)
        snapshot.append_color(WHITE, card_box)
        snapshot.pop()

        face_box = rect(-face_w * 0.5, -face_h * 0.5, face_w, face_h)
        face_rounded_rect = rounded_rect(face_box, face_radius)
        snapshot.push_rounded_clip(face_rounded_rect)
        append_linear(
            snapshot,
            face_box,
            155.0,
            [stop(0.0, gradient_top), stop(1.0, gradient_bottom)],
        )
        append_linear(
            snapshot,
            face_box,
            -26.0,
            [
                stop(0.0, TRANSPARENT),
                stop(0.32, TRANSPARENT),
                stop(0.32, rgba(255, 255, 255, 0.24)),
                stop(0.68, rgba(255, 255, 255, 0.24)),
                stop(0.68, TRANSPARENT),
                stop(1.0, TRANSPARENT),
            ],
        )
        snapshot.pop()
        snapshot.restore()

    # 6. Top glossy sheen
    append_linear(
        snapshot,
        bounds,
        180.0,
        [stop(0.0, rgba(255, 255, 255, 0.14)), stop(0.45, rgba(255, 255, 255, 0.0))],
    )
