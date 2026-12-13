import logging
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, GLib, Pango
from stackslib.enums import CardType
from stackslib.game import Card
from ...game.cards import CARD_LABELS, format_card, format_color, format_color_symbol
from ...i18n import _
from .player_card import PlayerCard

__all__ = [
    "CARD_WIDTH",
    "CARD_HEIGHT",
    "CARD_ICON_NAMES",
    "create_card_face",
    "create_card_preview",
    "create_mini_card",
    "create_flying_card",
    "CardButton",
    "EventBanner",
    "TableCardView",
    "PlayerCard",
]

CARD_WIDTH = 84
CARD_HEIGHT = 124

CARD_ICON_NAMES = {
    CardType.CARD_REVERSE: "arrows-bidirectional-symbolic",
    CardType.CARD_SKIP: "cross-symbolic",
    CardType.CARD_WILDCARD: "starred-symbolic",
}


def _card_color_css_class(card: Card) -> str:
    if card.color is not None:
        return f"card-{card.color.name.lower()}"
    if card.card_type in (CardType.CARD_WILDCARD, None):
        return "card-wildcard"
    return "card-gray"


def _card_icon_name(card: Card) -> Optional[str]:
    if card.card_type is None:
        return "starred-symbolic"
    return CARD_ICON_NAMES.get(card.card_type)


def _card_text(card: Card) -> str:
    assert card.card_type is not None
    return CARD_LABELS.get(card.card_type, card.card_type.name.replace('CARD_', ''))


def create_card_face(card: Card, icon_size: int = 36) -> Gtk.Widget:
    icon_name = _card_icon_name(card)
    if icon_name is not None:
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(icon_size)
        icon.set_halign(Gtk.Align.CENTER)
        icon.set_valign(Gtk.Align.CENTER)
        icon.add_css_class("card-face-icon")
        return icon

    text = _card_text(card)
    label = Gtk.Label(label=text)
    label.set_wrap(True)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_halign(Gtk.Align.CENTER)
    label.set_valign(Gtk.Align.CENTER)
    label.add_css_class("card-label" if len(text) <= 2 else "card-label-text")
    return label


def _create_card_corner(card: Card, icon_size: int = 12) -> Gtk.Widget:
    icon_name = _card_icon_name(card)
    if icon_name is not None:
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(icon_size)
        icon.add_css_class("card-corner-icon")
        return icon

    label = Gtk.Label(label=_card_text(card))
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


