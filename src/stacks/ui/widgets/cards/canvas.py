import math
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Adw, Graphene, Gsk, Gtk
from stackslib.game import Card
from ....game.cards import format_card
from .specs import (
    CARD_ICON_NAMES,
    CARD_SIZE_SPECS,
    card_color_css_class,
    card_icon_name,
    card_text,
)
from .texture_cache import get_card_texture_cache

CARD_WIDTH = 84
CARD_HEIGHT = 124
NORMAL_CARD_OUTER_WIDTH = CARD_WIDTH + 16
NORMAL_CARD_OUTER_HEIGHT = CARD_HEIGHT + 16
MEDIUM_CARD_WIDTH = 80
MEDIUM_CARD_HEIGHT = 116
COMPACT_CARD_WIDTH = 66
COMPACT_CARD_HEIGHT = 96
CARD_FACE_ICON_SIZE = 40
MEDIUM_CARD_FACE_ICON_SIZE = 34
COMPACT_CARD_FACE_ICON_SIZE = 30
CARD_CORNER_ICON_SIZE = 12
MEDIUM_CARD_CORNER_ICON_SIZE = 11
COMPACT_CARD_CORNER_ICON_SIZE = 10

CARD_SIZE_TIERS: dict[str, tuple[int, int, int, int, int, int, Optional[str]]] = {
    "normal": (
        NORMAL_CARD_OUTER_WIDTH,
        NORMAL_CARD_OUTER_HEIGHT,
        NORMAL_CARD_OUTER_WIDTH,
        CARD_FACE_ICON_SIZE,
        CARD_CORNER_ICON_SIZE,
        10,
        None,
    ),
    "medium": (
        MEDIUM_CARD_WIDTH,
        MEDIUM_CARD_HEIGHT,
        MEDIUM_CARD_WIDTH,
        MEDIUM_CARD_FACE_ICON_SIZE,
        MEDIUM_CARD_CORNER_ICON_SIZE,
        9,
        "card-medium",
    ),
    "compact": (
        COMPACT_CARD_WIDTH,
        COMPACT_CARD_HEIGHT,
        COMPACT_CARD_WIDTH,
        COMPACT_CARD_FACE_ICON_SIZE,
        COMPACT_CARD_CORNER_ICON_SIZE,
        8,
        "card-compact",
    ),
}

_HAS_3D_FLIP = hasattr(Gsk.Transform, "perspective") and hasattr(Gsk.Transform, "rotate_3d")
_Y_AXIS = Graphene.Vec3()
_Y_AXIS.init(0.0, 1.0, 0.0)


def _supports_3d_flip(widget: Gtk.Widget) -> bool:
    """Return True if the widget's active GSK renderer supports 3D perspective transforms."""
    if not _HAS_3D_FLIP:
        return False
    native = widget.get_native()
    if native is None:
        return False
    renderer = native.get_renderer()
    if renderer is None:
        return False
    return not isinstance(renderer, Gsk.CairoRenderer)


def _pixel_snap_offset(widget: Gtk.Widget, scale: float) -> tuple[float, float]:
    """Return a sub-pixel logical offset that aligns a 1:1 axis-aligned card to physical pixels."""
    if scale <= 0.0 or scale == float(int(scale)):
        return 0.0, 0.0
    native = widget.get_native()
    if native is None:
        return 0.0, 0.0
    ok, mat = widget.compute_transform(native)
    if not ok:
        return 0.0, 0.0
    is_2d, xx, yx, xy, yy, x0, y0 = mat.to_2d()
    if (
        not is_2d
        or abs(xx - 1.0) > 1e-3
        or abs(yy - 1.0) > 1e-3
        or abs(yx) > 1e-3
        or abs(xy) > 1e-3
    ):
        return 0.0, 0.0
    tx, ty = native.get_surface_transform()
    phys_x = (x0 + tx) * scale
    phys_y = (y0 + ty) * scale
    return (round(phys_x) - phys_x) / scale, (round(phys_y) - phys_y) / scale


def snapshot_card_texture(
    widget: Gtk.Widget,
    snapshot: Gtk.Snapshot,
    card: Optional[Card],
    *,
    size_tier: str,
    shadow_profile: str,
    colorblind_mode: bool,
    show_face: bool = True,
    face_down: bool = False,
    snap_to_pixel: bool = True,
) -> None:
    if not face_down and card is None:
        return
    cached = get_card_texture_cache().get_texture(
        widget,
        card,
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        colorblind_mode=colorblind_mode,
        show_face=show_face,
        face_down=face_down,
    )
    snap_dx, snap_dy = (
        _pixel_snap_offset(widget, cached.scale) if snap_to_pixel else (0.0, 0.0)
    )
    bounds = Graphene.Rect()
    bounds.init(
        -cached.pad_left + snap_dx,
        -cached.pad_top + snap_dy,
        cached.logical_width,
        cached.logical_height,
    )
    snapshot.append_texture(cached.texture, bounds)


