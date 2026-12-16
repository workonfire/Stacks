from typing import Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GObject, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.cards import format_card, format_color, format_color_symbol
from ...game.stats import MoveRecord
from ...i18n import _
from .card_widgets import card_color_css_class, card_icon_name, card_text

__all__ = [
    "MoveListItem",
    "PileCardListItem",
    "ReusableMiniCard",
    "MoveRowHolder",
    "PileItemHolder",
    "move_signature",
    "card_signature",
]

_PILE_CAPTION_CLASSES = (
    "history-pile-top-pill",
    "history-pile-start-pill",
    "caption",
    "dim-label",
    "numeric",
)


def move_signature(move: MoveRecord) -> tuple:
    top_sig = (move.cards[-1].card_type, move.cards[-1].color) if move.cards else None
    return (
        move.turn_number,
        move.message,
        move.chosen_color,
        move.is_winning_move,
        top_sig,
    )


def card_signature(card: Card) -> tuple[Optional[CardType], Optional[CardColor]]:
    return (card.card_type, card.color)


def _build_icon_label_slot(
    *,
    icon_size: int,
    icon_class: str,
    label_class: Optional[str] = None,
    wrap_label: bool = False,
) -> tuple[Gtk.Box, Gtk.Image, Gtk.Label]:
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    icon = Gtk.Image()
    icon.set_pixel_size(icon_size)
    icon.add_css_class(icon_class)
    icon.set_visible(False)
    box.append(icon)

    label = Gtk.Label(label="")
    if label_class:
        label.add_css_class(label_class)
    if wrap_label:
        label.set_wrap(True)
        label.set_justify(Gtk.Justification.CENTER)
    label.set_visible(False)
    box.append(label)
    return box, icon, label


def _bind_icon_or_text(
    icon: Gtk.Image,
    label: Gtk.Label,
    icon_name: Optional[str],
    text: Optional[str],
):
    if icon_name is not None:
        icon.set_from_icon_name(icon_name)
        icon.set_visible(True)
        label.set_visible(False)
    else:
        assert text is not None
        label.set_label(text)
        label.set_visible(True)
        icon.set_visible(False)


class MoveListItem(GObject.Object):
    """Lightweight list model wrapper for a MoveRecord."""

    __gtype_name__ = "StacksMoveListItem"

    def __init__(self, move: MoveRecord):
        super().__init__()
        self.move = move


class PileCardListItem(GObject.Object):
    """Lightweight list model wrapper for a card in the table pile."""

    __gtype_name__ = "StacksPileCardListItem"

    def __init__(self, card: Card, card_num: int, is_top: bool, is_start: bool):
        super().__init__()
        self.card = card
        self.card_num = card_num
        self.is_top = is_top
        self.is_start = is_start