def _build_card_box(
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
    box.add_css_class(_card_color_css_class(card))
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
        widget = _build_card_box(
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
        widget = _build_card_box(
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
    box.add_css_class(_card_color_css_class(card))
    box.set_tooltip_text(format_card(card))

    overlay = Gtk.Overlay()
    overlay.set_halign(Gtk.Align.FILL)
    overlay.set_valign(Gtk.Align.FILL)
    overlay.set_hexpand(True)
    overlay.set_vexpand(True)

    icon_name = _card_icon_name(card)
    if icon_name is not None:
        face = Gtk.Image.new_from_icon_name(icon_name)
        face.set_pixel_size(icon_size)
        face.set_halign(Gtk.Align.CENTER)
        face.set_valign(Gtk.Align.CENTER)
        face.add_css_class("card-face-icon")
    else:
        text = _card_text(card)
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
    widget = _build_card_box(
        card,
        align=Gtk.Align.START,
        colorblind_mode=colorblind_mode,
        extra_classes=("card-flying",),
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
    box.add_css_class(_card_color_css_class(card))
    box.set_tooltip_text(format_card(card))

    overlay = Gtk.Overlay()
    overlay.set_halign(Gtk.Align.FILL)
    overlay.set_valign(Gtk.Align.FILL)
    overlay.set_hexpand(True)
    overlay.set_vexpand(True)

    icon_name = _card_icon_name(card)
    if icon_name is not None:
        face = Gtk.Image.new_from_icon_name(icon_name)
        face.set_pixel_size(icon_size)
        face.set_halign(Gtk.Align.CENTER)
        face.set_valign(Gtk.Align.CENTER)
        face.add_css_class("card-face-icon")
    else:
        text = _card_text(card)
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

        self.add_css_class(_card_color_css_class(card))
        self.add_css_class("card-button")
        self.connect("clicked", on_clicked)


class EventBanner(Gtk.Box):
    EVENT_CLASSES = (
        "event-neutral",
        "event-stack",
        "event-penalty",
        "event-skip",
        "event-reverse",
        "event-wild",
    )

    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pulse_timer_id: Optional[int] = None
        self._on_activate = on_activate

        self.set_halign(Gtk.Align.CENTER)
        self.add_css_class("event-banner")
        self.add_css_class("event-neutral")

        if on_activate is not None:
            self.add_css_class("clickable-pill")
            self.set_tooltip_text(_("View move history"))
            self.set_cursor_from_name("pointer")
            click = Gtk.GestureClick.new()
            click.connect("released", self._on_clicked)
            self.add_controller(click)

        self.event_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.event_icon.set_pixel_size(16)
        self.append(self.event_icon)

        self.event_label = Gtk.Label(label="")
        self.event_label.add_css_class("heading")
        self.append(self.event_label)

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

    def set_event(
        self,
        message: str,
        icon_name: str = "dialog-information-symbolic",
        style: str = "neutral",
        pulse: bool = True,
    ):
        logging.info(f"[EVENT] {message}")
        self.event_icon.set_from_icon_name(icon_name)
        self.event_label.set_label(message)

        for css_class in self.EVENT_CLASSES:
            self.remove_css_class(css_class)
        self.add_css_class(f"event-{style}")

        if pulse:
            self.stop_animations()
            self.remove_css_class("event-banner-pulse")
            self.add_css_class("event-banner-pulse")
            self._pulse_timer_id = GLib.timeout_add(240, self._clear_pulse)

    def _clear_pulse(self) -> bool:
        self._pulse_timer_id = None
        self.remove_css_class("event-banner-pulse")
        return False

    def stop_animations(self):
        if self._pulse_timer_id is not None:
            GLib.source_remove(self._pulse_timer_id)
            self._pulse_timer_id = None
        self.remove_css_class("event-banner-pulse")


class TableCardView(Gtk.Box):
    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._badge_timer_id: Optional[int] = None
        self._card_display: Optional[Gtk.Widget] = None
        self._on_activate = on_activate

        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_vexpand(False)

        last_card_label = Gtk.Label()
        last_card_label.set_markup(_("<b>Last card:</b>"))
        self.append(last_card_label)

        self.table_card_overlay = Gtk.Overlay()
        self.table_card_overlay.set_halign(Gtk.Align.CENTER)
        self.table_card_overlay.set_valign(Gtk.Align.CENTER)
        self.table_card_overlay.set_vexpand(False)
        if on_activate is not None:
            self.table_card_overlay.add_css_class("table-pile-clickable")
            self.table_card_overlay.set_tooltip_text(_("View card pile"))
            self.table_card_overlay.set_cursor_from_name("pointer")
            click = Gtk.GestureClick.new()
            click.connect("released", self._on_clicked)
            self.table_card_overlay.add_controller(click)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_margin_top(4)
        self.stack_badge.set_margin_end(4)
        self.stack_badge.add_css_class("stack-badge")
        self.stack_badge.set_visible(False)
        self.table_card_overlay.add_overlay(self.stack_badge)

        self.append(self.table_card_overlay)

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

    @staticmethod
    def _build_card_underlay(card: Card, slot: int, animate: bool) -> Gtk.Box:
        underlay = Gtk.Box()
        underlay.set_size_request(CARD_WIDTH, CARD_HEIGHT)
        underlay.set_halign(Gtk.Align.CENTER)
        underlay.set_valign(Gtk.Align.CENTER)
        underlay.set_hexpand(False)
        underlay.set_vexpand(False)
        underlay.set_can_target(False)
        underlay.add_css_class("card-table")
        underlay.add_css_class("card-stack-underlay")
        underlay.add_css_class(f"card-stack-underlay-{slot}")
        underlay.add_css_class(_card_color_css_class(card))
        if animate:
            underlay.add_css_class(f"card-stack-underlay-{slot}-anim")
        return underlay

    def render(
        self,
        last_card: Card,
        stack_count: int = 1,
        stacked_underlays: Optional[list[Card]] = None,
        animate: bool = False,
        colorblind_mode: bool = False,
    ):
        anim_classes = (
            ("card-stacked-land" if stack_count > 1 else "card-played",)
            if animate
            else ()
        )
        last_card_display = _build_card_box(
            last_card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
            extra_classes=anim_classes,
        )
        self._card_display = last_card_display

        if stack_count > 1:
            underlays = (
                stacked_underlays[-2:]
                if stacked_underlays
                else [last_card] * min(2, stack_count - 1)
            )
            stack_stage = Gtk.Overlay()
            stack_stage.set_halign(Gtk.Align.CENTER)
            stack_stage.set_valign(Gtk.Align.CENTER)
            stack_stage.add_css_class("table-stack-stage")

            stack_stage.set_child(
                self._build_card_underlay(underlays[0], slot=1, animate=animate)
            )
            if len(underlays) >= 2:
                stack_stage.add_overlay(
                    self._build_card_underlay(underlays[1], slot=2, animate=animate)
                )
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)

            self.table_card_overlay.set_child(stack_stage)
            self.stack_badge.set_label(f"×{stack_count}")
            self.stack_badge.set_visible(True)
            if animate:
                self._pulse_stack_badge()
        else:
            single_stage = Gtk.Box()
            single_stage.set_halign(Gtk.Align.CENTER)
            single_stage.set_valign(Gtk.Align.CENTER)
            single_stage.add_css_class("table-stack-stage")
            single_stage.append(last_card_display)
            self.table_card_overlay.set_child(single_stage)
            self.stack_badge.set_visible(False)

    def _pulse_stack_badge(self):
        self.stop_animations()
        self.stack_badge.remove_css_class("stack-badge-pop")
        self.stack_badge.add_css_class("stack-badge-pop")
        self._badge_timer_id = GLib.timeout_add(300, self._clear_badge_pop)

    def _clear_badge_pop(self) -> bool:
        self._badge_timer_id = None
        self.stack_badge.remove_css_class("stack-badge-pop")
        return False

    def get_card_target_widget(self) -> Gtk.Widget:
        if self._card_display is not None and self._card_display.get_mapped():
            return self._card_display
        return self.table_card_overlay

    def stop_animations(self):
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")
