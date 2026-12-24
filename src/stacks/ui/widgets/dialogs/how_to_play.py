import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ....i18n import _
from ..cards import create_card_preview
from .how_to_play_examples import (
    build_matching_example,
    build_queuing_example,
    build_stacking_example,
    make_body_label,
    make_fanned_pair,
    make_section_heading,
)

__all__ = ["show_how_to_play_dialog"]


def _make_card_guide_row(
    preview: Gtk.Widget,
    title: str,
    description: str,
) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    row.add_css_class("card")
    row.add_css_class("how-to-play-guide-row")
    row.set_valign(Gtk.Align.CENTER)

    preview_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    preview_slot.set_size_request(82, -1)
    preview_slot.set_halign(Gtk.Align.CENTER)
    preview_slot.set_valign(Gtk.Align.CENTER)
    preview.set_halign(Gtk.Align.CENTER)
    preview.set_valign(Gtk.Align.CENTER)
    preview_slot.append(preview)
    row.append(preview_slot)

    text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    text_col.set_hexpand(True)
    text_col.set_valign(Gtk.Align.CENTER)

    title_label = Gtk.Label(label=title)
    title_label.add_css_class("heading")
    title_label.set_halign(Gtk.Align.START)
    title_label.set_xalign(0.0)
    text_col.append(title_label)

    text_col.append(make_body_label(description, dim=True))
    row.append(text_col)
    return row


def _make_tip_row(icon_name: str, title: str, description: str) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    row.set_valign(Gtk.Align.START)

    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_pixel_size(20)
    icon.set_valign(Gtk.Align.START)
    icon.set_margin_top(2)
    icon.add_css_class("dim-label")
    row.append(icon)

    text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    text_col.set_hexpand(True)

    title_label = Gtk.Label(label=title)
    title_label.add_css_class("heading")
    title_label.set_halign(Gtk.Align.START)
    title_label.set_xalign(0.0)
    text_col.append(title_label)

    text_col.append(make_body_label(description, dim=True))
    row.append(text_col)
    return row


def _build_card_guide_entries(colorblind_mode: bool) -> list[tuple[Gtk.Widget, str, str]]:
    def _preview(card_type: CardType, color: CardColor | None) -> Gtk.Widget:
        return create_card_preview(
            Card(card_type, color),
            colorblind_mode=colorblind_mode,
            compact=True,
        )

    return [
        (
            make_fanned_pair(
                Card(CardType.CARD_7, CardColor.BLUE),
                Card(CardType.CARD_3, CardColor.RED),
                colorblind_mode=colorblind_mode,
            ),
            _("Number Cards (0–9)"),
            _("Standard cards in four colors. Play one matching the active color or number."),
        ),
        (
            _preview(CardType.CARD_SKIP, CardColor.GREEN),
            _("Skip"),
            _(
                "Skips the next player's turn. With Skip card queuing enabled, players can "
                "chain Skip cards onto the next player instead of being blocked immediately."
            ),
        ),
        (
            _preview(CardType.CARD_REVERSE, CardColor.BLUE),
            _("Reverse"),
            _(
                "Reverses the direction of play. In a two-player game, it acts like a Skip "
                "and gives you another turn immediately."
            ),
        ),
        (
            _preview(CardType.CARD_PLUS_2, CardColor.YELLOW),
            _("Draw Two (+2)"),
            _(
                "Forces the next player to draw 2 cards. Can also be stacked or chained "
                "when enabled in Game Settings."
            ),
        ),
        (
            _preview(CardType.CARD_WILDCARD, None),
            _("Wildcard"),
            _("Can be played on any card. Lets you choose the next active color."),
        ),
        (
            _preview(CardType.CARD_PLUS_4, None),
            _("Wild Draw Four (+4)"),
            _(
                "Can be played on any card. Forces the next player to draw 4 cards and lets "
                "you choose the next active color."
            ),
        ),
    ]


def show_how_to_play_dialog(
    parent: Gtk.Window,
    *,
    colorblind_mode: bool = False,
) -> Adw.Dialog:
    dialog = Adw.Dialog()
    dialog.set_title(_("How to Play"))
    dialog.set_content_width(660)
    dialog.set_content_height(580)
    if hasattr(Adw, "DialogPresentationMode"):
        dialog.set_presentation_mode(Adw.DialogPresentationMode.BOTTOM_SHEET)

    header_bar = Adw.HeaderBar()

    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content.set_margin_top(12)
    content.set_margin_bottom(28)
    content.set_margin_start(20)
    content.set_margin_end(20)

    intro_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    intro_box.add_css_class("card")
    intro_box.add_css_class("how-to-play-card")
    intro_title = Gtk.Label(label=_("Objective"))
    intro_title.add_css_class("heading")
    intro_title.set_halign(Gtk.Align.START)
    intro_box.append(intro_title)
    intro_box.append(
        make_body_label(
            _(
                "Be the first player to play all the cards from your hand. "
                "Each player starts with 7 cards by default. On your turn, play a matching "
                "card onto the pile or draw from the deck."
            ),
            dim=True,
        )
    )
    content.append(intro_box)

    content.append(make_section_heading(_("Examples")))
    content.append(build_matching_example(colorblind_mode))
    content.append(build_stacking_example(colorblind_mode))
    content.append(build_queuing_example(colorblind_mode))

    content.append(make_section_heading(_("Cards")))
    for preview, title, description in _build_card_guide_entries(colorblind_mode):
        content.append(_make_card_guide_row(preview, title, description))

    content.append(make_section_heading(_("Tips & Controls")))
    tips_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    tips_box.add_css_class("card")
    tips_box.add_css_class("how-to-play-card")
    tips_box.append(
        _make_tip_row(
            "preferences-system-symbolic",
            _("Customizable Rules"),
            _(
                "All optional rules are off by default. Before starting a match or creating a room, "
                "customize starting cards, stacking, draw and skip queuing, drawing until playable, "
                "and passing."
            ),
        )
    )
    tips_box.append(
        _make_tip_row(
            "input-keyboard-symbolic",
            _("Keyboard Shortcuts"),
            _(
                "Press 1–9 to play a card, D to draw, P to pass, and 1–4 to pick a wildcard "
                "color. Press Ctrl+? anytime to view all shortcuts."
            ),
        )
    )
    content.append(tips_box)

    clamp = Adw.Clamp()
    clamp.set_maximum_size(600)
    clamp.set_tightening_threshold(420)
    clamp.set_child(content)

    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_vexpand(True)
    scroll.set_hexpand(True)
    scroll.set_child(clamp)

    toolbar_view = Adw.ToolbarView()
    toolbar_view.add_top_bar(header_bar)
    toolbar_view.set_content(scroll)
    dialog.set_child(toolbar_view)

    dialog.present(parent)
    return dialog