class ReusableMiniCard:
    """Reusable 30x44 mini card widget for virtualized Move History rows."""

    __slots__ = (
        "overlay_root",
        "box",
        "face_icon",
        "face_label",
        "cb_symbol_label",
        "stack_badge",
        "_color_class",
    )

    def __init__(self):
        self._color_class: Optional[str] = None

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.set_size_request(30, 44)
        self.box.set_halign(Gtk.Align.CENTER)
        self.box.set_valign(Gtk.Align.CENTER)
        self.box.set_hexpand(False)
        self.box.set_vexpand(False)
        self.box.add_css_class("card-mini")

        inner_overlay = Gtk.Overlay()
        inner_overlay.set_halign(Gtk.Align.FILL)
        inner_overlay.set_valign(Gtk.Align.FILL)
        inner_overlay.set_hexpand(True)
        inner_overlay.set_vexpand(True)

        face_box, self.face_icon, self.face_label = _build_icon_label_slot(
            icon_size=16,
            icon_class="card-face-icon",
        )
        face_box.set_halign(Gtk.Align.CENTER)
        face_box.set_valign(Gtk.Align.CENTER)
        inner_overlay.set_child(face_box)

        self.cb_symbol_label = Gtk.Label(label="")
        self.cb_symbol_label.set_halign(Gtk.Align.END)
        self.cb_symbol_label.set_valign(Gtk.Align.START)
        self.cb_symbol_label.add_css_class("card-mini-cb-symbol")
        self.cb_symbol_label.set_visible(False)
        inner_overlay.add_overlay(self.cb_symbol_label)
        inner_overlay.set_measure_overlay(self.cb_symbol_label, False)

        self.box.append(inner_overlay)

        self.overlay_root = Gtk.Overlay()
        self.overlay_root.set_child(self.box)
        self.overlay_root.set_halign(Gtk.Align.CENTER)
        self.overlay_root.set_valign(Gtk.Align.CENTER)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.add_css_class("history-mini-stack-badge")
        self.stack_badge.add_css_class("numeric")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_visible(False)
        self.overlay_root.add_overlay(self.stack_badge)

    def bind(self, card: Card, stack_count: int, colorblind_mode: bool):
        color_cls = card_color_css_class(card)
        if self._color_class != color_cls:
            if self._color_class is not None:
                self.box.remove_css_class(self._color_class)
            self.box.add_css_class(color_cls)
            self._color_class = color_cls

        self.box.set_tooltip_text(format_card(card))

        icon_name = card_icon_name(card)
        text = None if icon_name is not None else card_text(card)
        _bind_icon_or_text(self.face_icon, self.face_label, icon_name, text)
        if text is not None:
            is_small = len(text) >= 2
            self.face_label.add_css_class("card-mini-label-sm" if is_small else "card-mini-label")
            self.face_label.remove_css_class("card-mini-label" if is_small else "card-mini-label-sm")

        symbol = format_color_symbol(card.color) if (colorblind_mode and card.color is not None) else ""
        if symbol:
            self.cb_symbol_label.set_label(symbol)
            self.cb_symbol_label.set_visible(True)
        else:
            self.cb_symbol_label.set_visible(False)

        if stack_count > 1:
            self.stack_badge.set_label(f"×{stack_count}")
            self.stack_badge.set_visible(True)
        else:
            self.stack_badge.set_visible(False)


class MoveRowHolder:
    """Reusable Move History row widget tree bound on demand by Gtk.ListView."""

    __slots__ = (
        "row",
        "turn_label",
        "avatar",
        "name_label",
        "win_pill",
        "msg_label",
        "mini_card",
        "action_pill",
        "_pill_style",
        "_is_win",
    )

    def __init__(self):
        self._pill_style: Optional[str] = None
        self._is_win = False

        self.row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.row.add_css_class("history-move-row")

        self.turn_label = Gtk.Label(label="", xalign=0.0)
        for cls in ("history-turn-num", "numeric", "dim-label"):
            self.turn_label.add_css_class(cls)
        self.turn_label.set_valign(Gtk.Align.CENTER)
        self.row.append(self.turn_label)

        self.avatar = Adw.Avatar.new(26, "", True)
        self.avatar.set_valign(Gtk.Align.CENTER)
        self.row.append(self.avatar)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_hexpand(True)
        text_box.set_valign(Gtk.Align.CENTER)

        top_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.name_label = Gtk.Label(label="", xalign=0.0)
        self.name_label.add_css_class("caption-heading")
        self.name_label.set_ellipsize(Pango.EllipsizeMode.END)
        top_line.append(self.name_label)

        self.win_pill = Gtk.Label(label=_("Winning move"))
        self.win_pill.add_css_class("history-win-pill")
        self.win_pill.set_valign(Gtk.Align.CENTER)
        self.win_pill.set_visible(False)
        top_line.append(self.win_pill)
        text_box.append(top_line)

        self.msg_label = Gtk.Label(label="", xalign=0.0)
        self.msg_label.add_css_class("caption")
        self.msg_label.add_css_class("dim-label")
        self.msg_label.set_wrap(True)
        self.msg_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        text_box.append(self.msg_label)
        self.row.append(text_box)

        self.mini_card = ReusableMiniCard()
        self.mini_card.overlay_root.set_valign(Gtk.Align.CENTER)
        self.mini_card.overlay_root.set_visible(False)
        self.row.append(self.mini_card.overlay_root)

        self.action_pill = Gtk.Label(label="")
        self.action_pill.add_css_class("history-action-pill")
        self.action_pill.set_valign(Gtk.Align.CENTER)
        self.action_pill.set_visible(False)
        self.row.append(self.action_pill)

    def bind(self, move: MoveRecord, colorblind_mode: bool):
        if move.is_winning_move != self._is_win:
            self._is_win = move.is_winning_move
            if move.is_winning_move:
                self.row.add_css_class("history-move-win")
            else:
                self.row.remove_css_class("history-move-win")
            self.win_pill.set_visible(move.is_winning_move)

        self.turn_label.set_label(f"#{move.turn_number}")
        self.avatar.set_text(move.player_name)
        if move.is_computer:
            self.avatar.set_show_initials(False)
            self.avatar.set_icon_name("computer-symbolic")
        else:
            self.avatar.set_icon_name(None)
            self.avatar.set_show_initials(True)

        self.name_label.set_label(move.player_name)
        self.msg_label.set_label(move.message)

        if move.action == "play" and move.cards:
            self.mini_card.bind(move.cards[-1], len(move.cards), colorblind_mode)
            self.mini_card.overlay_root.set_visible(True)
            self.action_pill.set_visible(False)
            return

        self.mini_card.overlay_root.set_visible(False)

        pill_text: Optional[str] = None
        pill_style: Optional[str] = None
        numeric = False
        if move.action == "draw" and move.drawn_count > 0:
            pill_text = f"+{move.drawn_count}"
            pill_style = "history-pill-penalty" if move.was_penalty else "history-pill-neutral"
            numeric = True
        elif move.was_skip_accept:
            pill_text = _("Skip")
            pill_style = "history-pill-skip"
        elif move.action == "pass":
            pill_text = _("Pass")
            pill_style = "history-pill-neutral"

        if pill_text is not None and pill_style is not None:
            self.action_pill.set_label(pill_text)
            if self._pill_style != pill_style:
                if self._pill_style is not None:
                    self.action_pill.remove_css_class(self._pill_style)
                self.action_pill.add_css_class(pill_style)
                self._pill_style = pill_style
            if numeric:
                self.action_pill.add_css_class("numeric")
            else:
                self.action_pill.remove_css_class("numeric")
            self.action_pill.set_visible(True)
        else:
            self.action_pill.set_visible(False)


