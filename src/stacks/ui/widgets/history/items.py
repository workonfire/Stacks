from typing import Optional
import gi

gi.require_version("Gtk", "4.0")

from gi.repository import GObject, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ....game.cards import format_card
from ....game.stats import MoveRecord
from ....i18n import _
from ..cards import FixedCardPicture
from .avatar_cache import FixedAvatarPicture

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
        "card_picture",
        "stack_badge",
        "_card",
        "_stack_count",
        "_badge_visible",
        "_tooltip_handler_id",
    )

    def __init__(self):
        self._card: Optional[Card] = None
        self._stack_count = 0
        self._badge_visible = False

        self.card_picture = FixedCardPicture(
            size_tier="mini",
            shadow_profile="mini_flat",
            align=Gtk.Align.CENTER,
        )
        self.card_picture.add_css_class("card-mini")
        self.card_picture.add_css_class("card-mini-picture")
        self.card_picture.set_has_tooltip(True)
        self._tooltip_handler_id: Optional[int] = self.card_picture.connect(
            "query-tooltip", self._on_query_tooltip
        )

        self.overlay_root = Gtk.Overlay()
        self.overlay_root.set_child(self.card_picture)
        self.overlay_root.set_halign(Gtk.Align.CENTER)
        self.overlay_root.set_valign(Gtk.Align.CENTER)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.add_css_class("history-mini-stack-badge")
        self.stack_badge.add_css_class("numeric")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_visible(False)
        self.overlay_root.add_overlay(self.stack_badge)

    def _on_query_tooltip(
        self,
        _widget: Gtk.Widget,
        _x: int,
        _y: int,
        _keyboard_mode: bool,
        tooltip: Gtk.Tooltip,
    ) -> bool:
        if self._card is None:
            return False
        tooltip.set_text(format_card(self._card))
        return True

    def bind(
        self,
        card: Card,
        stack_count: int,
        colorblind_mode: bool,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ):
        self._card = card
        self.card_picture.set_card(
            card,
            colorblind_mode=colorblind_mode,
            ref_widget=ref_widget,
            scale=scale,
        )

        show_badge = stack_count > 1
        if show_badge:
            if stack_count != self._stack_count:
                self._stack_count = stack_count
                self.stack_badge.set_label(f"×{stack_count}")
            if not self._badge_visible:
                self._badge_visible = True
                self.stack_badge.set_visible(True)
        elif self._badge_visible:
            self._badge_visible = False
            self.stack_badge.set_visible(False)

    def refresh_texture(
        self,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
        colorblind_mode: Optional[bool] = None,
    ):
        self.card_picture.refresh_texture(
            ref_widget=ref_widget,
            scale=scale,
            colorblind_mode=colorblind_mode,
        )

    def clear(self):
        self._card = None
        self._stack_count = 0
        self.card_picture.clear_card()

    def teardown(self):
        self.clear()
        if self._tooltip_handler_id is not None:
            self.card_picture.disconnect(self._tooltip_handler_id)
            self._tooltip_handler_id = None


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
        "_turn_number",
        "_player_name",
        "_message",
        "_pill_text",
        "_pill_style",
        "_pill_numeric",
        "_is_win",
        "_show_mini_card",
        "_show_action_pill",
        "_bound",
        "_has_mini_card",
        "_tooltip_handler_id",
    )

    def __init__(self):
        self._turn_number = -1
        self._player_name = ""
        self._message = ""
        self._pill_text = ""
        self._pill_style: Optional[str] = None
        self._pill_numeric = False
        self._is_win = False
        self._show_mini_card = False
        self._show_action_pill = False
        self._bound = False
        self._has_mini_card = False

        self.row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.row.add_css_class("history-move-row")

        self.turn_label = Gtk.Label(label="", xalign=0.0)
        for cls in ("history-turn-num", "numeric", "dim-label"):
            self.turn_label.add_css_class(cls)
        self.turn_label.set_valign(Gtk.Align.CENTER)
        self.row.append(self.turn_label)

        self.avatar = FixedAvatarPicture(26)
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
        self.msg_label.set_lines(2)
        self.msg_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.msg_label.set_has_tooltip(True)
        self._tooltip_handler_id: Optional[int] = self.msg_label.connect(
            "query-tooltip", self._on_msg_query_tooltip
        )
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

    def _on_msg_query_tooltip(
        self,
        label: Gtk.Label,
        _x: int,
        _y: int,
        _keyboard_mode: bool,
        tooltip: Gtk.Tooltip,
    ) -> bool:
        if not self._message:
            return False
        layout = label.get_layout()
        if layout is None or not layout.is_ellipsized():
            return False
        tooltip.set_text(self._message)
        return True

    def bind(
        self,
        move: MoveRecord,
        colorblind_mode: bool,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ):
        self._bound = True
        if move.is_winning_move != self._is_win:
            self._is_win = move.is_winning_move
            if move.is_winning_move:
                self.row.add_css_class("history-move-win")
            else:
                self.row.remove_css_class("history-move-win")
            self.win_pill.set_visible(move.is_winning_move)

        if move.turn_number != self._turn_number:
            self._turn_number = move.turn_number
            self.turn_label.set_label(f"#{move.turn_number}")

        self.avatar.set_avatar(
            move.player_name,
            is_computer=move.is_computer,
            ref_widget=ref_widget,
            scale=scale,
        )

        if move.player_name != self._player_name:
            self._player_name = move.player_name
            self.name_label.set_label(move.player_name)

        if move.message != self._message:
            self._message = move.message
            self.msg_label.set_label(move.message)

        if move.action == "play" and move.cards:
            self._has_mini_card = True
            self.mini_card.bind(
                move.cards[-1],
                len(move.cards),
                colorblind_mode,
                ref_widget=ref_widget,
                scale=scale,
            )
            if not self._show_mini_card:
                self._show_mini_card = True
                self.mini_card.overlay_root.set_visible(True)
            if self._show_action_pill:
                self._show_action_pill = False
                self.action_pill.set_visible(False)
            return

        self._has_mini_card = False
        if self._show_mini_card:
            self._show_mini_card = False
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
            if pill_text != self._pill_text:
                self._pill_text = pill_text
                self.action_pill.set_label(pill_text)
            if self._pill_style != pill_style:
                if self._pill_style is not None:
                    self.action_pill.remove_css_class(self._pill_style)
                self.action_pill.add_css_class(pill_style)
                self._pill_style = pill_style
            if numeric != self._pill_numeric:
                self._pill_numeric = numeric
                if numeric:
                    self.action_pill.add_css_class("numeric")
                else:
                    self.action_pill.remove_css_class("numeric")
            if not self._show_action_pill:
                self._show_action_pill = True
                self.action_pill.set_visible(True)
        elif self._show_action_pill:
            self._show_action_pill = False
            self.action_pill.set_visible(False)

    def unbind(self):
        self._bound = False

    def teardown(self):
        self._bound = False
        self._has_mini_card = False
        self._message = ""
        if self._tooltip_handler_id is not None:
            self.msg_label.disconnect(self._tooltip_handler_id)
            self._tooltip_handler_id = None
        self.avatar.clear_avatar()
        self.mini_card.teardown()

    def refresh_texture(
        self,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
        colorblind_mode: Optional[bool] = None,
    ):
        if not self._bound:
            return
        self.avatar.refresh_texture(ref_widget=ref_widget, scale=scale)
        if self._has_mini_card:
            self.mini_card.refresh_texture(
                ref_widget=ref_widget,
                scale=scale,
                colorblind_mode=colorblind_mode,
            )


