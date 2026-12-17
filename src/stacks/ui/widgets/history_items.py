from typing import Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GObject, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.cards import format_card
from ...game.stats import MoveRecord
from ...i18n import _
from .card_widgets import CardCanvas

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
        "card_canvas",
        "stack_badge",
    )

    def __init__(self):
        self.card_canvas = CardCanvas(
            size_tier="mini",
            shadow_profile="mini",
            align=Gtk.Align.CENTER,
        )
        self.card_canvas.add_css_class("card-mini")

        self.overlay_root = Gtk.Overlay()
        self.overlay_root.set_child(self.card_canvas)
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
        self.card_canvas.set_card(card, colorblind_mode=colorblind_mode)
        self.card_canvas.set_tooltip_text(format_card(card))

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
        "card_canvas",
        "caption",
        "_caption_mode",
    )

    def __init__(self):
        self._caption_mode: Optional[str] = None

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.root.set_halign(Gtk.Align.CENTER)
        self.root.set_valign(Gtk.Align.START)

        self.card_canvas = CardCanvas(
            size_tier="preview",
            shadow_profile="hand",
            align=Gtk.Align.CENTER,
        )
        self.card_canvas.set_focusable(False)
        self.card_canvas.add_css_class("card-table")
        self.card_canvas.add_css_class("card-preview")
        self.root.append(self.card_canvas)

        self.caption = Gtk.Label(label="")
        self.caption.set_halign(Gtk.Align.CENTER)
        self.root.append(self.caption)

    def bind(self, item: PileCardListItem, colorblind_mode: bool):
        card = item.card
        self.card_canvas.set_card(card, colorblind_mode=colorblind_mode)
        self.card_canvas.set_tooltip_text(f"#{item.card_num} — {format_card(card)}")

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