def snapshot_card_with_flip(
    widget: Gtk.Widget,
    snapshot: Gtk.Snapshot,
    card: Optional[Card],
    *,
    size_tier: str,
    shadow_profile: str,
    colorblind_mode: bool,
    show_face: bool = True,
    flip_progress: float = 1.0,
) -> None:
    if flip_progress <= 0.001:
        snapshot_card_texture(
            widget,
            snapshot,
            card,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            show_face=show_face,
            face_down=True,
        )
        return
    if flip_progress >= 0.999:
        snapshot_card_texture(
            widget,
            snapshot,
            card,
            size_tier=size_tier,
            shadow_profile=shadow_profile,
            colorblind_mode=colorblind_mode,
            show_face=show_face,
            face_down=False,
        )
        return

    spec = CARD_SIZE_SPECS[size_tier]
    cx = float(spec.width) * 0.5
    cy = float(spec.height) * 0.5
    arc = math.sin(math.pi * flip_progress)
    lift_y = -6.0 * arc
    pop_scale = 1.0 + 0.03 * arc
    show_back = flip_progress < 0.5

    center_pt = Graphene.Point()
    center_pt.init(cx, cy + lift_y)
    neg_pt = Graphene.Point()
    neg_pt.init(-cx, -cy)

    transform = Gsk.Transform().translate(center_pt)
    if _supports_3d_flip(widget):
        angle_deg = flip_progress * 180.0 if show_back else (flip_progress - 1.0) * 180.0
        transform = (
            transform.perspective(650.0)
            .rotate_3d(angle_deg, _Y_AXIS)
            .scale(pop_scale, pop_scale)
        )
    else:
        scale_x = max(0.01, abs(math.cos(math.pi * flip_progress)))
        transform = transform.scale(scale_x * pop_scale, pop_scale)
    transform = transform.translate(neg_pt)

    snapshot.save()
    snapshot.transform(transform)
    snapshot_card_texture(
        widget,
        snapshot,
        card,
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        colorblind_mode=colorblind_mode,
        show_face=show_face,
        face_down=show_back,
        snap_to_pixel=False,
    )
    snapshot.restore()


def create_card_face(card: Card, icon_size: int = 36) -> Gtk.Widget:
    icon_name = card_icon_name(card)
    if icon_name is not None:
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(icon_size)
        icon.set_halign(Gtk.Align.CENTER)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("card-face-icon")
        return icon

    text = card_text(card)
    label = Gtk.Label(label=text)
    label.set_wrap(True)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_halign(Gtk.Align.CENTER)
    label.set_valign(Gtk.Align.CENTER)
    label.add_css_class("card-label" if len(text) <= 2 else "card-label-text")
    return label


