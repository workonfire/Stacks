from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Pango
from stackslib.enums import CardType
from stackslib.game import Card
from ...game.cards import CARD_LABELS, format_card, format_color, format_color_symbol

__all__ = [
    "CARD_WIDTH",
    "CARD_HEIGHT",
    "NORMAL_CARD_OUTER_WIDTH",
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
    "CardButton",
]

CARD_WIDTH = 84
CARD_HEIGHT = 124
# Normal CardButton CSS adds 5px padding + 3px border on each side (16px total).
NORMAL_CARD_OUTER_WIDTH = CARD_WIDTH + 16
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

# (request_w, request_h, outer_w, face_icon_size, corner_icon_size, cb_margin_bottom, css_class)
CARD_SIZE_TIERS: dict[str, tuple[int, int, int, int, int, int, Optional[str]]] = {
    "normal": (
        CARD_WIDTH,
        CARD_HEIGHT,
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


def _create_card_corner(card: Card, icon_size: int = 12) -> Gtk.Widget:
    icon_name = card_icon_name(card)
    if icon_name is not None:
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(icon_size)
        icon.add_css_class("card-corner-icon")
        return icon

    label = Gtk.Label(label=card_text(card))
    label.add_css_class("card-corner-label")
    return label


def _build_card_content(
    card: Card,
    *,
    icon_size: int = CARD_FACE_ICON_SIZE,
    corner_icon_size: int = CARD_CORNER_ICON_SIZE,
    colorblind_mode: bool = False,
    cb_margin_bottom: int = 10,
) -> Gtk.Overlay:
    overlay = Gtk.Overlay()
    overlay.set_halign(Gtk.Align.FILL)
    overlay.set_valign(Gtk.Align.FILL)
    overlay.set_hexpand(False)
    overlay.set_vexpand(False)

    show_cb_markers = colorblind_mode and card.color is not None

    face_widget = create_card_face(card, icon_size=icon_size)
    face_widget.set_halign(Gtk.Align.CENTER)
    face_widget.set_valign(Gtk.Align.CENTER)
    if show_cb_markers:
        face_widget.set_margin_bottom(cb_margin_bottom)
    overlay.set_child(face_widget)

    top_corner = _create_card_corner(card, icon_size=corner_icon_size)
    top_corner.set_halign(Gtk.Align.START)
    top_corner.set_valign(Gtk.Align.START)
    top_corner.add_css_class("card-corner-top")
    overlay.add_overlay(top_corner)
    overlay.set_measure_overlay(top_corner, False)

    if show_cb_markers:
        assert card.color is not None
        symbol = format_color_symbol(card.color)
        if symbol:
            symbol_label = Gtk.Label(label=symbol)
            symbol_label.set_halign(Gtk.Align.END)
            symbol_label.set_valign(Gtk.Align.START)
            symbol_label.add_css_class("card-color-symbol")
            overlay.add_overlay(symbol_label)
            overlay.set_measure_overlay(symbol_label, False)

        color_label = Gtk.Label(label=format_color(card.color).upper())
        color_label.set_halign(Gtk.Align.FILL)
        color_label.set_valign(Gtk.Align.END)
        color_label.set_ellipsize(Pango.EllipsizeMode.END)
        color_label.add_css_class("card-color-label")
        color_label.add_css_class("card-color-label-cb")
        overlay.add_overlay(color_label)
        overlay.set_measure_overlay(color_label, False)
    else:
        bottom_corner = _create_card_corner(card, icon_size=corner_icon_size)
        bottom_corner.set_halign(Gtk.Align.END)
        bottom_corner.set_valign(Gtk.Align.END)
        bottom_corner.add_css_class("card-corner-bottom")
        overlay.add_overlay(bottom_corner)
        overlay.set_measure_overlay(bottom_corner, False)

    return overlay


def build_card_box(
    card: Card,
    *,
    align: Gtk.Align = Gtk.Align.CENTER,
    colorblind_mode: bool = False,
    extra_classes: tuple[str, ...] = (),
    width: int = CARD_WIDTH,
    height: int = CARD_HEIGHT,
    icon_size: int = 40,
    corner_icon_size: int = 12,
) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.set_size_request(width, height)
    box.set_halign(align)
    box.set_valign(align)
    box.set_hexpand(False)
    box.set_vexpand(False)
    box.add_css_class("card-table")
    box.add_css_class(card_color_css_class(card))
    for css_class in extra_classes:
        box.add_css_class(css_class)

    content = _build_card_content(
        card,
        icon_size=icon_size,
        corner_icon_size=corner_icon_size,
        colorblind_mode=colorblind_mode,
    )
    content.set_hexpand(True)
    content.set_vexpand(True)
    box.append(content)
    return box


def create_card_preview(
    card: Card,
    *,
    colorblind_mode: bool = False,
    compact: bool = False,
) -> Gtk.Box:
    if compact:
        widget = build_card_box(
            card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
            extra_classes=("card-preview",),
            width=60,
            height=88,
            icon_size=26,
            corner_icon_size=10,
        )
    else:
        widget = build_card_box(
            card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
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
) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.set_size_request(width, height)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    box.set_hexpand(False)
    box.set_vexpand(False)
    box.add_css_class("card-mini")
    box.add_css_class(card_color_css_class(card))
    box.set_tooltip_text(format_card(card))

    overlay = Gtk.Overlay()
    overlay.set_halign(Gtk.Align.FILL)
    overlay.set_valign(Gtk.Align.FILL)
    overlay.set_hexpand(True)
    overlay.set_vexpand(True)

    icon_name = card_icon_name(card)
    if icon_name is not None:
        face: Gtk.Widget = Gtk.Image.new_from_icon_name(icon_name)
        face.set_pixel_size(icon_size)
        face.set_halign(Gtk.Align.CENTER)
        face.set_valign(Gtk.Align.CENTER)
        face.add_css_class("card-face-icon")
    else:
        text = card_text(card)
        face = Gtk.Label(label=text)
        face.set_halign(Gtk.Align.CENTER)
        face.set_valign(Gtk.Align.CENTER)
        face.add_css_class("card-mini-label-sm" if len(text) >= 2 else "card-mini-label")
    overlay.set_child(face)

    if colorblind_mode and card.color is not None:
        symbol = format_color_symbol(card.color)
        if symbol:
            symbol_label = Gtk.Label(label=symbol)
            symbol_label.set_halign(Gtk.Align.END)
            symbol_label.set_valign(Gtk.Align.START)
            symbol_label.add_css_class("card-mini-cb-symbol")
            overlay.add_overlay(symbol_label)
            overlay.set_measure_overlay(symbol_label, False)

    box.append(overlay)
    return box


def create_flying_card(
    card: Card,
    *,
    colorblind_mode: bool = False,
) -> Gtk.Box:
    widget = build_card_box(
        card,
        align=Gtk.Align.START,
        colorblind_mode=colorblind_mode,
        extra_classes=("card-flying",),
    )
    widget.set_can_target(False)
    widget.set_focusable(False)
    return widget


class CardButton(Gtk.Button):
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

        if colorblind_mode:
            self.set_tooltip_text(format_card(card))

        self.add_css_class(card_color_css_class(card))
        self.add_css_class("card-button")
        self._apply_size_tier(tier, initial=True)
        self.connect("clicked", on_clicked)

    @property
    def compact(self) -> bool:
        return self.size_tier == "compact"

    @property
    def outer_width(self) -> int:
        return CARD_SIZE_TIERS[self.size_tier][2]

    def _apply_size_tier(self, size_tier: str, *, initial: bool = False):
        self.size_tier = size_tier
        (
            width,
            height,
            _outer_w,
            face_icon_size,
            corner_icon_size,
            cb_margin_bottom,
            css_class,
        ) = CARD_SIZE_TIERS[size_tier]

        for _name, spec in CARD_SIZE_TIERS.items():
            cls = spec[6]
            if cls is not None:
                if cls == css_class:
                    self.add_css_class(cls)
                else:
                    self.remove_css_class(cls)

        self.set_size_request(width, height)
        if initial:
            self.set_child(
                _build_card_content(
                    self.card,
                    icon_size=face_icon_size,
                    corner_icon_size=corner_icon_size,
                    colorblind_mode=self._colorblind_mode,
                    cb_margin_bottom=cb_margin_bottom,
                )
            )
            return

        overlay = self.get_child()
        if not isinstance(overlay, Gtk.Overlay):
            return
        face_widget = overlay.get_child()
        if isinstance(face_widget, Gtk.Image):
            face_widget.set_pixel_size(face_icon_size)
        if face_widget is not None and self._colorblind_mode and self.card.color is not None:
            face_widget.set_margin_bottom(cb_margin_bottom)
        child = overlay.get_first_child()
        while child is not None:
            if child is not face_widget and isinstance(child, Gtk.Image):
                child.set_pixel_size(corner_icon_size)
            child = child.get_next_sibling()

    def set_size_tier(self, size_tier: str):
        if size_tier not in CARD_SIZE_TIERS or self.size_tier == size_tier:
            return
        self._apply_size_tier(size_tier)

    def set_compact(self, compact: bool):
        self.set_size_tier("compact" if compact else "normal")