class PileItemHolder:
    """Reusable compact Card Pile tile bound on demand by Gtk.GridView."""

    __slots__ = (
        "root",
        "card_box",
        "face_box",
        "face_icon",
        "face_label",
        "top_icon",
        "top_label",
        "bottom_corner",
        "bottom_icon",
        "bottom_label",
        "cb_symbol_label",
        "cb_color_label",
        "caption",
        "_color_class",
        "_caption_mode",
    )

    def __init__(self):
        self._color_class: Optional[str] = None
        self._caption_mode: Optional[str] = None

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.root.set_halign(Gtk.Align.CENTER)
        self.root.set_valign(Gtk.Align.START)

        self.card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.card_box.set_size_request(60, 88)
        self.card_box.set_halign(Gtk.Align.CENTER)
        self.card_box.set_valign(Gtk.Align.CENTER)
        self.card_box.set_hexpand(False)
        self.card_box.set_vexpand(False)
        self.card_box.set_focusable(False)
        self.card_box.add_css_class("card-table")
        self.card_box.add_css_class("card-preview")

        overlay = Gtk.Overlay()
        overlay.set_halign(Gtk.Align.FILL)
        overlay.set_valign(Gtk.Align.FILL)
        overlay.set_hexpand(True)
        overlay.set_vexpand(True)

        self.face_box, self.face_icon, self.face_label = _build_icon_label_slot(
            icon_size=26,
            icon_class="card-face-icon",
            wrap_label=True,
        )
        self.face_box.set_halign(Gtk.Align.CENTER)
        self.face_box.set_valign(Gtk.Align.CENTER)
        overlay.set_child(self.face_box)

        top_corner, self.top_icon, self.top_label = _build_icon_label_slot(
            icon_size=10,
            icon_class="card-corner-icon",
            label_class="card-corner-label",
        )
        top_corner.set_halign(Gtk.Align.START)
        top_corner.set_valign(Gtk.Align.START)
        top_corner.add_css_class("card-corner-top")
        overlay.add_overlay(top_corner)
        overlay.set_measure_overlay(top_corner, False)

        self.bottom_corner, self.bottom_icon, self.bottom_label = _build_icon_label_slot(
            icon_size=10,
            icon_class="card-corner-icon",
            label_class="card-corner-label",
        )
        self.bottom_corner.set_halign(Gtk.Align.END)
        self.bottom_corner.set_valign(Gtk.Align.END)
        self.bottom_corner.add_css_class("card-corner-bottom")
        overlay.add_overlay(self.bottom_corner)
        overlay.set_measure_overlay(self.bottom_corner, False)

        self.cb_symbol_label = Gtk.Label(label="")
        self.cb_symbol_label.set_halign(Gtk.Align.END)
        self.cb_symbol_label.set_valign(Gtk.Align.START)
        self.cb_symbol_label.add_css_class("card-color-symbol")
        self.cb_symbol_label.set_visible(False)
        overlay.add_overlay(self.cb_symbol_label)
        overlay.set_measure_overlay(self.cb_symbol_label, False)

        self.cb_color_label = Gtk.Label(label="")
        self.cb_color_label.set_halign(Gtk.Align.FILL)
        self.cb_color_label.set_valign(Gtk.Align.END)
        self.cb_color_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.cb_color_label.add_css_class("card-color-label")
        self.cb_color_label.add_css_class("card-color-label-cb")
        self.cb_color_label.set_visible(False)
        overlay.add_overlay(self.cb_color_label)
        overlay.set_measure_overlay(self.cb_color_label, False)

        self.card_box.append(overlay)
        self.root.append(self.card_box)

        self.caption = Gtk.Label(label="")
        self.caption.set_halign(Gtk.Align.CENTER)
        self.root.append(self.caption)

    def bind(self, item: PileCardListItem, colorblind_mode: bool):
        card = item.card
        color_cls = card_color_css_class(card)
        if self._color_class != color_cls:
            if self._color_class is not None:
                self.card_box.remove_css_class(self._color_class)
            self.card_box.add_css_class(color_cls)
            self._color_class = color_cls

        self.card_box.set_tooltip_text(f"#{item.card_num} — {format_card(card)}")

        show_cb = colorblind_mode and card.color is not None
        self.face_box.set_margin_bottom(10 if show_cb else 0)

        icon_name = card_icon_name(card)
        text = None if icon_name is not None else card_text(card)
        _bind_icon_or_text(self.face_icon, self.face_label, icon_name, text)
        _bind_icon_or_text(self.top_icon, self.top_label, icon_name, text)
        _bind_icon_or_text(self.bottom_icon, self.bottom_label, icon_name, text)
        if text is not None:
            is_short = len(text) <= 2
            self.face_label.add_css_class("card-label" if is_short else "card-label-text")
            self.face_label.remove_css_class("card-label-text" if is_short else "card-label")

        if show_cb:
            assert card.color is not None
            self.bottom_corner.set_visible(False)
            symbol = format_color_symbol(card.color)
            if symbol:
                self.cb_symbol_label.set_label(symbol)
                self.cb_symbol_label.set_visible(True)
            else:
                self.cb_symbol_label.set_visible(False)
            self.cb_color_label.set_label(format_color(card.color).upper())
            self.cb_color_label.set_visible(True)
        else:
            self.bottom_corner.set_visible(True)
            self.cb_symbol_label.set_visible(False)
            self.cb_color_label.set_visible(False)

        if item.is_top:
            mode, caption_text = "top", _("Top")
        elif item.is_start:
            mode, caption_text = "start", _("Start")
        else:
            mode, caption_text = "num", f"#{item.card_num}"

        self.caption.set_label(caption_text)
        if self._caption_mode != mode:
            for cls in _PILE_CAPTION_CLASSES:
                self.caption.remove_css_class(cls)
            if mode == "top":
                self.caption.add_css_class("history-pile-top-pill")
            elif mode == "start":
                self.caption.add_css_class("history-pile-start-pill")
            else:
                for cls in ("caption", "dim-label", "numeric"):
                    self.caption.add_css_class(cls)
            self._caption_mode = mode