class PileItemHolder:
    """Reusable compact Card Pile tile bound on demand by Gtk.GridView."""

    __slots__ = (
        "root",
        "card_picture",
        "caption",
        "_card",
        "_card_num",
        "_caption_text",
        "_caption_mode",
        "_bound",
        "_tooltip_handler_id",
    )

    def __init__(self):
        self._card: Optional[Card] = None
        self._card_num = 0
        self._caption_text = ""
        self._caption_mode: Optional[str] = None
        self._bound = False

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.root.set_halign(Gtk.Align.CENTER)
        self.root.set_valign(Gtk.Align.START)

        self.card_picture = FixedCardPicture(
            size_tier="preview",
            shadow_profile="preview_flat",
            align=Gtk.Align.CENTER,
        )
        self.card_picture.add_css_class("card-table")
        self.card_picture.add_css_class("card-preview")
        self.card_picture.add_css_class("card-preview-picture")
        self.card_picture.set_has_tooltip(True)
        self._tooltip_handler_id: Optional[int] = self.card_picture.connect(
            "query-tooltip", self._on_query_tooltip
        )
        self.root.append(self.card_picture)

        self.caption = Gtk.Label(label="")
        self.caption.set_halign(Gtk.Align.CENTER)
        self.root.append(self.caption)

    def _on_query_tooltip(
        self,
        _widget: Gtk.Widget,
        _x: int,
        _y: int,
        _keyboard_mode: bool,
        tooltip: Gtk.Tooltip,
    ) -> bool:
        if self._card is None:
            return False
        tooltip.set_text(f"#{self._card_num} — {format_card(self._card)}")
        return True

    def bind(
        self,
        item: PileCardListItem,
        colorblind_mode: bool,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
    ):
        self._bound = True
        card = item.card
        self._card = card
        self._card_num = item.card_num
        self.card_picture.set_card(
            card,
            colorblind_mode=colorblind_mode,
            ref_widget=ref_widget,
            scale=scale,
        )

        if item.is_top:
            mode, caption_text = "top", _("Top")
        elif item.is_start:
            mode, caption_text = "start", _("Start")
        else:
            mode, caption_text = "num", f"#{item.card_num}"

        if caption_text != self._caption_text:
            self._caption_text = caption_text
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

    def unbind(self):
        self._bound = False

    def teardown(self):
        self._bound = False
        self._card = None
        if self._tooltip_handler_id is not None:
            self.card_picture.disconnect(self._tooltip_handler_id)
            self._tooltip_handler_id = None
        self.card_picture.clear_card()

    def refresh_texture(
        self,
        *,
        ref_widget: Optional[Gtk.Widget] = None,
        scale: Optional[float] = None,
        colorblind_mode: Optional[bool] = None,
    ):
        if self._bound:
            self.card_picture.refresh_texture(
                ref_widget=ref_widget,
                scale=scale,
                colorblind_mode=colorblind_mode,
            )
