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
    icon_size: int = 40,
    corner_icon_size: int = 12,
    colorblind_mode: bool = False,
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
        face_widget.set_margin_bottom(10)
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
    ):
        super().__init__()
        self.card = card
        self.set_size_request(CARD_WIDTH, CARD_HEIGHT)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_hexpand(False)
        self.set_vexpand(False)

        self.set_child(
            _build_card_content(
                card,
                icon_size=40,
                colorblind_mode=colorblind_mode,
            )
        )
        if colorblind_mode:
            self.set_tooltip_text(format_card(card))

        self.add_css_class(card_color_css_class(card))
        self.add_css_class("card-button")
        self.connect("clicked", on_clicked)
