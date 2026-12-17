from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Graphene, Gsk, Gtk
from stackslib.game import Card
from ...game.cards import format_card
from .card_texture_cache import (
    CARD_ICON_NAMES,
    CARD_SIZE_SPECS,
    card_color_css_class,
    card_icon_name,
    card_text,
    get_card_texture_cache,
)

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
    "create_card_face",
    "create_card_preview",
    "create_mini_card",
    "create_flying_card",
    "build_card_box",
    "CardCanvas",
    "CardButton",
]

CARD_WIDTH = 84
CARD_HEIGHT = 124
# Normal card outer box matches the historical 84x124 content + 5px padding + 3px border on each side.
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

# (outer_w, outer_h, outer_w, face_icon_size, corner_icon_size, cb_margin_bottom, css_class)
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

_HAS_SCALED_TEXTURE = hasattr(Gtk.Snapshot, "append_scaled_texture")


def _snapshot_card_texture(
    widget: Gtk.Widget,
    snapshot: Gtk.Snapshot,
    card: Card,
    *,
    size_tier: str,
    shadow_profile: str,
    colorblind_mode: bool,
    show_face: bool = True,
) -> None:
    cached = get_card_texture_cache().get_texture(
        widget,
        card,
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        colorblind_mode=colorblind_mode,
        show_face=show_face,
    )
    rect = Graphene.Rect()
    rect.init(
        -cached.pad_left,
        -cached.pad_top,
        cached.logical_width,
        cached.logical_height,
    )
    if _HAS_SCALED_TEXTURE:
        snapshot.append_scaled_texture(cached.texture, Gsk.ScalingFilter.TRILINEAR, rect)
    else:
        snapshot.append_texture(cached.texture, rect)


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
        align: Gtk.Align = Gtk.Align.CENTER,
    ):
        super().__init__()
        self._card: Optional[Card] = card
        self._size_tier = size_tier if size_tier in CARD_SIZE_SPECS else "normal"
        self._shadow_profile = shadow_profile
        self._colorblind_mode = colorblind_mode
        self._show_face = show_face

        self.set_halign(align)
        self.set_valign(align)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.VISIBLE)

    @property
    def card(self) -> Optional[Card]:
        return self._card

    def set_card(
        self,
        card: Optional[Card],
        *,
        colorblind_mode: Optional[bool] = None,
        size_tier: Optional[str] = None,
        shadow_profile: Optional[str] = None,
        show_face: Optional[bool] = None,
    ) -> None:
        changed = False
        if card is not self._card:
            self._card = card
            changed = True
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
        if changed:
            self.queue_draw()

    def do_measure(self, orientation: Gtk.Orientation, _for_size: int):
        spec = CARD_SIZE_SPECS[self._size_tier]
        size = spec.width if orientation == Gtk.Orientation.HORIZONTAL else spec.height
        return (size, size, -1, -1)

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if self._card is None:
            return
        _snapshot_card_texture(
            self,
            snapshot,
            self._card,
            size_tier=self._size_tier,
            shadow_profile=self._shadow_profile,
            colorblind_mode=self._colorblind_mode,
            show_face=self._show_face,
        )


def build_card_box(
    card: Card,
    *,
    align: Gtk.Align = Gtk.Align.CENTER,
    colorblind_mode: bool = False,
    extra_classes: tuple[str, ...] = (),
    size_tier: str = "normal",
    shadow_profile: str = "table",
    show_face: bool = True,
) -> CardCanvas:
    canvas = CardCanvas(
        card,
        size_tier=size_tier,
        shadow_profile=shadow_profile,
        colorblind_mode=colorblind_mode,
        show_face=show_face,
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
    card: Card,
    *,
    colorblind_mode: bool = False,
) -> CardCanvas:
    widget = build_card_box(
        card,
        align=Gtk.Align.START,
        colorblind_mode=colorblind_mode,
        extra_classes=("card-flying",),
        size_tier="normal",
        shadow_profile="flying",
    )
    widget.set_can_target(False)
    widget.set_focusable(False)
    return widget


class CardButton(Gtk.Button):
    """Single-widget interactive hand card backed by cached Gdk.Texture rendering."""

    def __init__(
        self,
        card: Card,
        on_clicked: Callable,
        *,
        colorblind_mode: bool = False,
        compact: bool = False,
        size_tier: Optional[str] = None,
    ):
        super().__init__()
        self.card = card
        self._colorblind_mode = colorblind_mode
        tier = size_tier if size_tier in CARD_SIZE_TIERS else ("compact" if compact else "normal")
        self.size_tier = tier
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.VISIBLE)

        self.update_property([Gtk.AccessibleProperty.LABEL], [format_card(card)])
        if colorblind_mode:
            self.set_tooltip_text(format_card(card))

        self.add_css_class("card-button")
        self._apply_size_tier(tier)
        self.connect("clicked", on_clicked)

    @property
    def compact(self) -> bool:
        return self.size_tier == "compact"

    @property
    def outer_width(self) -> int:
        return CARD_SIZE_TIERS[self.size_tier][2]

    def _apply_size_tier(self, size_tier: str) -> None:
        self.size_tier = size_tier
        spec = CARD_SIZE_SPECS[size_tier]
        css_class = CARD_SIZE_TIERS[size_tier][6]

        for _name, tier_spec in CARD_SIZE_TIERS.items():
            cls = tier_spec[6]
            if cls is not None:
                if cls == css_class:
                    self.add_css_class(cls)
                else:
                    self.remove_css_class(cls)

        self.set_size_request(spec.width, spec.height)
        self.queue_draw()

    def set_size_tier(self, size_tier: str) -> None:
        if size_tier not in CARD_SIZE_TIERS or self.size_tier == size_tier:
            return
        self._apply_size_tier(size_tier)

    def set_compact(self, compact: bool) -> None:
        self.set_size_tier("compact" if compact else "normal")

    def set_colorblind_mode(self, colorblind_mode: bool) -> None:
        if self._colorblind_mode == colorblind_mode:
            return
        self._colorblind_mode = colorblind_mode
        self.set_tooltip_text(format_card(self.card) if colorblind_mode else None)
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        _snapshot_card_texture(
            self,
            snapshot,
            self.card,
            size_tier=self.size_tier,
            shadow_profile="hand",
            colorblind_mode=self._colorblind_mode,
            show_face=True,
        )