class CardCanvas(Gtk.Widget):
    """Single-widget card surface that draws a pre-rendered cached Gdk.Texture."""

    def __init__(
        self,
        card: Optional[Card] = None,
        *,
        size_tier: str = "normal",
        shadow_profile: str = "hand",
        colorblind_mode: bool = False,
        show_face: bool = True,
        face_down: bool = False,
        align: Gtk.Align = Gtk.Align.CENTER,
    ):
        super().__init__()
        self._card: Optional[Card] = card
        self._size_tier = size_tier if size_tier in CARD_SIZE_SPECS else "normal"
        self._shadow_profile = shadow_profile
        self._colorblind_mode = colorblind_mode
        self._show_face = show_face
        self._face_down = face_down
        self._flip_progress = 0.0 if face_down else 1.0
        self._flip_anim: Optional[Adw.TimedAnimation] = None
        self._flip_done_handler_id: Optional[int] = None

        self.set_halign(align)
        self.set_valign(align)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.VISIBLE)

    @property
    def card(self) -> Optional[Card]:
        return self._card

    @property
    def face_down(self) -> bool:
        return self._face_down

    def cancel_flip(self, *, face_down: Optional[bool] = None) -> None:
        was_animating = self._flip_anim is not None
        if self._flip_anim is not None:
            if self._flip_done_handler_id is not None:
                self._flip_anim.disconnect(self._flip_done_handler_id)
                self._flip_done_handler_id = None
            self._flip_anim.pause()
            self._flip_anim = None
        if face_down is not None:
            target_progress = 0.0 if face_down else 1.0
            if (
                not was_animating
                and self._face_down == face_down
                and abs(self._flip_progress - target_progress) <= 1e-6
            ):
                return
            self._face_down = face_down
            self._flip_progress = target_progress
            self.queue_draw()

    def set_face_down(self, face_down: bool) -> None:
        self.cancel_flip(face_down=face_down)

    def animate_flip_to_face_up(
        self,
        *,
        duration_ms: int = 260,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        self.cancel_flip()
        if not self._face_down and self._flip_progress >= 0.999:
            if on_complete is not None:
                on_complete()
            return
        start_val = self._flip_progress

        def _on_value(val: float) -> None:
            self._flip_progress = val
            self._face_down = val < 0.5
            self.queue_draw()

        def _on_done(_anim) -> None:
            if self._flip_anim is not None and self._flip_done_handler_id is not None:
                self._flip_anim.disconnect(self._flip_done_handler_id)
            self._flip_done_handler_id = None
            self._flip_anim = None
            self._flip_progress = 1.0
            self._face_down = False
            self.queue_draw()
            if on_complete is not None:
                on_complete()

        target = Adw.CallbackAnimationTarget.new(_on_value)
        anim = Adw.TimedAnimation.new(self, start_val, 1.0, duration_ms, target)
        anim.set_easing(Adw.Easing.EASE_IN_OUT_CUBIC)
        self._flip_anim = anim
        self._flip_done_handler_id = anim.connect("done", _on_done)
        anim.play()

    def set_card(
        self,
        card: Optional[Card],
        *,
        colorblind_mode: Optional[bool] = None,
        size_tier: Optional[str] = None,
        shadow_profile: Optional[str] = None,
        show_face: Optional[bool] = None,
        face_down: Optional[bool] = None,
    ) -> None:
        changed = False
        prev_sig = (self._card.card_type, self._card.color) if self._card is not None else None
        new_sig = (card.card_type, card.color) if card is not None else None
        if new_sig != prev_sig:
            self._card = card
            changed = True
        elif card is not self._card:
            self._card = card
        if colorblind_mode is not None and colorblind_mode != self._colorblind_mode:
            self._colorblind_mode = colorblind_mode
            changed = True
        if size_tier is not None and size_tier in CARD_SIZE_SPECS and size_tier != self._size_tier:
            self._size_tier = size_tier
            self.queue_resize()
            changed = True
        if shadow_profile is not None and shadow_profile != self._shadow_profile:
            self._shadow_profile = shadow_profile
            changed = True
        if show_face is not None and show_face != self._show_face:
            self._show_face = show_face
            changed = True
        if face_down is not None and face_down != self._face_down:
            self.cancel_flip()
            self._face_down = face_down
            self._flip_progress = 0.0 if face_down else 1.0
            changed = True
        if changed:
            self.queue_draw()

    def do_measure(self, orientation: Gtk.Orientation, _for_size: int):
        spec = CARD_SIZE_SPECS[self._size_tier]
        size = spec.width if orientation == Gtk.Orientation.HORIZONTAL else spec.height
        return (size, size, -1, -1)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if self._card is None and self._flip_progress >= 0.5:
            return
        snapshot_card_with_flip(
            self,
            snapshot,
            self._card,
            size_tier=self._size_tier,
            shadow_profile=self._shadow_profile,
            colorblind_mode=self._colorblind_mode,
            show_face=self._show_face,
            flip_progress=self._flip_progress,
        )


class FixedCardPicture(Gtk.Picture):
    """Static card widget rendered purely in C via Gtk.Picture at fixed logical size."""

    def __init__(
        self,
        *,
        size_tier: str = "mini",
        shadow_profile: str = "mini_flat",
        align: Gtk.Align = Gtk.Align.CENTER,
    ):
        super().__init__()
        self._size_tier = size_tier if size_tier in CARD_SIZE_SPECS else "mini"
        self._shadow_profile = shadow_profile
        spec = CARD_SIZE_SPECS[self._size_tier]
        self._fixed_w = spec.width
        self._fixed_h = spec.height
        self._card: Optional[Card] = None
        self._colorblind_mode = False
        self._bound_key: Optional[tuple] = None

        self.set_can_shrink(True)
        self.set_content_fit(Gtk.ContentFit.FILL)
        self.set_halign(align)
        self.set_valign(align)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_focusable(False)

    def do_measure(self, orientation: Gtk.Orientation, _for_size: int):
        size = self._fixed_w if orientation == Gtk.Orientation.HORIZONTAL else self._fixed_h
        return (size, size, -1, -1)

    def set_card(
        self,
        card: Optional[Card],
        *,
        colorblind_mode: bool = False,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ) -> None:
        self._card = card
        self._colorblind_mode = colorblind_mode
        if card is None:
            if self._bound_key is not None:
                self._bound_key = None
                self.set_paintable(None)
            return
        cache = get_card_texture_cache()
        target_widget = ref_widget if ref_widget is not None else self
        resolved_scale = cache.widget_scale(target_widget) if scale is None else scale
        bind_key = (
            card.card_type,
            card.color,
            colorblind_mode,
            cache.state_token,
            resolved_scale,
        )
        if bind_key == self._bound_key:
            return
        cached = cache.get_texture(
            target_widget,
            card,
            size_tier=self._size_tier,
            shadow_profile=self._shadow_profile,
            colorblind_mode=colorblind_mode,
            scale=resolved_scale,
        )
        self._bound_key = bind_key
        self.set_paintable(cached.texture)

    def refresh_texture(
        self,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
        colorblind_mode: Optional[bool] = None,
    ) -> None:
        if self._card is None:
            return
        self.set_card(
            self._card,
            colorblind_mode=(
                self._colorblind_mode if colorblind_mode is None else colorblind_mode
            ),
            ref_widget=ref_widget,
            scale=scale,
        )

    def clear_card(self) -> None:
        self._card = None
        if self._bound_key is not None:
            self._bound_key = None
            self.set_paintable(None)


def build_card_box(
    card: Optional[Card],
    *,
    align: Gtk.Align = Gtk.Align.CENTER,
    colorblind_mode: bool = False,
    extra_classes: tuple[str, ...] = (),
    size_tier: str = "normal",
    shadow_profile: str = "table",
    show_face: bool = True,
    face_down: bool = False,
) -> CardCanvas:
    canvas = CardCanvas(
        card,
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        colorblind_mode=colorblind_mode,
        show_face=show_face,
        face_down=face_down,
        align=align,
    )
    canvas.add_css_class("card-table")
    for css_class in extra_classes:
        canvas.add_css_class(css_class)
    return canvas


def create_card_preview(
    card: Card,
    *,
    colorblind_mode: bool = False,
    compact: bool = False,
) -> CardCanvas:
    widget = build_card_box(
        card,
        align=Gtk.Align.CENTER,
        colorblind_mode=colorblind_mode,
        extra_classes=("card-preview",) if compact else (),
        size_tier="preview" if compact else "normal",
        shadow_profile="hand",
    )
    widget.set_can_target(False)
    widget.set_focusable(False)
    return widget


def create_mini_card(
    card: Card,
    *,
    colorblind_mode: bool = False,
    width: int = 30,
    height: int = 44,
    icon_size: int = 16,
) -> CardCanvas:
    size_tier = "mini_sm" if (width <= 26 and height <= 38) else "mini"
    canvas = CardCanvas(
        card,
        size_tier=size_tier,
        shadow_profile="mini",
        colorblind_mode=colorblind_mode,
        align=Gtk.Align.CENTER,
    )
    if (width, height) != (CARD_SIZE_SPECS[size_tier].width, CARD_SIZE_SPECS[size_tier].height):
        canvas.set_size_request(width, height)
    canvas.add_css_class("card-mini")
    canvas.set_tooltip_text(format_card(card))
    return canvas


def create_flying_card(
    card: Optional[Card],
    *,
    colorblind_mode: bool = False,
    face_down: bool = False,
    size_tier: str = "normal",
    shadow_profile: str = "flying",
) -> CardCanvas:
    widget = build_card_box(
        card,
        align=Gtk.Align.START,
        colorblind_mode=colorblind_mode,
        extra_classes=("card-flying",),
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        face_down=face_down,
    )
    widget.set_can_target(False)
    widget.set_focusable(False)
    return widget


__all__ = [
    "CARD_WIDTH",
    "CARD_HEIGHT",
    "NORMAL_CARD_OUTER_WIDTH",
    "NORMAL_CARD_OUTER_HEIGHT",
    "MEDIUM_CARD_WIDTH",
    "MEDIUM_CARD_HEIGHT",
    "COMPACT_CARD_WIDTH",
    "COMPACT_CARD_HEIGHT",
    "CARD_SIZE_TIERS",
    "CARD_ICON_NAMES",
    "card_color_css_class",
    "card_icon_name",
    "card_text",
    "snapshot_card_texture",
    "snapshot_card_with_flip",
    "create_card_face",
    "create_card_preview",
    "create_mini_card",
    "create_flying_card",
    "build_card_box",
    "CardCanvas",
    "FixedCardPicture",
]
